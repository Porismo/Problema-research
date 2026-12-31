#!/usr/bin/env python3
"""Put the wording of a question into Problema's JSON.

    python3 translate.py questions.jsonl > stated.jsonl

There is one rule per phrase, and every wording becomes one question. A rule
reads notation, puts a definition in place of its name and collects like terms.
It leaves the arithmetic uncomputed. Four steps rest on a fact that Problema is
not asked for. The coefficients of a derivative are taken from the derivatives
at 0 (`derivative` and `spell`). The chance of a sequence of letters is the
product of the chances of its letters (`draw`). The polynomial of least degree
through n terms is the only one of degree less than n (`sequence`). The integer
nearest to a root is found from the powers of its neighbors at distance 1/2
(`root`). A question that no rule fits or that Problema has no form for is
recorded as a gap with its reason. The input holds identifiers and wordings only,
never a published answer.
"""
import ast
import json
import re
import sys


class Gap(Exception):
    """Why a question cannot be stated."""


# Notation

# The set writes "fourteeen" and "fourty".
ORDINALS = ("zeroth first second third fourth fifth sixth seventh eighth ninth tenth eleventh "
            "twelth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()
WORDS = {w: n for n, w in enumerate(
    ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteeen "
     "fifteen sixteen seventeen eighteen nineteen").split())}
WORDS.update({w: 10 * n for n, w in enumerate("twenty thirty fourty fifty sixty seventy eighty ninety".split(), 2)})
SCALES = {"hundred": 100, "thousand": 1000, "million": 10**6, "billion": 10**9, "trillion": 10**12}
PARTS = {"half": 2, "halves": 2, "quarter": 4, "quarters": 4}
PARTS.update({w + s: n for n, w in enumerate(ORDINALS) for s in ("", "s") if n > 2})


def numeral(text):
    """`-0.31` is -31/100, as written."""
    whole, _, places = text.partition(".")
    return ["div", int(whole + places), 10 ** len(places)] if places else int(whole)


def words(text):
    """`twenty-seven quarters`, `one hundred thousand` or a numeral."""
    if re.fullmatch(r"-?[\d.]+(/\d+)?", text):
        return expression(text)
    total = group = 0
    *rest, last = re.split(r"[- ]", text)
    if last not in PARTS:
        rest.append(last)
    for word in rest:
        if word in WORDS:
            group += WORDS[word]
        elif word == "hundred":
            group *= 100
        elif word in SCALES:
            total, group = total + group * SCALES[word], 0
        elif word != "and":
            raise Gap("wording")
    return ["div", total + group, PARTS[last]] if last in PARTS else total + group


OPERATORS = {ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul", ast.Div: "div", ast.Pow: "pow"}


def expression(text):
    """Python's grammar gives the notation its usual precedence."""
    text = text.strip()

    def walk(e):
        if isinstance(e, ast.Constant):
            return numeral(ast.get_source_segment(text, e))
        if isinstance(e, ast.Name):
            return ["var", e.id]
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
            return negative(walk(e.operand))
        if isinstance(e, ast.BinOp) and type(e.op) in OPERATORS:
            return [OPERATORS[type(e.op)], walk(e.left), walk(e.right)]
        if isinstance(e, ast.Call) and len(e.args) == 1:
            return ["call", e.func.id, walk(e.args[0])]
        raise Gap("wording")
    try:
        return walk(ast.parse(text, mode="eval").body)
    except (SyntaxError, ValueError, AttributeError):
        raise Gap("wording") from None


# Expressions are nested lists, already in Problema's notation except for `call`
# and `diff`, which the functions below remove.

def head(e):
    return e[0] if isinstance(e, list) else None


def negative(e):
    return -e if isinstance(e, int) else e[1] if e[0] == "neg" else ["neg", e]


def times(a, b):
    return b if a == 1 else a if b == 1 else ["mul", a, b]


def balanced(op, items):
    """A long sum or product as a flat tree, since Problema limits the depth."""
    if len(items) == 1:
        return items[0]
    half = len(items) // 2
    return [op, balanced(op, items[:half]), balanced(op, items[half:])]


def total(terms):
    """A sum in which the negated terms are subtracted together."""
    plus = [x for x in terms if head(x) != "neg" and x != 0]
    minus = [x[1] for x in terms if head(x) == "neg"]
    if plus and minus:
        return ["sub", balanced("add", plus), balanced("add", minus)]
    return balanced("add", plus) if plus else negative(balanced("add", minus)) if minus else 0


def free(e):
    """The names an expression mentions."""
    if not isinstance(e, list):
        return set()
    if e[0] == "var":
        return {e[1]}
    if e[0] == "diff":
        return free(e[4]) | free(e[3]) - {e[2]}
    return set().union(*map(free, e[1:]))


def substitute(e, name, value):
    if not isinstance(e, list):
        return e
    if e[0] == "var":
        return value if e[1] == name else e
    if e[0] == "diff":
        return [*e[:4], substitute(e[4], name, value)]
    return [e[0], *(substitute(x, name, value) for x in e[1:])]


def exponent(e):
    """The exponent of a variable. A family takes only a literal one."""
    if not isinstance(e, int):
        raise Gap("computed exponent")
    return e


def closed(e):
    """Whether an expression is a calculation with literal exponents."""
    if not isinstance(e, list):
        return True
    if e[0] == "pow" and not isinstance(e[2], int):
        return False
    return e[0] in ("neg", *OPERATORS.values()) and all(map(closed, e[1:]))


def size(e):
    return 1 + sum(map(size, e[1:])) if isinstance(e, list) else 1


def depth(e):
    return 1 + max(map(depth, e[1:])) if isinstance(e, list) else 0


def term(e):
    """A calculation with literal exponents, as the families write it."""
    if isinstance(e, int):
        return e
    op, *args = e
    if op == "pow":
        k = exponent(args[1])
        power = balanced("mul", [term(args[0])] * abs(k)) if k else 1
        return ["div", 1, power] if k < 0 else power
    if op in ("add", "sub") and len(terms := signed(e)) > 3:
        return total([term(x) for x in terms])
    return [op, *map(term, args)]


def signed(e, sign=1):
    """The terms of a sum with their signs."""
    if head(e) in ("add", "sub"):
        return signed(e[1], sign) + signed(e[2], sign if e[0] == "add" else -sign)
    return [e if sign > 0 else negative(e)]


def collect(e, names):
    """Coefficients of a polynomial in `names` by exponents, uncomputed."""
    if not free(e) & set(names):
        return {(0,) * len(names): [e]}
    op, *args = e
    if op == "var":
        return {tuple(int(n == args[0]) for n in names): [1]}
    if op in ("add", "sub", "neg"):
        out = {}
        for sign, x in zip((1, 1 if op == "add" else -1) if op != "neg" else (-1,), args):
            for key, terms in collect(x, names).items():
                out.setdefault(key, []).extend(terms if sign > 0 else map(negative, terms))
        return out
    if op == "div" and not free(args[1]) & set(names):
        return {key: [["div", total(terms), args[1]]] for key, terms in collect(args[0], names).items()}
    if op == "pow":
        args = [args[0]] * exponent(args[1])
    elif op != "mul":
        raise Gap("derivative inside a question" if op == "diff"
                  else "system inside a question")
    out = {(0,) * len(names): [1]}
    for x in args:
        factor, product = collect(x, names), {}
        for k, a in out.items():
            for l, b in factor.items():
                product.setdefault(tuple(i + j for i, j in zip(k, l)), []).append(times(total(a), total(b)))
        out = product
    return out


def coefficients(e, name):
    """c0, c1, … of a polynomial in one name."""
    found = collect(e, [name])
    return [total(found.get((k,), [0])) for k in range(max(found)[0] + 1)]


# Definitions

class Scope:
    """What the sentences before the question define."""

    def __init__(self):
        self.names = {}      # name: expression
        self.functions = {}  # name: (parameter, expression)
        self.systems = []    # (unknowns, expressions that equal zero)
        self.roots = {}      # name: polynomial that equals zero
        self.helpers = {}    # name: values, for a part that a family cannot calculate

    def expand(self, e):
        if not isinstance(e, list):
            return e
        if e[0] == "var":
            return self.names.get(e[1], e)
        if e[0] == "call" and e[1] in self.functions:
            parameter, body = self.functions[e[1]]
            return substitute(body, parameter, self.expand(e[2]))
        return [e[0], *map(self.expand, e[1:])]

    def read(self, text):
        return self.expand(expression(text))

    def unknowns(self, e):
        """The names of an expression that a sentence defines by equations."""
        return free(e) & {n for names, _ in self.systems for n in names}

    def derivative(self, order, text, name=None):
        """Orders add up if the argument is itself a derivative."""
        e = self.read(text)
        names = free(e) - self.unknowns(e)
        if not name and len(names) > 1:
            raise Gap("wording")
        name = name or (names.pop() if names else "x")
        if head(e) == "diff" and e[4] == ["var", name]:
            return ["diff", order + e[1], *e[2:]]
        return ["diff", order, name, e, ["var", name]]

    def define(self, sentence):
        if m := re.fullmatch(r"Let (\w)\((\w)\) be the (\w+) derivative of (.+)\.", sentence):
            self.functions[m[1]] = m[2], self.derivative(ORDINALS.index(m[3]), m[4], m[2])
        elif (m := re.fullmatch(r"Let (\w)\((\w)\) = (.+)\.", sentence)) and m[1] not in self.functions:
            self.functions[m[1]] = m[2], self.read(m[3])
        elif m := re.fullmatch(r"Let (\w) (?:be|=) ([^=]+)\.", sentence):
            self.names[m[1]] = self.read(m[2])
        elif m := re.fullmatch(r"(?:Let|Suppose) (.+=.+)\.", sentence):
            self.suppose(m[1])
        else:
            raise Gap("wording")

    def suppose(self, text):
        """Linear equations are a system. Any other equation has a list of roots.
        The result is the list of unknowns."""
        zeros = [["sub", *map(self.read, side)] for side in (e.split("=") for e in text.split(", "))]
        names = sorted(set().union(*(free(e) - self.unknowns(e) for e in zeros)))
        if len(names) == 1 and len(zeros) == 1:
            row = coefficients(self.spell(zeros[0], names[0]), names[0])
            if len(row) > 2:
                self.roots[names[0]] = row
                return names
        self.systems.append((names, [self.spell(e, *names) for e in zeros]))
        return names

    def helper(self, value):
        """A name for a value."""
        for name, values in self.helpers.items():
            if values == [value]:
                return ["var", name]
        name = f"part{len(self.helpers) + 1}"
        self.helpers[name] = [value]
        return ["var", name]

    def spell(self, e, *names):
        """Write each derivative with the names in it as a polynomial. Its coefficients
        are the derivatives at 0, divided by factorials."""
        if not isinstance(e, list) or not free(e) & set(names):
            return e
        if e[0] != "diff":
            return [e[0], *(self.spell(x, *names) for x in e[1:])]
        _, order, name, body, at = e
        if free(body) - self.unknowns(body) - {name}:
            raise Gap("derivative in several variables inside a question")
        body, at = self.spell(body, name), self.spell(at, *names)
        top = max(len(coefficients(body, name)) - 1 - order, 0)
        slopes = [over_factorial(self.value(["diff", order + k, name, body, 0]), k) for k in range(top + 1)]
        return total([times(self.helper(e), ["pow", at, k] if k else 1) for k, e in enumerate(slopes)])

    def value(self, e):
        """An expression of the general language."""
        if not isinstance(e, list) or e[0] == "var":
            return e
        if e[0] == "call":
            raise Gap("wording")
        if e[0] == "diff":
            _, order, name, body, at = e
            row = coefficients(self.spell(body, name), name)
            return ["derivatives", ["values", *map(self.argument, row)], ["differentiate", order, self.argument(at)]]
        return [e[0], *map(self.value, e[1:])]

    def argument(self, e):
        """A family takes numbers and names. Any other calculation gets a name."""
        if head(e) == "var":
            return e
        return term(e) if closed(e) else self.helper(self.value(e))

    def system(self, name):
        """The family that solves for an unknown."""
        names, zeros = next((system for system in reversed(self.systems) if name in system[0]), ([], []))
        if not names:
            raise Gap("wording")
        rows = [affine(e, names) for e in zeros]
        equations = [["equation", *map(self.argument, [negative(row[0]), *row[1:]])] for row in rows]
        return ["linsolve", len(names), ["equations", *equations], ["solution", names.index(name)]]


def over_factorial(e, k):
    return ["div", e, balanced("mul", list(range(1, k + 1)))] if k > 1 else e


def affine(e, names):
    """Constant and coefficients of a linear expression."""
    found = collect(e, names)
    if any(sum(key) > 1 for key in found):
        raise Gap("nonlinear system")
    unit = [tuple(int(i == j) for i in range(len(names))) for j in range(-1, len(names))]
    return [total(found.get(key, [0])) for key in unit]


# Layouts

def ask(where, question="unique", **more):
    """A question with the unknown x."""
    return {"where": where, "ask": question, **more}


def named(scope, domains, where=True, question="unique"):
    """A question about named values. It also defines the names that they use."""
    known = {n for names, _ in scope.systems for n in names}
    domains = dict(domains)

    def visit(e):
        if isinstance(e, dict):
            for x in e.values():
                visit(x)
        elif isinstance(e, list):
            name = e[1] if len(e) == 2 and e[0] == "var" else None
            if name is None:
                for x in e:
                    visit(x)
            elif name not in domains and (name in known or name in scope.helpers):
                domains[name] = {"from": scope.system(name)} if name in known else scope.helpers[name]
                visit(domains[name])
    visit([*domains.values(), where])
    return {"domains": domains, "where": where, "ask": question}


def var(name):
    return ["var", name]


def number(scope, e):
    """The value of an expression."""
    if closed(e) and size(e) <= 60 and depth(e) <= 11:
        return ask(["values", term(e)])
    return named(scope, {"answer": [scope.value(e)]})


def polynomial(scope, e, name, power=None):
    """The coefficients of a polynomial up to its degree as written, or one of them."""
    def walk(e):
        if name not in free(e):
            return scope.argument(e), 0
        op, *args = e
        if op == "var":
            return ["monomial", 1], 1
        if op == "pow":
            p, d = walk(args[0])
            return ["pow", p, exponent(args[1])], d * args[1]
        if op == "div" and name not in free(args[1]):
            p, d = walk(args[0])
            return ["mul", scope.argument(["div", 1, args[1]]), p], d
        if op in ("add", "sub") and len(terms := signed(e)) > 3:
            parts = [walk(x) for x in terms]
            return total([p for p, _ in parts]), max(d for _, d in parts)
        if op not in ("add", "sub", "neg", "mul"):
            raise Gap("fractional powers" if op == "div" else "wording")
        parts = [walk(x) for x in args]
        degree = sum if op == "mul" else max
        return [op, *(p for p, _ in parts)], degree(d for _, d in parts)
    p, degree = walk(scope.spell(e, name))
    if power is not None:
        return named(scope, {"answer": [["polynomial", 1, p, ["coefficient", power]]]})
    return named(scope, {"power": {"range": [0, degree]},
                         "coefficient": [["polynomial", 1, p, ["coefficient", var("power")]]]}, question="all")


def numbered(items, index):
    """The item with this number in a list."""
    if items.count(items[0]) == len(items):
        return items[0]
    *first, last = enumerate(items, 1)
    e = last[1]
    for i, x in reversed(first):
        e = ["if", ["eq", index, i], x, e]
    return e


def listed_values(scope, items):
    """Each item of a list with its value. `other` is one of the items too."""
    items = [scope.value(x) for x in items]
    count = {"range": [1, len(items)]}
    return ({"item": count, "value": [numbered(items, var("item"))]},
            {"other": count, "its": [numbered(items, var("other"))]})


def ranked(scope, items, falling, rank=None):
    """The rank of each item, or the item of one rank. Equal values share a rank."""
    domains, others = listed_values(scope, items)
    ahead = ["gt" if falling else "lt", var("its"), var("value")]
    domains["rank"] = [["add", 1, ["count", others, ahead]]]
    if rank is None:
        return named(scope, domains, question="all")
    return named(scope, domains, ["eq", var("rank"), rank])


def digits(scope, value, base, length):
    """The digits of |value|, the last one in place 0. There is no zero in front."""
    unit = ["pow", base, var("place")]
    return named(scope, {"value": [value], "place": {"range": [0, length - 1]},
                         "digit": [["mod", ["floor", ["div", ["abs", var("value")], unit]], base]]},
                 ["or", ["eq", var("place"), 0], ["le", unit, ["abs", var("value")]]], "all")


# Questions

RULES = []


def rule(pattern):
    def keep(function):
        RULES.append((re.compile(pattern), function))
        return function
    return keep


def out(kind, question, **read):
    return {"kind": kind, "problem": question, **read}


GAPS = {r"Factor .+": "factoring a polynomial",
        r"Simplify .+ assuming \w is positive": "fractional powers",
        r"Simplify .*sqrt.*": "square roots"}
ASK = r"(?:What is|What are|Calculate|Give|Determine|Find|Evaluate|Work out|List|Simplify) "
EQUATION = r"(.+=.+)"


@rule(rf"Solve {EQUATION} for (\w)")
def solve(scope, equations, name):
    scope.suppose(equations)
    return roots(scope, name)


@rule(rf"What is (\w) in {EQUATION}|(?:Find|Determine) (\w)(?: such that|, given that| so that) {EQUATION}")
def solution(scope, name, equations, found, conditions):
    return solve(scope, equations or conditions, name or found)


@rule(rf"Solve {EQUATION}")
def only(scope, equations):
    names = scope.suppose(equations)
    if len(names) != 1:
        raise Gap("wording")
    return roots(scope, *names)


def roots(scope, name):
    if name not in scope.roots:
        return out("number", family(scope, scope.system(name)))
    row = ["values", *map(scope.argument, scope.roots[name])]
    return out("roots", family(scope, ["polyroots", ["rational", row]], "all"), note="rational roots")


def family(scope, e, question="unique"):
    """All results of a family. Its arguments can use names."""
    if free(e):
        return named(scope, {"answer": {"from": e}}, question=question)
    return ask(e, question)


@rule(r"What (?:is next in|comes next:|is the next term in) (.+)|What is the (\w)'th term of (.+)")
def sequence(scope, shown, name, listed):
    """The rule is not stated. Take the polynomial of least degree."""
    terms = [numeral(x) for x in (shown or listed).split(", ")]
    n = len(terms)
    rows = [["equation", t, *((i + 1) ** k for k in range(n))] for i, t in enumerate(terms)]
    if name:
        solution = ["linsolve", n, ["equations", *rows], ["solution", var("power")]]
        return out("polynomial", named(scope, {"power": {"range": [0, n - 1]}, "coefficient": [solution]}, question="all"),
                   names=[name], note="rule of a sequence")
    rows = [[*row, 0] for row in rows] + [["equation", 0, *((n + 1) ** k for k in range(n)), -1]]
    return out("number", ask(["linsolve", n + 1, ["equations", *rows], ["solution", n]]), note="rule of a sequence")


@rule(r"In base (\d+), what is (-?\w+) (\+|-) (-?\w+)")
def base_sum(scope, base, p, sign, q):
    base = int(base)
    value = ["add" if sign == "+" else "sub", spelled(p, base), spelled(q, base)]
    return out("digits", digits(scope, value, base, max(len(p), len(q)) + 1))


@rule(r"(?:What is |Convert )?(-?\w+) \(base (\d+)\) (?:to|in) base (\d+)")
def base_change(scope, shown, base, target):
    base, target = int(base), int(target)
    length = next(k for k in range(1, 200) if target ** k >= base ** len(shown.lstrip("-")))
    return out("digits", digits(scope, spelled(shown, base), target, length))


def spelled(text, base):
    """A numeral in another base as its uncomputed sum."""
    sign, text = (-1, text[1:]) if text[0] == "-" else (1, text)
    parts = [times(sign * int(c, base), ["pow", base, k] if k else 1)
             for k, c in enumerate(reversed(text)) if c != "0"]
    return balanced("add", parts) if parts else 0


@rule(r"What is (\d+) to the power of 1/(\d+), to the nearest integer"
      r"|What is the (\w+) root of (\d+) to the nearest integer")
def root(scope, value, k, name, other):
    """The root lies within 1/2 of the integer."""
    value, k = int(value or other), int(k) if k else {"square": 2, "cube": 3}.get(name) or ORDINALS.index(name)
    n, half = var("answer"), ["div", 1, 2]
    near = [["le", ["pow", ["sub", n, half], k], value], ["le", value, ["pow", ["add", n, half], k]]]
    return out("number", named(scope, {"answer": "integer"}, ["and", ["ge", n, 1], *near]))


@rule(r"(?:What is|Find) the (\w+) derivative of (.+?)(?: wrt (\w))?|Differentiate (.+?)(?: with respect to (\w)| wrt (\w))?"
      r"|What is the derivative of (.+?)(?: wrt (\w))?")
def derivative(scope, nth, a, x, b, y, z, c, w):
    _, order, name, body, at = scope.derivative(ORDINALS.index(nth) if nth else 1, a or b or c, x or y or z or w)
    others = sorted(free(body) - scope.unknowns(body) - {name})
    found = collect(scope.spell(body, name, *others), [name, *others])
    degree, terms = max(k for k, *_ in found), sorted({key[1:] for key in found})
    # The other variables are constants. A term is a product of their powers.
    row = [numbered([total(found.get((k, *term), [0])) for term in terms], var("term")) for k in range(degree + 1)]
    slope = ["derivatives", ["values", *map(scope.argument, row)], ["differentiate", var("order"), 0]]
    power, step = var("power"), var("step")
    factorial = ["product", {"step": {"range": [1, power]}}, True, step]
    domains = {"power": {"range": [0, max(degree - order, 0)]}, "order": [["add", power, order]],
               "coefficient": [["div", slope, factorial]]}
    if not others:
        return out("polynomial", named(scope, domains, question="all"), names=[at[1]])
    domains["term"] = {"range": [1, len(terms)]}
    return out("polynomial", named(scope, domains, question="all"), names=[at[1], *others], terms=terms)


RELATIONS = {
    "less than": "lt", "smaller than": "lt", "<": "lt", "greater than": "gt", "bigger than": "gt", ">": "gt",
    "at most as big as": "le", "at most": "le", "less than or equal to": "le", "<=": "le",
    "at least as big as": "ge", "at least": "ge", "greater than or equal to": "ge", ">=": "ge",
    "equal to": "eq", "=": "eq", "equal": "eq", "the same value": "eq", "not equal to": "ne", "!=": "ne",
    "unequal": "ne", "nonequal": "ne", "non-equal": "ne", "different values": "ne"}
WORDED = "|".join(sorted(map(re.escape, RELATIONS), key=len, reverse=True))


def truth(scope, *condition):
    """Whether a condition holds."""
    return out("truth", named(scope, {"answer": [list(condition)]}))


@rule(rf"(?:Is|Does) (.+?) ({WORDED}) (.+)|(?:Are|Do) (.+) and (.+?)(?: have)? ({WORDED})")
def pair(scope, a, phrase, b, c, d, phrase2):
    a, b = scope.value(scope.read(a or c)), scope.value(scope.read(b or d))
    return truth(scope, RELATIONS[phrase or phrase2], a, b)


@rule(r"Which is (bigger|greater|smaller): (.+) or (.+)")
def which(scope, word, *texts):
    a, b = (scope.value(scope.read(x)) for x in texts)
    relation = "lt" if word == "smaller" else "gt"
    first, second = [["when", [relation, a, b], 1], ["when", [relation, b, a], 2]]
    return out("item", named(scope, {"item": [first, second]}), items=texts)


LISTED = r"(?: in (.+)|\?  \(a\) (.+))"


def listed(scope, shown, lettered):
    """The items of a list and the text that stands for each in an answer."""
    texts = shown.split(", ") if shown else re.split(r"  \(\w\) ", lettered)
    return [scope.read(x) for x in texts], list("abcdefghijklmnop"[:len(texts)]) if lettered else texts


@rule(rf"(?:What|Which) is the (?:(\w+) )?(biggest|smallest) value{LISTED}")
def kth(scope, nth, end, shown, lettered):
    items, texts = listed(scope, shown, lettered)
    return out("item", ranked(scope, items, end == "biggest", ORDINALS.index(nth) if nth else 1), items=texts)


@rule(r"(?:Sort|Put(?! together)) (.+?)(?: in (ascending|increasing|descending|decreasing) order)?")
def sort(scope, shown, direction):
    items, texts = listed(scope, shown, None)
    return out("sorted", ranked(scope, items, direction in ("descending", "decreasing")), items=texts)


@rule(rf"(?:What|Which) is the (?:closest|nearest) to (.+?){LISTED}")
def closest(scope, goal, shown, lettered):
    """The item whose distance is the least."""
    items, texts = listed(scope, shown, lettered)
    domains, others = listed_values(scope, items)
    goal = scope.argument(scope.read(goal))
    least = ["min", others, True, ["abs", ["sub", var("its"), goal]]]
    return out("item", named(scope, domains, ["eq", ["abs", ["sub", var("value"), goal]], least]), items=texts)


UNITS = {
    "meter m": (1, 1), "kilometer km": (1000, 1), "centimeter cm": (1, 100), "millimeter mm": (1, 1000),
    "micrometer um": (1, 10**6), "nanometer nm": (1, 10**9),
    "second s": (1, 1), "minute": (60, 1), "hour": (3600, 1), "day": (86400, 1), "week": (604800, 1),
    "millisecond ms": (1, 1000), "microsecond us": (1, 10**6), "nanosecond ns": (1, 10**9),
    "year": (12, 1), "decade": (120, 1), "century": (1200, 1), "millennium": (12000, 1), "month": (1, 1),
    "kilogram kg": (1000, 1), "tonne t": (10**6, 1), "gram g": (1, 1), "milligram mg": (1, 1000),
    "microgram ug": (1, 10**6), "nanogram ng": (1, 10**9), "litre l": (1, 1), "millilitre ml": (1, 1000),
}
UNITS = {name: size for names, size in UNITS.items() for name in names.split()}
UNITS.update({"centuries": UNITS["century"], "millennia": UNITS["millennium"]})


@rule(r"How many (\w+) are there in (.+?)(?: of an?)? ?([a-z]+)"
      r"|(?:What is|Convert) (.+?)(?: of an?)? ?([a-z]+) (?:in|to) ([a-z]+)")
def convert(scope, target, amount, unit, amount2, unit2, target2):
    try:
        (a, b), (c, d) = (UNITS.get(u) or UNITS[u.removesuffix("s")] for u in (unit or unit2, target or target2))
    except KeyError:
        raise Gap("wording") from None
    return out("number", ask(["values", ["div", ["mul", words(amount or amount2), ["mul", a, d]], ["mul", b, c]]]))


CLOCK = r"(\d+):(\d+) ([AP]M)"


def minutes(hour, minute, half):
    """Minutes after midnight. Twelve o'clock counts as zero."""
    return ["add", ["mul", 60, ["add", int(hour) % 12, 12 if half == "PM" else 0]], int(minute)]


@rule(rf"What is (\d+) minutes (before|after) {CLOCK}")
def clock(scope, duration, way, *shown):
    then = ["add" if way == "after" else "sub", minutes(*shown), int(duration)]
    time = var("time")
    return out("clock", named(scope, {
        "time": [["mod", then, 1440]], "minute": [["mod", time, 60]],
        "hour": [["add", ["mod", ["sub", ["floor", ["div", time, 60]], 1], 12], 1]],
        "half": [["if", ["lt", time, 720], "AM", "PM"]]}))


@rule(rf"How many minutes are there between {CLOCK} and {CLOCK}")
def between(scope, *shown):
    """Up to the next time the clock shows the second time."""
    start, end = minutes(*shown[:3]), minutes(*shown[3:])
    return out("number", named(scope, {"answer": [["mod", ["sub", end, start], 1440]]}), note="midnight between two times")


PLACES = ["units", "tens", "hundreds"] + [a + b for b in (
    "thousands millions billions trillions quadrillions").split() for a in ("", "ten ", "hundred ")]


@rule(r"What is the ([a-z ]+) digit of (.+)")
def place(scope, name, value):
    shown = ["floor", ["div", ["abs", scope.value(scope.read(value))], ["pow", 10, PLACES.index(name)]]]
    return out("number", named(scope, {"answer": [["mod", shown, 10]]}))


@rule(r"(?:Round|What is) (.+?) (?:rounded )?to (?:the nearest (.+)|(\S+) (?:decimal places?|dps?))")
def rounding(scope, value, unit, places):
    """A multiple of the unit within half a unit. A tie has two."""
    unit = (1 if unit == "integer" else words(unit)) if unit else ["div", 1, ["pow", 10, words(places)]]
    half, ratio = ["div", 1, 2], var("ratio")
    return out("number", named(scope, {
        "ratio": [["div", scope.value(scope.read(value)), unit]],
        "multiple": {"range": [["sub", ratio, half], ["add", ratio, half]]},
        "answer": [["mul", unit, var("multiple")]]}))


@rule(r"Is (.+) a factor of (.+)|Does (.+) divide (.+)|Is (.+) a multiple of (.+)|Is (.+) (even)")
def divides(scope, f, v, g, w, x, h, y, even):
    f, v = (scope.value(scope.read(e)) for e in (f or g or h or "2", v or w or x or y))
    return truth(scope, "eq", ["mod", v, f], 0)


@rule(r"(?:What is|Calculate) the remainder when (.+) is divided by (.+)")
def rest(scope, *shown):
    return out("number", named(scope, {"answer": [["mod", *(scope.value(scope.read(x)) for x in shown)]]}))


@rule(r"(?:What is|Calculate) the \w+ common (divisor|factor|multiple) of (.+) and (.+)")
def common(scope, word, *shown):
    return out("number", family(scope, ["divisors", ["lcm" if word == "multiple" else "gcd",
                                                     *(scope.argument(scope.read(x)) for x in shown)]]))


@rule(r"(?:What is|Calculate|Find) the common denominator of (.+) and (.+)")
def denominator(scope, *shown):
    """The least common multiple of the denominators. If a value has yet to be
    computed, the least positive number that makes both values integers."""
    note = "least common denominator"
    if all(re.fullmatch(r"-?\d+/\d+", x) for x in shown):
        return out("number", ask(["divisors", ["lcm", *(int(x.split("/")[1]) for x in shown)]]), note=note)
    n = var("answer")
    products = [["mul", n, scope.helper(scope.value(scope.read(x)))] for x in shown]
    question = named(scope, {"answer": "integer"}, ["and", ["ge", n, 1], *(["eq", e, ["floor", e]] for e in products)])
    return out("number", {**question, "ask": "min", "cost": n}, note=note)


PRIME = r"(prime|composite|a prime number|a composite number)"


def prime(n, name="factor"):
    """No number between 1 and n divides it."""
    return ["and", ["gt", n, 1], ["not", divisor(n, name)]]


def divisor(n, name="factor"):
    return ["exists", {name: {"range": [2, ["sub", n, 1]]}}, ["eq", ["mod", n, var(name)], 0]]


@rule(rf"Is (.+) {PRIME}")
def primality(scope, value, word):
    n = scope.argument(scope.read(value))
    return truth(scope, *(prime(n) if "prime" in word else divisor(n)))


@rule(r"(?:What are|List) the prime factors of (.+)")
def factors(scope, value):
    n, p = scope.argument(scope.read(value)), var("answer")
    return out("factors", named(scope, {"answer": {"range": [2, n]}}, ["and", ["eq", ["mod", n, p], 0], prime(p)], "all"))


@rule(r"(?:Express|Rearrange) (.+) (?:in the form|to the form|as|to|in) (\S.*) and give (\w)")
def one_coefficient(scope, shown, form, name):
    e = scope.read(shown)
    (v,) = free(e) - scope.unknowns(e)
    place = [k for (k,), c in collect(expression(form), [v]).items() if c == [var(name)]]
    if len(place) != 1:
        raise Gap("wording")
    return out("number", polynomial(scope, e, v, *place))


BAG = r"(\w+) letters picked without replacement from (\{.+\}|\w+)"
EVENT = r"(?:sequence (\w+)|picking (.+))"


@rule(rf"{BAG}\. (?:What is|Give) prob of {EVENT}|(?:What is|Calculate) prob of {EVENT} when {BAG}")
def draw(scope, count, bag, word, hand, word2, hand2, count2, bag2):
    count, bag, word, hand = WORDS[(count or count2).lower()], bag or bag2, word or word2, hand or hand2
    if bag[0] == "{":
        bag = {c: int(n) for c, n in re.findall(r"(\w): (\d+)", bag)}
    else:
        bag = {c: bag.count(c) for c in sorted(set(bag))}
    size = sum(bag.values())
    if word:
        steps = [["div", ["sub", bag.get(c, 0), word[:i].count(c)], ["sub", size, i]] for i, c in enumerate(word)]
        return out("number", ask(["values", balanced("mul", steps)]))
    letters = [f"{c}{i}" for c, n in bag.items() for i in range(n)]
    hands = {"sets": {"universes": {"bag": letters}, "variables": [["hand", "bag"]]}}
    wanted = [["exactly", ["intersection", var("hand"), ["set", "bag", *(x for x in letters if x[0] == c)]], int(n)]
              for n, c in re.findall(r"(\d+) (\w)", hand)]
    every = ["exactly", var("hand"), count]
    counts = [["answer", {**hands, "where": where, "ask": "count"}] for where in (["and", every, *wanted], every)]
    return out("number", named(scope, {"answer": [["div", *counts]]}))


PHRASES = [(r"(?:Add together|Put together|Add|Sum|{ask}the (?:sum|total) of|Total of) (.+) and (.+)", "add"),
           (r"{ask}(.+) plus (.+)", "add"), (r"{ask}(.+) (?:minus|take away) (.+)", "sub"),
           (r"Subtract (.+) from (.+)", "bus"), (r"{ask}(.+) less than (.+)", "bus"),
           (r"{ask}(?:the )?(?:difference|distance) between (.+) and (.+)", "gap"),
           (r"(?:Multiply|{ask}the product of|Product of) (.+) and (.+)", "mul"), (r"{ask}(.+) times (.+)", "mul"),
           (r"Divide (.+) by (.+)", "div"), (r"{ask}(.+) divided by (.+)", "div")]


@rule(r".+")
def value(scope):
    text = scope.question
    for pattern, op in PHRASES:
        if m := re.fullmatch(pattern.replace("{ask}", f"(?:{ASK})?"), text):
            a, b = scope.read(m[1]), scope.read(m[2])
            if op == "gap":
                return out("number", named(scope, {"answer": [["abs", ["sub", scope.value(a), scope.value(b)]]]}))
            return out("number", number(scope, ["sub", b, a] if op == "bus" else [op, a, b]))
    e = scope.read(re.sub(rf"^(?:{ASK})?(?:the value of )?|^Expand |^Collect the terms in ", "", text))
    names = free(e) - scope.unknowns(e)
    if len(names) > 1:
        raise Gap("wording")
    if not names:
        return out("number", number(scope, e))
    (name,) = names
    if name in scope.roots:
        raise Gap("one of several roots")
    return out("polynomial", polynomial(scope, e, name), names=[name])


def translate(text):
    scope = Scope()
    *definitions, question = re.split(r"(?<=[.?]) (?=[A-Z])", text)
    if re.search(r"picked without", text):
        definitions, question = [], text
    scope.question = question.rstrip(".?") if not re.search(r"\d\.$", question) else question[:-1]
    for pattern, reason in GAPS.items():
        if re.fullmatch(pattern, scope.question):
            raise Gap(reason)
    for sentence in definitions:
        scope.define(sentence)
    if (m := re.fullmatch(r"(?:What is|Calculate) (\w)", scope.question)) and m[1] in scope.roots:
        return roots(scope, m[1])
    for pattern, function in RULES:
        if m := pattern.fullmatch(scope.question):
            return function(scope, *m.groups())
    raise Gap("wording")


if __name__ == "__main__":
    for line in open(sys.argv[1]):
        item = json.loads(line)
        try:
            result = translate(item["question"])
        except Gap as reason:
            result = {"gap": str(reason)}
        print(json.dumps({"id": item["id"], **result}))
