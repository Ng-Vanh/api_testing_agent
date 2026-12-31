"""A reviewed schema must give one verdict in the runner and in the exported Postman test."""

import json
import re
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from app.generation.patterns import check_pattern, runner_pattern
from app.generation.review import portable_schema
from app.runtime.assertions import evaluate_assertions

ACCEPTED = [
    "^[0-9a-fA-F]{24}$",
    "^\\d{3}-\\d{4}$",
    "^(?:VN|QH)[0-9]{1,4}$",
    "[A-Z]+",
    "^\\w+@[a-z]+\\.[a-z]{2,}$",
    "a$|^b",
    "^[\\w\\-.]*?x$",
    "^(ab)?$",
]
VALUES = [
    "",
    "a",
    "b",
    "x",
    "ab",
    "ab\n",
    "0" * 24,
    "0" * 24 + "\n",
    "123-4567",
    "١٢٣-٤٥٦٧",
    "VN12",
    "VN12\n",
    "é@ab.vn",
    "e@ab.vn",
    "\nb",
    "a-b.x",
    "\u2028ABC",
    "😀A",
]


@pytest.mark.parametrize(
    "pattern",
    [
        "^.+$",
        "[^a]",
        "\\s",
        "\\bword",
        "(?=a)",
        "(?i)a",
        "(?P<n>a)",
        "(a)\\1",
        "a{,3}",
        "a++",
        "^*",
        "[]a]",
        "a{",
        "é",
        "[z-a]",
        "(a",
        "a" * 501,
        "\\u0041",
        "\\-",
        5,
    ],
)
def test_rejects_syntax_the_engines_may_read_differently(pattern):
    with pytest.raises(ValueError):
        check_pattern(pattern)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
@pytest.mark.parametrize("flags", ["", "u"])
def test_accepted_patterns_agree_with_javascript(flags):
    script = (
        "const [p, v, f] = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify(p.map(x => v.map(y => new RegExp(x, f).test(y)))));"
    )
    done = subprocess.run(
        ["node", "-e", script],
        input=json.dumps([ACCEPTED, VALUES, flags]),
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    assert json.loads(done.stdout) == [
        [bool(runner_pattern(check_pattern(p)).search(v)) for v in VALUES] for p in ACCEPTED
    ]


def test_final_newline_is_not_accepted_as_the_end_of_the_value():
    assert re.search("^[0-9]+$", "12\n")  # Plain Python would report a false PASS.
    assert not runner_pattern("^[0-9]+$").search("12\n")


def test_keeps_all_of_and_pattern_and_records_dropped_formats():
    unchecked = []
    schema = portable_schema(
        {
            "allOf": [
                {"type": "object", "properties": {"id": {"type": "string", "pattern": "^[a-f]+$"}}},
                {
                    "required": ["at"],
                    "properties": {
                        "at": {"type": "string", "format": "date-time"},
                        "log": {"type": "array", "items": {"type": "string", "format": "date"}},
                    },
                },
            ]
        },
        unchecked,
    )
    assert schema["allOf"][0]["properties"]["id"]["pattern"] == "^[a-f]+$"
    assert "format" not in json.dumps(schema)
    assert unchecked == ["format date-time tại /at", "format date tại /log/*"]


@pytest.mark.parametrize("schema", [{"oneOf": [{}]}, {"nullable": True}, {"pattern": "."}])
def test_still_rejects_keywords_outside_the_shared_subset(schema):
    with pytest.raises(ValueError):
        portable_schema(schema)


@pytest.mark.parametrize(
    ("body", "verdict"),
    [
        ({"id": "abc", "n": 1}, "PASS"),
        ({"id": "abc\n", "n": 1}, "FAIL"),
        ({"id": "abc"}, "FAIL"),
        ({"id": "xyz", "n": 1}, "FAIL"),
    ],
)
def test_runner_grades_all_of_and_pattern(body, verdict):
    expected = portable_schema(
        {
            "allOf": [
                {"type": "object", "properties": {"id": {"type": "string", "pattern": "^[a-f]+$"}}},
                {"required": ["n"]},
            ]
        }
    )
    trace = SimpleNamespace(
        error=None, response={"status": 200, "headers": {}, "body": json.dumps(body)}
    )
    version = {
        "assertions": [{"kind": "schema", "expected": expected, "source": "spec"}],
        "case": {"operation_id": "getItem"},
    }
    assert evaluate_assertions(version, trace)[0].verdict == verdict
