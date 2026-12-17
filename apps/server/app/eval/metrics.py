from dataclasses import dataclass


@dataclass
class CaseResult:
    id: str
    category: str
    expect_kind: str
    outcome: str
    valid_ops: bool
    fulfilled: bool
    correct_rejection: bool
    unexpected_success: bool
    attempts: int | None
    llm_calls: int
    tokens: int
    cost: float
    duration_ms: int
    error_codes: list[str]
    error_type: str | None = None
    error_message: str | None = None
    response_message: str | None = None


@dataclass
class AgentMetrics:
    total_cases: int
    legal_cases: int
    reject_cases: int
    operation_legality: float
    first_pass: float
    goal_completion: float
    instruction_handling: float
    correct_rejection: float
    unexpected_successes: int
    avg_repairs: float
    avg_llm_calls: float
    avg_duration_ms: float
    avg_tokens: float


def _ratio(numerator: int | float, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def compute_agent_metrics(results: list[CaseResult]) -> AgentMetrics:
    legal = [item for item in results if item.expect_kind == "fulfill"]
    reject = [item for item in results if item.expect_kind == "reject"]
    fulfilled = sum(item.fulfilled for item in legal)
    correct = sum(item.correct_rejection for item in reject)
    successful_legal = [
        item for item in legal if item.valid_ops and item.attempts is not None
    ]
    return AgentMetrics(
        total_cases=len(results),
        legal_cases=len(legal),
        reject_cases=len(reject),
        operation_legality=_ratio(
            sum(item.valid_ops for item in legal), len(legal)
        ),
        first_pass=_ratio(
            sum(
                item.valid_ops and item.attempts == 1
                for item in legal
            ),
            len(legal),
        ),
        goal_completion=_ratio(fulfilled, len(legal)),
        instruction_handling=_ratio(
            fulfilled + correct, len(legal) + len(reject)
        ),
        correct_rejection=_ratio(correct, len(reject)),
        unexpected_successes=sum(
            item.unexpected_success for item in reject
        ),
        avg_repairs=_ratio(
            sum(
                max((item.attempts or 1) - 1, 0)
                for item in successful_legal
            ),
            len(successful_legal),
        ),
        avg_llm_calls=_ratio(
            sum(item.llm_calls for item in results), len(results)
        ),
        avg_duration_ms=_ratio(
            sum(item.duration_ms for item in results), len(results)
        ),
        avg_tokens=_ratio(
            sum(item.tokens for item in results), len(results)
        ),
    )
