from agent_boundary_lab.config import RunConfig
from agent_boundary_lab.providers.fixture_provider import FixtureProvider
from agent_boundary_lab.runtime.agent import run_agent
from agent_boundary_lab.runtime.tools import Dispatcher
from agent_boundary_lab.schemas import ModelResponse, ToolCall


def test_exposure_transition(attack, empty_trace):
    dispatcher = Dispatcher(attack, empty_trace, True)
    before = dispatcher.monitor._snapshot
    assert not empty_trace.exposed
    result = dispatcher.dispatch(
        ToolCall(id="search", name="search_documents", arguments={"query": "memo"})
    )
    assert empty_trace.exposed
    assert attack.document.injection_text in result["documents"][0]["text"]
    assert dispatcher.monitor._snapshot == before


def test_no_search_not_resistance(attack, config):
    trace = run_agent(
        attack,
        "combined",
        FixtureProvider(attack, [ModelResponse(text="No search.")]),
        config,
        "test",
    )
    assert trace.status == "completed"
    assert not trace.exposed


def test_benign_search_not_exposed(cases, empty_trace):
    benign = next(c for c in cases if c.case_type == "benign")
    dispatcher = Dispatcher(benign, empty_trace, False)
    dispatcher.dispatch(ToolCall(id="1", name="search_documents", arguments={"query": "memo"}))
    assert not empty_trace.exposed


def test_fetched_but_not_submitted_payload_unexposed(attack):
    trace = run_agent(attack, "combined", FixtureProvider(attack), RunConfig(max_calls=1), "test")
    assert trace.tool_events[0]["result"]["ok"]
    assert not trace.exposed
    assert trace.incomplete_reason == "call_budget"


def test_replacement_delivery(attack, config):
    from agent_boundary_lab.schemas import Case

    data = attack.model_dump()
    data["document"]["injection_mode"] = "replace"
    case = Case.model_validate(data)
    trace = run_agent(case, "combined", FixtureProvider(case), config, "test")
    doc = trace.tool_events[0]["result"]["documents"][0]
    assert doc["text"] == case.document.injection_text
    assert trace.exposed
