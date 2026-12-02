"""T07 / TLP-001 + TLP-002: recorder faults and abnormal-exit cleanup."""

from __future__ import annotations

import pytest

from jcheng_teleop.adapters.input.base import InputSource
from jcheng_teleop.core.model import InputSample
from jcheng_teleop.core.runner import TeleopRunner
from jcheng_teleop.core.session import SessionState

from conftest import make_sample, make_session, write_resolved


class ScriptedSource(InputSource):
    def __init__(
        self,
        samples,
        *,
        raise_at: int,
        exc: BaseException,
        open_exc: BaseException | None = None,
        close_exc: BaseException | None = None,
    ) -> None:
        self.samples = list(samples)
        self.raise_at = raise_at
        self.exc = exc
        self.open_exc = open_exc
        self.close_exc = close_exc
        self.index = 0
        self.opened = False
        self.closed = False

    def open(self) -> None:
        if self.open_exc is not None:
            raise self.open_exc
        self.opened = True

    def poll(self, now_ns: int) -> InputSample | None:
        if self.index == self.raise_at:
            raise self.exc
        if self.index >= len(self.samples):
            return None
        sample = self.samples[self.index]
        self.index += 1
        return sample

    def close(self) -> None:
        self.closed = True
        if self.close_exc is not None:
            raise self.close_exc


def _samples(resolved, count: int = 8):
    return [
        make_sample(resolved, index, values=(0.2,) + (0.0,) * (resolved.joint_count - 1))
        for index in range(count)
    ]


@pytest.mark.parametrize("exc", [RuntimeError("runner failure"), KeyboardInterrupt()])
def test_tlp002_abnormal_exit_stops_and_cleans(tmp_path, exc: BaseException) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(_samples(resolved), raise_at=3, exc=exc)
    runner = TeleopRunner(session=session, source=source, clock=clock)

    with pytest.raises(type(exc)):
        runner.run_ticks(8)

    assert source.closed is True
    assert session.state in {SessionState.CLOSED, SessionState.FAULT}
    assert session.lease is None
    assert not gateway.leases
    assert gateway.stop_requests


def test_tlp002_stop_failure_does_not_mask_original_exception(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    gateway.fail("stop_unavailable")
    source = ScriptedSource(
        _samples(resolved), raise_at=3, exc=RuntimeError("original failure")
    )
    runner = TeleopRunner(session=session, source=source, clock=clock)

    with pytest.raises(RuntimeError, match="original failure"):
        runner.run_ticks(8)

    assert session.state in {SessionState.CLOSED, SessionState.FAULT}
    assert not gateway.leases


def test_tlp002_cleanup_is_idempotent(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(
        _samples(resolved), raise_at=2, exc=RuntimeError("boom")
    )
    runner = TeleopRunner(session=session, source=source, clock=clock)
    with pytest.raises(RuntimeError):
        runner.run_ticks(8)
    session.close()
    session.close()
    assert session.state is SessionState.CLOSED
    assert not gateway.leases


def test_tlp001_safety_critical_recorder_fault_stops(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(_samples(resolved), raise_at=99, exc=RuntimeError("unused"))
    runner = TeleopRunner(session=session, source=source, clock=clock)
    runner.observer_required = True

    def broken_observer(result, sample, now):  # type: ignore[no-untyped-def]
        raise RuntimeError("recorder serialization crash")

    runner.observer = broken_observer
    results = runner.run_ticks(8)

    assert runner.observer_errors == 1
    assert gateway.stop_requests
    assert any(result.stop_sent for result in results)
    assert session.state is not SessionState.ACTIVE


def test_tlp001_noncritical_observer_fault_does_not_stop(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(_samples(resolved), raise_at=99, exc=RuntimeError("unused"))
    runner = TeleopRunner(session=session, source=source, clock=clock)

    def broken_observer(result, sample, now):  # type: ignore[no-untyped-def]
        raise RuntimeError("telemetry observer crash")

    runner.observer = broken_observer
    results = runner.run_ticks(8)

    assert runner.observer_errors == 8
    assert gateway.stop_requests == []
    assert len(results) == 8


def test_tlp001_normal_completion_unchanged(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(_samples(resolved), raise_at=99, exc=RuntimeError("unused"))
    runner = TeleopRunner(session=session, source=source, clock=clock)
    seen: list[int] = []

    def observer(result, sample, now):  # type: ignore[no-untyped-def]
        seen.append(int(now))
        return True

    runner.observer = observer
    runner.observer_required = True
    results = runner.run_ticks(8)

    assert len(results) == 8
    assert len(seen) == 8
    assert runner.observer_errors == 0
    assert source.closed is True


def test_b3qa04_source_open_failure_cleans_up(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(
        _samples(resolved),
        raise_at=99,
        exc=RuntimeError("unused"),
        open_exc=RuntimeError("open failed"),
    )
    runner = TeleopRunner(session=session, source=source, clock=clock)
    with pytest.raises(RuntimeError, match="open failed"):
        runner.run_ticks(8)
    assert source.closed is True
    assert session.state in {SessionState.CLOSED, SessionState.FAULT}
    assert not gateway.leases


def test_b3qa04_close_failure_before_exception_is_not_hidden(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(
        _samples(resolved),
        raise_at=99,
        exc=RuntimeError("unused"),
        close_exc=RuntimeError("close failed"),
    )
    runner = TeleopRunner(session=session, source=source, clock=clock)
    with pytest.raises(RuntimeError, match="close failed"):
        runner.run_ticks(8)


def test_b3qa04_original_exception_survives_close_failure(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(
        _samples(resolved),
        raise_at=3,
        exc=RuntimeError("original poll failure"),
        close_exc=RuntimeError("close failed"),
    )
    runner = TeleopRunner(session=session, source=source, clock=clock)
    with pytest.raises(RuntimeError, match="original poll failure"):
        runner.run_ticks(8)


def test_b3qa05_release_failure_is_observable(tmp_path) -> None:
    from jcheng_teleop.core.gateway import GatewayError

    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)

    def broken_release(lease_id):  # type: ignore[no-untyped-def]
        raise GatewayError("remote release failed")

    gateway.release = broken_release  # type: ignore[method-assign]
    source = ScriptedSource(
        _samples(resolved), raise_at=3, exc=RuntimeError("boom")
    )
    runner = TeleopRunner(session=session, source=source, clock=clock)
    with pytest.raises(RuntimeError, match="boom"):
        runner.run_ticks(8)

    assert session.lease is None
    assert session.release_attempted is True
    assert session.release_confirmed is False
    assert session.release_error == "remote release failed"
    assert session.release_failure_events
    assert session.release_failure_events[0].code == "LEASE_RELEASE_FAILED"


def test_b3qa05_stop_acceptance_is_distinct_from_confirmation(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(_samples(resolved), raise_at=99, exc=RuntimeError("unused"))
    runner = TeleopRunner(session=session, source=source, clock=clock)
    runner.run_ticks(4)
    sent, events = session.stop("test_stop", system=True)
    assert sent is True
    assert session.stop_requested is True
    assert session.stop_accepted is True
    assert session.stop_confirmed is None  # mock cannot prove physical stop
    assert any(event.code == "SYSTEM_STOP" for event in events)


def test_b3qa05_stop_rejected_is_not_success(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    gateway.fail("stop_rejected")
    source = ScriptedSource(_samples(resolved), raise_at=99, exc=RuntimeError("unused"))
    runner = TeleopRunner(session=session, source=source, clock=clock)
    runner.run_ticks(4)
    sent, events = session.stop("test_stop", system=True)
    assert sent is True
    assert session.stop_accepted is False
    assert any(event.code == "SYSTEM_STOP_FAILED" for event in events)


def test_b3qa04_session_close_second_exception_keeps_original(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(
        _samples(resolved), raise_at=3, exc=RuntimeError("original failure")
    )
    runner = TeleopRunner(session=session, source=source, clock=clock)

    def broken_close() -> None:
        raise RuntimeError("secondary close failure")

    session.close = broken_close  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="original failure"):
        runner.run_ticks(8)


def test_b3qa04r_close_only_failure_cleans_up(tmp_path) -> None:
    resolved = write_resolved(tmp_path, joints=5)
    session, gateway, clock = make_session(resolved)
    source = ScriptedSource(
        _samples(resolved),
        raise_at=99,
        exc=RuntimeError("unused"),
        close_exc=RuntimeError("close-only failure"),
    )
    runner = TeleopRunner(session=session, source=source, clock=clock)
    observed: dict[str, object] = {}
    original_close = source.close

    def probe_close() -> None:
        observed["state"] = session.state
        observed["lease"] = session.lease
        original_close()

    source.close = probe_close  # type: ignore[method-assign]

    with pytest.raises(RuntimeError, match="close-only failure"):
        runner.run_ticks(6)

    assert observed["state"] is SessionState.ACTIVE
    assert observed["lease"] is not None

    assert session.state in {SessionState.CLOSED, SessionState.FAULT}
    assert session.lease is None
    assert not gateway.leases
    assert gateway.stop_requests
    assert session.stop_requested is True
