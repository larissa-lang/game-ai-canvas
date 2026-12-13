import threading

from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.models import FaultKind, FaultSpec, RunRecord


class FaultInjector:
    def __init__(self, engine: Engine, run_id: str):
        self._engine = engine
        self._run_id = run_id
        self._lock = threading.Lock()

    def consume(self, node_id: str) -> FaultKind | None:
        with self._lock, Session(self._engine) as session:
            run = session.get(RunRecord, self._run_id)
            if run is None:
                return None
            faults = [FaultSpec.model_validate(item) for item in run.faults]
            for index, fault in enumerate(faults):
                if fault.node_id == node_id and fault.times > 0:
                    faults[index] = fault.model_copy(
                        update={"times": fault.times - 1}
                    )
                    run.faults = [
                        item.model_dump(by_alias=True) for item in faults
                    ]
                    session.add(run)
                    session.commit()
                    return fault.kind
            return None
