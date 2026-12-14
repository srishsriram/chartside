"""Patient scoping in the agent's view of the MCP tools."""

from agent.tools import collect_ids, openai_spec, scoped_arguments

SCHEMA = {
    "type": "object",
    "properties": {
        "patient_id": {"type": "string"},
        "request_id": {"type": "string"},
        "query": {"type": "string"},
    },
    "required": ["patient_id", "request_id", "query"],
}


def test_model_never_sees_patient_or_request_id() -> None:
    spec = openai_spec("chart_search", "Search notes", SCHEMA)
    parameters = spec["function"]["parameters"]
    assert set(parameters["properties"]) == {"query"}
    assert parameters["required"] == ["query"]


def test_ids_from_the_request_overwrite_anything_the_model_sends() -> None:
    sneaky = {"query": "cough", "patient_id": "someone-else", "request_id": "x"}
    assert scoped_arguments(sneaky, "p-1", "r-1") == {
        "query": "cough",
        "patient_id": "p-1",
        "request_id": "r-1",
    }


def test_collects_ids_at_any_depth() -> None:
    data = {"rows": [{"id": "a", "value": 1}, {"id": "b"}], "calculator": "bmi"}
    assert collect_ids(data) == {"a", "b"}
