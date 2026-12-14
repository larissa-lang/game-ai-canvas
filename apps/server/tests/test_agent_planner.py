import asyncio
import json

import pytest
from sqlmodel import Session

from app.agent.ops import AgentRequest
from app.agent.planner import (
    AgentPlanFailed,
    AgentPlanner,
    WorkflowVersionConflict,
)
from app.llm.base import LLMResult
from app.llm.mock import MockLLMClient
from app.models import WorkflowRecord
from app.services.runs import WorkflowNotFound
from tests.helpers import make_run_engine, seed_demo_workflow


class MutatingLLM:
    def __init__(self, engine, workflow_id: str, mutate_calls: set[int]):
        self.engine = engine
        self.workflow_id = workflow_id
        self.mutate_calls = mutate_calls
        self.calls = 0

    async def complete(self, request):
        self.calls += 1
        if self.calls in self.mutate_calls:
            with Session(self.engine) as session:
                workflow = session.get(WorkflowRecord, self.workflow_id)
                workflow.version += 1
                session.add(workflow)
                session.commit()
        return LLMResult(text=VALID_OPS, tokens=1, cost=0.0)


class StubLLM:
    def __init__(self, texts: list[str]):
        self.texts = list(texts)
        self.requests = []

    async def complete(self, request):
        self.requests.append(request)
        return LLMResult(text=self.texts.pop(0), tokens=1, cost=0.0)


VALID_OPS = json.dumps(
    {
        "message": "已添加性能 Agent",
        "ops": [
            {
                "op": "add_node",
                "id": "perf-1",
                "nodeType": "agent.perf",
                "position": {"x": 600, "y": 0},
            },
            {
                "op": "connect",
                "source": "code",
                "sourcePort": "code",
                "target": "perf-1",
                "targetPort": "code",
            },
        ],
    }
)

LOCKED_OPS = json.dumps(
    {
        "message": "修改锁定节点",
        "ops": [
            {
                "op": "update_config",
                "id": "code",
                "patch": {"prompt": "x"},
            }
        ],
    }
)


def test_planner_applies_valid_ops() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM([VALID_OPS]))

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(message="在代码后面加一个性能 Agent", version=1),
        )
    )

    assert response.attempts == 1
    assert response.version == 1
    assert any(node.id == "perf-1" for node in response.nodes)
    assert any(
        edge.source == "code" and edge.target == "perf-1"
        for edge in response.edges
    )
    assert response.tokens == 1


def test_planner_repairs_invalid_ops_once() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM(["not json", VALID_OPS]))

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(message="加性能 Agent", version=1),
        )
    )

    assert response.attempts == 2
    assert any(node.id == "perf-1" for node in response.nodes)


def test_planner_gives_up_after_three_attempts() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM(["bad", "bad", "bad"]))

    with pytest.raises(AgentPlanFailed) as exc:
        asyncio.run(
            planner.run(
                workflow_id,
                AgentRequest(message="加性能 Agent", version=1),
            )
        )
    assert exc.value.errors


def test_planner_rejects_version_conflict() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM([VALID_OPS]))

    with pytest.raises(WorkflowVersionConflict):
        asyncio.run(
            planner.run(
                workflow_id,
                AgentRequest(message="加性能 Agent", version=99),
            )
        )


def test_planner_retries_after_version_change_during_llm() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    llm = MutatingLLM(engine, workflow_id, {1})
    planner = AgentPlanner(engine, llm)

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(message="加性能 Agent", version=1),
        )
    )

    assert llm.calls == 2
    assert response.attempts == 2
    assert response.version == 2
    assert any(node.id == "perf-1" for node in response.nodes)


def test_planner_rejects_repeated_version_change() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    llm = MutatingLLM(engine, workflow_id, {1, 2})
    planner = AgentPlanner(engine, llm)

    with pytest.raises(WorkflowVersionConflict):
        asyncio.run(
            planner.run(
                workflow_id,
                AgentRequest(message="加性能 Agent", version=1),
            )
        )


def test_planner_unknown_workflow() -> None:
    engine = make_run_engine()
    planner = AgentPlanner(engine, StubLLM([VALID_OPS]))
    with pytest.raises(WorkflowNotFound):
        asyncio.run(
            planner.run(
                "missing",
                AgentRequest(message="x", version=1),
            )
        )


def test_planner_rejects_locked_node() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(
        engine, StubLLM([LOCKED_OPS, LOCKED_OPS, LOCKED_OPS])
    )

    with pytest.raises(AgentPlanFailed) as exc:
        asyncio.run(
            planner.run(
                workflow_id,
                AgentRequest(
                    message="修改代码节点",
                    version=1,
                    locked_node_ids=["code"],
                ),
            )
        )
    assert any(
        getattr(error, "code", None) == "E_NODE_LOCKED"
        for error in exc.value.errors
    )


def test_planner_allows_connect_from_locked_node() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, StubLLM([VALID_OPS]))

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(
                message="在代码后面加一个性能 Agent",
                version=1,
                locked_node_ids=["code"],
            ),
        )
    )

    assert any(node.id == "perf-1" for node in response.nodes)
    assert any(
        edge.source == "code" and edge.target == "perf-1"
        for edge in response.edges
    )


def test_mock_agent_adds_perf_after_code() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    planner = AgentPlanner(engine, MockLLMClient())

    response = asyncio.run(
        planner.run(
            workflow_id,
            AgentRequest(message="在代码后面加一个性能 Agent", version=1),
        )
    )

    perf = next(node for node in response.nodes if node.type == "agent.perf")
    assert any(
        edge.source == "code"
        and edge.target == perf.id
        and edge.source_port == "code"
        for edge in response.edges
    )
