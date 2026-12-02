"""D17 PICO Cartesian-twist input tests (virtual frames, no device)."""

from __future__ import annotations

import math

import pytest

from jcheng_teleop.adapters.input.pico import (
    PicoConfig,
    PicoFrame,
    PicoInputSource,
    VirtualPicoSource,
)
from jcheng_teleop.core.model import InputSample, Mode


def frame(
    t_ms: int,
    position=(0.0, 0.0, 0.0),
    quaternion=(1.0, 0.0, 0.0, 0.0),
    grip: float = 0.0,
    trigger: float | None = None,
) -> PicoFrame:
    return PicoFrame(
        t_source_ns=t_ms * 1_000_000,
        position_m=position,
        orientation_wxyz=quaternion,
        grip=grip,
        trigger=trigger,
    )


def source(frames, **kwargs) -> PicoInputSource:
    return PicoInputSource(
        VirtualPicoSource(frames),
        frame_id=kwargs.pop("frame_id", "base_link"),
        **kwargs,
    )


def test_grip_activation_and_linear_cap():
    src = source(
        [
            frame(0, grip=0.7),
            frame(20, position=(0.001, 0.0, 0.0), grip=0.7),
        ]
    )
    src.open()
    first = src.poll(0)
    assert first is not None and first.deadman is True
    assert first.mode is Mode.CARTESIAN_TWIST
    assert first.cartesian_twist is not None
    second = src.poll(20_000_000)
    assert second is not None and second.deadman is True
    twist = second.cartesian_twist
    assert twist is not None
    assert twist.linear_x == pytest.approx(0.05)
    assert twist.frame_id == "base_link"
    src.close()


def test_workspace_and_step_caps():
    src = source(
        [
            frame(0, grip=0.7),
            frame(20, position=(0.2, 0.0, 0.0), grip=0.7),
        ]
    )
    src.open()
    src.poll(0)
    sample = src.poll(20_000_000)
    assert sample is not None and sample.cartesian_twist is not None
    speed = math.sqrt(
        sample.cartesian_twist.linear_x ** 2
        + sample.cartesian_twist.linear_y ** 2
        + sample.cartesian_twist.linear_z ** 2
    )
    assert speed <= 0.05 + 1e-12


def test_release_and_reanchor():
    src = source(
        [
            frame(0, grip=0.7),
            frame(20, position=(0.001, 0.0, 0.0), grip=0.7),
            frame(40, grip=0.3),
            frame(60, position=(0.01, 0.0, 0.0), grip=0.7),
            frame(80, position=(0.011, 0.0, 0.0), grip=0.7),
        ]
    )
    src.open()
    src.poll(0)
    src.poll(20_000_000)
    released = src.poll(40_000_000)
    assert released is not None and released.deadman is False
    assert released.cartesian_twist == released.cartesian_twist.__class__(
        linear_x=0.0,
        linear_y=0.0,
        linear_z=0.0,
        angular_x=0.0,
        angular_y=0.0,
        angular_z=0.0,
        frame_id="base_link",
    )
    anchored = src.poll(60_000_000)
    assert anchored is not None and anchored.deadman is True
    assert anchored.cartesian_twist.linear_x == pytest.approx(0.0)
    moved = src.poll(80_000_000)
    assert moved is not None and moved.cartesian_twist is not None
    assert moved.cartesian_twist.linear_x == pytest.approx(0.05)


def test_grip_hysteresis_holds_until_off_threshold():
    src = source(
        [
            frame(0, grip=0.7),
            frame(20, grip=0.5),
            frame(40, grip=0.39),
        ]
    )
    src.open()
    assert src.poll(0).deadman is True
    assert src.poll(20_000_000).deadman is True
    assert src.poll(40_000_000).deadman is False


def test_rotation_is_capped():
    yaw90 = (math.cos(math.pi / 4), 0.0, 0.0, math.sin(math.pi / 4))
    src = source(
        [
            frame(0, grip=0.7),
            frame(20, quaternion=yaw90, grip=0.7),
        ]
    )
    src.open()
    src.poll(0)
    sample = src.poll(20_000_000)
    assert sample is not None and sample.cartesian_twist is not None
    angular = sample.cartesian_twist
    norm = math.sqrt(
        angular.angular_x ** 2 + angular.angular_y ** 2 + angular.angular_z ** 2
    )
    assert norm <= 0.5 + 1e-12
    assert norm == pytest.approx(0.5)


def test_trigger_maps_to_gripper():
    src = source([frame(0, grip=0.7, trigger=0.5)])
    src.open()
    sample = src.poll(0)
    assert sample is not None
    assert sample.gripper_valid is True
    assert sample.gripper_normalized == pytest.approx(0.5)
    src.close()
    src = source([frame(0, grip=0.7)])
    src.open()
    sample = src.poll(0)
    assert sample is not None and sample.gripper_valid is False


def test_stale_frame_times_out():
    src = source([frame(0, grip=0.7)])
    src.open()
    assert src.poll(600_000_000) is None
    assert src.health.state == "STALE"


def test_invalid_quaternion_is_rejected():
    with pytest.raises(ValueError):
        PicoFrame(
            t_source_ns=0,
            position_m=(0.0, 0.0, 0.0),
            orientation_wxyz=(0.0, 0.0, 0.0, 0.0),
            grip=0.5,
        )


def test_sample_round_trips_through_contract():
    src = source([frame(0, grip=0.7, trigger=0.2)])
    src.open()
    sample = src.poll(0)
    assert sample is not None
    parsed = InputSample.from_mapping(sample.to_dict())
    assert parsed.mode is Mode.CARTESIAN_TWIST
    assert parsed.cartesian_twist is not None
    assert parsed.cartesian_twist.frame_id == "base_link"
    assert parsed.gripper_normalized == pytest.approx(0.2)


def test_config_rejects_bad_hysteresis():
    with pytest.raises(ValueError):
        PicoConfig(grip_on=0.4, grip_off=0.5)
