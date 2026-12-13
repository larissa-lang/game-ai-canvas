from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from app.engine.events import RunEventWriter, list_events
from app.models import RunRecord


def make_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


def test_event_writer_allocates_contiguous_seq_and_camel_case_payload() -> None:
    engine = make_engine()
    with Session(engine) as session:
        run = RunRecord(
            workflow_id="w1",
            status="running",
            workflow_snapshot={},
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        run_id = run.id

    writer = RunEventWriter(engine, run_id)
    first = writer.emit("run_started", data={"status": "running"})
    second = writer.emit(
        "node_log",
        node_id="n1",
        attempt=1,
        data={"message": "hi"},
    )
    assert (first.seq, second.seq) == (1, 2)

    with Session(engine) as session:
        events = list_events(session, run_id, after_seq=1)
    assert [event.seq for event in events] == [2]
    assert events[0].node_id == "n1"
