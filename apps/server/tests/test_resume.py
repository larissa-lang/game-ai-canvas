import asyncio

from sqlmodel import Session, select

from app.engine.runner import RunExecutor
from app.llm.mock import MockLLMClient
from app.models import FaultSpec, NodeRunRecord, RunEventRecord, RunRecord
from app.services.runs import (
    create_run,
    mark_orphan_runs_failed,
    validate_resume,
)
from tests.helpers import (
    demo_graph,
    make_run_engine,
    seed_demo_workflow,
    wait_for_run,
)


async def no_sleep(_: float) -> None:
    return None


def test_resume_reuses_successful_upstream() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    executor = RunExecutor(engine, MockLLMClient(), sleep=no_sleep)
    run = create_run(
        engine,
        workflow_id,
        [FaultSpec(node_id="review", kind="error", times=1)],
    )

    asyncio.run(executor.execute(run.id))

    with Session(engine) as session:
        assert session.get(RunRecord, run.id).status == "failed"
        upstream_counts = {
            node_id: len(
                session.exec(
                    select(NodeRunRecord).where(
                        NodeRunRecord.run_id == run.id,
                        NodeRunRecord.node_id == node_id,
                    )
                ).all()
            )
            for node_id in ["task", "req", "art", "code"]
        }

    asyncio.run(executor.resume(run.id, "review"))

    with Session(engine) as session:
        assert session.get(RunRecord, run.id).status == "success"
        for node_id, count in upstream_counts.items():
            assert (
                len(
                    session.exec(
                        select(NodeRunRecord).where(
                            NodeRunRecord.run_id == run.id,
                            NodeRunRecord.node_id == node_id,
                        )
                    ).all()
                )
                == count
            )
        review_attempts = session.exec(
            select(NodeRunRecord)
            .where(
                NodeRunRecord.run_id == run.id,
                NodeRunRecord.node_id == "review",
            )
            .order_by(NodeRunRecord.attempt)
        ).all()
        assert [item.attempt for item in review_attempts] == [1, 2]
        assert [item.status for item in review_attempts] == [
            "failed",
            "success",
        ]

        resumed_events = session.exec(
            select(RunEventRecord).where(
                RunEventRecord.run_id == run.id,
                RunEventRecord.type == "run_started",
            )
        ).all()
        assert any(
            item.payload["data"].get("resumed") for item in resumed_events
        )


def test_resume_after_orphan_recovery() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)

    # 先正常完成一次，得到上游成功输出。
    run = create_run(engine, workflow_id, [])
    asyncio.run(
        RunExecutor(engine, MockLLMClient(), sleep=no_sleep).execute(run.id)
    )

    # 模拟服务中断：run 仍是 running，Review 留下一个 running attempt。
    with Session(engine) as session:
        run_record = session.get(RunRecord, run.id)
        run_record.status = "running"
        run_record.ended_at = None
        session.add(run_record)
        session.add(
            NodeRunRecord(
                run_id=run.id,
                node_id="review",
                attempt=2,
                status="running",
            )
        )
        session.commit()

    mark_orphan_runs_failed(engine)

    with Session(engine) as session:
        review_runs = session.exec(
            select(NodeRunRecord)
            .where(
                NodeRunRecord.run_id == run.id,
                NodeRunRecord.node_id == "review",
            )
            .order_by(NodeRunRecord.attempt)
        ).all()
    assert review_runs[-1].status == "failed"
    assert "服务重启" in review_runs[-1].error["message"]

    # 孤儿恢复后仍能通过 resume 校验，并继续从 Review 恢复。
    validate_resume(engine, run.id, "review")
    asyncio.run(
        RunExecutor(engine, MockLLMClient(), sleep=no_sleep).resume(
            run.id, "review"
        )
    )

    with Session(engine) as session:
        assert session.get(RunRecord, run.id).status == "success"
        review_runs = session.exec(
            select(NodeRunRecord)
            .where(
                NodeRunRecord.run_id == run.id,
                NodeRunRecord.node_id == "review",
            )
            .order_by(NodeRunRecord.attempt)
        ).all()
    assert [item.attempt for item in review_runs] == [1, 2, 3]
    assert [item.status for item in review_runs] == [
        "success",
        "failed",
        "success",
    ]


def test_resume_api_success(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    run = client.post(
        f"/api/workflows/{workflow['id']}/runs",
        json={"faults": [{"nodeId": "review", "kind": "error", "times": 1}]},
    ).json()
    assert wait_for_run(client, run["id"])["status"] == "failed"

    response = client.post(
        f"/api/runs/{run['id']}/resume", params={"from": "review"}
    )
    assert response.status_code == 202
    assert response.json()["status"] in {"queued", "running", "success"}

    detail = wait_for_run(client, run["id"])
    assert detail["status"] == "success"
    review_runs = [
        item for item in detail["nodeRuns"] if item["nodeId"] == "review"
    ]
    assert [item["attempt"] for item in review_runs] == [1, 2]
    assert [item["status"] for item in review_runs] == ["failed", "success"]


def test_resume_unknown_run(client):
    response = client.post("/api/runs/missing/resume", params={"from": "x"})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_RUN_NOT_FOUND"


def test_resume_unknown_node(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    run = client.post(
        f"/api/workflows/{workflow['id']}/runs",
        json={"faults": [{"nodeId": "review", "kind": "error", "times": 1}]},
    ).json()
    assert wait_for_run(client, run["id"])["status"] == "failed"

    response = client.post(
        f"/api/runs/{run['id']}/resume", params={"from": "missing"}
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "E_NODE_NOT_FOUND"


def test_resume_rejects_successful_run(client, completed_run_id):
    response = client.post(
        f"/api/runs/{completed_run_id}/resume", params={"from": "review"}
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "E_RUN_NOT_RESUMABLE"


def test_resume_rejects_upstream_not_success(client):
    workflow = client.post(
        "/api/workflows",
        json={"name": "demo", **demo_graph()},
    ).json()
    run = client.post(
        f"/api/workflows/{workflow['id']}/runs",
        json={"faults": [{"nodeId": "req", "kind": "error", "times": 1}]},
    ).json()
    assert wait_for_run(client, run["id"])["status"] == "failed"

    response = client.post(
        f"/api/runs/{run['id']}/resume", params={"from": "review"}
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "E_RESUME_UPSTREAM_NOT_SUCCESS"
