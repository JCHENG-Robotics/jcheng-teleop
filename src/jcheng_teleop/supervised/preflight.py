"""Offline M6 preflight: validate a session authorization.

Preflight never contacts the system, the robot or a device, so it says nothing
about hardware readiness. A passing authorization means "the paperwork and
profile are consistent", not "motion is allowed": the system gateway decides
that from live state, the lease and the safety supervisor.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..core.profile import ResolvedProfile
from .authorization import SupervisedAuthorization, SupervisedError

@dataclass(frozen=True)
class PreflightReport:
    status: str                  # "authorized" | "refused"
    errors: tuple[str, ...]
    authorization_hash: str
    session: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "jcheng.teleop.preflight.v2",
            "status": self.status,
            "errors": list(self.errors),
            "authorization_hash": self.authorization_hash,
            "session": self.session,
        }


def run_preflight(
    authorization: SupervisedAuthorization,
    profile: ResolvedProfile,
    *,
    contract_hash: str,
    now: datetime,
) -> PreflightReport:
    errors: tuple[str, ...] = ()
    try:
        authorization.validate(
            profile=profile, contract_hash=contract_hash, now=now
        )
    except SupervisedError as exc:
        errors = exc.problems
    session = {
        "session_id": authorization.session_id,
        "operator_id": authorization.operator_id,
        "supervisor_id": authorization.supervisor_id,
        "authorization_ref": authorization.authorization_ref,
        "profile_id": authorization.profile_id,
        "profile_hash": authorization.profile_hash,
        "contract_hash": authorization.contract_hash,
        "motion_scope": list(authorization.motion_scope),
        "max_velocity_rad_s": authorization.max_velocity_rad_s,
        "issued_at": authorization.issued_at,
        "expires_at": authorization.expires_at,
    }
    return PreflightReport(
        status="refused" if errors else "authorized",
        errors=errors,
        authorization_hash=authorization.record_hash(),
        session=session,
    )
