from app.integrations.db import get_engine
from app.models import Base


def run_migrations() -> None:
    Base.metadata.create_all(bind=get_engine())


if __name__ == "__main__":
    run_migrations()
