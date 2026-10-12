"""The Alembic migration must build the same schema as the ORM models and be reversible."""

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect

import app.models  # noqa: F401
from app.core.db import Base, make_engine

ROOT = Path(__file__).resolve().parents[1]


def alembic_config(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["url"] = url
    return cfg


@pytest.fixture()
def fresh_db(tmp_path):
    import os
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'migrate.db'}"
    engine = make_engine(url)
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    yield url, engine
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    engine.dispose()


def test_upgrade_creates_every_table(fresh_db):
    url, engine = fresh_db
    command.upgrade(alembic_config(url), "head")
    names = set(inspect(engine).get_table_names())
    assert set(Base.metadata.tables) <= names and "alembic_version" in names


def test_migration_matches_models_no_drift(fresh_db):
    url, engine = fresh_db
    command.upgrade(alembic_config(url), "head")
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": False})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], f"models and migrations have drifted: {diff}"


def test_downgrade_then_upgrade(fresh_db):
    url, engine = fresh_db
    cfg = alembic_config(url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    command.upgrade(cfg, "head")
    assert "findings" in inspect(engine).get_table_names()


def test_constraints_are_enforced_by_the_database(fresh_db):
    """Checks that rely on the schema itself (not the API) really exist after migrating."""
    import sqlalchemy as sa
    url, engine = fresh_db
    command.upgrade(alembic_config(url), "head")
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO users (id,email,display_name,password_hash,is_active,token_version,preferences,created_at,updated_at) "
                             "VALUES ('u1','a@b.co','A','x',true,0,'{}',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
        conn.exec_driver_sql("INSERT INTO assessments (id,owner_id,name,scope,objectives,status,notes,is_demo,created_at,updated_at) "
                             "VALUES ('a1','u1','A','','','active','',false,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
    with pytest.raises(sa.exc.IntegrityError):  # invalid enum value
        with engine.begin() as conn:
            conn.exec_driver_sql("INSERT INTO assessments (id,owner_id,name,scope,objectives,status,notes,is_demo,created_at,updated_at) "
                                 "VALUES ('a2','u1','B','','','bogus','',false,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
    with pytest.raises(sa.exc.IntegrityError):  # foreign key
        with engine.begin() as conn:
            conn.exec_driver_sql("INSERT INTO assets (id,assessment_id,name,asset_type,description,status,created_at,updated_at) "
                                 "VALUES ('x','missing','n','host','','in_scope',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
    with pytest.raises(sa.exc.IntegrityError):  # self-loop edge
        with engine.begin() as conn:
            conn.exec_driver_sql("INSERT INTO graph_edges (id,assessment_id,source_type,source_id,target_type,target_id,relation_type,confidence,description,created_at,updated_at) "
                                 "VALUES ('e','a1','finding','f','finding','f','related_to','confirmed','',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
