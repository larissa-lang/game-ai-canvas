RUN_TRANSITIONS = {
    "pending": {"queued"},
    "queued": {"running", "failed"},
    "running": {"success", "failed"},
    "success": set(),
    "failed": {"queued"},
}

NODE_TRANSITIONS = {
    "pending": {"queued"},
    "queued": {"running", "skipped"},
    "running": {"success", "failed"},
    "success": set(),
    "failed": set(),
    "skipped": set(),
}


def assert_transition(
    current: str,
    new: str,
    transitions: dict[str, set[str]],
) -> None:
    if new not in transitions.get(current, set()):
        raise ValueError(f"invalid status transition: {current} -> {new}")
