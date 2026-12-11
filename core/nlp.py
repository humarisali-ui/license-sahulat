"""Text normalisation for English, Urdu script and Roman Urdu (incl. common misspellings).

Idea: every query AND every passage is turned into a list of tokens. Roman Urdu / Urdu /
misspelled words also get an English "canonical" token added (e.g. "lisens" -> "licence",
"umar" -> "age", "عمر" -> "age"), so a Roman Urdu question can match an English passage.
"""
import difflib
import re
import unicodedata

URDU_CHARS = re.compile(r"[؀-ۿ]")
URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# canonical token -> variants (Roman Urdu, Urdu script, misspellings, English synonyms)
_CANON = {
    "licence": ["license", "licence", "licenses", "licences", "lisens", "lisence", "laisens", "laisans",
                "liscence", "licens", "lycense", "lic", "lisans", "lsc", "لائسنس", "لائیسنس", "لیسنس"],
    "fee": ["fees", "fis", "fess", "feez", "fess", "fise", "cost", "costs", "charges", "price", "rupay",
            "rupaye", "rupees", "rupee", "paise", "paisay", "kharcha", "فیس", "روپے", "قیمت"],
    "motorcycle": ["motorcycle", "motorbike", "bike", "motrsaikal", "motorsaikal", "motorsaikil",
                   "motersaikal", "motarsaikal", "motorcycl", "motarsycle", "motorsycle", "motercycle", "motorcyle", "motrcycle", "موٹرسائیکل", "سائیکل", "بائیک"],
    "car": ["car", "gari", "gaari", "gaadi", "gadi", "jeep", "کار", "گاڑی", "جیپ"],
    "age": ["age", "umar", "umr", "umer", "omar", "عمر"],
    "minimum": ["minimum", "min", "کم"],
    "year": ["year", "years", "saal", "sal", "yr", "yrs", "سال"],
    "month": ["month", "months", "mahine", "mahina", "maheene", "maah", "ماہ", "مہینے"],
    "day": ["day", "days", "din", "dino", "دن"],
    "week": ["week", "weeks", "hafte", "hafta", "ہفتے"],
    "document": ["documents", "document", "docs", "kaghzat", "kagzat", "kaghzaat", "kaghaz", "papers",
                 "dastavezat", "کاغذات", "دستاویزات"],
    "renew": ["renew", "renewal", "renewed", "tajdeed", "tajdid", "expired", "expire", "expiry", "تجدید"],
    "fine": ["fine", "fined", "fines", "jurmana", "jurmaana", "jurmane", "challan", "penalty", "جرمانہ"],
    "without": ["without", "bina", "baghair", "beghair", "bagair", "بغیر", "بغیرلائسنس"],
    "test": ["test", "tests", "imtihan", "ٹیسٹ"],
    "fail": ["fail", "failed", "faile", "ناکام"],
    "retest": ["retake", "retest", "dobara", "dubara", "again", "دوبارہ"],
    "duplicate": ["duplicate", "lost", "gum", "kho", "khoya", "damaged", "گم", "ڈپلیکیٹ"],
    "international": ["international", "idp", "abroad", "overseas", "bahir", "باہر"],
    "learner": ["learner", "lerner", "larner", "learning", "لرنر"],
    "permit": ["permit", "permits", "پرمٹ"],
    "online": ["online", "website", "site", "ghar", "app", "آن"],
    "valid": ["valid", "validity", "karamad", "کارآمد"],
    "verify": ["verify", "check", "real", "fake", "jaali", "asli", "tasdeeq", "authentic", "تصدیق"],
    "apply": ["apply", "banwana", "banwane", "banwaun", "banwayen", "banana", "darkhwast", "get", "obtain"],
    "together": ["together", "dono", "both", "combined", "saath", "sath"],
    "elicence": ["elicence", "elicense", "phone", "mobile", "download", "digital"],
    "track": ["track", "status", "ready", "tracking"],
    "pay": ["pay", "payment", "jama", "ادائیگی"],
    "late": ["late", "der", "delay", "تاخیر"],
}
SYNONYMS = {}
for canon, variants in _CANON.items():
    for v in variants:
        SYNONYMS.setdefault(v, set()).add(canon)
    SYNONYMS.setdefault(canon, set()).add(canon)

# multi-word phrases -> extra canonical tokens
PHRASES = [
    (r"kam az kam|kam se kam|کم از کم", "minimum"),
    (r"ek saath|ek sath|دونوں", "together"),
    (r"bain ul aqwami|بین الاقوامی", "international"),
    (r"موٹر سائیکل|motor cycle|motor saikal", "motorcycle"),
    (r"kitne ka|kitni fee|kitne paise|kitna kharcha|kitne ki", "fee"),
    (r"e[- ]?licen[cs]e|ای لائسنس|e-driving", "elicence"),
    (r"e[- ]?sign|ای سائن|sign test", "esign test"),
    (r"live abroad|bahar rehta|bahir rehta", "international overseas"),
]

NUMBER_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
                "teen": "3", "panch": "5"}

STOPWORDS = set("""
a an the is are was were be been do does did i my me we you your it its this that these those of to in on
for and or with at by from as how what which when where who whom why can could should would will shall
much many there here please tell about any some am have has had so if then than also just very into
ka ki ke hai hain hy he ho hota hoti hote kya ko se mein me main aur ya to na nahi nahin bhi kar karen
karna karte liye lye lie wala wali walay kaise kese kaisay kahan kab kitna kitni kitne sakte sakta sakti skte
hum mai mera meri mere mujhe aap apna apni ap ab koi kuch yeh ye woh wo
کیا ہے ہیں کے کی کا کو سے میں اور یا تو نہیں بھی کر لیے کتنا کتنی کتنے کیسے کب کہاں
""".split())


def normalize(text: str) -> str:
    """Lowercase, unify unicode forms, Urdu digits -> ASCII, '1,980' -> '1980'."""
    text = unicodedata.normalize("NFKC", str(text or "")).lower().translate(URDU_DIGITS)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    text = text.replace("ي", "ی").replace("ك", "ک").replace("ۀ", "ہ")
    return text


def _stem(tok: str) -> str:
    if tok.isascii() and len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def tokenize(text: str, vocab=None) -> list:
    """Return tokens + canonical expansions. If vocab is given, unknown words are fuzzy-corrected."""
    t = normalize(text)
    extra = []
    for pat, canon in PHRASES:
        if re.search(pat, t):
            extra.extend(canon.split())
    tokens = []
    for raw in re.findall(r"\w+", t):
        raw = NUMBER_WORDS.get(raw, raw)
        if raw in STOPWORDS or (len(raw) < 2 and not raw.isdigit()):
            continue
        tok = _stem(raw)
        tokens.append(tok)
        canon = SYNONYMS.get(raw) or SYNONYMS.get(tok)
        if not canon and vocab is not None and tok not in vocab and tok.isascii() and tok.isalpha() and len(tok) >= 5:
            canon = _fuzzy(tok, vocab)
        if canon:
            tokens.extend(c for c in canon if c != tok)
    return tokens + extra


def _fuzzy(tok, vocab):
    """Spelling correction: closest known word (KB vocabulary or synonym list)."""
    candidates = [w for w in vocab if w.isascii() and abs(len(w) - len(tok)) <= 3] + list(SYNONYMS)
    match = difflib.get_close_matches(tok, candidates, n=1, cutoff=0.84)
    if not match:
        return None
    m = match[0]
    return SYNONYMS.get(m, {m})


ROMAN_URDU_MARKERS = set("""hai hain hy kya ka ki ke ko se mein kitni kitna kitne kaise kese chahiye chahye
banwana banwane banwaun kahan kab nahi bhi karna karen sakte umar saal din rupay jurmana kaghzat liye""".split())


def detect_language(text: str) -> str:
    if URDU_CHARS.search(text or ""):
        return "ur"
    words = set(re.findall(r"[a-z]+", normalize(text)))
    return "roman_ur" if len(words & ROMAN_URDU_MARKERS) >= 1 else "en"


# ---------- numbers (used for conflict detection) ----------
_UNIT_DAYS = {"day": 1, "days": 1, "din": 1, "دن": 1, "week": 7, "weeks": 7, "hafte": 7, "ہفتے": 7}
_UNIT_MONTH = {"month", "months", "mahine", "mahina", "ماہ", "مہینے"}
_UNIT_YEAR = {"year", "years", "yr", "yrs", "saal", "sal", "سال"}


def extract_facts(text: str) -> dict:
    """Pull out money amounts and durations: {'rs': {950, 1980}, 'year': {1, 5}, 'day': {42}, 'month': {6}}."""
    t = normalize(text)
    for w, d in NUMBER_WORDS.items():
        t = re.sub(rf"\b{w}\b", d, t)
    facts = {"rs": set(), "year": set(), "day": set(), "month": set()}
    for m in re.finditer(r"(?:rs\.?|pkr)\s*(\d+)", t):
        facts["rs"].add(int(m.group(1)))
    for m in re.finditer(r"(\d+)\s*(?:rupay|rupaye|rupees|rupee|روپے)", t):
        facts["rs"].add(int(m.group(1)))
    for m in re.finditer(r"(\d+)\s*[- ]?\s*(\w+)", t):
        n, unit = int(m.group(1)), m.group(2)
        if unit in _UNIT_YEAR:
            facts["year"].add(n)
        elif unit in _UNIT_MONTH:
            facts["month"].add(n)
        elif unit in _UNIT_DAYS:
            facts["day"].add(n * _UNIT_DAYS[unit])
    return {k: v for k, v in facts.items() if v}


# categories that make a passage specific (demoted if the question does not mention them)
CATEGORY_WORDS = {"motorcycle", "car", "rickshaw", "ltv", "htv", "psv", "tractor", "agriculture", "commercial",
                  "duplicate", "international", "renew", "learner", "fine", "invalid", "disabled"}

# words that show a question is about driving licences at all (used by the abstain gate)
DOMAIN_WORDS = set(_CANON) | {"driving", "drive", "driver", "dlims", "esign", "sign", "highway", "challan",
                              "point", "traffic", "helmet", "overspeeding", "speed", "medical", "form", "centre",
                              "center", "van", "vehicle", "ltv", "htv", "psv", "rickshaw", "tractor", "cnic",
                              "photograph", "endorsement", "category", "permanent", "regular", "courier"}
