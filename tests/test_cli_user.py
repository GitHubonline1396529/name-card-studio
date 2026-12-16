"""Tests for the `user` command line subcommands."""

from __future__ import annotations

import time

import pytest

from src import cli
from src.auth.store import AuthStore, LoginFailure


def _seed(store: AuthStore, *rows: tuple[str, str, str]) -> None:
    """Insert one throttle row per `(scope, client, username)` triple."""
    now = time.time()
    store.save_login_failures(
        [
            LoginFailure(
                scope=scope,
                client=client,
                username=username,
                failures=5,
                window_started_at=now,
                locked_until=0.0,
            )
            for scope, client, username in rows
        ]
    )


@pytest.fixture
def fixed_password(monkeypatch) -> None:
    """Make every password prompt return one valid password."""

    def fake_getpass(prompt: str = "") -> str:
        return "password123"

    monkeypatch.setattr("getpass.getpass", fake_getpass)


def test_init_su(isolated_config, fixed_password, capsys) -> None:
    """`init-su` creates the protected account once."""
    assert cli.main(["user", "init-su"]) == 0
    assert "已初始化" in capsys.readouterr().out
    assert AuthStore().has_su()
    assert cli.main(["user", "init-su"]) == 1
    assert "不能重复" in capsys.readouterr().out


def test_create_and_list(isolated_config, fixed_password, capsys) -> None:
    """`create` stores a normal user that must change its password."""
    assert cli.main(["user", "create", "alice"]) == 0
    assert "alice" in capsys.readouterr().out
    user = AuthStore().get_user_by_username("alice")
    assert user.role == "user"
    assert user.must_change_password

    assert cli.main(["user", "list"]) == 0
    listing = capsys.readouterr().out
    assert "alice" in listing
    assert "普通用户" in listing


def test_reset_password(isolated_config, fixed_password, capsys) -> None:
    """`reset-password` replaces the hash and forces a change."""
    assert cli.main(["user", "create", "alice"]) == 0
    assert cli.main(["user", "reset-password", "alice"]) == 0
    assert "已重置" in capsys.readouterr().out
    store = AuthStore()
    updated = store.authenticate("alice", "password123")
    assert updated is not None
    assert updated.must_change_password


def test_password_mismatch(isolated_config, monkeypatch, capsys) -> None:
    """Mismatched confirmation aborts with exit code 2."""
    values = iter(["password123", "password456"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(values))
    assert cli.main(["user", "init-su"]) == 2
    assert "不一致" in capsys.readouterr().out
    assert not AuthStore().has_su()


def test_serve_requires_su(isolated_config, capsys) -> None:
    """`serve` refuses to start before `su` is initialized."""
    assert cli.main(["serve", "--no-open"]) == 2
    assert "init-su" in capsys.readouterr().out


def test_unlock_user_clears_account_and_pairs(
    isolated_config, fixed_password, capsys
) -> None:
    """`user unlock NAME` drops the account row and that name's pairs."""
    assert cli.main(["user", "create", "alice"]) == 0
    capsys.readouterr()
    store = AuthStore()
    _seed(
        store,
        ("account", "", "alice"),
        ("pair", "10.0.0.1", "alice"),
        ("pair", "10.0.0.2", "alice"),
        ("ip", "10.0.0.1", ""),
    )

    assert cli.main(["user", "unlock", "alice"]) == 0

    assert "已解除" in capsys.readouterr().out
    assert store.count_login_failures() == 1
    remaining = store.get_login_failures([("ip", "10.0.0.1", "")])
    assert set(remaining) == {"ip"}


def test_unlock_ip_clears_source_and_pairs(
    isolated_config, fixed_password, capsys
) -> None:
    """`--ip` leaves other accounts untouched."""
    assert cli.main(["user", "create", "alice"]) == 0
    capsys.readouterr()
    store = AuthStore()
    _seed(
        store,
        ("ip", "10.0.0.5", ""),
        ("pair", "10.0.0.5", "alice"),
        ("account", "", "alice"),
    )

    assert cli.main(["user", "unlock", "--ip", "10.0.0.5"]) == 0

    assert "已解除来源" in capsys.readouterr().out
    remaining = store.get_login_failures([("account", "", "alice")])
    assert set(remaining) == {"account"}


def test_unlock_all_clears_every_row(
    isolated_config, fixed_password, capsys
) -> None:
    """`--all` empties the throttle table."""
    assert cli.main(["user", "create", "alice"]) == 0
    capsys.readouterr()
    store = AuthStore()
    _seed(
        store,
        ("account", "", "alice"),
        ("pair", "10.0.0.5", "alice"),
        ("ip", "10.0.0.5", ""),
    )

    assert cli.main(["user", "unlock", "--all"]) == 0

    assert "已清空" in capsys.readouterr().out
    assert store.count_login_failures() == 0


def test_unlock_without_lock_reports_nothing(
    isolated_config, fixed_password, capsys
) -> None:
    """An existing account with no counter still succeeds."""
    assert cli.main(["user", "create", "alice"]) == 0
    capsys.readouterr()

    assert cli.main(["user", "unlock", "alice"]) == 0

    assert "没有需要解除" in capsys.readouterr().out


def test_unlock_unknown_user_fails(isolated_config, capsys) -> None:
    """A missing account is reported with a non-zero exit code."""
    assert cli.main(["user", "unlock", "nobody"]) == 1
    assert "用户不存在" in capsys.readouterr().out


def test_unlock_requires_exactly_one_mode(isolated_config, capsys) -> None:
    """Missing or conflicting selectors print the usage line."""
    assert cli.main(["user", "unlock"]) == 2
    assert "用法" in capsys.readouterr().out
    assert cli.main(["user", "unlock", "alice", "--all"]) == 2
    assert "用法" in capsys.readouterr().out
