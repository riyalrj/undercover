"""Every operation follows docs/TECH_STACK.md."""

import pytest

from backend.main import app

SCHEMA = app.openapi()
OPERATIONS = [
    (f"{method.upper()} {path}", operation)
    for path, methods in SCHEMA["paths"].items()
    for method, operation in methods.items()
]


@pytest.mark.parametrize(("name", "operation"), OPERATIONS)
def test_operation(name, operation):
    assert "_api_" not in operation["operationId"], f"{name} has a generated id"
    assert operation["description"], f"{name} has no docstring"
    assert "\n" not in operation["description"]
    assert all(p["required"] for p in operation.get("parameters", []))
    if "requestBody" in operation:
        assert operation["requestBody"]["required"]
        reference = operation["requestBody"]["content"]["application/json"]["schema"]
        body = SCHEMA["components"]["schemas"][reference["$ref"].split("/")[-1]]
        assert set(body["required"]) == set(body["properties"])
