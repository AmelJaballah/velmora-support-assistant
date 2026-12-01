import json
import random
from pathlib import Path

from assistant import RETRIEVERS, answer, load_articles


def load_questions(folder="."):
    questions = []
    with open(Path(folder, "eval.jsonl"), encoding="utf-8") as file:
        for line in file:
            if line.strip():
                questions.append(json.loads(line))
    return questions


#judges 

def recall_at_k(ranked, gold, k):

    if not gold:
        return 0.0
    found = 0
    for article_id in gold:
        if article_id in ranked[:k]:
            found += 1
    return found / len(gold)


def keyword_judge(answer_text, keywords):
   
    if not keywords:
        return False
    for keyword in keywords:
        if keyword.lower() not in answer_text.lower():
            return False
    return True


def citation_ok(citations, gold):
    
    for article_id in citations:
        if article_id in gold:
            return True
    return False


def bootstrap_ci(values, n=2000, seed=42):
   
    rng = random.Random(seed)
    averages = []
    for _ in range(n):
        sample = [rng.choice(values) for _ in values]
        averages.append(sum(sample) / len(sample))
    averages.sort()
    return averages[int(0.025 * n)], averages[int(0.975 * n) - 1]


def verdict(r):
    if r["answerable"]:
        if r["refused"]:
            return "FALSE REFUSAL"
        return "CORRECT" if r["correct"] else "WRONG"
    return "GOOD REFUSAL" if r["refused"] else "ANSWERED BY MISTAKE"


# run all questions and count

def evaluate(retriever, questions):
   
    rows = []
    for q in questions:
        result = answer(q["question"], retriever)
        refused = len(result["citations"]) == 0
        row = {
            "method": retriever.name,
            "id": q["id"],
            "question": q["question"],
            "answerable": q["answerable"],
            "gold": q["source_articles"],
            "ranked": result["ranked"],
            "citations": result["citations"],
            "answer": result["text"],
            "coverage": round(result["coverage"], 3),
            "refused": refused,
            "recall@1": recall_at_k(result["ranked"], q["source_articles"], 1),
            "recall@3": recall_at_k(result["ranked"], q["source_articles"], 3),
            "recall@5": recall_at_k(result["ranked"], q["source_articles"], 5),
            "correct": False,
            "citation_ok": False,
        }
        if q["answerable"] and not refused:
            row["correct"] = keyword_judge(result["text"], q["answer_keywords"])
            row["citation_ok"] = citation_ok(result["citations"], q["source_articles"])
        rows.append(row)
    return rows


def summarize(rows):
    answerable = [row for row in rows if row["answerable"]]
    unanswerable = [row for row in rows if not row["answerable"]]
    n = len(answerable)
    correct_values = [1.0 if row["correct"] else 0.0 for row in answerable]
    return {
        "n_answerable": n,
        "n_unanswerable": len(unanswerable),
        "recall@1": sum(row["recall@1"] for row in answerable) / n,
        "recall@3": sum(row["recall@3"] for row in answerable) / n,
        "recall@5": sum(row["recall@5"] for row in answerable) / n,
        "correct": int(sum(correct_values)),
        "share_correct": sum(correct_values) / n,
        "correct_ci": bootstrap_ci(correct_values),
        "citation_ok": sum(1 for row in answerable if row["citation_ok"]),
        "good_refusals": sum(1 for row in unanswerable if row["refused"]),
        "false_refusals": sum(1 for row in answerable if row["refused"]),
    }


def failures(rows):
    failed = []
    for row in rows:
        if row["answerable"] and not row["correct"]:
            failed.append(row)
        elif not row["answerable"] and not row["refused"]:
            failed.append(row)
    return failed


# the one command 

def main():
    articles = load_articles(".")
    questions = load_questions(".")
    print("Articles:", len(articles), " Questions:", len(questions))

    all_rows = []
    summaries = {}
    for name, retriever_class in RETRIEVERS.items():
        rows = evaluate(retriever_class(articles), questions)
        all_rows += rows
        summaries[name] = summarize(rows)

        print("ALL 40 QUESTIONS:", name)
        for r in rows:
            print(r["id"], verdict(r), "|", r["question"])
            print("    cited:", r["citations"] or "none", " right:", r["gold"] or "none")
            print("    answer:", r["answer"])

        print("AILURES:", name)
        for r in failures(rows):
            print(r["id"], "|", r["question"])
            print("    right:", r["gold"], " cited:", r["citations"], " coverage:", r["coverage"])
            print("    answer:", r["answer"][:150])

    Path("results").mkdir(exist_ok=True)
    with open("results/results.jsonl", "w", encoding="utf-8") as file:
        for r in all_rows:
            file.write(json.dumps(r, ensure_ascii=False) + "\n")

    first = summaries["bm25"]
    n, m = first["n_answerable"], first["n_unanswerable"]
    print("\n===== SUMMARY:", n, "answerable +", m, "unanswerable questions =====")
    print("".ljust(40) + "bm25".rjust(12) + "tfidf".rjust(12))
    lines = [
        ("Recall@1 (answerable)", "recall@1"),
        ("Recall@3 (answerable)", "recall@3"),
        ("Recall@5 (answerable)", "recall@5"),
        ("Share of correct answers (answerable)", "share_correct"),
        ("  95% interval", "correct_ci"),
        ("Correct answers (of %d)" % n, "correct"),
        ("Cites a right article (of %d)" % n, "citation_ok"),
        ("Unanswerable correctly refused (of %d)" % m, "good_refusals"),
        ("Answerable refused by mistake (of %d)" % n, "false_refusals"),
    ]
    for label, key in lines:
        cells = ""
        for name in summaries:
            value = summaries[name][key]
            if key == "correct_ci":
                text = "%.0f-%.0f%%" % (value[0] * 100, value[1] * 100)
            elif key == "share_correct":
                text = "%.0f%%" % (value * 100)
            elif key.startswith("recall"):
                text = "%.3f" % value
            else:
                text = str(value)
            cells += text.rjust(12)
        print(label.ljust(40) + cells)
    print("\nEvery answer is saved in results/results.jsonl")


if __name__ == "__main__":
    main()
