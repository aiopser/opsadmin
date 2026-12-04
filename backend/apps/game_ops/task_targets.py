"""Resolve task-ticket targets within a game project."""

from rest_framework.exceptions import PermissionDenied, ValidationError

from common.workflow.node_types import CONTROL_NODE_TYPES


def uses_zone_targets(version):
    schema = version.target_selector_schema
    return isinstance(schema, dict) and schema.get("kind") == "zone"


def zone_target_steps(version):
    if not uses_zone_targets(version):
        return []
    editable = version.target_selector_schema.get("stepOverrides", [])
    if not isinstance(editable, list):
        editable = []
    return [
        {
            "id": node["id"],
            "name": node.get("name") or node["id"],
            "allowsOverride": node.get("type") in {"api", "jenkins"}
            and node["id"] in editable,
        }
        for node in (version.graph_snapshot or {}).get("nodes", [])
        if node.get("type") not in CONTROL_NODE_TYPES
    ]


def normalize_step_targets(zone_ids, node_keys, overrides):
    selected = set(zone_ids)
    unknown = overrides.keys() - set(node_keys)
    if unknown:
        raise ValidationError({"stepZoneIds": "存在不属于当前流程版本的步骤"})
    if any(not ids or not set(ids) <= selected for ids in overrides.values()):
        raise ValidationError({"stepZoneIds": "步骤目标必须是本次所选区服的非空子集"})
    return {key: list(dict.fromkeys(overrides.get(key, zone_ids))) for key in node_keys}


def resolve_ticket_zones(version, selection, actor):
    from common.auth.rbac import verify_permission

    from .models import GameZone
    from .services import _resolve_zone_bindings

    allowed, _ = verify_permission(actor, "/api/v1/game-ops/zones", "GET")
    if not allowed:
        raise PermissionDenied("当前用户缺少区服查询权限")
    zone_ids = list(dict.fromkeys(selection["zoneIds"]))
    if not zone_ids:
        raise ValidationError({"zoneTargets": "请选择至少一个区服"})
    zones = {
        zone.zone_id: zone
        for zone in GameZone.objects.filter(
            project__code=selection["projectCode"], zone_id__in=zone_ids
        )
    }
    if len(zones) != len(zone_ids):
        raise ValidationError({"zoneTargets": "所选区服不存在或不属于当前项目"})
    nodes = zone_target_steps(version)
    overrides = selection.get("stepZoneIds", {})
    steps = normalize_step_targets(zone_ids, [node["id"] for node in nodes], overrides)
    if any(not node["allowsOverride"] and node["id"] in overrides for node in nodes):
        raise ValidationError({"stepZoneIds": "当前流程版本的部分步骤未开放独立选服"})
    bindings = _resolve_zone_bindings(list(zones.values()))
    payloads = {
        zone_id: {
            "id": zone_id,
            "name": zone.name,
            "hostId": binding.host_id,
            "hostname": binding.host.hostname,
            "host": binding.host.internal_ip or binding.host.hostname,
            "port": binding.port or zone.port,
            "deployPath": binding.deploy_path or zone.deploy_path,
        }
        for zone_id, zone in zones.items()
        for binding in (bindings[zone.pk],)
    }
    return {
        "projectCode": selection["projectCode"],
        "zoneIds": zone_ids,
        "zones": [payloads[zone_id] for zone_id in zone_ids],
        "stepZoneIds": steps,
    }


def build_ticket_execution(resolved):
    zones = {zone["id"]: zone for zone in resolved["zones"]}
    step_zones = {
        key: [zones[zone_id] for zone_id in zone_ids]
        for key, zone_ids in resolved["stepZoneIds"].items()
    }
    host_ids = sorted({zone["hostId"] for zone in zones.values()})
    return host_ids, {"gameOpsTargets": {**resolved, "stepZones": step_zones}}
