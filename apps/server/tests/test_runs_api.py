from tests.helpers import demo_graph, wait_for_run


def test_start_run_completes(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    response = client.post(f"/api/workflows/{workflow['id']}/runs", json={})
    assert response.status_code == 201

    detail = wait_for_run(client, response.json()["id"])
    assert detail["status"] == "success"
    assert detail["llmMode"] == "mock"
    assert detail["nodeRuns"]
    assert detail["lastEventSeq"] >= 1


def test_workflow_not_found(client):
    response = client.post("/api/workflows/missing/runs", json={})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_WORKFLOW_NOT_FOUND"


def test_start_run_rejects_missing_required_inputs(client):
    workflow = client.post(
        "/api/workflows",
        json={
            "name": "incomplete",
            "nodes": [
                {
                    "id": "code",
                    "type": "agent.code",
                    "position": {"x": 0, "y": 0},
                    "config": {},
                }
            ],
            "edges": [],
        },
    ).json()
    response = client.post(f"/api/workflows/{workflow['id']}/runs", json={})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "E_INVALID_RUN_GRAPH"
    assert "E_REQUIRED_INPUT_MISSING" in {
        error["code"] for error in detail["errors"]
    }


def test_empty_workflow_rejected(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "empty", "nodes": [], "edges": []},
    ).json()
    response = client.post(f"/api/workflows/{workflow['id']}/runs", json={})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "E_EMPTY_WORKFLOW" in {error["code"] for error in detail["errors"]}


def test_unknown_fault_node_rejected(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    response = client.post(
        f"/api/workflows/{workflow['id']}/runs",
        json={"faults": [{"nodeId": "missing", "kind": "error", "times": 1}]},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "E_BAD_REF" in {error["code"] for error in detail["errors"]}


def test_snapshot_isolated_from_workflow_edits(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    run = client.post(f"/api/workflows/{workflow['id']}/runs", json={}).json()
    before = wait_for_run(client, run["id"])

    updated = client.put(
        f"/api/workflows/{workflow['id']}",
        json={
            "name": "changed",
            "version": workflow["version"],
            "nodes": [],
            "edges": [],
        },
    )
    assert updated.status_code == 200

    after = client.get(f"/api/runs/{run['id']}").json()
    assert after == before


def test_list_runs(client, completed_run_id):
    detail = client.get(f"/api/runs/{completed_run_id}").json()
    response = client.get(f"/api/workflows/{detail['workflowId']}/runs")
    assert response.status_code == 200
    assert response.json()[0]["id"] == completed_run_id


def test_list_runs_honors_limit(client, completed_run_id):
    detail = client.get(f"/api/runs/{completed_run_id}").json()
    second = client.post(
        f"/api/workflows/{detail['workflowId']}/runs", json={}
    )
    assert second.status_code == 201
    wait_for_run(client, second.json()["id"])

    response = client.get(
        f"/api/workflows/{detail['workflowId']}/runs", params={"limit": 1}
    )
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_run_not_found(client):
    response = client.get("/api/runs/missing")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_RUN_NOT_FOUND"


def test_orphan_runs_marked_failed():
    from sqlmodel import Session, select

    from app.models import NodeRunRecord, RunEventRecord, RunRecord
    from app.services.runs import mark_orphan_runs_failed
    from tests.helpers import make_run_engine

    engine = make_run_engine()
    with Session(engine) as session:
        run = RunRecord(workflow_id="w1", status="running", workflow_snapshot={})
        session.add(run)
        session.commit()
        session.refresh(run)
        run_id = run.id
        session.add(
            NodeRunRecord(
                run_id=run_id, node_id="n1", attempt=1, status="running"
            )
        )
        session.commit()

    mark_orphan_runs_failed(engine)

    with Session(engine) as session:
        assert session.get(RunRecord, run_id).status == "failed"
        node_run = session.exec(
            select(NodeRunRecord).where(NodeRunRecord.run_id == run_id)
        ).one()
        assert node_run.status == "failed"
        assert "服务重启" in node_run.error["message"]
        assert session.exec(
            select(RunEventRecord).where(
                RunEventRecord.run_id == run_id,
                RunEventRecord.type == "run_finished",
            )
        ).one()
