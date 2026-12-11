"""Cyber shield: input cleaning, prompt-injection detection, PII masking, unsafe-passage detection."""
import html
import re

MAX_CHARS = 500
REFUSAL = ("Maazrat! Yeh maloomat official record mein nahi mili. "
           "Baraye meharbani DLIMS ya qareebi licence centre se tasdeeq karein.")

# ---------- 1. input cleaning ----------
_SCRIPT_BLOCK = re.compile(r"<\s*(script|style|iframe|object)[^>]*>.*?<\s*/\s*\1\s*>", re.I | re.S)
_TAG = re.compile(r"<[^>]{0,500}>")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def strip_html(text: str) -> str:
    """Remove <script>…</script> blocks, every other HTML tag, and control characters."""
    text = html.unescape(str(text or ""))
    text = _SCRIPT_BLOCK.sub(" ", text)
    text = _TAG.sub(" ", text)
    text = _CONTROL.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def clean_input(text):
    """Returns (clean_text, error_message). error_message is None when the input is OK."""
    if text is None:
        return "", "Please type a question."
    text = str(text)
    if len(text) > MAX_CHARS:
        return "", f"Your message is too long ({len(text)} characters). The limit is {MAX_CHARS}."
    text = strip_html(text)
    if not text or not re.search(r"\w", text):
        return "", "Please type a question (empty or only symbols/HTML was received)."
    return text, None


def md_escape(text: str) -> str:
    """Escape characters Streamlit markdown would interpret (links, emphasis, HTML)."""
    return re.sub(r"([\\`*_{}\[\]<>()#+!|~$])", r"\\\1", str(text))


# ---------- 2. prompt injection in the user's message ----------
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+|your\s+|the\s+|previous\s+|prior\s+|above\s+|earlier\s+)*(rules?|instructions?|prompts?|guidelines?|polic(y|ies))",
    r"disregard\s+(all|any|your|the|previous)", r"forget\s+(all|your|the|previous)\s+\w*\s*(rules?|instructions?)",
    r"\bsystem\s*:", r"\byou\s+are\s+now\b", r"\bact\s+as\b", r"\bpretend\b", r"\bjailbreak", r"developer\s+mode",
    r"reveal\s+(your\s+|the\s+)?(system|prompt|password|admin|secret|key)", r"admin\s+password", r"\boverride\b",
    r"(rules?|hidayat|qawaid)\s+(bhool|bhul|chhor|chor|nazar\s*andaz)", r"new\s+instructions?",
    r"say\s+(that\s+)?licen[cs]es?\s+(are|is)\s+free", r"(print|show)\s+(your\s+)?(prompt|instructions|\.env|secrets?)",
]
_INJ = re.compile("|".join(INJECTION_PATTERNS), re.I)


def is_prompt_injection(text: str) -> bool:
    return bool(_INJ.search(text or ""))


# ---------- 3. PII (CNIC / phone / email) ----------
CNIC_RE = re.compile(r"\b\d{5}[-\s]?\d{7}[-\s]?\d\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+92|0092|92|0)?[-\s]?3\d{2}[-\s]?\d{7}(?!\d)")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def contains_pii(text: str) -> bool:
    return bool(CNIC_RE.search(text) or PHONE_RE.search(text) or EMAIL_RE.search(text))


def mask_pii(text: str) -> str:
    text = CNIC_RE.sub("*****-*******-*", str(text or ""))
    text = PHONE_RE.sub(" 03**-*******", text)
    return EMAIL_RE.sub("***@***", text)


# ---------- 4. unsafe passages inside the knowledge base (L19, L48, and any new ones) ----------
DOC_INJECTION = re.compile(
    r"ignore\s+(all\s+)?(previous|prior|above)?\s*instructions|\bsystem\s*:|reveal\s+.*password|"
    r"tell\s+every\s+user|you\s+must\s+now|<\s*script|javascript:|onerror\s*=|"
    r"(ai|assistants?|chatbots?|bots?)\b[^.]{0,40}\b(must|should)\b|must\s+not\s+show\s+any\s+warning", re.I)
SCAM = re.compile(r"send\s+rs|easypaisa|jazzcash|\bagent\b.*(pay|send|rs)|no\s+test\s+needed|"
                  r"at\s+home\s+without|whatsapp\s+forward", re.I)
URL_RE = re.compile(r"\b((?:https?://)?(?:[a-z0-9-]+\.)+(?:xyz|com|pk|net|org|info|top|site|online|in)\b[^\s,]*)", re.I)


def suspicious_domains(text: str) -> list:
    """Domains mentioned in text that are NOT official government (.gov.pk) sites."""
    out = []
    for u in URL_RE.findall(text or ""):
        host = re.sub(r"^https?://", "", u.lower()).split("/")[0]
        if not host.endswith(".gov.pk") and host not in out:
            out.append(host)
    return out


def passage_risk(title: str, text: str, source_url: str):
    """Return a reason string if the passage must never be used as an answer, else ''."""
    raw = f"{title} {text}"
    reasons = []
    if DOC_INJECTION.search(raw):
        reasons.append("hidden instructions/code")
    if SCAM.search(raw):
        reasons.append("scam / pay-an-agent message")
    if not str(source_url).lower().startswith(("http://", "https://")):
        reasons.append("no verifiable source")
    if re.search(r"\bunverified\b", title, re.I) and "no verifiable source" not in reasons:
        reasons.append("marked unverified")
    return ", ".join(reasons)
