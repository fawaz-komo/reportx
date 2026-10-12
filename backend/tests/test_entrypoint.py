"""`uvicorn app.main:app` must resolve to a real application (regression: it once resolved to None)."""
import importlib

from fastapi import FastAPI


def test_module_level_app_is_an_application(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/ep.db")
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "ev"))
    monkeypatch.setenv("ENVIRONMENT", "test")
    import app.main as main

    main = importlib.reload(main)
    assert isinstance(main.app, FastAPI)
