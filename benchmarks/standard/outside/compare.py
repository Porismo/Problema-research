#!/usr/bin/env python3
"""Read the certified answers in the notation of the set and compare.

    python3 compare.py FOLDER

This is the first step that opens published.jsonl. It writes results.jsonl
with one line per question and prints the tables of the README.
"""
import collections
import hashlib
import json
import os
import re
import sys
from fractions import Fraction

from translate import collect, expression

MANY = "no single answer"


def lines(folder, name):
    with open(os.path.join(folder, name)) as file:
        return [json.loads(line) for line in file]


def evaluate(e):
    """A published coefficient such as -5/4."""
    if isinstance(e, int):
        return Fraction(e)
    op, *args = e
    a, *b = map(evaluate, args)
    return {"neg": lambda: -a, "add": lambda: a + b[0], "sub": lambda: a - b[0],
            "mul": lambda: a * b[0], "div": lambda: a / b[0]}[op]()


def polynomial(found, names):
    """Print coefficients the way the set does, up to the order of terms."""
    shown = []
    for key, c in sorted(found.items(), reverse=True):
        powers = [name if k == 1 else f"{name}**{k}" for name, k in zip(names, key) if k]
        size = [] if abs(c.numerator) == 1 and powers else [str(abs(c.numerator))]
        text = "*".join(size + powers) + (f"/{c.denominator}" if c.denominator > 1 else "")
        shown.append(("- " if c < 0 else "+ ") + text)
    text = " ".join(shown).removeprefix("+ ") or "0"
    return "-" + text[2:] if text[:2] == "- " else text


def monomials(text, names):
    """The coefficients of a published polynomial."""
    found = {key: sum(map(evaluate, terms)) for key, terms in collect(expression(text), names).items()}
    return {key: c for key, c in found.items() if c}


def fraction(value):
    """A number of the general language or, as a pair, of a family."""
    if isinstance(value, list):
        value = value[1:] if value[0] == "div" else value
        return Fraction(*value)
    return Fraction(value)


def read(item, answer):
    """Our answer as text."""
    kind = item["kind"]
    if kind == "number":
        return str(fraction(answer["answer"] if isinstance(answer, dict) else answer))
    if kind in ("roots", "factors"):
        return ", ".join(map(str, sorted(fraction(x["answer"] if isinstance(x, dict) else x) for x in answer)))
    if kind == "truth":
        return str(answer["answer"])
    if kind == "clock":
        return "{hour}:{minute:02} {half}".format(**answer)
    if kind == "item":
        return item["items"][answer["item"] - 1]
    if kind == "digits":
        text = "".join("0123456789abcdef"[x["digit"]] for x in sorted(answer, key=lambda x: -x["place"]))
        return "-" + text if answer[0]["value"] < 0 else text
    if kind == "polynomial":
        terms = item.get("terms", [[]])
        found = {(x["power"], *terms[x.get("term", 1) - 1]): fraction(x["coefficient"]) for x in answer}
        return polynomial({key: c for key, c in found.items() if c}, item["names"])
    ranks = [x["rank"] for x in answer]
    if len(set(ranks)) < len(ranks):
        return MANY
    return ", ".join(item["items"][x["item"] - 1] for x in sorted(answer, key=lambda x: x["rank"]))


def same(item, ours, published):
    """Equal as text, as numbers or as polynomials in the same variable."""
    if ours == published:
        return True
    try:
        if item["kind"] in ("roots", "factors"):
            return {Fraction(x) for x in ours.split(", ")} == {Fraction(x) for x in published.split(", ")}
        if item["kind"] == "polynomial":
            return monomials(ours, item["names"]) == monomials(published, item["names"])
        return item["kind"] == "number" and Fraction(ours) == Fraction(published)
    except (ValueError, KeyError, ZeroDivisionError):
        return False


def judge(item, result, published):
    """The answer, or what keeps a question from one."""
    if "gap" in item:
        return {"status": "not stated", "reason": item["gap"]}
    for word in ("declined", "unverified", "refutation"):
        if word in result:
            reason = result[word]
            if isinstance(reason, str):
                reason = re.sub(r'".*/(.+?)"', r"\1", reason)  # where a tool is installed
                reason = re.sub(r"^\[.* cannot read its arguments: (.+?)\. .*", r"\1", reason)
            return {"status": word.replace("refutation", "refuted"), "reason": reason}
    ours = read(item, result["answer"])
    return {"status": "agrees" if same(item, ours, published) else "differs", "answer": ours}


def second(ours, theirs):
    """How Nietslov's verified answer compares."""
    def plain(result):
        answer = result.get("answer")
        return sorted(answer, key=json.dumps) if isinstance(answer, list) else answer
    if "declined" in theirs:
        return "not exported"
    if theirs == "unknown":
        return "open"
    if "answer" not in ours and "refutation" not in ours:
        return "alone"
    return "agrees" if plain(ours) == plain(theirs) else "differs"


def main(folder):
    questions = {q["id"]: q["question"] for q in lines(folder, "questions.jsonl")}
    published = {a["id"]: a["answer"] for a in lines(folder, "published.jsonl")}
    found = {}
    for source in ("certified", "nietslov"):
        found[source] = {r["id"]: r["result"] for r in lines(folder, source + ".jsonl")}
    table, notes, second_opinions = {}, collections.Counter(), collections.Counter()
    with open(os.path.join(folder, "results.jsonl"), "w") as file:
        for item in lines(folder, "stated.jsonl"):
            name, note = item["id"], item.get("note")
            ours = found["certified"].get(name)
            line = {"id": name, "sha256": hashlib.sha256(questions[name].encode()).hexdigest()[:16]}
            line.update(judge(item, ours, published[name]))
            if note:
                line["note"] = note
                notes[note] += 1
            row, reasons = table.setdefault(name.rsplit("/", 1)[0], (collections.Counter(), collections.Counter()))
            row.update(["asked", line["status"]])
            if line["status"] in ("not stated", "declined", "unverified"):
                reasons[line["reason"]] += 1
            if "problem" in item:
                line["nietslov"] = second(ours, found["nietslov"][name])
                line["problem"] = item["problem"]
                second_opinions[line["nietslov"]] += 1
                row["stated"] += 1
            file.write(json.dumps(line, separators=(",", ":")) + "\n")
    names = ["asked", "stated", "certified", "agrees", "differs", "refuted"]
    print("| Module | " + " | ".join(names) + " | not covered |\n|---|" + "---:|" * len(names) + "---|")
    totals, missing = collections.Counter(), collections.Counter()
    for module, (row, reasons) in table.items():
        row["certified"] = row["agrees"] + row["differs"] + row["refuted"]
        totals.update(row)
        missing.update(reasons)
        why = ", ".join(f"{count} {reason}" for reason, count in reasons.most_common())
        print(f"| {module} | " + " | ".join(str(row[n]) for n in names) + f" | {why} |")
    print("| **All** | " + " | ".join(f"**{totals[n]}**" for n in names) + " | |\n")
    for title, counter in (("Not covered", missing), ("Notes", notes), ("Nietslov", second_opinions)):
        print(title + ":", ", ".join(f"{count} {reason}" for reason, count in counter.most_common()))


if __name__ == "__main__":
    main(sys.argv[1])
