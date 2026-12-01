from alembic import command
from alembic.config import Config
from sqlalchemy import Engine


def test_models_and_migrations_are_in_sync(engine: Engine, alembic_config: Config) -> None:
    # Fails if a model changed without a matching migration (`alembic check`).
    command.check(alembic_config)


def test_migrations_downgrade_and_upgrade_cleanly(engine: Engine, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
