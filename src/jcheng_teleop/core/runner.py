"""Deterministic tick runner for M1/M3.

The optional `observer` receives every tick result and the sample consumed by
that tick. It is an observation hook (capture recorder, tracing): an exception
is counted and swallowed, and a `False` return requests a system stop so a
recorder fault cannot leave the session running. The default path has no
observer and is byte-identical to M1.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from .clock import ManualClock
from .model import InputSample, TickResult
from .session import TeleopSession
from ..adapters.input.base import InputSource

Observer = Callable[[TickResult, "InputSample | None", int], "bool | None"]


@dataclass
class TeleopRunner:
    session: TeleopSession
    source: InputSource
    clock: ManualClock
    tick_ns: int = 20_000_000
    stop_file: str | Path | None = None
    results: list[TickResult] = field(default_factory=list)
    on_tick: Callable[[TickResult], None] | None = None
    observer: Observer | None = None
    observer_required: bool = False
    observer_errors: int = 0

    def _observe(self, result: TickResult, sample: InputSample | None, now: int) -> bool:
        """Return False when the observer asks for a stop."""
        if self.observer is None:
            return True
        try:
            return self.observer(result, sample, now) is not False
        except Exception:
            self.observer_errors += 1
            # A safety-critical recorder must fault the session; a non-critical
            # observer (telemetry/tracing) is counted and ignored.
            return not self.observer_required

    def _stop(self, reason: str, now: int) -> TickResult:
        stop_sent, stop_events = self.session.stop(reason, system=True, now_ns=now)
        result = TickResult(
            state=self.session.state,
            intent=None,
            events=stop_events,
            submitted=False,
            gateway_result=None,
            stop_sent=stop_sent,
            stop_intent=self.session.last_stop_intent,
        )
        self.results.append(result)
        if self.on_tick is not None:
            self.on_tick(result)
        return result

    def run_ticks(self, ticks: int, *, start_ns: int | None = None) -> list[TickResult]:
        if ticks < 0:
            raise ValueError("ticks must be non-negative")
        if start_ns is not None:
            self.clock.set(start_ns)
        failure: BaseException | None = None
        try:
            self.source.open()
            for _ in range(ticks):
                now = self.clock.now_ns()
                if self.stop_file is not None and Path(self.stop_file).exists():
                    self._stop("operator_stop", now)
                    break
                sample = self.source.poll(now)
                if sample is not None:
                    self.session.on_sample(sample)
                result = self.session.tick(now)
                if result.stop_intent is None and self.session.last_stop_intent is not None:
                    # Expose the stop intent sent by the session on this tick.
                    result = replace(result, stop_intent=self.session.last_stop_intent)
                if (
                    result.submitted_intent is None
                    and self.session.last_submitted_intent is not None
                ):
                    # Expose the intent that was handed to the gateway.
                    result = replace(
                        result, submitted_intent=self.session.last_submitted_intent
                    )
                self.results.append(result)
                if self.on_tick is not None:
                    self.on_tick(result)
                if not self._observe(result, sample, now):
                    self._stop("recorder_fault", now)
                    break
                self.clock.advance(self.tick_ns)
        except BaseException as exc:
            # Any abnormal exit (RuntimeError, KeyboardInterrupt, gateway/source
            # failure) stops the existing control path and releases the lease.
            # Cleanup failures are suppressed so the original exception wins.
            failure = exc
            self._cleanup_after_failure("runner_exception")
            raise
        finally:
            try:
                self.source.close()
            except BaseException:  # noqa: BLE001
                # Never mask an original failure. A close-only failure still
                # needs the same stop/session/lease cleanup before propagating.
                if failure is None:
                    self._cleanup_after_failure("runner_close_failure")
                    raise
        return self.results

    def _cleanup_after_failure(self, reason: str) -> None:
        now = self.clock.now_ns()
        try:
            self.session.stop(reason, system=True, now_ns=now)
        except BaseException:  # noqa: BLE001 - preserve the original failure
            pass
        try:
            self.session.close()
        except BaseException:  # noqa: BLE001 - preserve the original failure
            pass

    def run_until(self, end_ns: int, *, start_ns: int | None = None) -> list[TickResult]:
        if start_ns is not None:
            self.clock.set(start_ns)
        if end_ns < self.clock.now_ns():
            raise ValueError("end_ns is before the clock")
        ticks = (end_ns - self.clock.now_ns()) // self.tick_ns
        return self.run_ticks(ticks)
