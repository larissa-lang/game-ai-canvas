import asyncio
import json
import time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from app.agent.apply import OpError
from app.agent.ops import AgentRequest
from app.agent.planner import AgentPlanFailed, AgentPlanner
from app.eval.matcher import match_expectation, validate_expectation
from app.eval.metrics import CaseResult
from app.llm.base import LLMClient, LLMRequest, LLMResult
from app.models import WorkflowRecord

VALID_CATEGORIES = {
    "add_node",
    "update_config",
    "insert_between",
    "delete",
    "ambiguous",
    "illegal",
}
CATEGORY_EXPECT_KIND = {
    "add_node": "fulfill",
    "update_config": "fulfill",
    "insert_between": "fulfill",
    "delete": "fulfill",
    "ambiguous": "reject",
    "illegal": "reject",
}
CATEGORY_COUNTS = {
    "add_node": 3,
    "update_config": 2,
    "insert_between": 3,
    "delete": 2,
    "ambiguous": 3,
    "illegal": 5,
}


class CountingLLM:
    def __init__(self, inner: LLMClient):
        self.inner = inner
        self.calls = 0
        self.tokens = 0
        self.cost = 0.0

    async def complete(self, request: LLMRequest) -> LLMResult:
        self.calls += 1
        result = await self.inner.complete(request)
        self.tokens += result.tokens
        self.cost += result.cost
        return result


def validate_cases(cases: list[dict]) -> None:
    if len(cases) != 18:
        raise ValueError(f"expected 18 cases, got {len(cases)}")
    ids = []
    for case in cases:
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id:
            raise ValueError("case id must be a non-empty string")
        ids.append(case_id)
    if len(set(ids)) != 18:
        raise ValueError("case ids must be unique")
    for case in cases:
        for key in (
            "id",
            "category",
            "expect_kind",
            "instruction",
            "initial_graph",
            "expect",
        ):
            if key not in case:
                raise ValueError(f"case {case.get('id')} missing {key}")
        if case["category"] not in VALID_CATEGORIES:
            raise ValueError(f"unknown category: {case['category']}")
        if case["expect_kind"] not in {"fulfill", "reject"}:
            raise ValueError(f"unknown expect_kind: {case['expect_kind']}")
        if CATEGORY_EXPECT_KIND[case["category"]] != case["expect_kind"]:
            raise ValueError(
                f"case {case['id']} category/expect_kind mismatch"
            )
        graph = case["initial_graph"]
        if (
            not isinstance(graph, dict)
            or not isinstance(graph.get("nodes"), list)
            or not isinstance(graph.get("edges"), list)
        ):
            raise ValueError(f"case {case['id']} has invalid initial_graph")
        locked = case.get("locked_node_ids", [])
        if not isinstance(locked, list) or not all(
            isinstance(item, str) and item for item in locked
        ):
            raise ValueError(
                f"case {case['id']} locked_node_ids must be non-empty strings"
            )
        expect = case["expect"]
        if not isinstance(expect, dict):
            raise ValueError(f"case {case['id']} expect must be an object")
        if case["expect_kind"] == "fulfill":
            allowed = {
                "must_have_nodes",
                "must_not_have_nodes",
                "must_have_edges",
                "must_not_have_edges",
            }
            unknown = set(expect) - allowed
            if unknown:
                raise ValueError(
                    f"case {case['id']} unknown expect fields: {sorted(unknown)}"
                )
            for key in allowed:
                if key in expect and not isinstance(expect[key], list):
                    raise ValueError(
                        f"case {case['id']} {key} must be a list"
                    )
            validate_expectation(expect)
        else:
            allowed = {"error_codes", "exact_error_codes"}
            unknown = set(expect) - allowed
            if unknown:
                raise ValueError(
                    f"case {case['id']} unknown reject fields: {sorted(unknown)}"
                )
            codes = expect.get("error_codes", [])
            if not isinstance(codes, list) or not all(
                isinstance(code, str) for code in codes
            ):
                raise ValueError(
                    f"case {case['id']} error_codes must be strings"
                )
            if "exact_error_codes" in expect and not isinstance(
                expect["exact_error_codes"], bool
            ):
                raise ValueError(
                    f"case {case['id']} exact_error_codes must be boolean"
                )
    category_counts = {
        category: sum(case["category"] == category for case in cases)
        for category in CATEGORY_COUNTS
    }
    if category_counts != CATEGORY_COUNTS:
        raise ValueError(
            f"unexpected category distribution: {category_counts}"
        )
    fulfill = sum(case["expect_kind"] == "fulfill" for case in cases)
    reject = sum(case["expect_kind"] == "reject" for case in cases)
    if (fulfill, reject) != (10, 8):
        raise ValueError(
            "unexpected expect_kind distribution: "
            f"fulfill={fulfill}, reject={reject}"
        )


def load_cases(path: Path) -> list[dict]:
    cases = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    validate_cases(cases)
    return cases


def _business_error_codes(exc: AgentPlanFailed) -> list[str]:
    return [
        error.code for error in exc.errors if isinstance(error, OpError)
    ]


def _rejection_correct(case: dict, codes: list[str]) -> bool:
    expected = case.get("expect", {}).get("error_codes", [])
    if not codes:
        return False
    if case.get("expect", {}).get("exact_error_codes"):
        return set(codes) == set(expected)
    if expected:
        return bool(set(codes) & set(expected))
    return True


def run_agent_case(case: dict, base_llm: LLMClient) -> CaseResult:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        return _run_agent_case_on_engine(engine, case, base_llm)
    except Exception as exc:
        return CaseResult(
            id=case.get("id", "<unknown>"),
            category=case.get("category", "unknown"),
            expect_kind=case.get("expect_kind", "fulfill"),
            outcome="error",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=False,
            unexpected_success=False,
            attempts=None,
            llm_calls=0,
            tokens=0,
            cost=0.0,
            duration_ms=0,
            error_codes=[],
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
    finally:
        engine.dispose()


def _run_agent_case_on_engine(
    engine,
    case: dict,
    base_llm: LLMClient,
) -> CaseResult:
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(
            WorkflowRecord(
                name=case["id"],
                graph=case["initial_graph"],
            )
        )
        session.commit()
        workflow = session.exec(select(WorkflowRecord)).one()
        workflow_id = workflow.id

    initial_node_ids = {
        item["id"] for item in case["initial_graph"].get("nodes", [])
    }
    llm = CountingLLM(base_llm)
    planner = AgentPlanner(engine, llm)
    request = AgentRequest(
        message=case["instruction"],
        version=1,
        locked_node_ids=case.get("locked_node_ids", []),
    )
    started = time.perf_counter()
    try:
        response = asyncio.run(planner.run(workflow_id, request))
    except AgentPlanFailed as exc:
        duration = int((time.perf_counter() - started) * 1000)
        codes = _business_error_codes(exc)
        correct = (
            case["expect_kind"] == "reject"
            and _rejection_correct(case, codes)
        )
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="rejected",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=correct,
            unexpected_success=False,
            attempts=None,
            llm_calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=codes,
            error_type="AgentPlanFailed",
            error_message=str(exc),
        )
    except Exception as exc:
        duration = int((time.perf_counter() - started) * 1000)
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="error",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=False,
            unexpected_success=False,
            attempts=None,
            llm_calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=[],
            error_type=type(exc).__name__,
            error_message=str(exc),
        )

    duration = int((time.perf_counter() - started) * 1000)
    ops = response.ops or []
    if (
        case["expect_kind"] == "reject"
        and not ops
        and response.message.strip()
    ):
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="rejected",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=True,
            unexpected_success=False,
            attempts=response.attempts,
            llm_calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=[],
            error_type="AgentRefusal",
            error_message=response.message,
            response_message=response.message,
        )
    try:
        fulfilled = (
            match_expectation(
                response.nodes,
                response.edges,
                case["expect"],
                initial_node_ids,
            )
            if case["expect_kind"] == "fulfill"
            else False
        )
    except Exception as exc:
        return CaseResult(
            id=case["id"],
            category=case["category"],
            expect_kind=case["expect_kind"],
            outcome="error",
            valid_ops=False,
            fulfilled=False,
            correct_rejection=False,
            unexpected_success=False,
            attempts=response.attempts,
            llm_calls=llm.calls,
            tokens=llm.tokens,
            cost=llm.cost,
            duration_ms=duration,
            error_codes=[],
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
    return CaseResult(
        id=case["id"],
        category=case["category"],
        expect_kind=case["expect_kind"],
        outcome="success",
        valid_ops=bool(ops),
        fulfilled=fulfilled,
        correct_rejection=False,
        unexpected_success=case["expect_kind"] == "reject",
        attempts=response.attempts,
        llm_calls=llm.calls,
        tokens=llm.tokens,
        cost=llm.cost,
        duration_ms=duration,
        error_codes=[],
        response_message=response.message,
    )
