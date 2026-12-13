import asyncio
from typing import Any

from sqlmodel import Session, func, select

from app.engine.events import RunEventWriter
from app.engine.executors import NodeContext, NodeFailed, get_executor
from app.engine.faults import FaultInjector
from app.engine.graph import downstream_ids, resolve_inputs, topological_order
from app.engine.state import (
    NODE_TRANSITIONS,
    RUN_TRANSITIONS,
    assert_transition,
)
from app.models import NodeRunRecord, RunRecord, WFEdge, WFNode, utcnow


class RunNotFound(Exception):
    pass


class NodeNotFound(Exception):
    pass


class ResumeUpstreamNotSuccess(Exception):
    pass


class RunNotResumable(Exception):
    pass


def latest_node_runs(
    session: Session,
    run_id: str,
) -> dict[str, NodeRunRecord]:
    records = session.exec(
        select(NodeRunRecord).where(NodeRunRecord.run_id == run_id)
    ).all()
    latest: dict[str, NodeRunRecord] = {}
    for record in records:
        current = latest.get(record.node_id)
        if current is None or record.attempt > current.attempt:
            latest[record.node_id] = record
    return latest


class RunExecutor:
    def __init__(self, engine, llm_client, sleep=asyncio.sleep):
        self._engine = engine
        self._llm = llm_client
        self._sleep = sleep

    async def execute(self, run_id: str) -> None:
        try:
            await self._run(run_id, from_node_id=None)
        except Exception:
            self._fail_run(run_id)
            raise

    async def resume(self, run_id: str, from_node_id: str) -> None:
        try:
            await self._run(run_id, from_node_id=from_node_id)
        except Exception:
            self._fail_run(run_id)
            raise

    def _fail_run(self, run_id: str) -> None:
        with Session(self._engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None or run.status in {"success", "failed"}:
                return
        # 与主流程一致：先发 run_finished，再提交状态。
        RunEventWriter(self._engine, run_id).emit(
            "run_finished",
            data={"status": "failed", "durationMs": 0},
        )
        with Session(self._engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None:
                return
            run.status = "failed"
            run.ended_at = utcnow()
            session.add(run)
            session.commit()

    def _load_graph(
        self,
        run: RunRecord,
    ) -> tuple[list[WFNode], list[WFEdge]]:
        snapshot = run.workflow_snapshot
        nodes = [WFNode.model_validate(item) for item in snapshot.get("nodes", [])]
        edges = [WFEdge.model_validate(item) for item in snapshot.get("edges", [])]
        return nodes, edges

    def _latest_node_runs(self, run_id: str) -> dict[str, NodeRunRecord]:
        with Session(self._engine) as session:
            return latest_node_runs(session, run_id)

    def _next_attempt(self, run_id: str, node_id: str) -> int:
        with Session(self._engine) as session:
            current = session.exec(
                select(func.max(NodeRunRecord.attempt)).where(
                    NodeRunRecord.run_id == run_id,
                    NodeRunRecord.node_id == node_id,
                )
            ).one()
        return int(current or 0) + 1

    def _upstream_ids(self, node_id: str, edges: list[WFEdge]) -> set[str]:
        return {edge.source for edge in edges if edge.target == node_id}

    def _append_log(
        self,
        writer: RunEventWriter,
        node_run: NodeRunRecord,
        level: str,
        message: str,
    ) -> None:
        event = writer.emit(
            "node_log",
            node_id=node_run.node_id,
            attempt=node_run.attempt,
            data={"level": level, "message": message},
        )
        entry = {
            "ts": utcnow().isoformat(),
            "level": level,
            "message": message,
            "seq": event.seq,
        }
        # 同步更新本地对象，避免后续 merge 用旧 logs 覆盖已写入的日志。
        node_run.logs = [*node_run.logs, entry]
        self._save_node_run(node_run)

    def _save_node_run(self, node_run: NodeRunRecord) -> None:
        with Session(self._engine) as session:
            # merge 按主键插入或更新；每次尝试都可能在新的 Session 中保存。
            session.merge(node_run)
            session.commit()

    def _validate_outputs(
        self,
        node_type: str,
        output: dict[str, Any],
    ) -> None:
        from app.registry.specs import get_spec

        spec = get_spec(node_type)
        if spec is None:
            raise NodeFailed(f"未知节点类型: {node_type}")
        missing = [port.name for port in spec.outputs if port.name not in output]
        if missing:
            raise NodeFailed(f"节点输出缺少端口: {', '.join(missing)}")

    def _bad_output(
        self,
        node_type: str,
        output: dict[str, Any],
    ) -> dict[str, Any]:
        if node_type == "agent.code":
            return {**output, "code": ""}
        if node_type == "agent.art":
            return {**output, "image": ""}
        return {}

    async def _run(
        self,
        run_id: str,
        from_node_id: str | None,
    ) -> None:
        with Session(self._engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None:
                raise RunNotFound(run_id)
            nodes, edges = self._load_graph(run)
            by_id = {node.id: node for node in nodes}
            if from_node_id is not None and from_node_id not in by_id:
                raise NodeNotFound(from_node_id)
            latest = self._latest_node_runs(run_id)
            affected = (
                {from_node_id} | downstream_ids(from_node_id, edges)
                if from_node_id is not None
                else set(by_id)
            )
            if from_node_id is not None:
                for upstream in self._upstream_ids(from_node_id, edges):
                    record = latest.get(upstream)
                    if record is None or record.status != "success":
                        raise ResumeUpstreamNotSuccess(upstream)
            if run.status == "pending":
                assert_transition("pending", "queued", RUN_TRANSITIONS)
                run.status = "queued"
            if run.status == "failed":
                assert_transition("failed", "queued", RUN_TRANSITIONS)
                run.status = "queued"
            assert_transition(run.status, "running", RUN_TRANSITIONS)
            run.status = "running"
            run.started_at = run.started_at or utcnow()
            run.ended_at = None
            session.add(run)
            session.commit()

        execution_started_at = utcnow()
        writer = RunEventWriter(self._engine, run_id)
        writer.emit(
            "run_started",
            data={
                "status": "running",
                **(
                    {"resumed": True, "fromNodeId": from_node_id}
                    if from_node_id
                    else {}
                ),
            },
        )

        injector = FaultInjector(self._engine, run_id)
        latest = self._latest_node_runs(run_id)
        outputs: dict[str, dict[str, Any]] = {
            node_id: record.output
            for node_id, record in latest.items()
            if record.status == "success"
        }
        failed: set[str] = set()
        skipped: set[str] = set()

        for node_id in topological_order(nodes, edges):
            if node_id not in affected:
                continue
            node = by_id[node_id]
            upstreams = self._upstream_ids(node_id, edges)
            if any(
                upstream in failed or upstream in skipped
                for upstream in upstreams
            ):
                attempt = self._next_attempt(run_id, node_id)
                node_run = NodeRunRecord(
                    run_id=run_id,
                    node_id=node_id,
                    attempt=attempt,
                    status="skipped",
                    input={},
                    output={},
                    logs=[],
                    error={"message": "上游失败或跳过"},
                    started_at=utcnow(),
                    ended_at=utcnow(),
                )
                self._save_node_run(node_run)
                writer.emit(
                    "node_skipped",
                    node_id=node_id,
                    attempt=attempt,
                    data={"reason": "上游失败或跳过"},
                )
                skipped.add(node_id)
                continue

            try:
                inputs = resolve_inputs(node, nodes, edges, outputs)
            except Exception as exc:
                attempt = self._next_attempt(run_id, node_id)
                node_run = NodeRunRecord(
                    run_id=run_id,
                    node_id=node_id,
                    attempt=attempt,
                    status="failed",
                    input={},
                    output={},
                    logs=[],
                    error={"message": str(exc), "reasons": []},
                    started_at=utcnow(),
                    ended_at=utcnow(),
                )
                self._save_node_run(node_run)
                writer.emit(
                    "node_failed",
                    node_id=node_id,
                    attempt=attempt,
                    data={"error": node_run.error, "durationMs": 0},
                )
                failed.add(node_id)
                continue

            result = await self._execute_node(
                run_id,
                node,
                inputs,
                writer,
                injector,
            )
            if result is None:
                failed.add(node_id)
            else:
                outputs[node_id] = result

        latest = self._latest_node_runs(run_id)
        run_status = (
            "failed"
            if any(record.status == "failed" for record in latest.values())
            else "success"
        )
        ended_at = utcnow()
        duration_ms = int(
            (ended_at - execution_started_at).total_seconds() * 1000
        )

        # 先写 run_finished，再提交 run 状态。这样 SSE 不会因状态先结束而漏掉最终事件。
        writer.emit(
            "run_finished",
            data={"status": run_status, "durationMs": duration_ms},
        )
        with Session(self._engine) as session:
            run = session.get(RunRecord, run_id)
            if run is not None:
                run.status = run_status
                run.ended_at = ended_at
                session.add(run)
                session.commit()

    async def _execute_node(
        self,
        run_id: str,
        node: WFNode,
        inputs: dict[str, Any],
        writer: RunEventWriter,
        injector: FaultInjector,
    ) -> dict[str, Any] | None:
        config = node.config or {}
        retry = config.get("retry") or {}
        if not isinstance(retry, dict):
            retry = {}
        max_retries = int(retry.get("max", 0))
        backoff_ms = int(retry.get("backoffMs", 0))
        base_attempt = self._next_attempt(run_id, node.id)

        for offset in range(max_retries + 1):
            attempt = base_attempt + offset
            node_run = NodeRunRecord(
                run_id=run_id,
                node_id=node.id,
                attempt=attempt,
                status="queued",
                input=inputs,
                output={},
                logs=[],
                error=None,
                started_at=None,
                ended_at=None,
            )
            self._save_node_run(node_run)
            writer.emit(
                "node_queued",
                node_id=node.id,
                attempt=attempt,
                data={"status": "queued"},
            )

            node_run.status = "running"
            node_run.started_at = utcnow()
            assert_transition("queued", "running", NODE_TRANSITIONS)
            self._save_node_run(node_run)
            writer.emit(
                "node_started",
                node_id=node.id,
                attempt=attempt,
                data={"status": "running"},
            )

            ctx = NodeContext(
                run_id=run_id,
                node_id=node.id,
                attempt=attempt,
                llm=self._llm,
                log=lambda level, message: self._append_log(
                    writer, node_run, level, message
                ),
            )
            fault = injector.consume(node.id)
            timeout_ms = int(config.get("timeoutMs", 60000))
            try:
                executor = get_executor(node.type)
                if fault == "error":
                    raise NodeFailed("故障注入：error")
                if fault == "timeout":
                    raise TimeoutError("故障注入：timeout")
                output = await asyncio.wait_for(
                    executor(ctx, inputs, config),
                    timeout=timeout_ms / 1000,
                )
                if fault == "bad_output":
                    output = self._bad_output(node.type, output)
                self._validate_outputs(node.type, output)
                node_run.status = "success"
                node_run.output = output
                node_run.tokens = ctx.tokens
                node_run.cost = ctx.cost
                node_run.ended_at = utcnow()
                self._save_node_run(node_run)
                writer.emit(
                    "node_succeeded",
                    node_id=node.id,
                    attempt=attempt,
                    data={
                        "output": output,
                        "tokens": ctx.tokens,
                        "cost": ctx.cost,
                        "durationMs": int(
                            (
                                node_run.ended_at - node_run.started_at
                            ).total_seconds()
                            * 1000
                        ),
                    },
                )
                return output
            except Exception as exc:
                reasons = getattr(exc, "reasons", [])
                message = (
                    f"节点执行超过 {timeout_ms / 1000:g} 秒"
                    if isinstance(exc, TimeoutError)
                    else str(exc)
                )
                error = {"message": message, "reasons": list(reasons)}
                node_run.status = "failed"
                node_run.error = error
                node_run.ended_at = utcnow()
                self._save_node_run(node_run)
                writer.emit(
                    "node_failed",
                    node_id=node.id,
                    attempt=attempt,
                    data={
                        "error": error,
                        "durationMs": int(
                            (
                                node_run.ended_at - node_run.started_at
                            ).total_seconds()
                            * 1000
                        ),
                    },
                )
                if offset < max_retries:
                    self._append_log(
                        writer,
                        node_run,
                        "warn",
                        f"重试 {offset + 1}/{max_retries}",
                    )
                    await self._sleep(backoff_ms / 1000)
                    continue
                return None
        return None
