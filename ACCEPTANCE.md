# Acceptance report — jcheng-teleop

> Status: **pass** as of 2026-12-10 for the M0 design and the M1 ROS-free core
> (L1 / in-process L2). Version 0.4.0 release candidate, pin `jcheng-interfaces` v0.9.0; commit
> `ca5584b`, tag `v0.3.0`. Local gate on the 2026-12-10 `origin/main` tree:
> repository gate OK, 243 tests pass.
> M1 is not hardware evidence; M2+ remains unverified. The current suite is 243
> tests (111 at the M1 snapshot) and includes the post-M1 offline surfaces, the
> D17 PICO input adapter and the T07 abnormal-exit/recorder-fault lifecycle.
> The D17 adapter and T07 close path are offline/mock-tested only; no operator
> device, recorder media or robot was opened.
> Operator: JerichoCheng approved the M0 design on 2026-11-26. Reviewer:
> independent design review Round 1 REJECT; Round 2 APPROVE WITH CHANGES, no
> blockers. M1 code review is recorded separately.
> Scope: M0 architecture, M1 core, and the later offline L1 surfaces (capture,
> replay, status API, supervised preflight, authority, base-intent guard). M2
> has a test-only ROS publisher and simulation L3 (ArmPi, Gate-2, PiPER X mock)
> but no input device, deployment or hardware session. No motion command
> reaches a robot.
> M0 reviewed content: `sha256:f8f6281d4b7e9168cd9d24d4716da668f3928309be821d8e7fe90b6a65f85e6c`
> on branch `docs/m0-architecture`; no commit or tag was created (operator
> action after approval).

## Main branch (2026-12-07)

Main now pins `jcheng-interfaces` v0.9.0 (`sha256:e2688e93…`) in [capability.yaml](capability.yaml) ([#27](https://github.com/JCHENG-Robotics/jcheng-teleop/pull/27), 2026-12-07). The repository CI passed on the updated main commit. The dated evidence below retains its original contract version and scope.

## 1. Scope

This report covers:

1. the M0 design package: admission, ecosystem audit, architecture, contract
   proposals, dependency review and M1 plan;
2. the M1 ROS-free core: input conditioning, profile mapping, deadman,
   session state machine, safety guard, in-process mock gateway, device-free
   adapters and CLI.

It does not cover a ROS 2 node, DDS transport, system gateway integration,
simulation plant, capture, replay, dataset export, studio integration or
hardware.

## 2. Gates

| Gate | Command | Level | Result | Evidence |
|---|---|---|---|---|
| Repository gate | `bash scripts/check_repo_gate.sh` | L0 | pass | `evidence/20261126_m1_core/gate.txt` |
| M0 document tests | `python3 -m pytest tests` | L0/L1 | pass | `evidence/20261126_m0_design/pytest.txt` |
| M1 unit and in-process L2 tests | `python3 -m pytest tests` | L1/L2 | pass (111 tests at the M1 snapshot; 243 current, 2026-12-10) | `evidence/20261126_m1_core/pytest.txt` |
| Contract pin (v0.9.0) | `pytest tests/test_contract.py` | L0 | pass | `capability.yaml`; `tests/test_contract.py` |
| Learning-side LeRobot pin | `docs/DATA_COLLECTION.md` review | L0 | documented, no runtime gate — `lerobot` 0.7.1 (`712d75a8`); teleop does not import LeRobot | `docs/DATA_COLLECTION.md` |
| Status-only loopback | `pytest tests/test_status_only.py` | L1 | pass (3 tests; idle sample, no intent/stop route) | `tests/test_status_only.py`; `docs/STATUS_API.md` |
| 2/5/6-DoF profile fixtures | `pytest tests/test_profile.py::test_2_5_6_dof_profiles_resolve` | L1 | pass | `evidence/20261126_m1_core/profiles.txt` |
| Deterministic trace | `pytest tests/test_runner_determinism.py`; CLI twice | L1/L2 | pass | `evidence/20261126_m1_core/determinism.txt`; `cli_trace_sha256.txt` |
| CLI virtual run | `jcheng-teleop --input virtual --ticks 20` | L2 | pass | `evidence/20261126_m1_core/cli_summary_1.txt` |
| Independent design review | review agent / operator | L0 | Round 1 REJECT; Round 2 APPROVE WITH CHANGES; operator approved | `evidence/20261126_m0_design/review.md` |
| Independent M1 code review | review agent | L1 | Round 1 REJECT; Round 2 APPROVE WITH CHANGES; six majors fixed; final re-review pending | `evidence/20261126_m1_core/review.md` |
| Simulation / mock end-to-end | test-only bridge + mock plant | L3 | recorded 2026-11-26; not re-run in this sync | `evidence/20261126_m2_ros/` |
| Offline replay of recorded captures | `jcheng-teleop-replay` | L1/L4 | pass on mock/simulation captures; no hardware capture | `evidence/20261126_m4_replay/` |
| Hardware | — | L5 | not applicable; no session authorized | — |

## 3. Verified claims

| Claim | Level | Evidence |
|---|---|---|
| The repository is an L3 capability with `hardware_access: none` and `safety.class: offline`; the manifest keeps an empty runtime because the `ros2_ws/` publisher is test-only and the M2 runtime is not admitted | L0 | `capability.yaml`; `tests/test_contract.py`; [docs/M2_CLOSEOUT.md](docs/M2_CLOSEOUT.md) |
| The capability pin and contract hash match interfaces v0.9.0 | L0 | `capability.yaml`; `tests/test_contract.py` |
| The status-only loopback entry point serves an idle status sample with no intent, stop or motion route | L1 | `tests/test_status_only.py`; `docs/STATUS_API.md` |
| The M0 document set, links and full M0–M9 roadmap exist | L0 | gate; `tests/test_contract.py` |
| The nine module responsibilities, dependencies, interfaces and lifecycles are recorded | L0 | `docs/ARCHITECTURE.md`; `docs/TELEOP_CORE.md` |
| The ecosystem audit identifies the missing system consumer, discrete motion path and vendor executor limits | L0 | `docs/INTEGRATION_CONTRACT.md`; `docs/proposals/SYSTEM_TELEOP_INTAKE.md` |
| The contract gaps and two contract-first proposals are recorded | L0 | `docs/proposals/` |
| Prior art and licenses are recorded with adopt/reject decisions | L0 | `docs/DEPENDENCY_REVIEW.md` |
| The core is importable and testable without ROS, DDS, a device or a robot | L1 | `src/jcheng_teleop/`; `tests/` |
| No intent is emitted before a fresh enable edge and a valid lease/state | L1/L2 | `tests/test_session.py` |
| Deadman release and input timeout produce one mode-specific stop intent and stop the session; no auto-resume | L1/L2 | `tests/test_deadman.py`; `tests/test_session.py` |
| Velocity clamping emits one limit event per continuous saturation episode | L1 | `tests/test_conditioning.py` |
| Position mode is typed and refused when the wire does not support it; no velocity emulation | L1/L2 | `tests/test_mapper.py`; `tests/test_session.py` |
| Profile/binding mismatch, duplicate/rollback seq, stamp rollback and non-finite input are rejected | L1 | `tests/test_profile.py`; `tests/test_conditioning.py` |
| The mock gateway covers lease, submit, unknown, busy, unavailable and stop; no motion retry | L2 | `tests/test_mock_gateway.py`; `tests/test_session.py` |
| 2/5/6-DoF profiles run through the same core | L1 | `tests/test_profile.py`; `evidence/20261126_m1_core/profiles.txt` |
| The same script produces a byte-identical trace | L1/L2 | `tests/test_runner_determinism.py`; `cli_trace_sha256.txt` |
| Capture provenance is immutable; mock/simulation cannot be relabelled hardware; `replay` is not a new capture | L1 | `tests/test_capture.py`; `docs/DATA_COLLECTION.md` |
| Observation rows copy `truth`/`verification` and gate `bus`/`simulated` by environment; a rejected row is recorded as an event | L1 | `tests/test_capture.py`; `capture/observation.py` |
| The recorder cannot block the tick loop or the stop path (bounded queue, observer isolation, stop on recorder fault) | L1/L2 | `tests/test_capture.py`; `core/runner.py` |
| A sealed capture re-reads with matching hashes; tampering is detected | L1 | `tests/test_capture.py`; `capture/verify.py` |
| Input replay re-derives recorded actions byte-identically; tampering and missing inputs are findings | L1 | `tests/test_replay.py`; `evidence/20261126_m4_replay/` |
| A capture with a `bus` label in a non-hardware environment, or non-monotonic time, is an anomaly error | L1 | `tests/test_replay.py`; `replay/anomaly.py` |
| A benchmark export is one row per motion action with unique ids, and only a hardware capture maps to `data_source: recorded` | L1 | `tests/test_replay.py`; `export/benchmark.py` |
| A supervised authorization must name different operator/supervisor, a clear workspace, exact profile joint order, a valid scope/velocity, matching profile/contract hashes and an unexpired timezone-aware window | L1 | `tests/test_supervised.py`; `supervised/authorization.py` |
| Preflight never reports `hardware_ready: true`; it lists the streaming, wire, stop-confirmation, e-stop and profile blockers | L1 | `tests/test_supervised.py`; `supervised/preflight.py` |
| A correction episode requires policy identity, a prior capture and a policy action sequence; other source classes cannot carry correction fields | L1 | `tests/test_mixed_dataset.py`; `capture/provenance.py` |
| A mixed-source index keeps per-episode environment/source labels, groups by source class, verifies capture hashes and resolves correction references | L1 | `tests/test_mixed_dataset.py`; `export/mixed.py` |
| A base intent is rejected without a lease/deadman, outside the mobile limits, over 20 Hz, stale or with a duplicate sequence; the guard publishes nothing | L1 | `tests/test_base_intent.py`; `core/base.py` |
| Shared authority has one source or explicit blend weights, records a reason on every transition, hands over on low confidence/fault and keeps the policy action on a correction | L1 | `tests/test_authority.py`; `core/authority.py` |
| 30 × 60 s mock captures are valid with complete provenance and 0 label violations | L1 | `tools/capture_acceptance_drill.py`; `evidence/20261126_m3_capture/drills.txt` |
| A storage write failure faults the recorder, sends a stop and stops the session; no tick is blocked | L1 | `tools/disk_full_drill.py`; `evidence/20261126_m3_capture/drills.txt` |
| The D17 PICO adapter maps grip/trigger poses to a bounded `CARTESIAN_TWIST` with hysteresis, re-anchor, 5 cm workspace, 3 mm/5 cm/s caps, a 0.5 s stale gap and no IK/SDK/device access | L1 | `adapters/input/pico.py`; `tests/test_pico_input.py` (10 tests); `docs/PICO-INPUT.md` |
| Abnormal exit and recorder faults request one stop, record stop acceptance/confirmation and release the lease; a secondary close failure remains fault evidence | L1/L2 | `core/session.py`, `core/runner.py`, `cli.py`; `tests/test_t07_lifecycle.py` |
| No device, vendor topic, motion call, model weight or recording exists in the tree | L0 | `tests/test_no_hardware.py`; gate |

## 4. Not verified

| Item | Reason | Risk |
|---|---|---|
| ROS 2 Jazzy/Humble node, DDS QoS and lease handshake | Publisher and Jazzy/Humble build exist (M2); no lease handshake from teleop, no deployment | No deployed intent path |
| System teleoperation intake and streaming session | Intake + ROS subscriber merged for mock only; `TeleopState` absent | No production consumer |
| Simulation bridge and multi-robot teleoperation | Test-only bridge; ArmPi, Gate-2 and PiPER X mock L3 proven on domain 42 + 43 | No hardware or canonical PiPER X profile |
| Measured state at teleop rate | Mock state only | Position/leader teleoperation not validated |
| Episode capture | Capture core implemented (M3): provenance gate, non-blocking writer, seal/verify, 26 tests, mock CLI recording, ROS-harness observation rows from the system telemetry tap, a 30 × 60 s mock acceptance set and a storage-fault drill; media, a simulation/hardware episode set and cross-stream time sync open | No demonstration dataset yet |
| Offline replay | Input replay + command wire-projection replay implemented (M4): recorded mock/simulation captures replay with 0 divergences; anomaly scan, basic quality metrics and benchmark JSONL export landed. LeRobot export blocked on the learning contract | No export dataset yet |
| Studio teleoperation panel | Read-only status API implemented (M5): `jcheng.teleop.status.v1` over loopback with staleness/degraded semantics, profile/contract/lease-ref and capture counters. The studio panel + opt-in system stop are in `jcheng-studio` (`evidence/20261126_teleop_panel/`) | Panel browser E2E not run |
| Leader-arm and hardware teleoperation | Offline M6 prerequisites implemented: `jcheng.teleop.authorization.v1` and `jcheng-teleop-preflight` validate a per-session authorization against profile/contract and report blockers. Hardware blocked: vendor executor cannot stream multi-joint, wire v0.2 missing, stop confirmation missing | No hardware claim; no e-stop |
| Hybrid demonstration/policy data | Offline M7 data side implemented: correction provenance and a mixed-source index that keeps per-episode labels. Training, policy rollout, takeover and evaluation blocked | No policy, no training, no multi-source episode set |
| Mobile manipulation teleoperation | Offline M9 interface: base-intent guard (limits/deadman/lease/rate) and the mobile-owns-`/cmd_vel` design. No base contract, mode arbitration, coordinated simulation or hardware base motion | No `/cmd_vel` from teleop; base stop unproven |
| Shared autonomy and correction | Offline M8 model: explicit modes/blend, low-confidence/fault handover, takeover→correction linkage and coverage. Timed 20-trial takeover, capture emission and policy scenarios blocked | No runtime authority measurement |
| Independent M1 code review | Round 1 REJECT; Round 2 APPROVE WITH CHANGES; final re-review pending | M1 acceptance is not final |
| Hardware behavior | No authorization, no session | No L5 evidence |

## 5. Limitations

- M1 is an L1 / in-process L2 result. Mock behavior is not system behavior and
  never hardware validation.
- The mock gateway is a semantic fake, not the system arbiter; it does not
  prove the system gateway, lease manager or safety supervisor.
- The keyboard adapter consumes injected key events; a real terminal wrapper
  and a real gamepad driver remain operator-side.
- The demo profile is a fixture, not the canonical system profile; M2 must
  resolve the canonical profile and hash.
- The 50 Hz / 300 ms values are local design bounds; they are not a physical
  stop guarantee. The platform has no e-stop, brake, encoder or self-collision
  model.
- The system has a mock-only teleop intake and a test-only simulation bridge;
  there is no production consumer, no gateway lease adapter and no
  `TeleopState`. M2 is a cross-repository effort.
- PiPER X is simulation-only: `robot-profile.v1` cannot express a CAN arm and
  no CAN read has established whether vendor feedback is a measurement.
- The vendor executor accepts one-joint `JOINT_STEP` at about 5 commands/s;
  M6 hardware streaming is blocked.
- `jcheng.dataset.v1` is committed in `jcheng-learning` v0.2.0 but is still a
  learning-local contract, not registered in `jcheng-interfaces`.
- The `.github` teleop admission change is on an unmerged branch.
- No `LICENSE`; no third-party code was copied.

## 6. Sign-off

| Role | Name | Date |
|---|---|---|
| Operator | JerichoCheng | 2026-12-01 |
| M0 reviewer | independent review (Round 2 APPROVE WITH CHANGES) | 2026-11-26 |
| M0 design approval | JerichoCheng | 2026-11-26 |
| M1 code review | independent review (Round 2 APPROVE WITH CHANGES; final re-review pending) | 2026-11-26 |
| Commit/tag | operator action | pending |

M0 design is approved. M1 is not yet accepted: its tests pass at L1/in-process
L2, but the independent code review must be re-run on a frozen artifact. M3–M9
have offline L1 evidence only; M2 (test-only publisher and mock/simulation L3)
and all hardware remain unverified.

## 7. Machine-readable report

None. When produced, reports must validate against
`jcheng-interfaces/schemas/acceptance-report.v1.schema.json`.

## 8. Related

- [README](README.md)
- [ROADMAP](ROADMAP.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Integration contract](docs/INTEGRATION_CONTRACT.md)
- [Dependency review](docs/DEPENDENCY_REVIEW.md)
- [M1 plan](docs/M1_PLAN.md)
- [`jcheng-interfaces`](https://github.com/JCHENG-Robotics/jcheng-interfaces)
- [`jcheng-system`](https://github.com/JCHENG-Robotics/jcheng-system)
- [`.github` documentation standard](https://github.com/JCHENG-Robotics/.github/blob/main/docs/documentation-standard.md)
- [`jcheng-ops`](https://github.com/JCHENG-Robotics/jcheng-ops)
