"""Synthetic policy boundaries. All times here are explicit microseconds."""

import time

import httpx
import pytest
from backend.providers.riot.quota import (
    SECOND,
    Closed,
    Exhausted,
    Policy,
    State,
    classify,
    database_time,
)
from pydantic import ValidationError
from tests.test_riot_quota import policy_data


def multi():
    data = policy_data(20)
    for name in (
        "eu/val-match",
        "eu/history",
        "eu/detail",
        "na",
        "na/val-match",
        "na/history",
    ):
        data["windows"][name] = [{"capacity": 20, "seconds": 60}]
    return data


def complete(state, route="eu/history", at=0, status=200, headers=None):
    ticket = state.reserve(route, at)
    state.finish(ticket, status, httpx.Headers(headers), at)


@pytest.mark.parametrize(
    ("bucket", "allowed"),
    [
        ("global", set()),
        ("eu", {"na/history"}),
        ("eu/val-match", {"na/history", "eu/status"}),
        ("eu/history", {"na/history", "eu/status", "eu/detail"}),
    ],
)
def test_shared_and_independent_windows(bucket, allowed):
    data = multi()
    data["windows"][bucket][0]["capacity"] = 1
    state = State(policy=Policy.model_validate(data))
    complete(state)
    for route in ("eu/history", "eu/detail", "eu/status", "na/history"):
        if route in allowed:
            complete(state, route)
        else:
            before = state.digest()
            with pytest.raises(Exhausted):
                complete(state, route)
            assert state.digest() == before


def test_long_window_survives_short_expiry_and_exact_boundary():
    state = State(policy=Policy.model_validate(policy_data(1)))
    complete(state, "eu/status")
    complete(state, "eu/status", 60 * SECOND)
    with pytest.raises(Exhausted) as exc:
        complete(state, "eu/status", 120 * SECOND)
    assert exc.value.retry_after == 480
    complete(state, "eu/status", 600 * SECOND)
    assert len(state.events) == 2


@pytest.mark.parametrize(
    ("kind", "scope"),
    [
        ("application", "eu"),
        ("method", "eu/history"),
        ("service", "eu/val-match"),
        ("unknown", "global"),
        ("", "global"),
    ],
)
def test_scoped_cooldown_and_expiry(kind, scope):
    state = State(policy=Policy.model_validate(multi()))
    complete(
        state, status=429, headers={"X-Rate-Limit-Type": kind, "Retry-After": "120"}
    )
    assert state.cooldowns == {scope: 120 * SECOND}
    if scope != "global":
        complete(state, "na/history")
    with pytest.raises(Exhausted):
        complete(state, at=120 * SECOND - 1)
    complete(state, at=120 * SECOND)


@pytest.mark.parametrize(
    "value",
    [None, "", "-1", "1.2", "NaN", "Inf", "3e9", "2147483648", "9" * 70, "10, 5"],
)
def test_ambiguous_retry_requires_reconciliation(value):
    state = State(policy=Policy.model_validate(multi()))
    complete(state, status=429, headers={} if value is None else {"Retry-After": value})
    with pytest.raises(Exhausted) as err:
        complete(state, "na/history", at=10000 * SECOND)
    assert err.value.retry_after is None


@pytest.mark.parametrize("name", ["X-App-Rate-Limit", "X-Method-Rate-Limit"])
@pytest.mark.parametrize(
    ("limits", "counts", "blocked"),
    [
        ("2:60,4:600", "1:60,1:600", False),
        ("2:60,4:600", "2:60,2:600", True),
        ("2:60,4:600", "1:60", True),
        ("3:60,4:600", "1:60,1:600", True),
        ("1:60,4:600", "0:60,0:600", True),
        ("-1:60", "1:60", True),
        ("2:60,4:600", "NaN:60", True),
        ("2:60,4:600", "1:60,1:60", True),
        ("2:60,4:600", None, True),
        (None, "1:60", True),
        ("2:60,4:600", "999999999999:60", True),
    ],
)
def test_headers_can_only_restrict(name, limits, counts, blocked):
    state = State(policy=Policy.model_validate(policy_data()))
    h = {name: limits, name + "-Count": counts}
    complete(state, "eu/status", headers={k: v for k, v in h.items() if v is not None})
    if blocked:
        with pytest.raises(Exhausted):
            complete(state, "eu/status")
    else:
        complete(state, "eu/status")
        with pytest.raises(Exhausted):
            complete(state, "eu/status")


@pytest.mark.parametrize(
    "change", ["empty", "no_method", "zero", "duplicate", "extra", "negative"]
)
def test_incomplete_or_invalid_policy(change):
    data = policy_data()
    windows = data["windows"]
    if change == "empty":
        windows.clear()
    elif change == "no_method":
        del windows["eu/status"]
    elif change == "duplicate":
        windows["eu"].append(windows["eu"][0])
    elif change == "extra":
        data["unrecognized"] = 1
    else:
        windows["eu"][0]["capacity"] = 0 if change == "zero" else -1
    with pytest.raises(ValidationError):
        Policy.model_validate(data)


def test_invalid_routes_and_policy_expiry():
    policy = Policy.model_validate(policy_data())
    state = State(policy=policy)
    for route, now in [
        ("eu/status", policy.valid_until),
        ("na/status", 1),
        ("eu/unknown", 1),
    ]:
        with pytest.raises(Closed):
            state.reserve(route, now)
    assert not state.pending


@pytest.mark.parametrize(
    "url",
    [
        "http://eu.api.riotgames.com/val/status/v1/platform-data",
        "https://example.org/val/status/v1/platform-data",
        "https://eu.api.riotgames.com/bad",
        "https://eu.api.riotgames.com/riot/account/v1/accounts/by-riot-id/a/b",
        "https://eu.api.riotgames.com:123/val/status/v1/platform-data",
    ],
)
def test_reject_unauthorized_route(url):
    with pytest.raises(Closed):
        classify(httpx.Request("GET", url))


@pytest.mark.parametrize("delta", [-10, 10])
def test_system_clock_jump(monkeypatch, delta):
    now = time.time_ns()

    class Database:
        def scalar(self, sql):
            return now // 1000

    monkeypatch.setattr(time, "time_ns", lambda: now + delta * 10**9)
    with pytest.raises(Closed):
        database_time(Database(), 0)


def test_database_clock_regression():
    state = State(policy=Policy.model_validate(policy_data()))
    complete(state, "eu/status", 100)
    with pytest.raises(Closed):
        state.reserve("eu/status", 99)


def test_state_cannot_replay_or_reassign_ticket():
    state = State(policy=Policy.model_validate(multi()))
    original = state.reserve("eu/detail", 0)
    with pytest.raises(Closed):
        state.reserve("eu/history", 0)
    with pytest.raises(Closed):
        state.finish("f" * 32, 200, httpx.Headers(), 1)
    state.finish(original, 200, httpx.Headers(), 1)
    with pytest.raises(Closed):
        state.finish(original, 200, httpx.Headers(), 2)
    assert len(state.events) == 1


@pytest.mark.parametrize(
    "corrupt", ["negative", "alien", "order", "duplicate", "unlisted", "future"]
)
def test_corrupt_state_never_opens_windows(corrupt):
    state = State(policy=Policy.model_validate(multi()))
    complete(state, at=1)
    complete(state, at=2)
    raw = state.model_dump()
    if corrupt == "negative":
        raw["cooldowns"]["eu"] = -1
    elif corrupt == "alien":
        raw["cooldowns"]["unassigned"] = 0
    elif corrupt == "order":
        raw["events"].reverse()
    elif corrupt == "duplicate":
        raw["events"][1]["ticket"] = raw["events"][0]["ticket"]
    elif corrupt == "unlisted":
        raw["events"][0]["route"] = "eu/other"
    else:
        raw["events"][1]["at"] = 3
    with pytest.raises(ValidationError):
        State.model_validate(raw)


@pytest.mark.parametrize("scope", ["App", "Method"])
def test_renewed_external_spend_survives_header_loss(scope):
    state = State(policy=Policy.model_validate(policy_data(4)))
    name = f"X-{scope}-Rate-Limit"
    for second, count in [(0, "2:60,2:600"), (50, "3:60,4:600")]:
        complete(
            state,
            "eu/status",
            second * SECOND,
            headers={name: "4:60,8:600", name + "-Count": count},
        )
    state = State.model_validate_json(state.model_dump_json())
    for second in (61, 62):
        complete(state, "eu/status", second * SECOND)
    with pytest.raises(Exhausted):
        state.reserve("eu/status", 63 * SECOND)
    complete(state, "eu/status", 110 * SECOND)
    complete(state, "eu/status", 111 * SECOND)
    with pytest.raises(Exhausted):
        state.reserve("eu/status", 112 * SECOND)
    complete(state, "eu/status", 650 * SECOND)


def test_smaller_delayed_observation_has_independent_expiry():
    state = State(policy=Policy.model_validate(policy_data(6)))
    name = "X-App-Rate-Limit"
    for start, end, counts in [(0, 0, "4:60,4:600"), (45, 50, "4:60,5:600")]:
        ticket = state.reserve("eu/status", start * SECOND)
        headers = httpx.Headers({name: "6:60,12:600", name + "-Count": counts})
        state.finish(ticket, 200, headers, end * SECOND)
    state = State.model_validate_json(state.model_dump_json())
    # A stale lower counter cannot restore capacity.
    complete(
        state,
        "eu/status",
        51 * SECOND,
        headers={name: "6:60,12:600", name + "-Count": "1:60,1:600"},
    )
    with pytest.raises(Exhausted):
        state.reserve("eu/status", 52 * SECOND)
    for second in (61, 62):
        complete(state, "eu/status", second * SECOND)
    with pytest.raises(Exhausted):
        state.reserve("eu/status", 63 * SECOND)
    complete(state, "eu/status", 110 * SECOND)
