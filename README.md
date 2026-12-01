# Velmora help-center assistant

A simple question-answering assistant for the 30 Velmora help-center articles (`kb/`), and an evaluation
that measures it on the 40 questions of `eval.jsonl`.

The assistant finds the best article, answers with **1 or 2 sentences copied from it**, and cites its id
(for example `KB-06`). When the help center does not cover the question, it says **"I don't know"** and cites nothing.

## Files

| File | What it contains |
|---|---|
| `assistant.py` | Loading the articles, text cleaning, the two search methods (BM25 and TF-IDF), and `answer()` |
| `run_eval.py` | The judges, the metrics, and the one command that evaluates the 40 questions |
| `tests.py` | 8 automated tests |
| `README.md` | This file: how to run, results, choices, failure analysis |
| `DESIGN.md` | The one-page design note, with the Limits section |
| `kb/`, `eval.jsonl` | The provided data, not modified |

**Requirements:** Python 3.9 or newer. **Nothing to install**: only the standard library is used. No API key, no account, no network.

## How to run

Ask one question (run from this folder):

```
python assistant.py "How long is a gift card valid?"
python assistant.py "How long is a gift card valid?" --method tfidf
```

Evaluate on all 40 questions, with **one command**:

```
python run_eval.py
```

For each method (BM25, then TF-IDF) it prints:
1. **all 40 questions**: a verdict (CORRECT, WRONG, FALSE REFUSAL, GOOD REFUSAL or ANSWERED BY MISTAKE), the
   cited and the right articles, and the full answer;
2. the failed questions again, with their coverage.

It ends with a **summary table** comparing the two methods. Every answer is also saved in
**`results/results.jsonl`**: one JSON line per question and method (80 lines), with the answer, the citations,
the top 5 articles, the coverage, recall@1/3/5 and the judges' results.

The numbers are the same at every run: there is no randomness except the bootstrap, which has a fixed seed (42).

## How to test

```
python tests.py
```

8 tests on a tiny hand-made help center, so no data is needed and the right result is obvious.
- **6 test the evaluation code:** recall@k, the keyword judge, the citation judge, the counting of refusals
  and correct answers, unanswerable questions left out of recall, and the bootstrap's reproducibility.
- **2 test the assistant:** it answers with the right citation, and it refuses an off-topic question.

## How it works

**Text cleaning.** Lower case; common words removed ("the", "how"); simple endings cut ("parcels" becomes "parcel").
Numbers like `7.90` and `14:00` stay whole, because prices and times are often the answer.

**Search.** **BM25** (default; k1 = 1.5 and b = 0.75, the usual values) or **TF-IDF + cosine similarity**, for
comparison. Both have the same function, `search(question, k)`, so the evaluation can compare them fairly.

**Old articles.** An article not updated for more than 2 years (by its `updated` field; today is 1 July 2026)
has its score divided by 2. Only KB-07 (2022) is affected: it gives older Express prices than KB-06 (2026).

**Refusal.** *Coverage* = the share of the question's words, weighted by rarity, found in the best article.
A word found in no article ("Lyon", "reseller") weighs a lot. Below **0.40**: "I don't know", no citation.

**Answer.** The 2 sentences of the best article that share the rarest words with the question, in reading order,
copied as they are, and the article's id as citation.

## Results

From `python run_eval.py` (35 answerable and 5 unanswerable questions):

| Metric | BM25 | TF-IDF |
|---|---|---|
| Recall@1 (answerable) | 0.843 | 0.786 |
| Recall@3 (answerable) | 0.900 | 0.857 |
| Recall@5 (answerable) | 0.900 | 0.900 |
| **Share of correct answers** (answerable, keyword judge) | **71%** (25/35) | 71% (25/35) |
| 95% bootstrap interval | 57–86% | 57–86% |
| Cites a right article | 28/35 | 27/35 |
| **Unanswerable correctly refused** | **5/5** | 5/5 |
| **Answerable refused by mistake** | **5/35** | 6/35 |

BM25 is the default: it ranks better (recall@1 0.843 vs 0.786) and gives the same number of correct answers.

**How to read these numbers:**
- **Only the 40 provided questions exist, and the 0.40 threshold was chosen on them**: it is the smallest value
  that refuses all 5 unanswerable questions. At 0.35, only 4 of the 5 would be refused. Nothing else was tuned
  on the scores: BM25 uses its usual values, the 2-year rule comes from reading the articles, and the answer is
  always 2 sentences. An earlier version had a synonym list written after reading the failures; I removed it
  because it was fitted to these questions. **These numbers describe these 40 questions, not general performance.**
- With 35 questions, one question is about 3 points, which is why the interval is wide.
- The keyword judge needs the exact expected words, so it can be too strict (Q17 below).

## Failure analysis

BM25, threshold 0.40. I checked every failure by hand against the articles.
**10 questions fail**: 10 of the 35 answerable ones, and none of the 5 unanswerable ones. TF-IDF fails on the
same 10; it refuses Q08 instead of answering it wrongly, and cites the wrong article (KB-09) for Q17.

| Cause | Questions |
|---|---|
| A. Refusal failure: the customer's words are not the help center's words | Q05, Q10, Q15, Q22, Q27 |
| B. Retrieval failure: a wrong article is ranked first | Q02, Q08 |
| C. Answer extraction: right article, wrong sentence | Q37, Q17 |
| D. Conflicting articles: the second one is not shown | Q04 |

### A. Refusal failure: different words (5)

| Question | Expected | Assistant | Why |
|---|---|---|---|
| **Q05** "My package has been stuck on the same status for a week…" | KB-09: contact support after 7 days | "I don't know" | "package", "stuck", "status", "week" are not in KB-09 ("parcel", "tracking", "7 days"). KB-09 is ranked 12th. |
| **Q15** "Can I send back something I bought by mistake?" | KB-12: within 30 days | "I don't know" | KB-12 says "return", not "send back", "bought", "mistake". Ranked 14th. |
| **Q27** "I can't remember how to get into my profile anymore." | KB-20: Forgot password, reset link | "I don't know" | KB-20 says "password", "account"; never "remember", "profile". Ranked 21st. |
| **Q10** "How fast is Express delivery and what is the order cut-off time?" | KB-06: next working day, before 14:00 | "I don't know" (coverage 0.26) | KB-06 is ranked 1st, but "fast", "time", "cut", "off" are not in it. |
| **Q22** "I received a broken item. How fast must I report it?" | KB-16: within 48 hours | "I don't know" (coverage 0.34) | KB-16 is ranked 1st, but it says "damaged", not "broken". |

The assistant prefers silence to a wrong answer, as intended, but it costs 5 answerable questions. In Q10 and Q22 the
search was right and only the refusal rule failed.

### B. Retrieval failure: wrong article first (2)

- **Q02 "Which payment methods can I use?"** Expected KB-02 (Visa, Mastercard, PayPal, SEPA…). The assistant cited
  **KB-15 (Refunds)**: "We refund to your original payment method…". KB-15 also contains "payment method" and is a
  bit shorter (27 words vs 31), and BM25 favours shorter articles: 4.52 vs 4.25. KB-02 is 2nd.
- **Q08 "How long do refunds take?"** Expected 5 business days (KB-15), and 10 for sale items (KB-13). The assistant
  cited **KB-09 (Parcel lost)**: "…an investigation with the carrier, which takes up to 10 working days. Then we send a
  new parcel or refund you." KB-09 contains "takes" and "refund"; KB-15 only "refund", so it is 3rd.
  **This is the most serious failure: a confident, wrong answer with a citation.**

### C. Answer extraction: wrong sentence (2)

- **Q37 "What are the opening hours of customer support?"** The assistant found KB-27 but answered "We answer emails
  within 24 hours on working days." Title words are ignored when choosing the sentence ("customer", "support"), so
  only "hours" is left, and it is in the wrong sentence. The right one says "Monday to Friday, 9:00 to 18:00 CET".
- **Q17 "Can you deliver to Switzerland?"** The assistant found KB-11 and answered "We deliver to Belgium, Germany,
  Spain, Italy, the Netherlands and Portugal." The key sentence ("We do not ship to countries outside the European
  Union") says "ship", not "deliver". The answer implies "no", but the judge needs the exact phrase, so this is
  **partly a judge limitation**.

### D. Conflicting articles (1)

- **Q04 "How many days do I have to return an item?"** Expected 30 days (KB-12) **and** 14 days for sale items (KB-13).
  The assistant gave only 30 days. KB-13 is ranked 2nd, but only the best article is used. Conflict detection was cut
  because of the 3-hour limit.

### Difficult cases that passed

- **Q03 and Q18 (delivery prices).** KB-07 (2022) gives older prices than KB-06 (2026). Thanks to the date rule, KB-06
  comes first and the current prices are given.
- **The 5 unanswerable questions were refused, but 4 only just.** Q06 (Lyon) had coverage 0.0; the others had 0.27 to 0.35.
  Q30 ("carbon footprint of a standard delivery") reached 0.35 because "standard" and "delivery" are in KB-24.

## Limitations

- **Only words are matched, not meaning**, so "broken" does not match "damaged". This causes most wrong refusals.
- **One article per answer**: when two articles disagree (KB-12 vs KB-13), only one is shown.
- **The refusal threshold is fragile**: 4 of the 5 unanswerable questions are at 0.27–0.35, close to 0.40.
- **The keyword judge** can be too strict (exact phrase) or too easy (a keyword in the wrong sentence still counts).

More, with what I would do next, in the Limits section of [DESIGN.md](DESIGN.md).

## Notes on the data

`kb/` and `eval.jsonl` were not modified. Things I noticed:
- **KB-07 (2022) contradicts KB-06 (2026)** on Express delivery (9.90 vs 7.90 EUR) and on free standard delivery (80 vs 60 EUR). KB-07 looks outdated.
- **KB-13 (summer sale) differs from KB-12 and KB-15** for sale items (14 vs 30 days to return, 10 vs 5 days to refund). It ends on 20 July 2026, but its header has no end date.
- **Q17's keyword** is a whole sentence, so a correct answer in other words fails.
