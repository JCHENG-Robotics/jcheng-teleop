"""Contract checks for the jcheng-teleop capability manifest.

The checks mirror `capability-manifest.v1.schema.json` in jcheng-interfaces
without adding a jsonschema runtime dependency.
"""

from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = yaml.safe_load((ROOT / "capability.yaml").read_text(encoding="utf-8"))

TOP_LEVEL = {
    "schema_version",
    "name",
    "version",
    "contract",
    "safety",
    "hardware_access",
    "runtime",
}
CONTRACT_HASH = (
    "sha256:e2688e9370382127d5886f3d50bfae37caed244a1eb8ce24cf27e94be44cd74f"
)


def test_top_level_fields():
    assert set(MANIFEST) == TOP_LEVEL


def test_identity_and_version():
    assert MANIFEST["schema_version"] == 1
    assert MANIFEST["name"] == "jcheng-teleop"
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", MANIFEST["version"])
    assert MANIFEST["version"] == (ROOT / "VERSION").read_text().strip()


def test_contract_hash_and_ranges():
    contract = MANIFEST["contract"]
    assert set(contract) == {"interfaces", "contract_hash", "system_api"}
    assert contract["interfaces"] == ">=0.9,<0.10"
    assert contract["system_api"] == ">=0.1,<0.2"
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", contract["contract_hash"])
    assert contract["contract_hash"] == CONTRACT_HASH


def test_safety_is_offline_and_scoped_out():
    safety = MANIFEST["safety"]
    assert set(safety) == {
        "class",
        "scopes",
        "requires_lease",
        "max_rate_hz",
        "deadman_ms",
    }
    assert safety["class"] == "offline"
    assert safety["scopes"] == []
    # Required by the v1 schema; the envelope is declared but inactive while
    # the capability is offline.
    assert safety["requires_lease"] is True
    assert safety["max_rate_hz"] == 50
    assert safety["deadman_ms"] == 300


def test_hardware_access_is_none():
    assert MANIFEST["hardware_access"] == "none"


def test_runtime_surface_is_empty():
    runtime = MANIFEST["runtime"]
    assert set(runtime) == {"ros_domains", "publishes", "subscribes"}
    assert runtime["ros_domains"] == []
    assert runtime["publishes"] == []
    assert runtime["subscribes"] == []


def test_ros_publisher_default_hash_matches_manifest():
    source = (
        ROOT
        / "ros2_ws"
        / "src"
        / "jcheng_teleop_ros"
        / "jcheng_teleop_ros"
        / "publisher.py"
    ).read_text(encoding="utf-8")
    match = re.search(r'^CONTRACT_HASH = "(sha256:[0-9a-f]{64})"$', source, re.MULTILINE)
    assert match, "publisher CONTRACT_HASH default not found"
    assert match.group(1) == MANIFEST["contract"]["contract_hash"]
