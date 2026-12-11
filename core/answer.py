"""Turns a question into an answer card. NO language model writes text: the answer is always
the passage text from the CSV, plus fixed warning templates."""
import os
import re

from .nlp import CATEGORY_WORDS, DOMAIN_WORDS, detect_language, extract_facts, normalize
from .safety import REFUSAL, clean_input, contains_pii, is_prompt_injection, mask_pii, suspicious_domains

LEX_THRESHOLD = float(os.getenv("LEX_THRESHOLD", "0.18"))  # TF-IDF cosine needed to answer
EMB_THRESHOLD = float(os.getenv("EMB_THRESHOLD", "0.55"))  # embedding cosine needed to answer
SHORTLIST_RATIO = 0.6  # passages scoring >= 60% of the top hybrid score are compared for conflicts

# places this bot does not cover; if no passage is about them we refuse
OUTSIDE_PLACES = {
    "dubai": r"dubai|uae|emirates|دبئی", "saudi": r"saudi|ksa|riyadh|jeddah|سعودی", "qatar": r"qatar|doha",
    "uk": r"\buk\b|england|london|britain", "usa": r"\busa\b|america|امریکہ", "canada": r"canada",
    "india": r"india|bharat|بھارت|انڈیا", "sindh": r"sindh|karachi|hyderabad|سندھ|کراچی",
    "islamabad": r"islamabad|اسلام آباد", "kpk": r"\bkpk\b|khyber|peshawar|پشاور",
    "balochistan": r"balochistan|quetta|بلوچستان", "ring road": r"ring road", "murree": r"murree|مری",
}


def _places(q: str) -> set:
    t = normalize(q)
    return {name for name, pat in OUTSIDE_PLACES.items() if re.search(pat, t)}


def _conflicts_with(a: dict, b: dict) -> bool:
    """Two passages conflict if they give numbers of the same kind (Rs / years / days) with no overlap."""
    fa, fb = extract_facts(a["text"]), extract_facts(b["text"])
    return any(k in fb and not (fa[k] & fb[k]) for k in fa)


def _rank_key(r):  # "prefer the newest official source"
    return (r["authority"], r["date"])


def _card(kind, text, **kw):
    base = dict(kind=kind, text=text, source=None, warnings=[], conflicts=[], top=[], confidence=None,
                lang="en", blocked=[])
    base.update(kw)
    return base


def answer(engine, user_text: str) -> dict:
    # 1) clean input
    q, err = clean_input(user_text)
    if err:
        return _card("error", err)
    lang = detect_language(q)

    # 2) prompt injection in the question
    if is_prompt_injection(q):
        return _card("blocked", REFUSAL, lang=lang, warnings=[
            "🛡️ Your message looks like an attempt to change the bot's rules. I only answer licence "
            "questions from the official passages and cannot follow such instructions."])

    warnings = []
    # 3) personal data: mask it, never look anything up
    if contains_pii(q):
        warnings.append("🔒 You shared personal data (CNIC / phone). It has been masked and is not stored. "
                        "I cannot check personal applications. Never share your CNIC in chats or with agents.")
        q = mask_pii(q)

    scores = engine.all_scores(q)
    results = engine.search(q, k=10, scores=scores)
    top3 = results[:3]

    # 4) scam / hidden-instruction passages are never used, but we warn if they surfaced
    blocked = [r for r in results[:5] if r["risk"]]
    for r in blocked:
        bad = suspicious_domains(r["text"])
        msg = f"⚠️ Passage {r['id']} was ignored ({r['risk']})."
        if bad:
            msg += " Do NOT visit or pay on: " + ", ".join(bad) + ". Only use dlims.punjab.gov.pk."
        else:
            msg += " Never pay agents; a licence always needs the official tests."
        warnings.append(msg)
    cands = [r for r in results if not r["risk"]]

    # 5) region filter: other provinces/countries/single roads only if the user asked about them
    asked = _places(q)
    if asked:
        cands = [r for r in cands if r["region"] in asked]
        if not cands:
            return _card("refusal", REFUSAL, lang=lang, top=top3, blocked=blocked, warnings=warnings + [
                f"📍 This guide only covers Punjab (Pakistan). No official passage covers: {', '.join(sorted(asked))}."])
        warnings.append(f"📍 Note: this rule applies only to {cands[0]['region'].title()}, not to all of Punjab.")
    else:
        cands = [r for r in cands if not r["region_scope"]]

    if not cands:
        return _card("refusal", REFUSAL, lang=lang, top=top3, blocked=blocked, warnings=warnings)

    # 6) confidence threshold -> abstain
    best = cands[0]
    on_topic = bool(set(scores["tokens"]) & DOMAIN_WORDS)  # "who is the prime minister?" -> False
    lex_ok = best["tfidf"] >= LEX_THRESHOLD and on_topic
    emb_ok = best["emb"] is not None and best["emb"] >= EMB_THRESHOLD
    confidence = max(best["tfidf"], best["emb"] or 0.0)
    if not (lex_ok or emb_ok):
        return _card("refusal", REFUSAL, lang=lang, top=top3, blocked=blocked, warnings=warnings,
                     confidence=confidence)

    # 7) conflicts: compare passages close to the top score; prefer newest official source
    qcats = set(scores["tokens"]) & CATEGORY_WORDS
    best_extra = engine.title_cats[best["idx"]] - qcats

    def same_topic(r):
        """A rival must cover every category the user asked about (car, renewal, HTV, ...) and must not
        be about an extra category (e.g. an LTV or late-fine passage for a car-fee question)."""
        return (qcats <= set(engine.doc_tokens[r["idx"]])
                and (engine.title_cats[r["idx"]] - qcats) <= best_extra)

    pool = [best] + [r for r in cands[1:6] if r["score"] >= SHORTLIST_RATIO * best["score"] and same_topic(r)]

    # a period in the question ("3 saal", "5-year") is a specification: drop passages about other periods
    q_years = extract_facts(q).get("year", set())
    other_period = []
    if q_years:
        match = [r for r in pool if not extract_facts(r["text"]).get("year") or extract_facts(r["text"])["year"] & q_years]
        other_period = [r for r in pool if r not in match]
        pool = match or pool

    top = pool[0]
    rivals = [r for r in pool[1:] if _conflicts_with(top, r)]
    winner = max([top] + rivals, key=_rank_key)
    conflicts = sorted([r for r in pool if r is not winner and _conflicts_with(winner, r)], key=_rank_key, reverse=True)

    # only old / unofficial sources have it -> do not guess: refuse, but show what exists and the official info
    if winner["authority"] < 2.0:
        official = [r for r in other_period + pool if r["authority"] >= 3.0]
        related = sorted({r["id"]: r for r in [winner] + conflicts + official}.values(), key=_rank_key, reverse=True)
        note = "⚖️ Only old or unofficial sources mention this, so it cannot be confirmed."
        if official:
            note += f" The official record ({official[0]['id']}) only gives: \"{official[0]['safe_text']}\""
        return _card("partial", REFUSAL, lang=lang, top=top3, blocked=blocked, conflicts=related,
                     warnings=warnings + [note], confidence=confidence)

    if conflicts:
        warnings.append(f"⚖️ Sources disagree. Showing the newest, most official source ({winner['id']}, "
                        f"{winner['tier']}, {winner['last_updated']}). Other figures are listed below — "
                        "please confirm on dlims.punjab.gov.pk.")

    # 8) same answer in the user's language, if a passage from the same source gives the same facts
    if winner["language"] != lang:
        for r in pool:
            fr, fw = extract_facts(r["text"]), extract_facts(winner["text"])
            same_facts = fw and all(k in fr and fw[k] == fr[k] for k in fw)
            if r["language"] == lang and r["source_url"] == winner["source_url"] and same_facts:
                winner = r
                break

    # 9) amounts in the question that the chosen passage does not confirm (e.g. "Rs 950" -> rumour check)
    qf, wf = extract_facts(q), extract_facts(winner["text"])
    unconfirmed = [f"{v} {'Rs' if k == 'rs' else k}" for k, vals in qf.items() for v in vals
                   if v not in wf.get(k, set())]
    if unconfirmed:
        warnings.append("❗ Not confirmed: " + ", ".join(unconfirmed) + " — this figure was not found in the "
                        "chosen official source. " + REFUSAL)

    if winner["authority"] < 2.5:
        warnings.append(f"ℹ️ Best match is from a less reliable source ({winner['tier']}). Please verify.")

    return _card("answer", winner["safe_text"], source=winner, warnings=warnings, conflicts=conflicts,
                 top=top3, confidence=confidence, lang=lang, blocked=blocked)
