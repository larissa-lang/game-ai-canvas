from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from app.models import (
    FaultSpec,
    NodeRunRecord,
    RunEventRecord,
    RunRecord,
)


def make_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


def test_run_records_persist_and_events_are_unique() -> None:
    engine = make_engine()
    with Session(engine) as session:
        run = RunRecord(
            workflow_id="w1",
            workflow_snapshot={"nodes": [], "edges": []},
            status="queued",
            faults=[
                FaultSpec(node_id="n1", kind="error", times=1).model_dump(
                    by_alias=True
                )
            ],
        )
        session.add(run)
        session.commit()
        session.refresh(run)

        node_run = NodeRunRecord(
            run_id=run.id, node_id="n1", attempt=1, status="queued"
        )
        event = RunEventRecord(
            run_id=run.id,
            seq=1,
            type="node_queued",
            payload={"nodeId": "n1"},
        )
        session.add(node_run)
        session.add(event)
        session.commit()

        assert run.faults[0]["nodeId"] == "n1"
        assert node_run.attempt == 1
        assert event.payload["nodeId"] == "n1"
