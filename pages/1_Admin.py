"""Password-protected admin page: add / edit / delete knowledge-base rows.
Password comes from Streamlit secrets or .env (ADMIN_PASSWORD) — never from the code."""
import os
import shutil
import time

import pandas as pd
import streamlit as st

from core.guard import check_password, get_secret
from core.kb import default_kb_path
from core.safety import passage_risk, strip_html

st.set_page_config(page_title="Admin · License Sahulat", page_icon="🔒")
from core.theme import apply_theme  # noqa: E402
apply_theme(header=False)
st.title("🔒 Admin — knowledge base")

ADMIN_PASSWORD = get_secret("ADMIN_PASSWORD")
MAX_TRIES, LOCK_SECONDS = 5, 300

if not ADMIN_PASSWORD:
    st.error("Admin is disabled: set ADMIN_PASSWORD in .env (local) or in the app's Secrets (cloud).")
    st.stop()

st.session_state.setdefault("admin_ok", False)
st.session_state.setdefault("fails", 0)
st.session_state.setdefault("locked_until", 0.0)

if not st.session_state.admin_ok:
    if time.time() < st.session_state.locked_until:
        st.error(f"Too many wrong passwords. Try again in {int(st.session_state.locked_until - time.time())} s.")
        st.stop()
    with st.form("login"):
        pw = st.text_input("Password", type="password", max_chars=200)
        if st.form_submit_button("Log in"):
            if check_password(pw, ADMIN_PASSWORD):
                st.session_state.admin_ok, st.session_state.fails = True, 0
                st.rerun()
            st.session_state.fails += 1
            if st.session_state.fails >= MAX_TRIES:
                st.session_state.locked_until, st.session_state.fails = time.time() + LOCK_SECONDS, 0
            st.error("Wrong password.")
    st.stop()

path = default_kb_path()
st.caption(f"Editing `{os.path.basename(path)}`. Changes are saved to the CSV and the bot reloads automatically.")
if st.button("Log out"):
    st.session_state.admin_ok = False
    st.rerun()

df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
edited = st.data_editor(df, num_rows="dynamic", use_container_width=True, hide_index=True, key="editor")

if st.button("💾 Save changes", type="primary"):
    new = edited.fillna("").astype(str)
    for c in ["title", "text"]:
        new[c] = new[c].map(strip_html)  # no HTML/script can be stored
    new["id"] = new["id"].str.strip()
    errors = []
    if (new["id"] == "").any() or (new["text"].str.strip() == "").any():
        errors.append("Every row needs an id and a text.")
    if new["id"].duplicated().any():
        errors.append("Duplicate ids: " + ", ".join(new.loc[new["id"].duplicated(), "id"]))
    if errors:
        for e in errors:
            st.error(e)
    else:
        shutil.copy(path, path + ".bak")  # one-step undo
        new.to_csv(path, index=False, encoding="utf-8")
        risky = [(r.id, passage_risk(r.title, r.text, r.source_url)) for r in new.itertuples()]
        risky = [f"{i} ({why})" for i, why in risky if why]
        st.success(f"Saved {len(new)} rows. Backup written to {os.path.basename(path)}.bak")
        if risky:
            st.info("These rows will be quarantined (never used as answers): " + ", ".join(risky))
        st.cache_resource.clear()
