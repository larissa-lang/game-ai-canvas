import threading
from typing import Any

from sqlalchemy.engine import Engine
from sqlmodel import Session, func, select

from app.models import RunEvent, RunEventRecord, utcnow


class RunEventWriter:
    def __init__(self, engine: Engine, run_id: str):
        self._engine = engine
        self._run_id = run_id
        self._lock = threading.Lock()

    def emit(
        self,
        event_type: str,
        *,
        node_id: str | None = None,
        attempt: int | None = None,
        data: dict[str, Any] | None = None,
    ) -> RunEvent:
        with self._lock, Session(self._engine) as session:
            current = session.exec(
                select(func.max(RunEventRecord.seq)).where(
                    RunEventRecord.run_id == self._run_id
                )
            ).one()
            seq = int(current or 0) + 1
            ts = utcnow()
            record = RunEventRecord(
                run_id=self._run_id,
                seq=seq,
                type=event_type,
                payload={
                    "nodeId": node_id,
                    "attempt": attempt,
                    "ts": ts.isoformat(),
                    "data": data or {},
                },
            )
            session.add(record)
            session.commit()
            return RunEvent(
                run_id=self._run_id,
                node_id=node_id,
                attempt=attempt,
                seq=seq,
                ts=ts,
                type=event_type,
                data=data or {},
            )


def list_events(
    session: Session,
    run_id: str,
    after_seq: int = 0,
) -> list[RunEvent]:
    records = session.exec(
        select(RunEventRecord)
        .where(
            RunEventRecord.run_id == run_id,
            RunEventRecord.seq > after_seq,
        )
        .order_by(RunEventRecord.seq)
    ).all()
    return [
        RunEvent(
            run_id=record.run_id,
            node_id=record.payload.get("nodeId"),
            attempt=record.payload.get("attempt"),
            seq=record.seq,
            ts=record.created_at,
            type=record.type,
            data=record.payload.get("data", {}),
        )
        for record in records
    ]
