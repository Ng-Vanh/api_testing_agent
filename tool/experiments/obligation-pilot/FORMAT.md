# Obligation format

An obligation is one behaviour of the API that a tester could check through HTTP only.
Output file: a JSON array of obligations.

{
  "id": "short-kebab-id",
  "title": "one sentence",
  "evidence": {
    "level": "explicit | structural | hypothesis",
    "pointer": "JSON Pointer into openapi.json, e.g. /paths/~1loans/post/description",
    "quote": "exact text copied from that location (required for explicit, else may be empty)"
  },
  "steps": [
    {"id": "s1", "operation_id": "getBook", "role": "setup|action|observe",
     "request": {"path": {"id": {"fixture": "book.id"}}, "query": {}, "body": {}}}
  ],
  "checks": [ ... ]
}

evidence.level: explicit = the spec states the rule in words or as a constraint; structural = follows from
the shape of the API (e.g. create then read returns the same values); hypothesis = plausible domain rule the
spec does not state.

Request values: a literal, {"fixture": "name"} for existing data the tester supplies,
or {"from": ["s1", "/loan/_id"]} for a value from an earlier response.

Checks (all must hold):
- {"kind": "status", "step": "s2", "in": [201]}
- {"kind": "compare", "op": "eq|ne|lt|le|gt|ge", "left": EXPR, "right": EXPR}
- {"kind": "absent", "step": "s2", "pointer": "/field"}
- {"kind": "forall", "step": "s2", "list": "/items or empty string if the body is the array", "item": "/field", "op": "eq|le|ge|...", "right": EXPR}

EXPR: {"literal": 1} | {"response": ["s1", "/json/pointer"]} | {"request": ["s2", "/body/field"]}
 | {"add": [EXPR, EXPR]} | {"sub": [EXPR, EXPR]} | {"mul": [EXPR, EXPR]} | {"len": EXPR}

Example (different domain): borrowing a book lowers available copies by one.
{"id": "loan-lowers-copies", "title": "Creating a loan lowers copies by one",
 "evidence": {"level": "hypothesis", "pointer": "/paths/~1loans/post", "quote": ""},
 "steps": [
  {"id": "before", "operation_id": "getBook", "role": "setup", "request": {"path": {"id": {"fixture": "book.id"}}}},
  {"id": "loan", "operation_id": "createLoan", "role": "action", "request": {"body": {"bookID": {"fixture": "book.id"}}}},
  {"id": "after", "operation_id": "getBook", "role": "observe", "request": {"path": {"id": {"fixture": "book.id"}}}}],
 "checks": [
  {"kind": "status", "step": "loan", "in": [201]},
  {"kind": "compare", "op": "eq", "left": {"response": ["after", "/copies"]},
   "right": {"sub": [{"response": ["before", "/copies"]}, {"literal": 1}]}}]}
