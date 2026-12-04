import hashlib
import json
import re

import yaml
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit_center.services import create_domain_audit_event

from .client import GameBackendClient, GameBackendError

from .models import (
    ConfigFileType,
    GameConfigTemplate,
    GameProject,
    GameZone,
    GameZoneBinding,
    GameZoneSyncRecord,
    ZoneSource,
)
from .serializers import (
    GameConfigTemplateSerializer,
    GameProjectSerializer,
    GameZoneSerializer,
)

VARIABLE_PATTERN = re.compile(r"\$\{([^}]+)\}")


def template_checksum(content):
    return hashlib.sha256((content or "").encode("utf-8")).hexdigest()


def _stringify_variable(value):
    """变量值统一转文本：对象/数组序列化为 JSON，保持嵌套结构可用。"""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if value is None:
        return ""
    return json.dumps(value, ensure_ascii=False)


def _resolve_zone_bindings(zones):
    """按区服解析启用中的主执行主机绑定，缺失或禁用时返回结构化错误。"""
    bindings = (
        GameZoneBinding.objects.select_related("host")
        .filter(zone__in=zones, is_primary=True)
        .order_by("zone_id", "id")
    )
    by_zone = {}
    for binding in bindings:
        by_zone.setdefault(binding.zone_id, binding)

    resolved = {}
    errors = []
    for zone in zones:
        binding = by_zone.get(zone.pk)
        if binding is None:
            errors.append(
                {
                    "zoneId": zone.zone_id,
                    "reason": "missing_binding",
                    "message": "未绑定执行主机",
                }
            )
            continue
        if not binding.enabled:
            errors.append(
                {
                    "zoneId": zone.zone_id,
                    "reason": "binding_disabled",
                    "message": f"绑定主机 {binding.host.hostname} 已禁用",
                }
            )
            continue
        if binding.host.status != "active":
            errors.append(
                {
                    "zoneId": zone.zone_id,
                    "reason": "host_unavailable",
                    "message": f"绑定主机 {binding.host.hostname} 不可用",
                }
            )
            continue
        resolved[zone.pk] = binding

    if errors:
        detail = "；".join(f"{item['zoneId']}：{item['message']}" for item in errors)
        raise ValidationError(
            {"zoneIds": f"区服主机绑定检查未通过（{detail}）", "zoneErrors": errors}
        )
    return resolved


def config_template_values(template, zone, overrides=None, allocated_ports=None):
    from .ports import binding_ports

    values = {
        str(variable.get("key") or "").strip(): _stringify_variable(
            variable.get("defaultValue")
        )
        for variable in (template.variables or [])
        if str(variable.get("key") or "").strip()
    }
    primary_binding = (
        GameZoneBinding.objects.filter(zone=zone, is_primary=True, enabled=True)
        .select_related("host")
        .first()
    )
    values.update(
        {
            str(key): _stringify_variable(value)
            for key, value in (overrides or {}).items()
            if not str(key).startswith("zone.")
        }
    )
    values.update(
        {
            "zone.id": zone.zone_id,
            "zone.name": zone.name,
            "zone.host": zone.host,
            "zone.ip": primary_binding.host.internal_ip if primary_binding else "",
            "zone.port": str(zone.port or ""),
            "zone.environment": zone.environment,
            "zone.deployPath": zone.deploy_path,
        }
    )
    reserved = (
        binding_ports(primary_binding) if allocated_ports is None else allocated_ports
    )
    policy_keys = (
        (template.port_policy or zone.project.port_policy or {})
        .get("offsets", {})
        .keys()
    )
    if policy_keys - reserved.keys():
        files = template.files or [
            {"filePath": template.file_path, "content": template.content}
        ]
        used = {
            key.strip()
            for entry in files
            for key in VARIABLE_PATTERN.findall(
                f"{entry['filePath']}\n{entry['content']}"
            )
        }
        missing_ports = sorted(used & (policy_keys - reserved.keys()))
        if missing_ports:
            raise ValidationError({"overrides": f"区服尚未预留端口：{', '.join(missing_ports)}"})
    values.update({key: str(port) for key, port in reserved.items()})

    missing = [
        variable.get("key")
        for variable in (template.variables or [])
        if variable.get("required") and not values.get(str(variable.get("key") or ""))
    ]
    if missing:
        raise ValidationError({"overrides": f"缺少必填变量：{', '.join(missing)}"})
    for variable in template.variables or []:
        key = variable.get("key", "")
        kind = variable.get("valueType", "string")
        value = values.get(key)
        if not value or key.startswith("zone."):
            continue
        valid = (
            kind == "string"
            or (kind == "integer" and re.fullmatch(r"-?[0-9]+", value))
            or (kind == "boolean" and value in ("true", "false"))
            or (kind == "enum" and value in variable.get("options", []))
        )
        if not valid:
            raise ValidationError({"overrides": f"变量「{key}」不符合定义的类型或选项"})
    return values


def substitute_config_variables(content, values):
    def replace(match):
        key = match.group(1).strip()
        if key not in values:
            raise ValidationError({"overrides": f"未定义的模板变量：{key}"})
        return values[key]

    return VARIABLE_PATTERN.sub(replace, content or "")


def render_template_content(template, zone, overrides=None):
    return substitute_config_variables(
        template.content, config_template_values(template, zone, overrides)
    )


def validate_config_relative_path(value):
    if (
        not value
        or any(part in ("", ".", "..") for part in value.split("/"))
        or re.search(r"[\\:\x00-\x1f]", value)
    ):
        raise ValidationError({"filePath": "请使用相对文件路径，且路径中不能包含上级目录"})


def config_file_validation_error(file_type, content):
    try:
        if file_type == ConfigFileType.JSON:
            json.loads(content)
        elif file_type == ConfigFileType.YAML:
            for _ in yaml.compose_all(content, Loader=yaml.SafeLoader):
                pass
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        mark = getattr(exc, "problem_mark", None)
        line = mark.line + 1 if mark else getattr(exc, "lineno", None)
        return f"{file_type.upper()} 格式有误" + (f"（第 {line} 行）" if line else "")
    return ""


def render_config_template_files(template, zone, overrides=None, allocated_ports=None):
    values = config_template_values(template, zone, overrides, allocated_ports)
    entries = template.files or [
        {
            "filePath": template.file_path,
            "fileType": template.file_type,
            "content": template.content,
        }
    ]
    rendered = []
    paths = set()
    for entry in entries:
        path = entry["filePath"]
        if template.files:
            path = substitute_config_variables(path, values)
            validate_config_relative_path(path)
        if path in paths:
            raise ValidationError({"files": f"渲染后的文件路径重复：{path}"})
        paths.add(path)
        content = substitute_config_variables(entry["content"], values)
        rendered.append(
            {
                "filePath": path,
                "fileType": entry["fileType"],
                "content": content,
                "checksum": template_checksum(content),
                "validationError": config_file_validation_error(
                    entry["fileType"], content
                ),
            }
        )
    return rendered


def preview_zones(project):
    """拉取游戏后台区服数据用于预览，不写入数据库。"""
    backend = dict(project.backend_config or {})
    has_base_url = bool(str(backend.get("baseUrl") or "").strip())
    if not has_base_url and not backend.get("zoneListEndpointId"):
        raise GameBackendError("请先配置同步接口（集成资源 API）或游戏后台 Base URL")
    return GameBackendClient(project).fetch_zones()


@transaction.atomic
def sync_zones(project, actor, request=None):
    started_at = timezone.now()
    record = GameZoneSyncRecord.objects.create(
        project=project,
        status=GameZoneSyncRecord.Status.RUNNING,
        started_at=started_at,
    )
    backend = dict(project.backend_config or {})
    remote_zones = None
    error_message = ""

    if str(backend.get("baseUrl") or "").strip() or backend.get("zoneListEndpointId"):
        try:
            remote_zones = GameBackendClient(project).fetch_zones()
        except GameBackendError as exc:
            error_message = str(exc)

    if remote_zones is None and error_message:
        record.status = GameZoneSyncRecord.Status.FAILED
        record.finished_at = timezone.now()
        record.message = error_message
        record.save()
        create_domain_audit_event(
            actor=actor,
            action="game_ops.zone.sync",
            resource_type="game_ops_project",
            resource_id=project.code,
            after={"status": record.status, "message": error_message},
            request=request,
            domain="ops",
        )
        return record

    created = 0
    updated = 0
    if remote_zones is None:
        # 未配置游戏后台时保留本地快照，仅刷新同步时间。
        for zone in GameZone.objects.filter(project=project):
            zone.synced_at = started_at
            zone.source = ZoneSource.API
            zone.save(update_fields=["synced_at", "source", "updated_at"])
            updated += 1
    else:
        seen_ids = set()
        for item in remote_zones:
            zone_id = item["id"]
            seen_ids.add(zone_id)
            environment = item.get("environment") or project.environment
            if environment not in {"prod", "staging", "test"}:
                environment = project.environment
            _, was_created = GameZone.objects.update_or_create(
                project=project,
                zone_id=zone_id,
                defaults={
                    "name": item["name"],
                    "host": item.get("host", ""),
                    "deploy_path": item.get("deployPath", ""),
                    "port": item.get("port"),
                    "environment": environment,
                    "game_status": item.get("gameStatus", "unknown"),
                    "source": ZoneSource.API,
                    "synced_at": started_at,
                    "health_status": "healthy",
                    "online_players": item.get("onlinePlayers", 0),
                    "game_version": item.get("gameVersion", ""),
                },
            )
            if was_created:
                created += 1
            else:
                updated += 1

        GameZone.objects.filter(project=project).exclude(zone_id__in=seen_ids).update(
            source=ZoneSource.UNAVAILABLE,
            updated_at=timezone.now(),
        )

    record.status = GameZoneSyncRecord.Status.SUCCEEDED
    record.finished_at = timezone.now()
    record.total = len(remote_zones) if remote_zones is not None else created + updated
    record.created = created
    record.updated = updated
    if remote_zones is None:
        record.message = "未配置游戏后台地址，已刷新本地快照时间"
    elif remote_zones:
        record.message = "区服快照已从游戏后台同步"
    else:
        record.message = "游戏后台返回 0 个区服，请检查应用 ID、区服命令和接口配置"
    record.save()

    create_domain_audit_event(
        actor=actor,
        action="game_ops.zone.sync",
        resource_type="game_ops_project",
        resource_id=project.code,
        after={
            "total": record.total,
            "created": record.created,
            "updated": record.updated,
        },
        request=request,
        domain="ops",
    )
    return record


def test_connection(project, actor, request=None):
    backend = dict(project.backend_config or {})
    base_url = str(backend.get("baseUrl") or "").strip()
    zone_endpoint_id = backend.get("zoneListEndpointId")
    connected = False
    message = ""

    if base_url or zone_endpoint_id:
        try:
            result = GameBackendClient(project).health()
            connected = result.get("status") == "ok"
            message = result.get("message") or ("游戏后台连接正常" if connected else "游戏后台连接失败")
        except GameBackendError as exc:
            message = str(exc)
    else:
        message = "请先配置同步接口（集成资源 API）或游戏后台 Base URL"

    backend["connected"] = connected
    backend["lastError"] = "" if connected else message
    backend["lastCheckedAt"] = timezone.now().strftime("%Y-%m-%d %H:%M:%S")
    project.backend_config = backend
    project.save(update_fields=["backend_config", "updated_at"])

    create_domain_audit_event(
        actor=actor,
        action="game_ops.project.test_connection",
        resource_type="game_ops_project",
        resource_id=project.code,
        after={"baseUrl": base_url, "connected": connected, "message": message},
        request=request,
        domain="ops",
    )
    return {
        "connected": connected,
        "lastCheckedAt": backend["lastCheckedAt"],
        "message": message,
    }


def get_project(code):
    try:
        return GameProject.objects.get(code=code)
    except GameProject.DoesNotExist as exc:
        raise NotFound("游戏项目不存在") from exc


def get_zone(project, zone_id):
    try:
        return GameZone.objects.get(project=project, zone_id=zone_id)
    except GameZone.DoesNotExist as exc:
        raise NotFound("区服不存在") from exc


def bootstrap_payload():
    projects = list(GameProject.objects.all().order_by("code"))
    zones = list(
        GameZone.objects.select_related("project")
        .prefetch_related("bindings__host")
        .all()
        .order_by("project__code", "zone_id")
    )
    config_templates = list(
        GameConfigTemplate.objects.all().order_by("-updated_at", "-id")
    )

    synced_at = max((zone.synced_at for zone in zones if zone.synced_at), default=None)
    return {
        "projects": GameProjectSerializer(projects, many=True).data,
        "zones": GameZoneSerializer(zones, many=True).data,
        "configTemplates": GameConfigTemplateSerializer(
            config_templates, many=True
        ).data,
        "syncedAt": synced_at.strftime("%Y-%m-%d %H:%M:%S") if synced_at else "",
        "stats": overview_stats(),
    }


def overview_stats():
    return {
        "projectCount": GameProject.objects.count(),
        "zoneCount": GameZone.objects.count(),
        "pendingOpenCount": GameZone.objects.filter(game_status="pending_open").count(),
        "templateCount": GameConfigTemplate.objects.count(),
    }
