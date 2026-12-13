import json

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.factory import create_app


def main() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    app = create_app(engine)
    print(json.dumps(app.openapi(), ensure_ascii=False))


if __name__ == "__main__":
    main()
