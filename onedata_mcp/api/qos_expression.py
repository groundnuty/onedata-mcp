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
  `anyStorage<op>anyStorage` is), which 25.0 prints without them.

Only the forms this module fully understands are given a stored form: a number written with a
fraction or an exponent (printed by 25.0's JSON encoder, whose float format is not mirrored here)
or anything the grammar refuses gives None, which callers read as "not the same". Seen live: the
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
_CHAR = "a-zA-Z0-9_. -῿"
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
type Tree = str | tuple[str, Tree, Tree] | tuple[str, str, int]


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


def _integer(text: str) -> int:
    """A number token as 25.0 decodes it, when it is an integer; a fraction or an exponent is a
    float, which 25.0's encoder prints in a form not mirrored here."""
    if not text.isdigit():
        raise _NotUnderstood("a number with a fraction or an exponent")
    return int(text)


def _infix(tree: Tree) -> str:
    if isinstance(tree, str):
        return tree  # anyStorage
    op, left, right = tree
    if isinstance(left, str) and isinstance(right, str):
        return f"{left}{op}{right}"  # a comparison of strings, or anyStorage<op>anyStorage
    if isinstance(right, int):
        return f"{left}{op}{right}"
    return f"({_infix(left)}{op}{_infix(right)})"


def stored_form(expression: object) -> str | None:
    """The expression as 25.0 stores and gives it back, or None when it is not one this module
    fully understands (then no two expressions are taken for the same)."""
    if not isinstance(expression, str):
        return None
    try:
        parser = _Parser(_tokens(expression))
        tree = parser.expression()
        if parser.at != len(parser.tokens):
            raise _NotUnderstood("tokens after the expression")
    except _NotUnderstood:
        return None
    return _infix(tree)


def same_expression(a: object, b: object) -> bool:
    """Whether two expressions are the same after 25.0's normalisation. Only full understanding
    of both counts: anything else is "not the same"."""
    first = stored_form(a)
    return first is not None and first == stored_form(b)
