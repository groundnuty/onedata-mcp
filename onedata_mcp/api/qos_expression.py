"""A QoS expression in the form Onedata 25.0 stores it (M-105, design/27).

25.0 parses an expression when a requirement is added and gives it back from the parsed tree:
`GET /qos_requirements/{id}` answers `qos_expression:to_infix(Tree)` (op-worker 25.0,
`qos_rest_translator.erl`), so `providerId=X & anyStorage` comes back as
`(providerId=X&anyStorage)` (Onedata finding 27). To tell whether a new expression is the same as
one already on a file, this module mirrors that parse and print, from op-worker's tag `25.0`:
`src/modules/qos/expression/qos_expression_scanner.xrl` (the tokens),
`qos_expression_parser.yrl` (the grammar) and `qos_expression.erl` (`to_infix/1`).

- **Tokens** (leex: the longest match wins, and the earlier rule on a tie): an operator `|`, `&`
  or `\\`; `=`; a comparator `<`, `<=`, `>=`, `>`; `anyStorage`; a number; a string of the
  characters `[a-zA-Z0-9_.]` and U+00A0 to U+1FFF, which may hold spaces and hyphens inside but
  not at either end; `(` and `)`. Whitespace (code points 0 to 32) and a `%` comment to the end of
  the line are skipped, and so is every `"`.
- **Grammar:** `string comparator number`, `string = string|number`, `anyStorage`, a bracketed
  expression, and `expression operator expression`, where all three operators have one
  precedence and group from the left: `a & b | c` is `((a&b)|c)`.
- **Printed:** a comparison as `key<op>value` without spaces; `anyStorage` as itself; an operator
  node in parentheses, `(<left><op><right>)`, unless both its sides are bare words (only
  `anyStorage<op>anyStorage` is), which 25.0 prints without them. That one form is ambiguous
  inside another operator (`geo=EU \\ (anyStorage | anyStorage)` prints as
  `(geo=EU\\anyStorage|anyStorage)`, read back as another tree), so a tree holding it gets no
  stored form here, and a requirement's printed expression is compared as printed, never
  parsed again.

Only the forms this module fully understands are given a stored form: a number written with a
fraction or an exponent (printed by 25.0's JSON encoder, whose float format is not mirrored here),
an operator between two bare words, more than MAX_TOKENS tokens, or anything the grammar refuses
gives None, which callers read as "not the same". Seen live: the
two-operand form of finding 27, and `geo=EU & anyStorage | geo=PL` stored as
`((geo=EU&anyStorage)|geo=PL)` (the live QoS test, 2026-12-21); the rest follows the source and
is pinned by unit tests.
"""

from __future__ import annotations

import re

ANY_STORAGE = "anyStorage"
_OPERATORS = frozenset("|&\\")

# The scanner's rules, in its order (a tie in length goes to the earlier one). Each pattern finds
# the longest match of its leex rule at a position. leex's `\s` is the space character.
_CHAR = "a-zA-Z0-9_.\u00a0-\u1fff"
_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("operator", re.compile(r"[|&\\]")),
    ("eq", re.compile(r"=")),
    ("comparator", re.compile(r"<=|>=|<|>")),
    ("any_storage", re.compile(r"anyStorage")),
    ("number", re.compile(r"(?:[1-9][0-9]+|[0-9])(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?")),
    ("string", re.compile(f"[{_CHAR}][{_CHAR} -]*[{_CHAR}]|[{_CHAR}]")),
    ("paren", re.compile(r"[()]")),
    ("skip", re.compile(r"(?:[\x00-\x20]|%[^\n]*)+")),
    ("skip", re.compile(r'"')),
)

Token = tuple[str, str]
# A comparison's value is kept as its text: an integer token (digits, no leading 0) is printed by
# 25.0's JSON encoder as those same digits, so a number and a string print alike.
type Tree = str | tuple[str, Tree, Tree] | tuple[str, str, str]
# Longer expressions get no stored form (the parser and the printer recurse): a rule is short.
MAX_TOKENS = 256


class _NotUnderstood(Exception):
    """The expression is not one this module gives a stored form for."""


def _tokens(expression: str) -> list[Token]:
    out: list[Token] = []
    at = 0
    while at < len(expression):
        best: tuple[int, str] | None = None
        for kind, pattern in _RULES:
            match = pattern.match(expression, at)
            if match and match.end() > at and (best is None or match.end() > best[0]):
                best = (match.end(), kind)
        if best is None:
            raise _NotUnderstood(f"no token at {at}")
        end, kind = best
        if kind != "skip":
            out.append((kind, expression[at:end]))
            if len(out) > MAX_TOKENS:
                raise _NotUnderstood("too long")
        at = end
    return out


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.at = 0

    def _peek(self) -> Token | None:
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def _take(self) -> Token:
        token = self._peek()
        if token is None:
            raise _NotUnderstood("the expression ends early")
        self.at += 1
        return token

    def expression(self) -> Tree:
        left = self._primary()
        while (token := self._peek()) is not None and token[0] == "operator":
            self.at += 1
            left = (token[1], left, self._primary())
        return left

    def _primary(self) -> Tree:
        kind, text = self._take()
        if kind == "paren" and text == "(":
            inner = self.expression()
            if self._take() != ("paren", ")"):
                raise _NotUnderstood("an unclosed bracket")
            return inner
        if kind == "any_storage":
            return ANY_STORAGE
        if kind != "string":
            raise _NotUnderstood(f"unexpected {kind}")
        op_kind, op = self._take()
        value_kind, value = self._take()
        if op_kind == "comparator" and value_kind == "number":
            return (op, text, _integer(value))
        if op_kind == "eq" and value_kind == "string":
            return (op, text, value)
        if op_kind == "eq" and value_kind == "number":
            return (op, text, _integer(value))
        raise _NotUnderstood("not a comparison")


def _integer(text: str) -> str:
    """A number token when it is an integer, as 25.0 prints it (its digits: the token has no
    leading 0); a fraction or an exponent is a float, which 25.0's encoder prints in a form not
    mirrored here."""
    if not text.isdigit():
        raise _NotUnderstood("a number with a fraction or an exponent")
    return text


def _infix(tree: Tree) -> str:
    if isinstance(tree, str):
        return tree  # anyStorage
    op, left, right = tree
    if op in _OPERATORS and left == ANY_STORAGE and right == ANY_STORAGE:
        # 25.0 prints this node without brackets, also inside another operator, so its printing
        # is ambiguous there (one printed string for two trees; the external review)
        raise _NotUnderstood("an operator between two bare words")
    if isinstance(left, str) and isinstance(right, str):
        return f"{left}{op}{right}"  # a comparison
    return f"({_infix(left)}{op}{_infix(right)})"


def stored_form(expression: object) -> str | None:
    """The expression as 25.0 stores and gives it back, or None when it is not one this module
    fully understands (then it is never taken for the same as anything). Never raises."""
    if not isinstance(expression, str):
        return None
    try:
        parser = _Parser(_tokens(expression))
        tree = parser.expression()
        if parser.at != len(parser.tokens):
            raise _NotUnderstood("tokens after the expression")
        return _infix(tree)
    except (_NotUnderstood, RecursionError):
        return None


def same_expression(stored: object, sent: object) -> bool:
    """Whether a requirement's expression as 25.0 gave it back (`stored`, compared exactly as
    printed, never parsed again: 25.0's printing is not always parsed back to the same tree) is
    the expression `sent` after 25.0's normalisation. Anything this module does not fully
    understand is "not the same"."""
    want = stored_form(sent)
    return want is not None and isinstance(stored, str) and stored == want


# --- where 25.0's grammar stops on an expression it refuses (M-111, design/29) -----------------
#
# 25.0 scans the whole expression first (`qos_expression:parse/1`: the scanner, then the parser)
# and answers `400 invalidQosExpression` with "illegal characters …" at the first character no
# token starts with, or "syntax error before: …" at the first token the grammar cannot take
# there. The provider passes that answer on as it is, which points at a token (Bielik's
# `providerId=<id> AND geo=EU`: 'syntax error before: "="') and names no operator; Bielik resent
# it to the end of its served context. This reads the expression with the mirror above and, only
# where 25.0 would refuse it, says where the reading stops and what the grammar takes there.
#
# What is refused is exactly what the grammar refuses: the language of `qos_expression_parser.yrl`
# (a comparison `key<op>number` or `key=value`, `anyStorage`, a bracketed expression, and an
# expression, an operator and an expression), read left to right; a parser of that language that
# stops at the first token no valid expression continues with stops where an LR parser does,
# since both keep only prefixes of valid expressions. Everything the stored form leaves out (a
# number with a fraction, an operator between two bare words, a long expression) is accepted
# here, as 25.0 accepts it. An expression that is empty or only whitespace, one longer than
# MAX_EXPRESSION characters and one nested deeper than MAX_DEPTH brackets are not judged: they
# go to the provider as before.

MAX_EXPRESSION = 4096
MAX_DEPTH = 64
# What the grammar takes at each place it can stop.
_TAKES_START = "a comparison such as key=value, anyStorage, or '('"
_TAKES_AFTER_KEY = "'=' or one of <, <=, >=, >"
_TAKES_VALUE = "a value"
_TAKES_NUMBER = "a number"
_TAKES_AFTER = "one of the operators &, | and \\, or the end of the expression"
_TAKES_AFTER_INNER = "one of the operators &, | and \\, or ')'"
_SHOWN_MAX = 60
# A word operator inside a key or a value: 25.0 reads `<id> AND geo` as one value, since a value
# may hold spaces (the space character only: U+00A0 is a key's or value's character). The forms
# seen in the store, in upper case only: AND (Bielik) and OR (Granite, Ministral, Nanbeige).
_WORD_OPERATOR = re.compile(r"(?:^| )(AND|OR)(?: |$)")


class _Stop(Exception):
    """Where 25.0's grammar stops: the offset, the text there ('' for the end), what it takes."""

    def __init__(self, at: int, found: str, takes: str) -> None:
        super().__init__(found)
        self.at, self.found, self.takes = at, found, takes


class _NotJudged(Exception):
    """An expression this check leaves to the provider."""


def _scan(expression: str) -> list[tuple[str, str, int]]:
    """The tokens of 25.0's scanner, each with its offset; `_Stop` at the first character no
    token starts with (the scanner reads the whole expression before the parser starts)."""
    out: list[tuple[str, str, int]] = []
    at = 0
    while at < len(expression):
        best: tuple[int, str] | None = None
        for kind, pattern in _RULES:
            match = pattern.match(expression, at)
            if match and match.end() > at and (best is None or match.end() > best[0]):
                best = (match.end(), kind)
        if best is None:
            raise _Stop(at, expression[at], "")
        end, kind = best
        if kind != "skip":
            out.append((kind, expression[at:end], at))
        at = end
    return out


def _stops_at(tokens: list[tuple[str, str, int]], length: int) -> None:
    """Read the tokens by the grammar; `_Stop` at the first one no valid expression continues
    with (or at the end, `length`, when it ends early)."""
    i = 0

    def peek() -> tuple[str, str, int] | None:
        return tokens[i] if i < len(tokens) else None

    def stop(takes: str) -> _Stop:
        token = peek()
        return _Stop(length, "", takes) if token is None else _Stop(token[2], token[1], takes)

    def take(kinds: tuple[str, ...], takes: str) -> tuple[str, str, int]:
        nonlocal i
        token = peek()
        if token is None or token[0] not in kinds:
            raise stop(takes)
        i += 1
        return token

    def expression(depth: int) -> None:
        primary(depth)
        while (token := peek()) is not None and token[0] == "operator":
            take(("operator",), "")
            primary(depth)

    def primary(depth: int) -> None:
        token = peek()
        if token is not None and token[0] == "paren" and token[1] == "(":
            if depth >= MAX_DEPTH:
                raise _NotJudged()
            take(("paren",), "")
            expression(depth + 1)
            token = peek()
            if token is None or token[:2] != ("paren", ")"):
                raise stop(_TAKES_AFTER_INNER)
            take(("paren",), "")
            return
        kind, _, _ = take(("any_storage", "string"), _TAKES_START)
        if kind == "any_storage":
            return
        op_kind, _, _ = take(("eq", "comparator"), _TAKES_AFTER_KEY)
        if op_kind == "eq":
            take(("string", "number"), _TAKES_VALUE)
        else:
            take(("number",), _TAKES_NUMBER)

    expression(0)
    if peek() is not None:
        raise stop(_TAKES_AFTER)


def _quoted(text: str) -> str:
    """The text in quotes, cut at _SHOWN_MAX characters; a text holding a single quote is put in
    double quotes."""
    shown = text if len(text) <= _SHOWN_MAX else text[:_SHOWN_MAX] + "..."
    mark = '"' if "'" in shown else "'"
    return mark + shown + mark


def grammar_refusal(expression: object) -> str | None:
    """Why 25.0's grammar refuses this expression, as a fact (where its reading stops, and what
    the grammar takes there), or None when 25.0 would accept it or it is not judged here (see
    above). Never raises. The fact opens as the tool's other refusals do, names no tool, and
    holds none of the words PPAM's readers take from an answer ("cannot", "transfer",
    "fulfilled", "conflict", "exclusive", "done", ...)."""
    if not isinstance(expression, str) or not expression.strip():
        return None
    if len(expression) > MAX_EXPRESSION:
        return None
    tokens: list[tuple[str, str, int]] = []
    try:
        tokens = _scan(expression)
        _stops_at(tokens, len(expression))
        return None
    except (_NotJudged, RecursionError):
        return None
    except _Stop as where:
        return _fact(where, tokens)


def _fact(where: _Stop, tokens: list[tuple[str, str, int]]) -> str:
    if not where.takes:  # the scanner's stop: no token starts with this character
        return (
            "No QoS requirement was added. Onedata's QoS grammar has no token that starts with "
            f"{_quoted(where.found)} (character {where.at + 1} of the expression): a key or a "
            "value is made of letters, digits, '_' and '.', with spaces or '-' only inside it."
        )
    found = (
        "the end of the expression"
        if not where.found
        else f"{_quoted(where.found)}, character {where.at + 1} of the expression"
    )
    out = [
        f"No QoS requirement was added. Onedata's QoS grammar stops at {found}, where it takes "
        f"{where.takes}."
    ]
    # a word operator read into the token the grammar stopped at, or into the value read just
    # before the '=' or comparison sign it stopped at, or into the key it ended on; no other token
    # (the external review: `state=OR &` blames no OR)
    worded: tuple[str, str] | None = None
    at = next((i for i, token in enumerate(tokens) if token[2] == where.at), None)
    if at is not None and tokens[at][0] == "string":
        worded = (tokens[at][1], "token")
    elif at is not None and at > 0 and tokens[at][0] in ("eq", "comparator"):
        if tokens[at - 1][0] == "string" and at > 1 and tokens[at - 2][0] in ("eq", "comparator"):
            worded = (tokens[at - 1][1], "value")
    elif at is None and where.takes == _TAKES_AFTER_KEY and tokens and tokens[-1][0] == "string":
        worded = (tokens[-1][1], "key")
    word = _WORD_OPERATOR.search(worded[0]) if worded else None
    if worded is not None and word is not None:
        text, role = worded
        if text.strip() == word.group(1):
            out.append(f"{word.group(1)} is not an operator:")
        elif role == "token":
            out.append(
                f"{_quoted(text)} was read as one token, since a key or a value may hold spaces, "
                f"and {word.group(1)} is not an operator:"
            )
        else:
            out.append(
                f"{_quoted(text)} was read as one {role}, since a {role} may hold spaces, and "
                f"{word.group(1)} is not an operator:"
            )
        out[-1] += " the operators are the characters &, | and \\."
    return " ".join(out)
