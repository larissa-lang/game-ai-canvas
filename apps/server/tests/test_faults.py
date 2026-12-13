from sqlmodel import Session

from app.engine.faults import FaultInjector
from app.models import RunRecord
from tests.helpers import make_run_engine


def test_fault_is_consumed_once() -> None:
    engine = make_run_engine()
    with Session(engine) as session:
        run = RunRecord(
            workflow_id="w1",
            status="queued",
            workflow_snapshot={},
            faults=[{"nodeId": "n1", "kind": "error", "times": 1}],
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        run_id = run.id

    injector = FaultInjector(engine, run_id)
    assert injector.consume("n1") == "error"
    assert injector.consume("n1") is None
