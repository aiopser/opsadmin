import pytest
from types import SimpleNamespace
from rest_framework.exceptions import ValidationError

from apps.game_ops.task_targets import (
    build_ticket_execution,
    normalize_step_targets,
    zone_target_steps,
)


def test_step_targets_keep_distinct_zones_and_inherit_by_default():
    assert normalize_step_targets(
        ["101", "102"], ["stop", "start"], {"start": ["102"]}
    ) == {"stop": ["101", "102"], "start": ["102"]}


@pytest.mark.parametrize(
    "overrides", [{"start": []}, {"start": ["103"]}, {"unknown": ["101"]}]
)
def test_step_targets_reject_invalid_overrides(overrides):
    with pytest.raises(ValidationError):
        normalize_step_targets(["101", "102"], ["start"], overrides)


def test_execution_payload_deduplicates_hosts_without_losing_zone_scope():
    host_ids, inputs = build_ticket_execution(
        {
            "zones": [{"id": "101", "hostId": 4}, {"id": "102", "hostId": 4}],
            "stepZoneIds": {"start": ["102"]},
        }
    )
    assert host_ids == [4]
    assert inputs["gameOpsTargets"]["stepZones"]["start"] == [
        {"id": "102", "hostId": 4}
    ]


def test_step_override_requires_opt_in_and_supported_resource():
    version = SimpleNamespace(
        target_selector_schema={"kind": "zone", "stepOverrides": ["stop", "script"]},
        graph_snapshot={
            "nodes": [
                {"id": "start", "type": "start"},
                {"id": "stop", "name": "停服", "type": "api"},
                {"id": "verify", "type": "api"},
                {"id": "script", "type": "script"},
            ]
        },
    )
    assert zone_target_steps(version) == [
        {"id": "stop", "name": "停服", "allowsOverride": True},
        {"id": "verify", "name": "verify", "allowsOverride": False},
        {"id": "script", "name": "script", "allowsOverride": False},
    ]
