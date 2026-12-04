"""游戏后台 HTTP 适配器。

安全约束沿用 Consul 客户端：
- 只允许 HTTP(S) 主机地址，禁止凭据、路径和查询参数
- 校验 DNS 解析结果，拒绝链路本地和云元数据地址
- 关闭环境代理、禁止重定向、限制超时和响应体大小
- 错误信息不返回上游响应正文
"""

import hashlib
import hmac
import ipaddress
import json
import socket
import time
from urllib.parse import urlsplit

import requests
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.cmdb.crypto import decrypt_secret
from apps.cmdb.credentials import check_secret_ref
from apps.cmdb.models import CredentialRef
from apps.consul.client import blocked_address, validate_endpoint

from .models import GameProject

MAX_RESPONSE_BYTES = 4 * 1024 * 1024
DEFAULT_ZONES_PATH = "/zones"
DEFAULT_HEALTH_PATH = "/health"
DEFAULT_COMMAND_PATH = "/command"
DEFAULT_ZONE_LIST_COMMAND = "GetGameAreaList"

VALID_GAME_STATUSES = {
    "running",
    "pending_open",
    "maintaining",
    "merged",
    "unknown",
}

# 命令接口的游戏区服 state 枚举（可由 backend_config.zoneStateMap 覆盖）
DEFAULT_ZONE_STATE_MAP = {
    "0": "unknown",
    "1": "pending_open",
    "2": "running",
    "3": "maintaining",
    "4": "running",
}


class GameBackendError(Exception):
    pass


def _as_zone_list(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "list", "zones", "items", "records"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                nested = _as_zone_list(value)
                if nested:
                    return nested
    return []


def _zone_field(item, *names, default=""):
    for name in names:
        if name in item and item[name] not in (None, ""):
            return item[name]
    return default


def _normalize_zone(item, state_map=None):
    if not isinstance(item, dict):
        return None

    # 命令接口的 id 为游戏后台区服主键；serverIndex 仅作为兜底，避免多中心下区服号重复。
    zone_id = str(
        _zone_field(item, "id", "serverIndex", "zoneId", "zone_id", "zoneCode")
    ).strip()
    name = str(
        _zone_field(item, "name", "zoneName", "zone_name", default=zone_id)
    ).strip()
    if not zone_id:
        return None

    port = _zone_field(item, "port", "gamePort", "game_port", default=None)
    try:
        port = int(port) if port not in (None, "") else None
    except (TypeError, ValueError):
        port = None

    raw_status = _zone_field(
        item, "state", "gameStatus", "game_status", "status", default="unknown"
    )
    raw_status = str(raw_status).strip()
    game_status = (state_map or {}).get(raw_status, raw_status)
    if game_status not in VALID_GAME_STATUSES:
        game_status = "unknown"

    return {
        "id": zone_id,
        "name": name,
        "host": str(_zone_field(item, "host", "hostname", "ip", default="")),
        "deployPath": str(
            _zone_field(item, "deployPath", "deploy_path", "path", default="")
        ),
        "port": port,
        "environment": str(_zone_field(item, "environment", "env", default="prod")),
        "gameStatus": game_status,
        "source": "api",
        "onlinePlayers": int(
            _zone_field(item, "onlinePlayers", "online_players", default=0) or 0
        ),
        "gameVersion": str(
            _zone_field(item, "gameVersion", "game_version", "version", default="")
        ),
    }


class GameBackendClient:
    def __init__(self, project: GameProject):
        self.project = project
        self.config = dict(project.backend_config or {})

    def _endpoint(self):
        raw = str(self.config.get("baseUrl") or "").strip()
        if not raw:
            raise GameBackendError("游戏后台 Base URL 未配置")
        try:
            endpoint = validate_endpoint(raw)
        except ValidationError as exc:
            raise GameBackendError(
                str(exc.detail[0] if getattr(exc, "detail", None) else exc)
            ) from exc

        host = urlsplit(endpoint).hostname
        try:
            for item in socket.getaddrinfo(
                host, urlsplit(endpoint).port or 443, type=socket.SOCK_STREAM
            ):
                address = ipaddress.ip_address(item[4][0])
                if blocked_address(address):
                    raise GameBackendError("游戏后台地址解析到不允许访问的网络地址")
        except GameBackendError:
            raise
        except OSError as exc:
            raise GameBackendError("无法解析游戏后台主机，请检查 DNS 和地址配置") from exc

        return endpoint

    def _credential(self):
        ref = str(self.config.get("credentialRef") or "").strip()
        if not ref:
            return None

        credential = CredentialRef.objects.filter(name=ref, is_active=True).first()
        if credential is None:
            raise GameBackendError("游戏后台凭据引用不存在或已停用")

        if credential.encrypted_secret:
            return decrypt_secret(credential.encrypted_secret)

        secret_ref = credential.secret_ref or ""
        if not secret_ref:
            return None
        try:
            check_secret_ref(secret_ref)
        except ValueError as exc:
            raise GameBackendError(str(exc)) from exc

        if secret_ref.startswith("env:"):
            import os

            value = os.environ.get(secret_ref[4:])
            if not value:
                raise GameBackendError("游戏后台凭据环境变量未配置")
            return value
        if secret_ref.startswith("file:"):
            from pathlib import Path

            return Path(secret_ref[5:]).read_text(encoding="utf-8").strip()
        raise GameBackendError("游戏后台凭据类型暂不支持")

    def _headers(self):
        auth_type = self.config.get("authType") or "none"
        if auth_type == "none":
            return {}

        secret = self._credential()
        if not secret:
            return {}

        if auth_type == "aksk":
            if ":" not in secret:
                raise GameBackendError("AK/SK 凭据格式应为 access_key:secret_key")
            access_key, secret_key = secret.split(":", 1)
            timestamp = str(int(time.time()))
            signature = hmac.new(
                secret_key.encode(), timestamp.encode(), hashlib.sha256
            ).hexdigest()
            return {
                "X-Access-Key": access_key,
                "X-Timestamp": timestamp,
                "X-Signature": signature,
            }

        return {"Authorization": f"Bearer {secret}"}

    def _path(self, path):
        value = str(path or "").strip()
        if not value.startswith("/") or "//" in value or "://" in value:
            raise GameBackendError("游戏后台接口路径必须以 / 开头且不能包含完整 URL")
        return value

    def request(self, method, path, payload=None):
        endpoint = self._endpoint()
        timeout_seconds = max(1, int(self.config.get("timeoutSeconds") or 10))
        retry_count = max(0, min(3, int(self.config.get("retryCount") or 0)))
        verify_tls = bool(self.config.get("tlsVerify", True))
        headers = {"Accept": "application/json", **self._headers()}

        last_error = None
        for attempt in range(retry_count + 1):
            session = requests.Session()
            session.trust_env = False
            try:
                response = session.request(
                    method,
                    endpoint + self._path(path),
                    headers=headers,
                    json=payload,
                    timeout=(3, timeout_seconds),
                    allow_redirects=False,
                    verify=verify_tls,
                )
                if len(response.content) > MAX_RESPONSE_BYTES:
                    raise GameBackendError("游戏后台响应内容超过大小限制")
                if not 200 <= response.status_code < 300:
                    raise GameBackendError(f"游戏后台请求失败（HTTP {response.status_code}）")
                if not response.content or not response.content.strip():
                    return {}
                try:
                    return response.json()
                except json.JSONDecodeError as exc:
                    raise GameBackendError("游戏后台返回内容不是合法 JSON") from exc
            except requests.Timeout as exc:
                last_error = GameBackendError("游戏后台请求超时")
            except requests.RequestException as exc:
                last_error = GameBackendError("无法连接游戏后台，请检查地址、网络和证书")
            except GameBackendError as exc:
                last_error = exc
            finally:
                session.close()

            if attempt < retry_count:
                time.sleep(0.2 * (attempt + 1))

        raise last_error or GameBackendError("游戏后台请求失败")

    def _zone_state_map(self):
        state_map = dict(DEFAULT_ZONE_STATE_MAP)
        configured = self.config.get("zoneStateMap")
        if isinstance(configured, dict):
            state_map.update(
                {
                    str(key).strip(): str(value).strip()
                    for key, value in configured.items()
                    if str(value).strip() in VALID_GAME_STATUSES
                }
            )
        return state_map

    def _is_command_mode(self):
        style = str(self.config.get("apiStyle") or "").strip().lower()
        if style == "command":
            return True
        if style == "rest":
            return False
        # 兼容旧配置：显式配置了命令名，或区服接口路径指向 /command。
        if self.config.get("zoneListCommand"):
            return True
        return str(self.config.get("zonesPath") or "").strip().endswith("/command")

    def _uses_zone_endpoint(self):
        """区服同步改为引用集成资源 API（backend_config.zoneListEndpointId）。"""
        return bool(self.config.get("zoneListEndpointId"))

    def _fetch_zones_via_endpoint(self, endpoint_id, app_id):
        """按集成资源 API 同步区服：资源自带认证/成功判定/输出提取，
        body 支持 {{ inputs.appId }} 注入，输出提取变量 zones 优先于响应体信封解析。"""
        from apps.automation.models import ApiEndpoint
        from apps.jobs.node_executors import NodeExecutionError, execute_api_endpoint

        endpoint = ApiEndpoint.objects.filter(pk=endpoint_id, is_active=True).first()
        if endpoint is None:
            raise GameBackendError("区服同步接口（集成资源 API）不存在或已停用")

        context = {
            "inputs": {"appId": app_id, "projectCode": self.project.code},
            "system": {},
            "nodes": {},
        }
        try:
            result = execute_api_endpoint(endpoint, context)
        except NodeExecutionError as exc:
            raise GameBackendError(f"区服同步接口调用失败：{exc}") from exc
        except Exception as exc:  # noqa: BLE001 - 转换为业务错误提示
            raise GameBackendError(f"区服同步接口调用异常：{exc}") from exc

        payload = result.get("zones")
        if payload is None:
            payload = result.get("body")
        items = _as_zone_list(payload)
        if app_id:
            items = [
                item
                for item in items
                if not isinstance(item, dict)
                or not item.get("appId")
                or str(item.get("appId")) == app_id
            ]
        return items

    def fetch_zones(self):
        state_map = self._zone_state_map()
        app_id = str(self.config.get("appId") or self.project.code).strip()

        if self._uses_zone_endpoint():
            items = self._fetch_zones_via_endpoint(
                int(self.config.get("zoneListEndpointId")), app_id
            )
        elif self._is_command_mode():
            path = (
                self.config.get("commandPath")
                or self.config.get("zonesPath")
                or DEFAULT_COMMAND_PATH
            )
            command = str(
                self.config.get("zoneListCommand") or DEFAULT_ZONE_LIST_COMMAND
            ).strip()
            param = self.config.get("zoneListParam")
            payload = self.request(
                "POST",
                path,
                {
                    "appId": app_id,
                    "cmd": command,
                    "param": param if isinstance(param, dict) else {},
                },
            )
            if isinstance(payload, dict) and payload.get("code") not in (
                None,
                0,
                "0",
                200,
                "200",
            ):
                raise GameBackendError(str(payload.get("message") or "游戏后台命令执行失败"))
            items = _as_zone_list(payload)
            if app_id:
                items = [
                    item
                    for item in items
                    if not isinstance(item, dict)
                    or not item.get("appId")
                    or str(item.get("appId")) == app_id
                ]
        else:
            path = self.config.get("zonesPath") or DEFAULT_ZONES_PATH
            items = _as_zone_list(self.request("GET", path))

        zones = [_normalize_zone(item, state_map) for item in items]
        return [zone for zone in zones if zone]

    def health(self):
        checked_at = timezone.now().strftime("%Y-%m-%d %H:%M:%S")

        if self._uses_zone_endpoint() or self._is_command_mode():
            zones = self.fetch_zones()
            message = "" if zones else "调用成功但未返回区服，请检查应用 ID、区服命令或同步接口的输出提取"
            return {
                "status": "ok" if zones else "unknown",
                "message": message,
                "checkedAt": checked_at,
            }

        path = self.config.get("healthPath") or DEFAULT_HEALTH_PATH
        try:
            payload = self.request("GET", path)
        except GameBackendError:
            # 很多游戏后台没有独立健康检查接口，退化为区服列表可用性检测。
            self.fetch_zones()
            payload = {"status": "ok"}
        return {
            "status": "ok" if isinstance(payload, (dict, list)) else "unknown",
            "checkedAt": checked_at,
        }

    def fetch_metrics(self):
        path = self.config.get("metricsPath") or "/metrics"
        return self.request("GET", path)
