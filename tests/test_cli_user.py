"""Tests for the `user` command line subcommands."""

from __future__ import annotations

import pytest

from src import cli
from src.auth.store import AuthStore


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
