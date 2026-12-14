def build_demo_graph() -> dict:
    return {
        "nodes": [
            {
                "id": "task",
                "type": "task.input",
                "position": {"x": 0, "y": 0},
                "config": {"text": "make a game"},
            },
            {
                "id": "req",
                "type": "agent.requirement",
                "position": {"x": 0, "y": 0},
                "config": {},
            },
            {
                "id": "art",
                "type": "agent.art",
                "position": {"x": 0, "y": 0},
                "config": {},
            },
            {
                "id": "code",
                "type": "agent.code",
                "position": {"x": 0, "y": 0},
                "config": {
                    "prompt": "old",
                    "retry": {"max": 0, "backoffMs": 0},
                },
            },
            {
                "id": "review",
                "type": "agent.review",
                "position": {"x": 0, "y": 0},
                "config": {"retry": {"max": 0, "backoffMs": 0}},
            },
        ],
        "edges": [
            {
                "id": "e1",
                "source": "task",
                "sourcePort": "text",
                "target": "req",
                "targetPort": "input",
            },
            {
                "id": "e2",
                "source": "req",
                "sourcePort": "spec",
                "target": "art",
                "targetPort": "spec",
            },
            {
                "id": "e3",
                "source": "req",
                "sourcePort": "spec",
                "target": "code",
                "targetPort": "spec",
            },
            {
                "id": "e4",
                "source": "art",
                "sourcePort": "asset_manifest",
                "target": "code",
                "targetPort": "asset_manifest",
            },
            {
                "id": "e5",
                "source": "code",
                "sourcePort": "code",
                "target": "review",
                "targetPort": "code",
            },
            {
                "id": "e6",
                "source": "req",
                "sourcePort": "spec",
                "target": "review",
                "targetPort": "spec",
            },
            {
                "id": "e7",
                "source": "art",
                "sourcePort": "image",
                "target": "review",
                "targetPort": "image",
            },
        ],
    }
