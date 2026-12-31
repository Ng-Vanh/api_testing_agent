"""Gate 2: run an obligation on a controlled environment and report what was observed.

A trial never says PASS or FAIL. `conflict` means the proposal and the API disagree; either
side may be wrong, and only a reviewer decides which.
"""

import json
import secrets
import time
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.engine.execution.http_executor import execute, public_trace
from app.engine.preflight import check as preflight
from app.generation.core import security_schemes
from app.obligations.evaluate import (
    MISSING,
    CheckResult,
    Observation,
    evaluate,
    lookup,
    overall,
    sensitive,
)
from app.obligations.model import value_references, value_source
from app.obligations.mutate import Sensitivity, sensitivity
from app.runtime.request import concrete_request

READ_METHODS = {"GET", "HEAD", "OPTIONS"}


class TrialRun(BaseModel):
    """One repetition. Traces are already redacted."""

    model_config = ConfigDict(extra="forbid")
    outcome: Literal["consistent", "conflict", "not_triggered", "inconclusive", "not_run"]
    reason: str = ""
    checks: list[CheckResult] = Field(default_factory=list)
    traces: list[dict[str, Any]] = Field(default_factory=list)


class TrialResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    obligation_id: str
    digest: str
    outcome: Literal["consistent", "conflict", "not_triggered", "inconclusive", "not_run"]
    reason: str = ""
    # unverified: ran once, so a lucky or order-dependent result cannot be ruled out.
    repeat: Literal["verified", "unverified", "unstable"] = "unverified"
    # Steps answered with 5xx. Reported even when the spec documents a 500.
    server_errors: list[str] = Field(default_factory=list)
    delivery_unknown: list[str] = Field(default_factory=list)
    # Gate 3. Measured on the first consistent run; None when nothing agreed.
    sensitivity: Sensitivity | None = None
    runs: list[TrialRun] = Field(default_factory=list)


class Stop(Exception):
    """This repetition cannot continue."""


def generate(kind):
    """Fresh per run, held in memory only."""
    token = secrets.token_hex(4)
    return {
        "unique": lambda: "t" + token,
        "email": lambda: f"t{token}@example.test",
        "password": lambda: secrets.token_urlsafe(12) + "-Aa1",
        "object_id": lambda: secrets.token_hex(12),
        "integer_id": lambda: 2_000_000_000 + secrets.randbelow(100_000_000),
        "uuid": lambda: str(uuid4()),
    }[kind]()


def scrub(value, hidden):
    if isinstance(value, str):
        for secret in hidden:
            value = value.replace(secret, "[REDACTED]")
        return value
    if isinstance(value, dict):
        return {key: scrub(item, hidden) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub(item, hidden) for item in value]
    return value


def scrubbed(run, hidden):
    """Remove echoed secrets from free text only, never from identifiers or outcomes."""
    run.reason = scrub(run.reason, hidden)
    for item in run.checks:
        item.reason, item.expected, item.actual = (
            scrub(text, hidden) for text in (item.reason, item.expected, item.actual)
        )
    for trace in run.traces:
        trace["request"] = scrub(trace["request"], hidden)
        trace["response"] = scrub(trace["response"], hidden)
    return run


def observe(trace, request):
    response = trace.response
    has_json, document = False, None
    if response.get("body_complete", True):
        try:
            document, has_json = json.loads(response["body"]), True
        except (ValueError, RecursionError):
            pass
    return Observation(
        status=response["status"], request=request, has_json=has_json, json_body=document
    )


class TrialSession:
    """Trials that share one environment, one preflight and one request/time budget.

    `reset` restores the seeded state and is called before every repetition. Without it each
    obligation runs once, and records the obligation did not create are never deleted.
    """

    def __init__(self, endpoints, profile, *, reset=None, authorization="", repeats=2):
        self.endpoints = {e.operation_id: e for e in endpoints}
        self.profile = profile
        self.reset = reset
        self.authorization = authorization
        self.repeats = repeats if reset else 1
        self.requests_sent = 0
        self.started = time.monotonic()
        self.preflight = None
        self.run_id = uuid4().hex

    def remaining(self):
        return self.profile.time_budget_seconds - (time.monotonic() - self.started)

    def _ready(self):
        if self.preflight is None:
            self.requests_sent += 1
            self.preflight = preflight(self.profile, authorization=self.authorization or None)
        return "; ".join(self.preflight.issues)

    def _created_here(self, obligation, step, value):
        """Whether a path value names something this obligation made up or created itself."""
        source = value_source(value)
        if not source or source[0] in ("fixture", "literal"):
            return False
        if source[0] == "generate":
            return True
        origin = next(s for s in obligation.steps if s.id == source[1][0])
        if source[0] == "from":
            return self.endpoints[origin.operation_id].method == "POST"
        template = lookup(origin.request, source[1][1])
        return template is not MISSING and self._created_here(obligation, origin, template)

    def _refusal(self, obligation):
        """Reasons not to start, all decided before anything is sent."""
        for step in obligation.steps:
            endpoint = self.endpoints.get(step.operation_id)
            if endpoint is None:
                return f"Spec không có operation {step.operation_id}"
            if endpoint.method not in READ_METHODS and not self.profile.allow_writes:
                return "Môi trường không cho phép ghi"
            if endpoint.method == "DELETE" and not self.reset:
                values = step.request.get("path", {}).values()
                if not all(self._created_here(obligation, step, value) for value in values):
                    return (
                        "Môi trường không đặt lại được; không xóa dữ liệu mà nghĩa vụ không tự tạo"
                    )
            for kind, argument in value_references(step.request):
                if kind == "fixture" and argument not in self.profile.fixtures:
                    return f"Thiếu fixture {argument}"
        return self._ready()

    def _exhausted(self, obligation):
        if self.requests_sent + len(obligation.steps) > self.profile.request_budget:
            return "Hết ngân sách request"
        if self.remaining() <= 0:
            return "Hết ngân sách thời gian"
        return ""

    def _fill(self, value, observations, hidden, name=""):
        source = value_source(value)
        if source is None:
            if isinstance(value, dict):
                return {k: self._fill(v, observations, hidden, k) for k, v in value.items()}
            if isinstance(value, list):
                return [self._fill(v, observations, hidden, name) for v in value]
            return value
        kind, argument = source
        if kind == "literal":
            return argument
        if kind == "generate":
            made = generate(argument)
            if argument == "password":
                hidden.add(made)
            return made
        if kind == "fixture":
            found = self.profile.fixtures[argument]
            if sensitive("/" + argument.replace(".", "/"), "/" + name) and isinstance(found, str):
                hidden.add(found)
            return found
        step, pointer = argument
        observation = observations[step]
        if kind == "from" and not observation.has_json:
            raise Stop(f"Response của bước {step} không phải JSON")
        document = observation.json_body if kind == "from" else observation.request
        found = lookup(document, pointer)
        if found is MISSING:
            raise Stop(f"Bước {step} không trả {pointer or '/'}")
        return found

    def _once(self, obligation, result):
        """Send the steps in order. Nothing is ever resent."""
        observations, traces, hidden, reason = {}, [], set(), ""
        graded = {check.step for check in obligation.checks if check.kind == "status"}
        try:
            for step in obligation.steps:
                endpoint = self.endpoints[step.operation_id]
                try:
                    request = self._fill(step.request, observations, hidden)
                    concrete = concrete_request(
                        method=endpoint.method,
                        path=endpoint.path,
                        request=request,
                        base_url=self.profile.base_url,
                        security=endpoint.security,
                        security_schemes=security_schemes(endpoint),
                        authorization=self.authorization,
                    )
                except ValueError as exc:
                    raise Stop(f"Không dựng được request cho bước {step.id}: {exc}") from exc
                remaining = self.remaining()
                if remaining <= 0:
                    raise Stop("Hết ngân sách thời gian")
                timeout = min(remaining, self.profile.timeout_seconds)
                self.requests_sent += 1
                trace = execute(
                    concrete,
                    self.profile.model_copy(update={"timeout_seconds": timeout}),
                    run_id=self.run_id,
                    case_id=obligation.id,
                    step_id=step.id,
                )
                traces.append(public_trace(trace))
                if trace.response is None:
                    if trace.delivery == "delivery_unknown":
                        result.delivery_unknown.append(step.id)
                        raise Stop(f"Bước {step.id}: không rõ request đã tới server chưa")
                    raise Stop(f"Bước {step.id}: không gửi được request ({trace.error})")
                observations[step.id] = observe(trace, request)
                status = observations[step.id].status
                if status >= 500 and step.id not in result.server_errors:
                    result.server_errors.append(step.id)
                if step.role == "setup" and status >= 300 and step.id not in graded:
                    raise Stop(f"Bước chuẩn bị {step.id} trả HTTP {status}")
        except Stop as stop:
            reason = str(stop)
        checks = evaluate(obligation, observations, self.profile.fixtures)
        outcome = overall(checks)
        if reason and outcome != "conflict":
            # A violation seen before the stop is real; anything else was not fully exercised.
            outcome = "not_run"
        if outcome == "consistent" and result.sensitivity is None:
            result.sensitivity = sensitivity(obligation, observations, self.profile.fixtures)
        run = TrialRun(outcome=outcome, reason=reason, checks=checks, traces=traces)
        hidden = sorted((s for s in hidden if len(s) >= 4), key=len, reverse=True)
        return scrubbed(run, hidden)

    def run(self, obligation):
        result = TrialResult(
            obligation_id=obligation.id, digest=obligation.digest(), outcome="not_run"
        )
        if reason := self._refusal(obligation):
            result.reason = reason
            return result
        for _ in range(self.repeats):
            stopped = self._exhausted(obligation)
            if not stopped and self.reset:
                try:
                    self.reset()
                except Exception as exc:  # The adapter is external; its message may hold secrets.
                    stopped = f"Không đặt lại được môi trường ({type(exc).__name__})"
            if stopped:
                result.reason = stopped
                break
            result.runs.append(self._once(obligation, result))
            if result.delivery_unknown or result.runs[-1].outcome == "not_run":
                break
        return conclude(result)


def conclude(result):
    if not result.runs:
        return result
    first = result.runs[0]
    result.outcome = first.outcome
    result.reason = first.reason or result.reason
    if not result.reason and result.outcome in ("inconclusive", "not_triggered"):
        result.reason = next(c.reason for c in first.checks if c.outcome == result.outcome)
    if len(result.runs) > 1:
        if result.runs[-1].traces and result.runs[-1].traces[-1]["response"] is None:
            # The second run was cut off by the transport: it neither confirms nor contradicts.
            result.reason = result.runs[-1].reason
            return result
        observed = [
            (run.outcome, [(c.index, c.outcome) for c in run.checks]) for run in result.runs
        ]
        if all(item == observed[0] for item in observed):
            result.repeat = "verified"
        else:
            result.repeat = "unstable"
            result.outcome = "inconclusive"
            result.reason = "Hai lần chạy cho kết quả khác nhau"
    return result
