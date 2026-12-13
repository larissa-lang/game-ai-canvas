from fastapi import APIRouter

from app.registry.specs import NodeSpec, list_specs

router = APIRouter(prefix="/api", tags=["node-types"])


@router.get("/node-types", response_model=list[NodeSpec])
def node_types() -> list[NodeSpec]:
    return list_specs()
