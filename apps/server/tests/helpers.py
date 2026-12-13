from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from app.models import RunRecord, WorkflowRecord


def make_test_engine() -> Engine:
    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )


def make_run_engine() -> Engine:
    engine = make_test_engine()
    SQLModel.metadata.create_all(engine)
    return engine


def demo_graph(code_retry_max: int = 0) -> dict:
    return {
        "nodes": [
            {
                "id": "task",
                "type": "task.input",
                "position": {"x": 0, "y": 0},
                "config": {"text": "make a game"},
            },
            {
                "id": "req",
                "type": "agent.requirement",
                "position": {"x": 0, "y": 0},
                "config": {},
            },
            {
                "id": "art",
                "type": "agent.art",
                "position": {"x": 0, "y": 0},
                "config": {},
            },
            {
                "id": "code",
                "type": "agent.code",
                "position": {"x": 0, "y": 0},
                "config": {"retry": {"max": code_retry_max, "backoffMs": 0}},
            },
            {
                "id": "review",
                "type": "agent.review",
                "position": {"x": 0, "y": 0},
                "config": {},
            },
        ],
        "edges": [
            {
                "id": "e1",
                "source": "task",
                "sourcePort": "text",
                "target": "req",
                "targetPort": "input",
            },
            {
                "id": "e2",
                "source": "req",
                "sourcePort": "spec",
                "target": "art",
                "targetPort": "spec",
            },
            {
                "id": "e3",
                "source": "req",
                "sourcePort": "spec",
                "target": "code",
                "targetPort": "spec",
            },
            {
                "id": "e4",
                "source": "art",
                "sourcePort": "asset_manifest",
                "target": "code",
                "targetPort": "asset_manifest",
            },
            {
                "id": "e5",
                "source": "code",
                "sourcePort": "code",
                "target": "review",
                "targetPort": "code",
            },
            {
                "id": "e6",
                "source": "req",
                "sourcePort": "spec",
                "target": "review",
                "targetPort": "spec",
            },
            {
                "id": "e7",
                "source": "art",
                "sourcePort": "image",
                "target": "review",
                "targetPort": "image",
            },
        ],
    }


def seed_demo_workflow(engine, code_retry_max: int = 0) -> str:
    with Session(engine) as session:
        record = WorkflowRecord(
            name="demo",
            graph=demo_graph(code_retry_max),
        )
        session.add(record)
        session.commit()
        session.refresh(record)
        return record.id


def wait_for_run(client, run_id: str) -> dict:
    import time

    for _ in range(40):
        detail = client.get(f"/api/runs/{run_id}").json()
        if detail["status"] in {"success", "failed"}:
            return detail
        time.sleep(0.05)
    raise AssertionError(f"run did not finish: {run_id}")


def create_run_record(
    engine,
    workflow_id: str,
    faults=None,
    llm_mode: str = "mock",
) -> RunRecord:
    with Session(engine) as session:
        workflow = session.get(WorkflowRecord, workflow_id)
        run = RunRecord(
            workflow_id=workflow_id,
            workflow_snapshot={
                "name": workflow.name,
                "version": workflow.version,
                "nodes": workflow.graph.get("nodes", []),
                "edges": workflow.graph.get("edges", []),
            },
            status="queued",
            llm_mode=llm_mode,
            faults=[
                fault.model_dump(by_alias=True) for fault in (faults or [])
            ],
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run
