import hashlib
import json

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.cmdb.models import AssetHost
from .models import (
    GameConfigTemplate,
    GameProject,
    GameZone,
    GameZoneBinding,
    GameZonePortBlock,
)

DEFAULT_PORT_START = 20000
DEFAULT_PORT_END = 20999


def calculate_port_block(rule, occupied):
    ranges = sorted(occupied)
    cursor = 0
    size = rule["blockSize"]
    for start in range(rule["start"], rule["end"] - size + 2, size):
        end = start + size - 1
        while cursor < len(ranges) and ranges[cursor][1] < start:
            cursor += 1
        if cursor < len(ranges) and ranges[cursor][0] <= end:
            continue
        return {
            "start": start,
            "end": end,
            "ports": {key: start + offset for key, offset in rule["offsets"].items()},
        }
    raise ValidationError({"portPolicy": "该主机没有可用的连续端口段"})


def _block_data(block):
    return {"start": block.start, "end": block.end, "ports": block.ports}


def _confirmation(project, zone, host, template, block):
    return hashlib.sha256(
        json.dumps(
            [project.pk, zone.pk, host.pk, getattr(template, "pk", None), block],
            sort_keys=True,
        ).encode()
    ).hexdigest()


def preview_port_block(project, zone, host, binding_id=None, template=None):
    existing = GameZonePortBlock.objects.filter(
        host=host, zone=zone, template=template
    ).first()
    if existing:
        return {**_block_data(existing), "existing": True, "confirmation": ""}
    project_rule = project.port_policy or {}
    if template is not None:
        rule = {
            "start": project_rule.get("start", DEFAULT_PORT_START),
            "end": project_rule.get("end", DEFAULT_PORT_END),
            **template.port_policy,
        }
    else:
        rule = project_rule
    if not rule:
        raise ValidationError({"portPolicy": "当前项目使用手填端口"})
    blocks = list(
        GameZonePortBlock.objects.filter(host=host).values_list("start", "end")
    )
    manual = (
        GameZoneBinding.objects.filter(host=host, port__isnull=False)
        .exclude(pk=binding_id)
        .values_list("port", flat=True)
    )
    block = calculate_port_block(rule, [*blocks, *((port, port) for port in manual)])
    confirmation = _confirmation(project, zone, host, template, block)
    return {**block, "existing": False, "confirmation": confirmation}


@transaction.atomic
def save_binding_with_ports(save, attrs, instance=None):
    confirmation = attrs.pop("portConfirmation", "")
    host = AssetHost.objects.select_for_update().get(pk=attrs["host"].pk)
    attrs["host"] = host
    if host.status != AssetHost.HostStatus.ACTIVE:
        raise ValidationError({"hostId": "主机不可用"})
    project = GameProject.objects.select_for_update().get(pk=attrs["project"].pk)
    attrs["project"] = project
    zone = GameZone.objects.select_for_update().get(
        pk=attrs["zone"].pk, project=project
    )
    attrs["zone"] = zone
    primary = attrs.get("is_primary", getattr(instance, "is_primary", True))
    enabled = attrs.get("enabled", getattr(instance, "enabled", True))
    manual_port = attrs.get("port", getattr(instance, "port", None))
    if (
        primary
        and GameZoneBinding.objects.filter(zone=zone, is_primary=True)
        .exclude(pk=getattr(instance, "pk", None))
        .exists()
    ):
        raise ValidationError({"isPrimary": "该区服已存在主绑定"})
    if project.port_policy and primary and enabled and confirmation:
        preview = preview_port_block(project, zone, host, getattr(instance, "pk", None))
        if not preview["existing"]:
            if confirmation != preview["confirmation"]:
                raise ValidationError({"portConfirmation": "请重新预览并确认可用端口段"})
            GameZonePortBlock.objects.create(
                zone=zone,
                host=host,
                start=preview["start"],
                end=preview["end"],
                ports=preview["ports"],
            )
        if manual_port and not preview["start"] <= manual_port <= preview["end"]:
            raise ValidationError({"port": "手填端口须位于预留段内，或清空该字段"})
    elif (
        manual_port
        and GameZonePortBlock.objects.filter(
            host=host, start__lte=manual_port, end__gte=manual_port
        )
        .exclude(zone=zone)
        .exists()
    ):
        raise ValidationError({"port": "该端口已被其他区服预留"})
    return save(attrs)


def binding_ports(binding):
    if not binding:
        return {}
    block = GameZonePortBlock.objects.filter(
        zone_id=binding.zone_id, host_id=binding.host_id, template__isnull=True
    ).first()
    return block.ports if block else {}


def _template_host(zone):
    binding = (
        GameZoneBinding.objects.filter(
            zone=zone,
            is_primary=True,
            enabled=True,
            host__status=AssetHost.HostStatus.ACTIVE,
        )
        .select_related("host")
        .first()
    )
    if binding is None:
        raise ValidationError({"zoneId": "请先为区服设置启用且可用的主机绑定"})
    return binding.host


def preview_template_ports(template, zone):
    return preview_port_block(
        zone.project, zone, _template_host(zone), template=template
    )


@transaction.atomic
def reserve_template_ports(template, zone, confirmation, overrides):
    from .services import render_config_template_files

    host = AssetHost.objects.select_for_update().get(pk=_template_host(zone).pk)
    project = GameProject.objects.select_for_update().get(pk=zone.project_id)
    zone = GameZone.objects.select_for_update().get(pk=zone.pk)
    template = GameConfigTemplate.objects.select_for_update().get(pk=template.pk)
    if not template.port_policy or (
        template.project_id and template.project_id != project.pk
    ):
        raise ValidationError({"portPolicy": "模板已变更，请重新预览"})
    if _template_host(zone).pk != host.pk:
        raise ValidationError({"zoneId": "主机绑定已变更，请重新预览"})
    preview = preview_port_block(project, zone, host, template=template)
    block = {key: preview[key] for key in ("start", "end", "ports")}
    if confirmation != _confirmation(project, zone, host, template, block):
        raise ValidationError({"portConfirmation": "可用端口段已变化，请重新预览"})
    files = render_config_template_files(
        template, zone, overrides, allocated_ports=preview["ports"]
    )
    if any(file["validationError"] for file in files):
        raise ValidationError({"files": "请先修正渲染文件的格式错误"})
    if not preview["existing"]:
        GameZonePortBlock.objects.create(
            zone=zone,
            host=host,
            template=template,
            start=preview["start"],
            end=preview["end"],
            ports=preview["ports"],
        )
    return {**preview, "existing": True, "confirmation": ""}, files
