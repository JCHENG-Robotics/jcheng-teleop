# License review — jcheng-teleop

> Status: original code and documentation are **MIT** (owner decision,
> 2027-01-01); see [LICENSE](LICENSE). The third-party questions in section 4
> remain open.

## 1. Current facts

| Item | Fact |
|---|---|
| `LICENSE` file | MIT, `Copyright (c) 2026 Kewei (Jericho) Cheng` |
| Code in v0.3.0 | Python package (ROS-free core, adapters, CLI), tests and a shell gate; no third-party code copied |
| Runtime dependencies | `PyYAML` (MIT) |
| Test dependencies | `pytest` (MIT), `PyYAML` (MIT) |
| Operator input adapter | outside the repository and not distributed here |
| Recordings | outside the repository; each carries its own license |
| Vendor code or assets | none copied |

## 2. Decision

MIT covers this repository's original code and documentation. Two points were
not decided with it:

1. How operator input adapters and session records are licensed and surfaced;
   they are not part of this repository and MIT does not cover them.
2. Whether a `THIRD_PARTY_NOTICES.md` is required once ROS 2 packages enter
   the M2 runtime.

## 3. Third-party inventory (to verify at M1/M2)

| Dependency | Use | Known/probable license | Risk |
|---|---|---|---|
| Python standard library | M1 core | PSF | Low |
| pytest | tests only | MIT | Low |
| PyYAML | manifest parsing | MIT | Low |
| ROS 2 Jazzy | M2 runtime (default) | Apache-2.0 | Low; keep notices |
| ROS 2 Humble | ArmPi compatibility build | Apache-2.0 | Low; keep notices |
| CycloneDDS | M2 RMW (system-provided) | EPL-2.0 / EDL | Medium; no vendoring |
| Gamepad/SDL client library | operator-side adapter, not adopted | per library | Medium; must stay out of the repository |
| Session recordings | outside the repository | per record | Must not enter git |

## 4. Open questions

- [x] Confirm the copyright holder and year — `Kewei (Jericho) Cheng`, 2026.
- [x] Confirm MIT for this capability repository.
- [ ] Define how the operator-side input adapter is licensed and recorded.
- [ ] Decide the notice requirement for the ROS 2 runtime stack.
- [x] Record the ecosystem-wide decision in `.github/docs/license-review.md`.

## 5. Related

- [`.github/docs/license-review.md`](https://github.com/JCHENG-Robotics/.github/blob/main/docs/license-review.md)
- [Acceptance report](ACCEPTANCE.md)
- [README](README.md)
