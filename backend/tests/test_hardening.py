"""Rate-limit address handling, per-account login cap and API docs exposure."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.db import Base
from app.main import create_app
from tests.conftest import PASSWORD, make_settings

LOGIN = "/api/v1/auth/login"


def _client(tmp_path, **overrides):
    app = create_app(make_settings(tmp_path, **overrides))
    Base.metadata.create_all(app.state.engine)
    return app, TestClient(app)


def _bad_login(client, email="victim@example.com", forwarded=None):
    headers = {"X-Forwarded-For": forwarded} if forwarded else {}
    return client.post(LOGIN, json={"email": email, "password": PASSWORD + "x"}, headers=headers)


def test_docs_follow_environment_and_override(tmp_path):
    for env, flag, expect in [("development", None, 200), ("production", None, 404), ("production", True, 200), ("development", False, 404)]:
        extra = {"secret_key": "p" * 40} if env == "production" else {}
        sub = tmp_path / f"{env}-{flag}"
        sub.mkdir()
        app, c = _client(sub, environment=env, docs_enabled=flag, **extra)
        with c:
            assert c.get("/docs").status_code == expect, (env, flag)
            assert c.get("/openapi.json").status_code == expect, (env, flag)
            assert c.get("/health").status_code == 200
        app.state.engine.dispose()


def test_spoofed_forwarded_for_does_not_evade_the_ip_limit(tmp_path):
    app, c = _client(tmp_path, rate_limit_enabled=True, login_rate_limit="3/60", login_account_rate_limit="1000/60",
                     trust_proxy_headers=True, trusted_proxy_hops=1)
    with c:
        # The client rotates the leftmost value; the trusted proxy always appends the real address last.
        codes = [_bad_login(c, forwarded=f"10.9.9.{i}, 203.0.113.7").status_code for i in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]
    app.state.engine.dispose()


def test_forwarded_for_ignored_unless_trusted(tmp_path):
    app, c = _client(tmp_path, rate_limit_enabled=True, login_rate_limit="2/60", login_account_rate_limit="1000/60",
                     trust_proxy_headers=False)
    with c:
        codes = [_bad_login(c, forwarded=f"198.51.100.{i}").status_code for i in range(3)]
    assert codes == [401, 401, 429]
    app.state.engine.dispose()


@pytest.mark.parametrize("hops, chain, expected", [(1, "1.1.1.1, 2.2.2.2", "2.2.2.2"), (2, "1.1.1.1, 2.2.2.2", "1.1.1.1"), (3, "1.1.1.1", "1.1.1.1")])
def test_client_ip_counts_trusted_hops_from_the_right(tmp_path, hops, chain, expected):
    from app.core.ratelimit import client_ip

    app, _ = _client(tmp_path, trust_proxy_headers=True, trusted_proxy_hops=hops)

    class Req:
        def __init__(self):
            self.app = app
            self.headers = {"x-forwarded-for": chain}
            self.client = None

    assert client_ip(Req()) == expected
    app.state.engine.dispose()


def test_guessing_one_account_from_many_addresses_is_capped(tmp_path):
    app, c = _client(tmp_path, rate_limit_enabled=True, login_rate_limit="1000/60", login_account_rate_limit="4/60",
                     trust_proxy_headers=True)
    with c:
        codes = [_bad_login(c, forwarded=f"192.0.2.{i}").status_code for i in range(6)]
        other = _bad_login(c, email="someone-else@example.com", forwarded="192.0.2.99").status_code
    assert codes == [401, 401, 401, 401, 429, 429]
    assert other == 401  # other accounts are unaffected
    app.state.engine.dispose()
