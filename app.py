"""License Sahulat — Punjab driving licence guide (English / اردو / Roman Urdu).
Run:  streamlit run app.py
Every answer is a passage from the KB CSV, shown with its source. No LLM writes text."""
import os
import uuid

import streamlit as st

from core.answer import EMB_THRESHOLD, LEX_THRESHOLD, answer
from core.guard import RateLimiter, get_secret, log_event
from core.kb import default_kb_path, load_kb
from core.safety import MAX_CHARS, md_escape
from core.search import SearchEngine

st.set_page_config(page_title="License Sahulat", page_icon="🚗", layout="centered")


@st.cache_resource(show_spinner="Loading knowledge base and search model…")
def get_engine(path: str, mtime: float, use_emb: bool):  # mtime in the key -> swapping the CSV reloads it
    return SearchEngine(load_kb(path), use_embeddings=use_emb)


@st.cache_resource
def get_limiter():  # shared by all sessions
    return RateLimiter(limit=int(get_secret("RATE_LIMIT", "10")), window=int(get_secret("RATE_WINDOW", "60")))


def user_key() -> str:
    try:
        ip = st.context.headers.get("X-Forwarded-For", "")
        if ip:
            return ip.split(",")[0].strip()
    except Exception:
        pass
    if "sid" not in st.session_state:
        st.session_state.sid = str(uuid.uuid4())
    return st.session_state.sid


kb_path = default_kb_path()
use_emb = get_secret("USE_EMBEDDINGS", "1") != "0"
try:
    engine = get_engine(kb_path, os.path.getmtime(kb_path), use_emb)
except Exception as e:
    st.error(f"Could not load the knowledge base: {e}")
    st.stop()

# ---------------- sidebar ----------------
with st.sidebar:
    st.markdown("### 🚗 License Sahulat")
    st.caption(f"KB: `{os.path.basename(kb_path)}` · {len(engine.df)} passages")
    st.caption("Search: " + ("Hybrid BM25 + multilingual embeddings ✅" if engine.has_embeddings
                             else "Hybrid BM25 + TF-IDF (embeddings unavailable)"))
    st.caption(f"Abstain if TF-IDF < {LEX_THRESHOLD} and embedding < {EMB_THRESHOLD}")
    st.markdown("**Try:**")
    for ex in ["How do I get a driving licence in Punjab?", "lisens ki fis kitni hy motrsaikal",
               "موٹر سائیکل لائسنس کے لیے کم از کم عمر کیا ہے؟", "How much is the learner permit fee?",
               "Can I get a licence without a test?"]:
        if st.button(ex, use_container_width=True):
            st.session_state.pending = ex
    if st.button("🗑️ Clear chat", use_container_width=True):
        st.session_state.history = []
    st.caption("Answers come only from the provided passages. Always confirm on dlims.punjab.gov.pk.")

st.title("🚗 License Sahulat")
st.caption("Punjab driving licence guide · English · اردو · Roman Urdu")


# ---------------- rendering ----------------
def source_line(r: dict) -> str:
    url = r["source_url"]
    link = f"[{md_escape(url)}]({url})" if url.startswith("http") else md_escape(url)
    return f"**{r['id']}** · {md_escape(r['safe_title'])} · {r['tier']} · updated {r['last_updated']} · {link}"


def render(card: dict):
    kind = card["kind"]
    if kind == "error":
        st.warning(card["text"])
        return
    if kind in ("refusal", "blocked", "partial"):
        st.error(card["text"])
    else:
        st.markdown(md_escape(card["text"]))
        st.caption("📄 Source: " + source_line(card["source"]))
    for w in card["warnings"]:
        st.warning(md_escape(w))
    if card["conflicts"]:
        with st.expander(f"⚖️ Other sources ({len(card['conflicts'])}) — they disagree", expanded=True):
            for r in card["conflicts"]:
                st.markdown(f"- {md_escape(r['safe_text'])}")
                st.caption("  " + source_line(r))
    if card["top"]:
        with st.expander("🔎 Top 3 retrieved sources with scores"):
            rows = []
            for r in card["top"]:
                status = ("⛔ blocked: " + r["risk"]) if r["risk"] else (
                    f"📍 only {r['region']}" if r["region_scope"] else r["tier"])
                rows.append({"ID": r["id"], "Title": r["safe_title"][:60], "Hybrid": round(r["score"], 3),
                             "BM25": round(r["bm25"], 2), "TF-IDF": round(r["tfidf"], 3),
                             "Embedding": None if r["emb"] is None else round(r["emb"], 3), "Status": status,
                             "Link": r["source_url"]})
            st.dataframe(rows, hide_index=True, use_container_width=True)
            if card["confidence"] is not None:
                st.caption(f"Confidence of best passage: {card['confidence']:.3f}")


# ---------------- chat ----------------
st.session_state.setdefault("history", [])
for role, content in st.session_state.history:
    with st.chat_message(role):
        if role == "assistant":
            render(content)
        else:
            st.text(content)

typed = st.chat_input(f"Ask about licences… (max {MAX_CHARS} characters)", max_chars=MAX_CHARS)
question = typed if typed is not None else st.session_state.pop("pending", None)

if question is not None:
    from core.safety import mask_pii
    with st.chat_message("user"):
        st.text(mask_pii(question)[:MAX_CHARS])
    ok, wait = get_limiter().allow(user_key())
    if not ok:
        card = {"kind": "error", "text": f"⏳ Too many messages. Please wait {wait} seconds and try again."}
    else:
        try:
            card = answer(engine, question)
        except Exception:  # the app must never crash in front of a user
            card = {"kind": "error", "text": "Something went wrong while answering. Please rephrase your question."}
    with st.chat_message("assistant"):
        render(card)
    st.session_state.history.append(("user", mask_pii(question)[:MAX_CHARS]))
    st.session_state.history.append(("assistant", card))
    try:
        log_event(user_key(), question, card["kind"], card.get("source", {}) and card["source"]["id"] or "",
                  card.get("confidence"))
    except Exception:
        pass
