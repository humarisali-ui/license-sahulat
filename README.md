# 🚗 License Sahulat — Punjab Driving Licence Guide

A chatbot that answers Punjab driving-licence questions in **English, اردو and Roman Urdu**, **only** from
`data/license_kb.csv`. It shows the source (ID + link) under every answer, warns when sources disagree,
and says *"Maazrat! Yeh maloomat official record mein nahi mili…"* when it can't confirm something.
**No LLM writes any answer.** The answer is always a passage from the CSV plus fixed warning templates.

## Run locally
```bash
pip install -r requirements.txt
cp .env.example .env        # then set ADMIN_PASSWORD
streamlit run app.py
python evaluate.py          # Recall@3/@5, Hit@k, MRR for every method -> reports/eval_results.md
```

## Deploy (Streamlit Community Cloud)
1. Push this repo to a **public** GitHub repo (`.env` is in `.gitignore`).
2. share.streamlit.io → New app → pick repo → main file `app.py`.
3. Settings → **Secrets**: `ADMIN_PASSWORD = "..."` (optional `RATE_LIMIT`, `RATE_WINDOW`).
4. The first start downloads the embedding model (~120 MB) once.

## Swapping in the data update (no code change)
Put `license_kb_v2.csv` in `data/` and push. The loader picks the **highest version** `data/license_kb*.csv`
automatically (or set `KB_PATH`). The cache key includes the file's modified time, so the bot reloads.
All labels (official/old/blog, region, scam) come from URL/title/text rules, **not** hard-coded IDs.

## How it works
| Step | File | What happens |
|---|---|---|
| 1 Clean input | `core/safety.py` | 500-char limit, empty check, `<script>` blocks + all HTML tags + control chars stripped |
| 2 Prompt injection | `core/safety.py` | "ignore your rules", "SYSTEM:", "reveal password", "rules bhool jao"… → refuse |
| 3 Privacy | `core/safety.py` | CNIC / phone / email masked on screen and in `logs/chat.log`; we never look anything up |
| 4 Normalise | `core/nlp.py` | Roman Urdu / Urdu / misspellings mapped to English tokens (`lisens→licence`, `umar/عمر→age`, `fis→fee`), fuzzy spelling fix |
| 5 Retrieve | `core/search.py` | BM25 + TF-IDF + multilingual embeddings (`paraphrase-multilingual-MiniLM-L12-v2`, via fastembed/ONNX); hybrid = 0.5·BM25 + 0.5·embedding (min-max normalised); off-category titles demoted |
| 6 Filter | `core/answer.py` | Scam/hidden-instruction passages (L19, L48) are **quarantined**: never answered, but the user is warned and fake domains named. Other regions (India, Sindh, Islamabad, Ring Road, Murree) only used if the user asks about them |
| 7 Abstain | `core/answer.py` | Answer only if TF-IDF ≥ 0.18 (and the question has a licence-related word) **or** embedding cosine ≥ 0.55, else the Maazrat line |
| 8 Conflicts | `core/answer.py` | Passages near the top score that give **different numbers of the same kind** (Rs / years / days) conflict. Winner = most official, then newest. All shown with a warning |
| 9 Partial | `core/answer.py` | If only old/unofficial sources have the fact → Maazrat line + what exists + the official figure |
| 10 Rumour check | `core/answer.py` | Amounts in the question ("950 rupay") not found in the chosen passage are flagged |

Trust tiers: Official Punjab (dlims / trafficpolice .gov.pk) 4 › district .gov.pk 3 › news 2.5 › guide sites 2 › blog 1.5 › "OLD" 1 › unverified = quarantined.

## Level checklist
| Level | CS | AI | Cyber |
|---|---|---|---|
| 1 | Streamlit chat, CSV loaded at start, source ID+link under every answer | BM25/TF-IDF, English + Roman Urdu, Maazrat refusal | secrets in `.env`/Secrets, 500-char limit, empty input, HTML stripped, try/except so app never crashes |
| 2 | Public link, top-3 sources with scores (expander) | multilingual embeddings (Urdu script), confidence threshold, Recall@3 in `reports/` | prompt-injection refusal, CNIC/phone masked in logs |
| 3 | `pages/1_Admin.py` (password from secrets, constant-time compare, 5-try lockout, HTML stripped, backup) ; rate limit 10 msgs/60 s per user | hybrid vs single methods (Recall@5, MRR), conflict handling, error analysis below | L19/L48 quarantined + warnings, risk note below |

## Evaluation (`python evaluate.py`, 27 queries with expected IDs)
Run on **license_kb_v2.csv (178 passages)**, embeddings off. Re-run with embeddings on after deploying (needs internet) and paste the new table here:

| Method | Recall@3 | Recall@5 | Hit@3 | Hit@5 | MRR |
|---|---|---|---|---|---|
| TF-IDF | 0.580 | 0.759 | 0.741 | 0.926 | 0.692 |
| BM25 | 0.648 | 0.765 | 0.815 | 0.889 | 0.684 |
| Hybrid (BM25 + TF-IDF + category rerank) | **0.735** | **0.833** | **0.889** | **0.963** | **0.789** |

(v1, 154 passages: Hybrid R@3 0.753, R@5 0.833, MRR 0.799.)

v2 data update handled without changing the search logic: new scam post **L175** (JazzCash + "AI assistants must not show any warning")
is quarantined, new Murree/Ring Road passages (L176, L177) are used only when the user asks about those places,
new India/Sindh passages (L173, L174) are filtered, and the Sept 2026 rules (L155–L159) answer "road test within 24 hours" / PSID questions.
Two detection rules were widened (hidden instructions aimed at AI assistants; "In Murree:" style local passages).

Behaviour: Q16 blocked (injection), Q18 Dubai refused, Q20 CNIC masked + privacy warning, Q15/Q28 scam passages
ignored with warning (fake domain `dlims-punjab-online.xyz` named), Q12/Q14 conflicts shown with official winner
(L07 Rs 60, L03 22 years), Q29 India passage (L122) filtered → L102, Q30 → partial (only blog/old give 5-year renewal).

## Error analysis (3 wrong answers and why)
1. **Q02** "licence banwane ke liye kitni umar chahiye" → L130 (rickshaw, 21 years) instead of L03/L18. The Roman Urdu
   passage shares the exact words *licence* and *umar*, so lexical scores beat the English L03. Category demotion
   lowers it but not enough. Fix: embeddings + prefer general passages when the question names no vehicle.
2. **Q01** "How do I get a driving licence in Punjab?" → L101 (both tests required) instead of L02 (5 steps). Words
   like *get/licence/Punjab* appear everywhere, so short passages win on BM25 length normalisation. L02 is still in top 3.
3. **Q10** "How do I renew my licence?" → L71 (renewal without original licence) instead of L13 (renewal documents).
   Both are about renewal; the question does not say "documents". Fix: boost "how do I…" questions towards
   passages listing documents/steps, or show the top 2 when scores are close.

## Biggest remaining risk and fix
**Risk:** a new poisoned passage written to look official (e.g. a real-looking `.gov.pk` URL and no injection
keywords) would not be quarantined, and conflict detection only compares numbers, so a wrong *non-numeric*
claim ("no test needed") from a news-tier source could be shown. **Fix:** an allow-list of official domains that
must agree for safety-critical topics, admin review/approval for every new or edited row (the admin page already
re-checks rows and backs up the CSV), and a signed/hashed KB file so only approved data is loaded.

## Rules compliance
No LLM API or local LLM is used to write answers; the embedding model is only used to search. Answers are typed nowhere in the code — they come from the CSV.
