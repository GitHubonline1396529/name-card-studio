"""Tests for the SQLite-backed three-scope login limiter."""

from __future__ import annotations

from dataclasses import replace

from src.auth.store import AuthStore
from src.config import AuthConfig
from src.web.security import LoginLimiter


def _limiter(store: AuthStore, **overrides) -> LoginLimiter:
    """Return a limiter with the given threshold overrides."""
    return LoginLimiter(replace(AuthConfig(), **overrides), store)


def test_pair_scope_locks_address_and_name(isolated_config) -> None:
    """Two failures lock one address-name pair but leave others alone."""
    store = AuthStore()
    limiter = _limiter(store, login_pair_limit=2)

    limiter.record_failure("10.0.0.1", "alice")
    assert limiter.retry_after("10.0.0.1", "alice") == 0

    limiter.record_failure("10.0.0.1", "alice")
    assert limiter.retry_after("10.0.0.1", "alice") > 0
    assert limiter.retry_after("10.0.0.2", "alice") == 0
    assert limiter.retry_after("10.0.0.1", "bob") == 0


def test_account_scope_locks_across_addresses(isolated_config) -> None:
    """Failures for one name aggregate over every source address."""
    store = AuthStore()
    limiter = _limiter(
        store,
        login_pair_limit=100,
        login_account_limit=2,
        login_account_lock_seconds=900,
    )

    limiter.record_failure("10.0.0.1", "alice")
    limiter.record_failure("10.0.0.2", "Alice")

    assert limiter.retry_after("10.0.0.9", "alice") > 0
    assert limiter.retry_after("10.0.0.9", "bob") == 0


def test_ip_scope_locks_across_names(isolated_config) -> None:
    """One source address is locked after failures spread over names."""
    store = AuthStore()
    limiter = _limiter(
        store,
        login_pair_limit=100,
        login_account_limit=100,
        login_ip_limit=2,
    )

    limiter.record_failure("10.0.0.1", "alice")
    limiter.record_failure("10.0.0.1", "bob")

    assert limiter.retry_after("10.0.0.1", "carol") > 0
    assert limiter.retry_after("10.0.0.2", "carol") == 0


def test_source_only_failures_skip_account_keys(isolated_config) -> None:
    """Overlong names only touch the source scope."""
    store = AuthStore()
    limiter = _limiter(store, login_ip_limit=2)

    limiter.record_source_failure("10.0.0.1")
    assert limiter.retry_after("10.0.0.1") == 0
    limiter.record_source_failure("10.0.0.1")

    assert limiter.retry_after("10.0.0.1") > 0
    assert store.count_login_failures() == 1


def test_success_resets_every_scope(isolated_config) -> None:
    """A successful sign-in clears pair, account and source counters."""
    store = AuthStore()
    limiter = _limiter(store, login_pair_limit=5)

    limiter.record_failure("10.0.0.1", "alice")
    assert store.count_login_failures() == 3

    limiter.reset("10.0.0.1", "alice")

    assert store.count_login_failures() == 0
    assert limiter.retry_after("10.0.0.1", "alice") == 0


def test_state_survives_a_new_limiter(isolated_config) -> None:
    """Counters are persisted, so a restarted process still sees them."""
    limiter = _limiter(AuthStore(), login_pair_limit=2)
    limiter.record_failure("10.0.0.1", "alice")
    limiter.record_failure("10.0.0.1", "alice")

    restarted = _limiter(AuthStore(), login_pair_limit=2)

    assert restarted.retry_after("10.0.0.1", "alice") > 0


def test_expired_lock_starts_a_fresh_window(
    isolated_config, monkeypatch
) -> None:
    """Once the lock ends, the old failures do not count again."""
    clock = {"now": 1000.0}
    monkeypatch.setattr("src.web.security.time.time", lambda: clock["now"])
    limiter = _limiter(
        AuthStore(),
        login_pair_limit=2,
        login_pair_window_seconds=300,
        login_pair_lock_seconds=60,
    )
    limiter.record_failure("10.0.0.1", "alice")
    limiter.record_failure("10.0.0.1", "alice")
    assert limiter.retry_after("10.0.0.1", "alice") > 0

    clock["now"] += 61

    assert limiter.retry_after("10.0.0.1", "alice") == 0
    limiter.record_failure("10.0.0.1", "alice")
    assert limiter.retry_after("10.0.0.1", "alice") == 0


def test_new_window_drops_old_failures(isolated_config, monkeypatch) -> None:
    """Failures older than the window are not counted."""
    clock = {"now": 2000.0}
    monkeypatch.setattr("src.web.security.time.time", lambda: clock["now"])
    limiter = _limiter(
        AuthStore(),
        login_pair_limit=3,
        login_pair_window_seconds=10,
        login_pair_lock_seconds=5,
    )
    limiter.record_failure("10.0.0.1", "alice")
    limiter.record_failure("10.0.0.1", "alice")

    clock["now"] += 11
    limiter.record_failure("10.0.0.1", "alice")

    assert limiter.retry_after("10.0.0.1", "alice") == 0
