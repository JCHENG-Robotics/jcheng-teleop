# PICO input adapter (D17)

> Status: device-free adapter landed; no device or robot is opened. The PICO
> bridge is operator-side and supplies controller poses in the teleop
> workspace frame.

## Boundary

```text
PICO 4 Ultra (XRoboToolkit)
  └─ operator-side bridge: headset-relative mapping, unit normalization
       └─ PicoSource.poll() -> PicoFrame (position, wxyz, grip, trigger)
            └─ PicoInputSource (this repo): grip hysteresis, re-anchor,
               workspace/step/speed caps, timeout -> InputSample(CARTESIAN_TWIST)
```

The field PICO stack used Python IK to joint targets; that path is deliberately
not repeated. This adapter emits a Cartesian twist, leaving the controller's
Cartesian servo/IK to the robot gateway. It never runs IK, imports a vendor SDK
or opens a device.

## Safety mapping

| Rule | Value |
|---|---|
| grip activation / release | `>= 0.6` / `<= 0.4` (per arm) |
| re-anchor | on every grip activation; release clears the anchor |
| workspace | 5 cm from the anchor |
| per-frame translation | 3 mm |
| linear speed | 5 cm/s |
| angular speed | 0.5 rad/s |
| stale frame | 0.5 s; returns a gap, not a synthetic sample |
| trigger | normalized to the gripper; absent = invalid |

When inactive the adapter emits a zero twist with `deadman=false`, so the
session's deadman/watchdog path stops rather than holding the last motion.

## Contract

`PicoFrame` (metres, `wxyz`, `t_source_ns`) is already in the workspace frame.
`PicoInputSource(frame_id=...)` must use the profile's `workspace_frame`;
otherwise the conditioner rejects the sample as a frame mismatch. One source
instance drives one arm; dual-arm requires two sources/sessions.

`InputSample` is `CARTESIAN_TWIST` with `cartesian_twist.frame_id`, optional
`gripper_normalized`, `gripper_valid`, `deadman`, `profile_id` and monotonic
`seq`. `tests/test_pico_input.py` (10) covers activation/release, hysteresis,
re-anchor, workspace/step/linear/angular caps, trigger, timeout, invalid
quaternion and contract round-trip. Full suite green.

## Not done

- No PICO device, XRoboToolkit SDK, bridge process or ROS node.
- No dual-arm sample in one `ActionIntent`; the core carries one twist.
- No hardware motion authorization; the adapter only proposes a bounded twist.
