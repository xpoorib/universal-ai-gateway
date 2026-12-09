import os
import subprocess
from pathlib import Path
from sqlalchemy import create_engine, inspect


def test_migration_upgrade_downgrade_and_reupgrade(tmp_path):
    url = "sqlite:///" + str(tmp_path / "migration.db")
    env = {**os.environ, "DATABASE_URL": url}
    alembic = str(Path(__file__).resolve().parents[1] / ".venv/bin/alembic")

    def migrate(target):
        subprocess.run(
            [alembic, "upgrade" if target == "head" else "downgrade", target],
            env=env,
            check=True,
            capture_output=True,
        )

    migrate("head")
    subprocess.run([alembic, "check"], env=env, check=True, capture_output=True)
    engine = create_engine(url)
    assert {
        "users",
        "organizations",
        "providers",
        "api_keys",
        "api_requests",
        "audit_logs",
    } <= set(inspect(engine).get_table_names())
    assert inspect(engine).get_foreign_keys("api_keys")
    migrate("base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    migrate("head")
    assert "providers" in inspect(engine).get_table_names()
    engine.dispose()
