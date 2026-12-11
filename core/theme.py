"""Vintage 'old paper licence' look. Only static CSS/HTML written by us — never user or KB text."""
import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@700;900&family=Special+Elite&family=Lora:ital,wght@0,400;0,600;1,400&display=swap');

:root {
  --paper: #f3e9d2; --paper-dark: #e6d5b0; --ink: #3b2a1a; --sepia: #7a5c3a;
  --rust: #9c3d1f; --olive: #4f5d2f; --gold: #b8892b;
}

/* aged paper background */
.stApp {
  background-color: var(--paper);
  background-image:
    radial-gradient(circle at 20% 10%, rgba(255,255,255,.35) 0, transparent 40%),
    radial-gradient(circle at 85% 90%, rgba(122,92,58,.12) 0, transparent 45%),
    repeating-linear-gradient(0deg, rgba(122,92,58,.035) 0 1px, transparent 1px 4px);
  color: var(--ink);
}
html, body, .stApp, .stMarkdown, p, li, label, .stCaption { font-family: 'Lora', Georgia, serif !important; }
h1, h2, h3 { font-family: 'Playfair Display', Georgia, serif !important; color: var(--ink) !important; }
header[data-testid="stHeader"] { background: transparent; }

/* sidebar = darker kraft paper */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #e3cfa3 0%, #d9c08e 100%);
  border-right: 3px double var(--sepia);
}
section[data-testid="stSidebar"] * { color: var(--ink) !important; }
section[data-testid="stSidebar"] .stButton button {
  background: var(--paper); border: 1px dashed var(--sepia); border-radius: 2px;
  font-family: 'Special Elite', monospace !important; font-size: .82rem; color: var(--ink);
  box-shadow: 2px 2px 0 rgba(59,42,26,.25); transition: transform .1s;
}
section[data-testid="stSidebar"] .stButton button:hover { transform: translate(-1px,-1px); border-color: var(--rust); color: var(--rust) !important; }

/* header card */
.vintage-card {
  position: relative; margin: .2rem 0 1.4rem; padding: 1.4rem 8.5rem 1.1rem 1.6rem;
  background: linear-gradient(135deg, #fbf4e2 0%, #efdfba 100%);
  border: 3px double var(--sepia); border-radius: 6px;
  box-shadow: 0 0 0 6px var(--paper), 0 0 0 7px var(--sepia), 6px 8px 18px rgba(59,42,26,.25);
}
.vintage-card .eyebrow { font-family: 'Special Elite', monospace; letter-spacing: .25em; font-size: .72rem; color: var(--sepia); text-transform: uppercase; }
.vintage-card h1 { font-size: 2.5rem; margin: .1rem 0 .2rem; line-height: 1.1; padding: 0; }
.vintage-card .sub { font-style: italic; color: var(--sepia); }
.vintage-card .langs { margin-top: .6rem; font-family: 'Special Elite', monospace; font-size: .8rem; }
.vintage-card .langs span { border: 1px solid var(--sepia); padding: 2px 8px; margin-right: 6px; border-radius: 2px; background: rgba(255,255,255,.4); }
.stamp {
  position: absolute; right: 1.2rem; top: 1rem; transform: rotate(-12deg);
  border: 3px solid var(--rust); color: var(--rust); border-radius: 50%;
  width: 92px; height: 92px; display: flex; align-items: center; justify-content: center; text-align: center;
  font-family: 'Special Elite', monospace; font-size: .62rem; line-height: 1.15; opacity: .78;
  box-shadow: inset 0 0 0 3px var(--paper), inset 0 0 0 5px var(--rust);
}
@media (max-width: 640px) { .vintage-card { padding-right: 5rem; } .stamp { width: 64px; height: 64px; font-size: .45rem; right: .6rem; } .vintage-card h1 { font-size: 1.8rem; } }

/* chat messages = index cards */
div[data-testid="stChatMessage"] {
  background: #fbf6e9; border: 1px solid #cdb68a; border-radius: 3px; padding: .9rem 1rem;
  box-shadow: 3px 3px 0 rgba(122,92,58,.25); margin-bottom: .9rem;
}
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: #efe3c6; border-left: 5px solid var(--olive);
}
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) { border-left: 5px solid var(--rust); }
div[data-testid="stChatMessage"] pre, div[data-testid="stChatMessage"] code { font-family: 'Special Elite', monospace !important; background: transparent; }

/* alerts: muted vintage tones */
div[data-testid="stAlert"] { border-radius: 2px; border: 1px dashed var(--sepia); font-family: 'Lora', serif; }
div[data-testid="stAlertContentWarning"], div[data-testid="stAlertContentError"] { color: var(--ink) !important; }

/* expanders and tables */
div[data-testid="stExpander"] details { background: rgba(255,255,255,.35); border: 1px solid #cdb68a; border-radius: 2px; }
div[data-testid="stExpander"] summary { font-family: 'Special Elite', monospace; }

/* chat input = typewriter */
div[data-testid="stChatInput"] textarea { font-family: 'Special Elite', monospace !important; }
div[data-testid="stChatInput"] > div { background: #fbf6e9; border: 2px solid var(--sepia); border-radius: 3px; }
div[data-testid="stBottom"] > div { background: transparent; }
.stBottom, div[data-testid="stBottomBlockContainer"] { background: var(--paper); }

.source-tag { font-family: 'Special Elite', monospace; font-size: .8rem; color: var(--sepia); border-top: 1px dashed #cdb68a; padding-top: .4rem; margin-top: .4rem; }
.footer-note { text-align: center; font-family: 'Special Elite', monospace; font-size: .72rem; color: var(--sepia); margin-top: 1.5rem; }
</style>
"""

HEADER = """
<div class="vintage-card">
  <div class="stamp">PUNJAB<br>★ SAHULAT ★<br>EST. 2026</div>
  <div class="eyebrow">AIrHack 2026 · Punjab Driving Licence Guide</div>
  <h1>License Sahulat</h1>
  <div class="sub">Your trusted guide to the Punjab driving licence. Every answer comes from an official record.</div>
  <div class="langs"><span>English</span><span>اردو</span><span>Roman Urdu</span></div>
</div>
"""


def apply_theme(header: bool = True):
    st.markdown(CSS, unsafe_allow_html=True)
    if header:
        st.markdown(HEADER, unsafe_allow_html=True)
