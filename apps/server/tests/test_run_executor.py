import asyncio

from sqlmodel import Session, select

from app.engine.runner import RunExecutor
from app.llm.mock import MockLLMClient
from app.models import (
    FaultSpec,
    NodeRunRecord,
    RunEventRecord,
    RunRecord,
    WorkflowRecord,
)
from tests.helpers import (
    create_run_record,
    demo_graph,
    make_run_engine,
    seed_demo_workflow,
)


async def no_sleep(_: float) -> None:
    return None


def run_once(engine, workflow_id: str, faults=None) -> str:
    executor = RunExecutor(engine, MockLLMClient(), sleep=no_sleep)
    run = create_run_record(engine, workflow_id, faults or [])
    asyncio.run(executor.execute(run.id))
    return run.id


def node_attempts(engine, run_id: str, node_id: str) -> list[NodeRunRecord]:
    with Session(engine) as session:
        return session.exec(
            select(NodeRunRecord)
            .where(
                NodeRunRecord.run_id == run_id,
                NodeRunRecord.node_id == node_id,
            )
            .order_by(NodeRunRecord.attempt)
        ).all()


def test_successful_run_emits_contiguous_events() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    run_id = run_once(engine, workflow_id)

    with Session(engine) as session:
        assert session.get(RunRecord, run_id).status == "success"
        events = session.exec(
            select(RunEventRecord)
            .where(RunEventRecord.run_id == run_id)
            .order_by(RunEventRecord.seq)
        ).all()

    assert [event.seq for event in events] == list(
        range(1, len(events) + 1)
    )
    assert events[0].type == "run_started"
    assert events[-1].type == "run_finished"
    assert "node_succeeded" in {event.type for event in events}


def test_retry_then_success() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine, code_retry_max=1)
    run_id = run_once(
        engine,
        workflow_id,
        [FaultSpec(node_id="code", kind="error", times=1)],
    )

    attempts = node_attempts(engine, run_id, "code")
    assert [(item.attempt, item.status) for item in attempts] == [
        (1, "failed"),
        (2, "success"),
    ]
    with Session(engine) as session:
        assert session.get(RunRecord, run_id).status == "success"


def test_retry_exhausted_skips_downstream() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine, code_retry_max=0)
    run_id = run_once(
        engine,
        workflow_id,
        [FaultSpec(node_id="code", kind="error", times=1)],
    )

    assert node_attempts(engine, run_id, "code")[-1].status == "failed"
    assert node_attempts(engine, run_id, "review")[-1].status == "skipped"
    with Session(engine) as session:
        assert session.get(RunRecord, run_id).status == "failed"


def test_bad_output_fails_review() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine, code_retry_max=0)
    run_id = run_once(
        engine,
        workflow_id,
        [FaultSpec(node_id="code", kind="bad_output", times=1)],
    )

    assert node_attempts(engine, run_id, "code")[-1].status == "success"
    review = node_attempts(engine, run_id, "review")[-1]
    assert review.status == "failed"
    assert "代码为空" in " ".join(review.error["reasons"])


def test_snapshot_is_isolated_from_later_workflow_edits() -> None:
    engine = make_run_engine()
    workflow_id = seed_demo_workflow(engine)
    run_id = run_once(engine, workflow_id)

    with Session(engine) as session:
        workflow = session.get(WorkflowRecord, workflow_id)
        workflow.graph = demo_graph()
        workflow.graph["name"] = "changed"
        session.add(workflow)
        session.commit()

        run = session.get(RunRecord, run_id)
        assert run.status == "success"
        assert run.workflow_snapshot["name"] == "demo"
        assert node_attempts(engine, run_id, "code")[-1].output["code"]
