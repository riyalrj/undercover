"""Every operation follows docs/TECH_STACK.md."""

import pytest

from backend.main import app

SCHEMA = app.openapi()
OPERATIONS = [
    (f"{method.upper()} {path}", operation)
    for path, methods in SCHEMA["paths"].items()
    for method, operation in methods.items()
]


def inputs(schema):
    """Find every object inside a request, down to the ones in its lists."""
    if isinstance(schema, list):
        for part in schema:
            yield from inputs(part)
    elif isinstance(schema, dict):
        if "$ref" in schema:
            yield from inputs(SCHEMA["components"]["schemas"][schema["$ref"][21:]])
        if "properties" in schema:
            yield schema
        yield from inputs([value for key, value in schema.items() if key != "$ref"])


@pytest.mark.parametrize(("name", "operation"), OPERATIONS)
def test_operation(name, operation):
    assert "_api_" not in operation["operationId"], f"{name} has a generated id"
    assert operation["description"], f"{name} has no docstring"
    assert "\n" not in operation["description"]
    assert all(p["required"] for p in operation.get("parameters", []))
    if "requestBody" in operation:
        assert operation["requestBody"]["required"]
        for each in inputs(operation["requestBody"]):
            assert set(each["required"]) == set(each["properties"])


def test_the_check_reaches_inside_lists():
    operation = SCHEMA["paths"]["/api/claims/{claim_id}/payout"]["post"]
    assert [i["title"] for i in inputs(operation["requestBody"])] == [
        "NewPayout",
        "PayoutLine",
    ]
