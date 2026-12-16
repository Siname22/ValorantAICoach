"""Riot quota ledger. No automatic provisioning, policy discovery or reset."""

import asyncio
import hashlib
import json
import re
import threading
import time
from collections import Counter
from email.utils import parsedate_to_datetime
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from backend.app.storage.models import RiotQuotaRecord
from backend.providers.base.quota_storage import write_witness

from .exceptions import RiotError, RiotRateLimitError

SECOND = 1_000_000
_BOOT = time.time_ns() - time.monotonic_ns()
_LAST_MONO = time.monotonic_ns()
_CLOCK_LOCK = threading.Lock()
_ROUTES = {
    "status": ("val-status", r"/val/status/v1/platform-data"),
    "history": ("val-match", r"/val/match/v1/matchlists/by-puuid/[^/]+"),
    "detail": ("val-match", r"/val/match/v1/matches/[^/]+"),
    "account": ("account-v1", r"/riot/account/v1/accounts/by-riot-id/[^/]+/[^/]+"),
    "shard": (
        "account-v1",
        r"/riot/account/v1/active-shards/by-game/val/by-puuid/[^/]+",
    ),
}
_SHARDS = {"eu", "na", "ap", "br", "latam", "kr"}
_CLUSTERS = {"europe", "americas", "asia"}


class Closed(RiotError):
    def __init__(self, reason="unavailable"):
        self.reason = reason
        super().__init__("Riot quota cannot be confirmed", 503)


class Exhausted(RiotRateLimitError):
    def __init__(self, reason, wait):
        self.reason = reason
        super().__init__("Riot quota unavailable", 429)
        self.retry_after = wait / SECOND if wait is not None else None


def scopes(route):
    region, _, method = route.partition("/")
    if method not in _ROUTES:
        raise Closed()
    service = _ROUTES[method][0]
    if region not in (_CLUSTERS if service == "account-v1" else _SHARDS):
        raise Closed()
    return ("global", region, f"{region}/{service}", route)


def classify(request):
    url = request.url
    if request.method != "GET" or url.scheme != "https" or url.port or url.userinfo:
        raise Closed()
    if (
        b"?" in url.raw_path
        or url.fragment
        or re.search(r"[%\\?#\x00-\x1f\x7f]", url.path)
    ):
        raise Closed()
    host = url.host
    region, _, suffix = host.partition(".")
    if suffix != "api.riotgames.com":
        raise Closed()
    for method, (_, pattern) in _ROUTES.items():
        if re.fullmatch(pattern, url.path):
            route = f"{region}/{method}"
            scopes(route)
            return route
    raise Closed()


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Window(Strict):
    seconds: int = Field(gt=0, le=2**31 - 1)
    capacity: int = Field(gt=0, le=2**31 - 1)


class Policy(Strict):
    domain: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: int = Field(gt=0)
    valid_until: int = Field(gt=0)
    windows: dict[str, list[Window]]

    @model_validator(mode="after")
    def complete(self):
        required = set()
        for key, windows in self.windows.items():
            if not windows or len({w.seconds for w in windows}) != len(windows):
                raise ValueError("Missing or repeated window")
            if key.partition("/")[2] in _ROUTES:
                required.update(scopes(key))
        if not required or required != self.windows.keys():
            raise ValueError("Incomplete quota scopes")
        return self


class Event(Strict):
    ticket: str = Field(pattern=r"^[a-f0-9]{32}$")
    route: str
    at: int = Field(ge=0)
    uncertain: bool = Field(default=False, exclude_if=lambda value: not value)


def pairs(value):
    result = {}
    if not value or len(value) > 4096:
        raise ValueError
    for part in value.split(","):
        if not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", part.strip()):
            raise ValueError
        n, seconds = map(int, part.split(":"))
        if not 0 < seconds < 2**31 or n >= 2**31 or seconds in result:
            raise ValueError
        result[seconds] = n
    return result


class State(Strict):
    policy: Policy
    generation: str = Field(
        default_factory=lambda: uuid4().hex, pattern=r"^[a-f0-9]{32}$"
    )
    observed: int = Field(default=0, ge=0)
    pending: Event | None = None
    events: list[Event] = Field(default_factory=list)
    deficits: dict[str, dict[str, list[int]]] = Field(
        default_factory=dict, exclude_if=lambda d: not d
    )
    cooldowns: dict[str, int | None] = Field(default_factory=dict)
    # Omit empty fields so pre-upgrade witnesses retain their original digest.
    raised_limits: dict[str, dict[str, int]] = Field(
        default_factory=dict, exclude_if=lambda d: not d
    )

    @model_validator(mode="after")
    def consistent(self):
        windows = self.policy.windows
        for key, limits in self.raised_limits.items():
            allowed = {str(w.seconds): w.capacity for w in windows.get(key, [])}
            if not limits or any(
                k not in allowed or not allowed[k] < n < 2**31
                for k, n in limits.items()
            ):
                raise ValueError("Invalid observed limits")
        for key, entries in self.deficits.items():
            allowed = {str(w.seconds): w.capacity for w in windows.get(key, [])}
            for seconds, levels in entries.items():
                if not levels or len(levels) % 2:
                    raise ValueError("Invalid deficit levels")
                previous, end = allowed.get(seconds, 0) + 1, -1
                for amount, until in zip(levels[::2], levels[1::2], strict=True):
                    if not 0 < amount < previous or until <= end:
                        raise ValueError("Invalid quota deficit")
                    previous, end = amount, until
        for scope, until in self.cooldowns.items():
            if scope not in windows or (until is not None and until < 0):
                raise ValueError("Invalid cooldown")
        tickets = set()
        previous = 0
        for event in self.events:
            if (
                event.route not in windows
                or event.route.partition("/")[2] not in _ROUTES
                or not previous <= event.at <= self.observed
                or event.ticket in tickets
            ):
                raise ValueError("Invalid spend history")
            tickets.add(event.ticket)
            previous = event.at
        if self.pending and (
            self.pending.uncertain
            or self.pending.route not in windows
            or self.pending.route.partition("/")[2] not in _ROUTES
            or self.pending.at != self.observed
            or self.pending.ticket in tickets
        ):
            raise ValueError("Invalid pending attempt")
        return self

    def digest(self):
        data = json.dumps(self.model_dump(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(data.encode()).hexdigest().encode("ascii")

    def reserve(self, route, now):
        if self.pending is not None:
            raise Closed("pending")
        if now < self.observed or now >= self.policy.valid_until:
            raise Closed("clock_or_policy")
        keys = scopes(route)
        windows = self.policy.windows
        if route not in windows:
            raise Closed("unknown")
        horizon = max(w.seconds for group in windows.values() for w in group) * SECOND
        active = [e for e in self.events if e.at > now - horizon]
        wait = 0
        for key in keys:
            until = self.cooldowns.get(key, 0)
            if until is None:
                raise Exhausted("cooldown", None)
            if until > now:
                raise Exhausted("cooldown", until - now)
            times = [e.at for e in active if key in scopes(e.route)]
            for window in windows[key]:
                levels = self.deficits.get(key, {}).get(str(window.seconds), [])
                # Each lower bound expires independently. Either local spend
                # or that bound can expire first, releasing a slot.
                span = window.seconds * SECOND
                for amount, end in zip(levels[::2], levels[1::2], strict=True):
                    needed = window.capacity - amount
                    if end > now and len(times) >= needed:
                        release = min(end, times[-needed] + span) if needed else end
                        wait = max(wait, release - now)
                if len(times) >= window.capacity:
                    wait = max(wait, times[-window.capacity] + span - now)
        if wait:
            raise Exhausted("exhausted", wait)
        self.events = active
        self.pending = Event(route=route, ticket=uuid4().hex, at=now)
        self.observed = now
        return self.pending.ticket

    def _retire_unsent(self, ticket, now):
        if not self.pending or self.pending.ticket != ticket or now < self.observed:
            raise Closed()
        self.pending = None
        self.observed = now

    def _block(self, key, until):
        current = self.cooldowns.get(key, 0)
        self.cooldowns[key] = (
            None if current is None or until is None else max(current, until)
        )

    def reconcile_uncertain(self, ticket, generation, now):
        """Offline only, after fencing senders and verifying provider restrictions."""
        event = self.pending
        if (
            not event
            or event.ticket != ticket
            or self.generation != generation
            # Twice the transport deadline. This is an additional guard,
            # never a substitute for quiescing workers before maintenance.
            or now < event.at + 60 * SECOND
            or not self.observed <= now < self.policy.valid_until
        ):
            raise Closed("reconciliation")
        # Never backdate a possible send or issue a refund. Keep all existing
        # debits, deficits and restrictions, including indefinite cooldowns.
        event.at = now
        event.uncertain = True
        self.events.append(event)
        self.pending = None
        self.observed = now
        horizon = max(
            w.seconds for group in self.policy.windows.values() for w in group
        )
        self._block("global", now + horizon * SECOND)

    def _headers(self, status, headers, route, now):
        _, app, service, method = scopes(route)
        kind = headers.get("x-rate-limit-type", "").strip().lower()
        if status == 429 or (status == 503 and "retry-after" in headers):
            key = {"application": app, "method": method, "service": service}.get(
                kind, "global"
            )
            if status == 503:
                key = "global"
            raw = headers.get("retry-after", "").strip()
            try:
                if len(headers.get_list("retry-after")) != 1:
                    raise ValueError
                if re.fullmatch(r"[0-9]{1,10}", raw):
                    delay = int(raw) * SECOND
                else:
                    if not re.fullmatch(
                        r"[A-Z][a-z]{2}, [0-9]{2} [A-Z][a-z]{2} [0-9]{4} [0-9:]{8} GMT",
                        raw,
                    ):
                        raise ValueError
                    delay = int(parsedate_to_datetime(raw).timestamp()) * SECOND - now
                if not 0 <= delay < 2**31 * SECOND:
                    raise ValueError
            except (ValueError, TypeError, OverflowError, OSError):
                self._block(key, None)
            else:
                self._block(key, now + max(SECOND, delay))
        for label, key in (("app", app), ("method", method)):
            name = f"x-{label}-rate-limit"
            if name not in headers and name + "-count" not in headers:
                continue
            try:
                if any(len(headers.get_list(k)) != 1 for k in (name, name + "-count")):
                    raise ValueError
                limits = pairs(headers.get(name))
                counts = pairs(headers.get(name + "-count"))
                expected = {w.seconds: w.capacity for w in self.policy.windows[key]}
                if (
                    limits.keys() != expected.keys()
                    or counts.keys() != limits.keys()
                    or any(limits[k] < expected[k] for k in expected)
                ):
                    raise ValueError
                # Pause on a changed advertisement, not on every response.
                # The local policy alone sets capacity, even after the pause.
                raised = {str(k): n for k, n in limits.items() if n > expected[k]}
                if raised and raised != self.raised_limits.get(key):
                    self._block(key, now + SECOND)
                    self.raised_limits[key] = raised
                elif not raised:
                    self.raised_limits.pop(key, None)
                for seconds, n in counts.items():
                    known = sum(
                        key in scopes(e.route) and e.at > now - seconds * SECOND
                        for e in self.events
                    )
                    if n >= expected[seconds]:
                        self._block(key, now + seconds * SECOND)
                    elif n > known:
                        entries = self.deficits.setdefault(key, {})
                        # Keep the upper envelope of external spend. A later
                        # equal observation can represent different requests.
                        levels = entries.get(str(seconds), [])
                        deficit = n - known
                        expiry = now + seconds * SECOND
                        retained = []
                        for amount, end in zip(levels[::2], levels[1::2], strict=True):
                            if end > now and amount > deficit:
                                retained.extend((amount, end))
                        if not retained or retained[-1] < expiry:
                            retained.extend((deficit, expiry))
                        entries[str(seconds)] = retained
            except ValueError:
                self._block(key, None)

    def finish(self, ticket, status, headers, now):
        event = self.pending
        if (
            not event
            or event.ticket != ticket
            or now < self.observed
            or not 100 <= status <= 599
        ):
            raise Closed()
        event.at = now
        self.events.append(event)
        self._headers(status, headers, event.route, now)
        self.pending = None
        self.observed = now


def database_time(conn, observed):
    global _BOOT, _LAST_MONO
    now = conn.scalar(
        text("SELECT (EXTRACT(EPOCH FROM clock_timestamp())*1e6)::bigint")
    )
    with _CLOCK_LOCK:
        mono = time.monotonic_ns()
        wall = time.time_ns()
        drift = wall - mono - _BOOT
        if (
            now < observed
            or abs(now - (_BOOT + mono) // 1000) > SECOND
            or abs(now - wall // 1000) > SECOND
        ):
            raise Closed("clock")
        # Follow gradual slewing only (500 ppm), never absorb a step by
        # repeatedly sampling it. Do not adjust the database time itself.
        if mono > _LAST_MONO:
            if abs(drift) <= (mono - _LAST_MONO) // 2000:
                _BOOT += drift
            _LAST_MONO = mono
    return now


class RiotQuota:
    def __init__(self, engine, witness: Path, policy: Policy):
        if (
            engine.dialect.name != "postgresql"
            or not witness.is_absolute()
            or not isinstance(policy, Policy)
        ):
            raise Closed()
        self.engine = engine
        self.policy = Policy.model_validate(policy.model_dump())
        self.witness = witness
        self.metrics = Counter()
        self.queue = asyncio.Lock()

    def _change(self, operation, *args):
        table = RiotQuotaRecord.__table__
        target = table.c.domain == self.policy.domain
        with self.engine.begin() as conn:
            conn.execute(text("SET LOCAL synchronous_commit = on"))
            conn.execute(text("SET LOCAL lock_timeout = '500ms'"))
            conn.execute(text("SET LOCAL statement_timeout = '2s'"))
            raw = conn.execute(
                select(table.c.state).where(target).with_for_update()
            ).scalar_one()
            state = State.model_validate(raw)
            if state.policy != self.policy:
                raise Closed("policy")
            with self.witness.open("r+b", buffering=0) as file:
                if file.read(65) != state.digest():
                    raise Closed("continuity")
                now = database_time(conn, state.observed)
                result = operation(state, *args, now)
                state.generation = uuid4().hex
                changed = conn.execute(
                    update(table).where(target).values(state=state.model_dump())
                )
                if changed.rowcount != 1:
                    raise Closed()
                write_witness(file, state.digest())
        return result

    async def _run(self, operation, *args):
        start = time.perf_counter_ns()
        try:
            result = await asyncio.to_thread(self._change, operation, *args)
            self.metrics["accepted" if operation is State.reserve else "finished"] += 1
            return result
        except (Closed, Exhausted) as exc:
            self.metrics["rejected" if operation is State.reserve else "uncertain"] += 1
            self.metrics[exc.reason] += 1
            raise
        except asyncio.CancelledError:
            self.metrics["uncertain"] += 1
            raise
        except Exception as exc:
            self.metrics["rejected" if operation is State.reserve else "uncertain"] += 1
            code = (
                getattr(exc.orig, "sqlstate", None)
                if isinstance(exc, DBAPIError)
                else None
            )
            self.metrics[
                {
                    "55P03": "lock_timeout",
                    "40P01": "deadlock",
                    "57014": "sql_timeout",
                }.get(code, "persistence")
            ] += 1
            raise Closed() from None
        finally:
            self.metrics[operation.__name__ + "_ns"] += time.perf_counter_ns() - start

    async def reserve(self, route):
        return await self._run(State.reserve, route)

    async def retire_unsent(self, ticket):
        await self._run(State._retire_unsent, ticket)
        self.metrics["retired"] += 1

    async def finish(self, ticket, status, headers):
        await self._run(State.finish, ticket, status, headers)

    async def reconcile_uncertain(self, ticket, generation):
        """Authorized offline maintenance only. Never invoked by request paths."""
        await self._run(State.reconcile_uncertain, ticket, generation)
        self.metrics["reconciled"] += 1
