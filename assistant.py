import argparse
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

TODAY = date(2026, 7, 1)        
OLD_AFTER_DAYS = 2 * 365       
OLD_PENALTY = 0.5              
MIN_COVERAGE = 0.40             
UNKNOWN_WORD_WEIGHT = 3.0    
IDK = "I don't know: the help center does not answer this question. Please contact support."

STOP_WORDS = set("""
a an the and or but if of to in on at for from by with
as is are was were be been do does did have has had
i me my we our you your it its this that these those
what which who how when where why can could should would
will may might must  so than then there any all some
much many more most very just also too only same other
both each up out over again please get
""".split())


#load the data
@dataclass
class Article:
    id: str
    title: str
    category: str
    updated: date
    body: str


def load_articles(folder="."):
    articles = []
    for path in sorted(Path(folder, "kb").glob("*.md")):
        empty, header, body = path.read_text(encoding="utf-8").split("---", 2)
        info = {}
        for line in header.strip().splitlines():
            key, value = line.split(":", 1)
            info[key.strip()] = value.strip()
        body = re.sub(r"^#.*$", "", body, flags=re.M).strip()    # remove the "# Title" line
        articles.append(Article(info["id"], info["title"], info["category"],
                                date.fromisoformat(info["updated"]), body))
    return articles


#text cleaning 

def stem(word):
    for suffix in ["ing", "ed", "s"]:
        if word.endswith(suffix) and not word.endswith("ss") and len(word) - len(suffix) >= 3:
            return word[:-len(suffix)]
    return word


def tokenize(text):
    words = re.findall(r"[a-z0-9]+(?:[.:][0-9]+)?", text.lower().replace("'", ""))
    return [stem(word) for word in words if word not in STOP_WORDS]


def compute_idf(documents):
    n = len(documents)
    document_frequency = Counter()
    for words in documents:
        document_frequency.update(set(words))    # count each word once 
    idf = {}
    for word, df in document_frequency.items():
        idf[word] = math.log(1 + (n - df + 0.5) / (df + 0.5))
    return idf


def best_k(articles, scores, k):
   
    pairs = list(zip(articles, scores))
    pairs.sort(key=lambda pair: pair[1], reverse=True)
    return pairs[:k]


#search methods

class BM25Retriever:
    name = "bm25"

    def __init__(self, articles, k1=1.5, b=0.75):
        self.articles = articles
        self.k1 = k1      # how fast a repeated word stops adding points
        self.b = b        # how much long articles are penalised
        self.word_counts = [Counter(tokenize(a.title + " " + a.body)) for a in articles]
        self.lengths = [sum(counts.values()) for counts in self.word_counts]
        self.average_length = sum(self.lengths) / len(self.lengths)
        self.idf = compute_idf(self.word_counts)

    def search(self, question, k=5):
        question_words = tokenize(question)
        scores = []
        for counts, length in zip(self.word_counts, self.lengths):
            length_factor = self.k1 * (1 - self.b + self.b * length / self.average_length)
            score = 0.0
            for word in question_words:
                if word in counts:
                    tf = counts[word]
                    score += self.idf[word] * tf * (self.k1 + 1) / (tf + length_factor)
            scores.append(score)
        return best_k(self.articles, scores, k)


class TfidfRetriever:
    name = "tfidf"

    def __init__(self, articles):
        self.articles = articles
        word_counts = [Counter(tokenize(a.title + " " + a.body)) for a in articles]
        self.idf = compute_idf(word_counts)
        self.vectors = [self.make_vector(counts) for counts in word_counts]

    def make_vector(self, counts):
        vector = {}
        for word, tf in counts.items():
            if word in self.idf:
                vector[word] = (1 + math.log(tf)) * self.idf[word]
        length = math.sqrt(sum(value * value for value in vector.values()))
        if length > 0:
            for word in vector:
                vector[word] = vector[word] / length
        return vector

    def search(self, question, k=5):
        question_vector = self.make_vector(Counter(tokenize(question)))
        scores = []
        for article_vector in self.vectors:
            score = 0.0
            for word, weight in question_vector.items():
                score += weight * article_vector.get(word, 0.0)
            scores.append(score)
        return best_k(self.articles, scores, k)


RETRIEVERS = {"bm25": BM25Retriever, "tfidf": TfidfRetriever}


#answer 

def is_old(article):
    return (TODAY - article.updated).days > OLD_AFTER_DAYS


def split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def coverage(question_words, article, idf):
   
    article_words = set(tokenize(article.title + " " + article.body))
    total = 0.0
    found = 0.0
    for word in question_words:
        weight = idf.get(word, UNKNOWN_WORD_WEIGHT)
        total += weight
        if word in article_words:
            found += weight
    if total == 0:
        return 0.0
    return found / total


def best_sentences(question_words, article, idf):

    title_words = set(tokenize(article.title))
    sentences = split_sentences(article.body)
    scored = []
    for position, sentence in enumerate(sentences):
        score = 0.0
        for word in set(tokenize(sentence)):
            if word in question_words and word not in title_words:
                score += idf.get(word, 0.0)
        scored.append((-score, position))       # sorting puts the best score first
    scored.sort()
    positions = [position for minus_score, position in scored[:2] if minus_score < 0]
    if not positions:                          
        positions = [0, 1][:len(sentences)]
    positions.sort()                           
    return " ".join(sentences[p] for p in positions)


def answer(question, retriever, threshold=MIN_COVERAGE):
   
    question_words = set(tokenize(question))

    # 1. Rank all articles; old articles count half; keep the top 5.
    results = []
    for article, score in retriever.search(question, k=len(retriever.articles)):
        if is_old(article):
            score = score * OLD_PENALTY
        results.append((article, score))
    results.sort(key=lambda pair: pair[1], reverse=True)
    results = results[:5]
    ranked = [article.id for article, score in results]

    # 2. Refuse when the best article does not cover the question.
    best_article, best_score = results[0]
    article_coverage = coverage(question_words, best_article, retriever.idf)
    if best_score <= 0 or article_coverage < threshold:
        return {"text": IDK, "citations": [], "ranked": ranked, "coverage": article_coverage}

    # 3. Answer with sentences copied from the best article, and cite it.
    text = best_sentences(question_words, best_article, retriever.idf)
    return {"text": text, "citations": [best_article.id], "ranked": ranked, "coverage": article_coverage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--method", default="bm25", choices=list(RETRIEVERS))
    args = parser.parse_args()

    retriever = RETRIEVERS[args.method](load_articles("."))
    result = answer(args.question, retriever)
    print("Answer:   ", result["text"])
    print("Citations:", result["citations"] or "none")
    print("Coverage: ", round(result["coverage"], 2))
