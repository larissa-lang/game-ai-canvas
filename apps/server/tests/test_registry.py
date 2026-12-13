from app.registry.specs import REGISTRY, PortType, get_spec, list_specs


REQUIRED_TYPES = {
    "task.input",
    "agent.requirement",
    "agent.art",
    "agent.code",
    "agent.review",
}

EXPECTED_CONTRACT = {
    "task.input": {
        "inputs": [],
        "outputs": [("text", "text", False)],
    },
    "agent.requirement": {
        "inputs": [("input", "text", True)],
        "outputs": [("spec", "json", False)],
    },
    "agent.art": {
        "inputs": [("spec", "json", True)],
        "outputs": [
            ("image", "image", False),
            ("asset_manifest", "json", False),
        ],
    },
    "agent.code": {
        "inputs": [
            ("spec", "json", True),
            ("asset_manifest", "json", True),
        ],
        "outputs": [("code", "code", False)],
    },
    "agent.review": {
        "inputs": [
            ("spec", "json", True),
            ("image", "image", False),
            ("code", "code", True),
        ],
        "outputs": [("report", "report", False)],
    },
}


def test_required_node_types_registered() -> None:
    assert REQUIRED_TYPES <= set(REGISTRY)


def test_port_type_enum_is_complete() -> None:
    assert {item.value for item in PortType} == {
        "text",
        "json",
        "image",
        "code",
        "model3d",
        "report",
    }


def test_spec_is_well_formed() -> None:
    for spec in list_specs():
        assert spec.type
        assert spec.title
        assert spec.category in {"task", "agent", "preview"}
        assert isinstance(spec.config_schema, dict)
        assert isinstance(spec.default_config, dict)
        input_names = [p.name for p in spec.inputs]
        output_names = [p.name for p in spec.outputs]
        assert len(input_names) == len(set(input_names))
        assert len(output_names) == len(set(output_names))
        assert set(input_names).isdisjoint(output_names)


def test_exact_node_contract() -> None:
    for node_type, expected in EXPECTED_CONTRACT.items():
        spec = REGISTRY[node_type]
        assert _ports(spec.inputs) == expected["inputs"]
        assert _ports(spec.outputs) == expected["outputs"]


def test_demo_chain_ports_are_connectable() -> None:
    task = REGISTRY["task.input"]
    requirement = REGISTRY["agent.requirement"]
    art = REGISTRY["agent.art"]
    code = REGISTRY["agent.code"]
    review = REGISTRY["agent.review"]

    assert _port(task.outputs, "text").type == _port(requirement.inputs, "input").type
    assert _port(requirement.outputs, "spec").type == _port(art.inputs, "spec").type
    assert _port(art.outputs, "asset_manifest").type == _port(code.inputs, "asset_manifest").type
    assert _port(code.outputs, "code").type == _port(review.inputs, "code").type
    assert _port(requirement.outputs, "spec").type == _port(review.inputs, "spec").type
    assert _port(art.outputs, "image").type == _port(review.inputs, "image").type


def test_port_types_match_spec_contract() -> None:
    requirement = REGISTRY["agent.requirement"]
    art = REGISTRY["agent.art"]
    code = REGISTRY["agent.code"]
    review = REGISTRY["agent.review"]

    assert _port(requirement.outputs, "spec").type == "json"
    assert _port(art.inputs, "spec").type == "json"
    assert _port(art.outputs, "image").type == "image"
    assert _port(art.outputs, "asset_manifest").type == "json"
    assert _port(code.inputs, "spec").type == "json"
    assert _port(code.inputs, "asset_manifest").type == "json"
    assert _port(code.outputs, "code").type == "code"
    assert _port(review.inputs, "spec").type == "json"
    assert _port(review.inputs, "image").type == "image"
    assert _port(review.inputs, "code").type == "code"


def test_get_spec_unknown_returns_none() -> None:
    assert get_spec("agent.nope") is None


def test_list_specs_order_is_stable() -> None:
    assert [spec.type for spec in list_specs()] == [
        "task.input",
        "agent.requirement",
        "agent.art",
        "agent.code",
        "agent.review",
    ]


def _ports(ports) -> list[tuple[str, str, bool]]:
    return [(port.name, port.type.value, port.required) for port in ports]


def _port(ports, name: str):
    return next(port for port in ports if port.name == name)
