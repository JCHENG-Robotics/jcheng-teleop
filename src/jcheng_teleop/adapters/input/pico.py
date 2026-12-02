"""PICO 4 Ultra controller input as a Cartesian-twist teleop source.

The PICO bridge (XRoboToolkit / operator-side adapter) supplies controller
poses already expressed in the teleop workspace frame. This module owns the
safety mapping: per-arm grip hysteresis, re-anchoring, workspace/step/speed
caps, trigger-to-gripper and a 0.5 s stale-frame timeout. It emits
``CARTESIAN_TWIST`` samples and never runs IK or opens a device.

Provenance: A16 D17 (Ti5 PICO pilot, small-motion real-machine evidence); the
field stack used joint IK, which is deliberately not repeated here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol

from ...core.model import CartesianTwist, InputSample, Mode
from .base import InputHealth


@dataclass(frozen=True)
class PicoFrame:
    """One controller sample in the teleop workspace frame (metres, wxyz)."""

    t_source_ns: int
    position_m: tuple[float, float, float]
    orientation_wxyz: tuple[float, float, float, float]
    grip: float
    trigger: float | None = None

    def __post_init__(self) -> None:
        if self.t_source_ns < 0:
            raise ValueError("t_source_ns must be non-negative")
        if len(self.position_m) != 3 or not all(
            math.isfinite(float(v)) for v in self.position_m
        ):
            raise ValueError("position_m must be 3 finite values")
        if len(self.orientation_wxyz) != 4 or not all(
            math.isfinite(float(v)) for v in self.orientation_wxyz
        ):
            raise ValueError("orientation_wxyz must be 4 finite values")
        norm = math.sqrt(sum(float(v) ** 2 for v in self.orientation_wxyz))
        if abs(norm - 1.0) > 1e-3:
            raise ValueError("orientation_wxyz must be a unit quaternion")
        if not math.isfinite(self.grip) or not 0.0 <= self.grip <= 1.0:
            raise ValueError("grip must be finite in [0, 1]")
        if self.trigger is not None and (
            not math.isfinite(self.trigger) or not 0.0 <= self.trigger <= 1.0
        ):
            raise ValueError("trigger must be finite in [0, 1]")


class PicoSource(Protocol):
    def poll(self) -> PicoFrame | None: ...


class VirtualPicoSource:
    def __init__(self, frames: list[PicoFrame]) -> None:
        self._frames = list(frames)
        self._index = 0

    def poll(self) -> PicoFrame | None:
        if self._index >= len(self._frames):
            return None
        frame = self._frames[self._index]
        self._index += 1
        return frame


@dataclass(frozen=True)
class PicoConfig:
    grip_on: float = 0.6
    grip_off: float = 0.4
    timeout_ns: int = 500_000_000
    workspace_radius_m: float = 0.05
    max_step_m: float = 0.003
    max_linear_mps: float = 0.05
    max_angular_rps: float = 0.5
    rotation_scale: float = 1.0
    nominal_dt_s: float = 0.02

    def __post_init__(self) -> None:
        if not 0.0 <= self.grip_off < self.grip_on <= 1.0:
            raise ValueError("grip hysteresis requires 0 <= off < on <= 1")
        if self.timeout_ns <= 0:
            raise ValueError("timeout_ns must be positive")
        for name in (
            "workspace_radius_m",
            "max_step_m",
            "max_linear_mps",
            "max_angular_rps",
            "rotation_scale",
            "nominal_dt_s",
        ):
            value = float(getattr(self, name))
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be positive")


def _qmul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def _qconj(q):
    w, x, y, z = q
    return (w, -x, -y, -z)


def _rotvec(q):
    w = max(-1.0, min(1.0, float(q[0])))
    angle = 2.0 * math.acos(w)
    s = math.sqrt(max(0.0, 1.0 - w * w))
    if s <= 1e-12 or angle <= 1e-12:
        return (0.0, 0.0, 0.0)
    axis = (float(q[1]) / s, float(q[2]) / s, float(q[3]) / s)
    return (axis[0] * angle, axis[1] * angle, axis[2] * angle)


def _clamp_norm(vector, limit):
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= limit or norm <= 1e-12:
        return vector
    scale = limit / norm
    return tuple(value * scale for value in vector)


class PicoInputSource:
    """One arm's PICO controller -> ``CARTESIAN_TWIST`` samples."""

    def __init__(
        self,
        pico: PicoSource,
        *,
        frame_id: str,
        profile_id: str | None = None,
        config: PicoConfig | None = None,
        source_id: str = "pico_01",
    ) -> None:
        if not frame_id:
            raise ValueError("frame_id is required")
        self.pico = pico
        self.frame_id = frame_id
        self.profile_id = profile_id
        self.config = config or PicoConfig()
        self.source_id = source_id
        self._seq = 0
        self._opened = False
        self._health = InputHealth("CLOSED")
        self._last: int | None = None
        self._last_frame_ns: int | None = None
        self._active = False
        self._anchor: tuple[tuple[float, float, float], tuple[float, float, float, float]] | None = None

    def open(self) -> None:
        self._opened = True
        self._health = InputHealth("READY")

    def close(self) -> None:
        self._opened = False
        self._active = False
        self._anchor = None
        self._health = InputHealth("CLOSED", "", self._last)

    @property
    def health(self) -> InputHealth:
        return self._health

    def _update_grip(self, grip: float, frame: PicoFrame) -> None:
        if not self._active:
            if grip >= self.config.grip_on:
                self._active = True
                self._anchor = (frame.position_m, frame.orientation_wxyz)
        elif grip <= self.config.grip_off:
            self._active = False
            self._anchor = None

    def _twist(self, frame: PicoFrame) -> tuple[tuple[float, ...], tuple[float, ...]]:
        assert self._anchor is not None
        anchor_position, anchor_orientation = self._anchor
        delta = tuple(
            frame.position_m[index] - anchor_position[index] for index in range(3)
        )
        delta = _clamp_norm(delta, self.config.workspace_radius_m)
        delta = _clamp_norm(delta, self.config.max_step_m)

        if self._last_frame_ns is None:
            dt = self.config.nominal_dt_s
        else:
            dt = (frame.t_source_ns - self._last_frame_ns) / 1e9
            dt = max(0.001, min(0.1, dt))
        linear = _clamp_norm(
            tuple(value / dt for value in delta), self.config.max_linear_mps
        )

        delta_q = _qmul(frame.orientation_wxyz, _qconj(anchor_orientation))
        rotvec = _rotvec(delta_q)
        angular = _clamp_norm(
            tuple(value * self.config.rotation_scale / dt for value in rotvec),
            self.config.max_angular_rps,
        )
        return linear, angular

    def poll(self, now_ns: int) -> InputSample | None:
        if not self._opened:
            raise RuntimeError("input source is not open")
        frame = self.pico.poll()
        if frame is None:
            self._health = InputHealth("STALE", "no pico frame", self._last)
            return None
        if now_ns - frame.t_source_ns > self.config.timeout_ns:
            self._active = False
            self._anchor = None
            self._health = InputHealth("STALE", "pico frame timeout", self._last)
            return None

        self._update_grip(frame.grip, frame)
        if self._active:
            linear, angular = self._twist(frame)
            deadman = True
        else:
            linear = (0.0, 0.0, 0.0)
            angular = (0.0, 0.0, 0.0)
            deadman = False

        gripper = None if frame.trigger is None else max(0.0, min(1.0, frame.trigger))
        self._seq += 1
        sample = InputSample(
            schema=InputSample.SCHEMA,
            source_id=self.source_id,
            source_class="pico",
            seq=self._seq,
            t_source_ns=frame.t_source_ns,
            t_host_mono_ns=now_ns,
            mode=Mode.CARTESIAN_TWIST,
            cartesian_twist=CartesianTwist(
                linear_x=linear[0],
                linear_y=linear[1],
                linear_z=linear[2],
                angular_x=angular[0],
                angular_y=angular[1],
                angular_z=angular[2],
                frame_id=self.frame_id,
            ),
            gripper_normalized=gripper,
            gripper_valid=gripper is not None,
            deadman=deadman,
            profile_id=self.profile_id,
        )
        self._last_frame_ns = frame.t_source_ns
        self._last = now_ns
        self._health = InputHealth("STREAMING", "", self._last)
        return sample
