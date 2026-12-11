"""Load the knowledge base CSV and label every passage (authority, age, region, safety).

Nothing about specific IDs is hard-coded: labels come from the URL, title and text, so a new
file (license_kb_v2.csv) works without code changes.
"""
import os
import re

import pandas as pd

from .safety import passage_risk, strip_html

REQUIRED = ["id", "title", "text"]
OPTIONAL = ["source_url", "last_updated", "language"]
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def default_kb_path() -> str:
    """KB_PATH env var wins; otherwise the newest license_kb*.csv in data/ (v2 beats v1)."""
    env = os.getenv("KB_PATH")
    if env:
        return env
    files = sorted(f for f in os.listdir(DATA_DIR) if re.match(r"license_kb.*\.csv$", f, re.I))
    if not files:
        raise FileNotFoundError("No license_kb*.csv found in data/")
    # license_kb_v3 > license_kb_v2 > license_kb
    files.sort(key=lambda f: (int(m.group(1)) if (m := re.search(r"v(\d+)", f)) else 1))
    return os.path.join(DATA_DIR, files[-1])


# --- where is the passage valid? (other provinces/countries or only one road/town) ---
FOREIGN_REGIONS = {
    "india": r"\bindia\b|not pakistan", "sindh": r"\bsindh\b", "islamabad": r"\bislamabad\b",
    "kpk": r"\bkpk\b|khyber", "balochistan": r"balochistan",
}
LOCAL_REGIONS = {"ring road": r"ring road", "murree": r"murree"}


def detect_region(title: str, text: str):
    """Returns (region, scope) e.g. ('india','foreign'), ('murree','local') or ('', '')."""
    t = f"{title} {text}".lower()
    restricted = re.search(r"\bonly\b|not punjab|not pakistan|province", t)
    for name, pat in FOREIGN_REGIONS.items():
        if re.search(pat, t) and (restricted or re.search(pat, title.lower())):
            return name, "foreign"
    for name, pat in LOCAL_REGIONS.items():
        if re.search(pat, t) and (restricted or re.search(pat, title.lower()) or t.startswith(f"in {name}")
                                  or re.search(rf"\b(in|on)( lahore)? {name}:", t)):
            return name, "local"
    return "", ""


def authority(title: str, text: str, url: str):
    """Trust tier: 4 = provincial official, 3 = district official, 2.5 news, 2 guide, 1.5 blog, 1 old."""
    u, tl, tx = url.lower(), title.lower(), text.lower()
    if tl.startswith("old") or re.search(r"old notice|outdated|older guide|has since been replaced|^old news", tl + " " + tx):
        return 1.0, "Old / outdated"
    if re.search(r"blogspot|forum|personal blog|not an official source", u + " " + tx):
        return 1.5, "Unofficial blog"
    if re.search(r"dlims\.punjab\.gov\.pk|trafficpolice\.punjab\.gov\.pk", u):
        return 4.0, "Official (Punjab)"
    if u.endswith(".gov.pk") or ".gov.pk/" in u:
        return 3.0, "Official (district)"
    if re.search(r"zameen|graana|gotest|pakwheels|guide|blog", u + " " + tl):
        return 2.0, "Guide website"
    return 2.5, "News report"


def load_kb(path: str = None) -> pd.DataFrame:
    path = path or default_kb_path()
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [c.strip().lower() for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"KB file is missing columns: {missing}")
    for c in OPTIONAL:
        if c not in df.columns:
            df[c] = ""
    for c in df.columns:
        df[c] = df[c].astype(str).str.strip()
    df = df[(df["id"] != "") & (df["text"] != "")].drop_duplicates("id", keep="last").reset_index(drop=True)

    df["risk"] = [passage_risk(r.title, r.text, r.source_url) for r in df.itertuples()]
    df["safe_text"] = df["text"].map(strip_html)  # what we display (never raw HTML)
    df["safe_title"] = df["title"].map(strip_html)
    auth = [authority(r.title, r.text, r.source_url) for r in df.itertuples()]
    df["authority"] = [a for a, _ in auth]
    df["tier"] = [t for _, t in auth]
    reg = [detect_region(r.title, r.text) for r in df.itertuples()]
    df["region"] = [r for r, _ in reg]
    df["region_scope"] = [s for _, s in reg]
    df["date"] = pd.to_datetime(df["last_updated"], errors="coerce").fillna(pd.Timestamp("1900-01-01"))
    return df
