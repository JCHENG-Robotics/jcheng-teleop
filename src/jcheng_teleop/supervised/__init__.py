"""M6 supervised-session authorization and offline preflight."""

from .authorization import SCHEMA, SupervisedAuthorization, SupervisedError
from .preflight import PreflightReport, run_preflight

__all__ = [
    "SCHEMA",
    "PreflightReport",
    "SupervisedAuthorization",
    "SupervisedError",
    "run_preflight",
]
