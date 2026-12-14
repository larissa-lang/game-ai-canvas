import json

from fastapi.testclient import TestClient

from app.factory import create_app
from app.llm.base import LLMResult
from tests.helpers import demo_graph, make_test_engine


def agent_request(**overrides):
    body = {
        "message": "在代码后面加一个性能 Agent",
        "version": 1,
    }
    body.update(overrides)
    return body


def parse_sse(text: str) -> list[dict]:
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        event_type = None
        data_lines = []
        for line in block.splitlines():
            if line.startswith("event: "):
                event_type = line[len("event: "):]
            elif line.startswith("data: "):
                data_lines.append(line[len("data: "):])
        if event_type and data_lines:
            events.append(
                {
                    "event": event_type,
                    "data": json.loads("\n".join(data_lines)),
                }
            )
    return events


def test_agent_streams_validated_ops(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(),
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")

    events = parse_sse(response.text)
    op_events = [event for event in events if event["event"] == "agent_op"]
    assert [event["data"]["op"] for event in op_events] == [
        "add_node",
        "connect",
    ]

    finished = next(
        event for event in events if event["event"] == "agent_finished"
    )["data"]
    assert finished["message"]
    assert finished["attempts"] == 1
    assert finished["version"] == 1
    assert finished["llmMode"] == "mock"
    assert len(finished["ops"]) == len(op_events)
    perf = next(
        node for node in finished["nodes"] if node["type"] == "agent.perf"
    )
    assert any(
        edge["source"] == "code"
        and edge["target"] == perf["id"]
        and edge["sourcePort"] == "code"
        for edge in finished["edges"]
    )

    # 服务端不直接持久化，等前端确认后保存。
    unchanged = client.get(f"/api/workflows/{workflow['id']}").json()
    assert unchanged["version"] == workflow["version"]
    assert unchanged["nodes"] == workflow["nodes"]


def test_agent_workflow_not_found(client):
    response = client.post(
        "/api/workflows/missing/agent",
        json=agent_request(),
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_WORKFLOW_NOT_FOUND"


def test_agent_version_conflict(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(version=99),
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "E_VERSION_CONFLICT"


class LockedLLM:
    async def complete(self, request):
        return LLMResult(
            text=json.dumps(
                {
                    "message": "删除代码节点",
                    "ops": [{"op": "remove_node", "id": "code"}],
                }
            )
        )


def test_agent_locked_node_returns_422():
    client = TestClient(
        create_app(
            make_test_engine(),
            llm_client=LockedLLM(),
            llm_mode="mock",
        )
    )
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(lockedNodeIds=["code"]),
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "E_AGENT_INVALID_OPS"
    assert "E_NODE_LOCKED" in {
        error["code"] for error in detail["errors"]
    }


def test_agent_allows_connect_from_locked_node(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(lockedNodeIds=["code"]),
    )
    assert response.status_code == 200, response.text
    events = parse_sse(response.text)
    finished = next(
        event for event in events if event["event"] == "agent_finished"
    )["data"]
    perf = next(
        node for node in finished["nodes"] if node["type"] == "agent.perf"
    )
    assert any(
        edge["source"] == "code"
        and edge["target"] == perf["id"]
        and edge["sourcePort"] == "code"
        for edge in finished["edges"]
    )


class BadLLM:
    async def complete(self, request):
        return LLMResult(text="not json")


def test_agent_invalid_outputs_returns_422():
    client = TestClient(
        create_app(
            make_test_engine(),
            llm_client=BadLLM(),
            llm_mode="mock",
        )
    )
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()

    response = client.post(
        f"/api/workflows/{workflow['id']}/agent",
        json=agent_request(),
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "E_AGENT_INVALID_OPS"
    assert detail["errors"]
