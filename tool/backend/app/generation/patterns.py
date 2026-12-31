"""Regular expressions that give the same verdict in the Python runner and in Postman.

The accepted subset is ASCII only and has no negated class, dot, look-around, back-reference
or \\s: those differ between the engines on Unicode text. The one remaining difference is `$`,
which Python also matches before a final newline; `runner_pattern` rewrites it.
"""

import re

MAX_LENGTH = 500
# Only escapes that are also legal under the JavaScript "u" flag.
ESCAPE = r"\\(?:[dwnrt]|[\^$\\.*+?()\[\]{}|/])"
CLASS = rf"\[(?!\^|\])(?:{ESCAPE}|\\-|[^\\\[\]\x00-\x1f\x7f-\U0010ffff])+\]"
LITERAL = r"[^\\\[\](){}|^$.*+?\x00-\x1f\x7f-\U0010ffff]"
TOKEN = re.compile(
    rf"(?P<atom>{ESCAPE}|{CLASS}|{LITERAL})"
    r"|(?P<open>\((?:\?:)?(?!\?))|(?P<close>\))"
    r"|(?P<quantifier>(?:[*+?]|\{\d+(?:,\d*)?\})\??)"
    r"|(?P<anchor>[\^$])|(?P<alternative>\|)"
)


def _tokens(pattern):
    position = 0
    while position < len(pattern):
        match = TOKEN.match(pattern, position)
        if not match:
            raise ValueError("Pattern dùng cú pháp mà runner và Postman có thể hiểu khác nhau")
        yield match.lastgroup, match.group()
        position = match.end()


def check_pattern(pattern):
    """Return the pattern when both engines agree on it, otherwise raise ValueError."""
    if not isinstance(pattern, str) or len(pattern) > MAX_LENGTH:
        raise ValueError("Pattern không hợp lệ hoặc quá dài")
    previous = None
    for kind, _ in _tokens(pattern):
        if kind == "quantifier" and previous not in ("atom", "close"):
            raise ValueError("Pattern có ký hiệu lặp không đứng sau ký tự hoặc nhóm")
        previous = kind
    try:
        re.compile(pattern, re.ASCII)
    except (re.error, OverflowError) as exc:
        raise ValueError("Pattern không biên dịch được") from exc
    return pattern


def runner_pattern(pattern):
    """Compile with JavaScript semantics. Call only on a pattern that passed check_pattern."""
    source = "".join(
        r"\Z" if (kind, text) == ("anchor", "$") else text for kind, text in _tokens(pattern)
    )
    return re.compile(source, re.ASCII)
