from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.game_ops.models import (
    ConfigFileType,
    Environment,
    GameConfigTemplate,
    GameProject,
    GameZone,
)


PROJECTS = [
    {
        "code": "aola",
        "name": "王者传奇",
        "owner": "ops",
        "environment": Environment.PROD,
        "backend": {
            "baseUrl": "https://game-api.example.com",
            "authType": "bearer",
            "credentialRef": "game-api-prod",
            "timeoutSeconds": 10,
            "retryCount": 1,
            "tlsVerify": True,
            "connected": True,
            "lastCheckedAt": "",
        },
        "capabilities": [
            {
                "key": "zone_query",
                "label": "查询区服",
                "supported": True,
                "mode": "api",
                "resource": "/zones",
                "version": "-",
            },
            {
                "key": "status_query",
                "label": "状态查询",
                "supported": True,
                "mode": "api",
                "resource": "/zones/{id}/status",
                "version": "-",
            },
            {
                "key": "open",
                "label": "开服",
                "supported": True,
                "mode": "workflow",
                "resource": "game_open",
                "version": "v1.8",
            },
            {
                "key": "close",
                "label": "关服",
                "supported": True,
                "mode": "workflow",
                "resource": "game_close",
                "version": "v1.6",
            },
            {
                "key": "restart",
                "label": "重启",
                "supported": True,
                "mode": "script",
                "resource": "restart_game.sh",
                "version": "-",
            },
            {
                "key": "merge",
                "label": "合服",
                "supported": False,
                "mode": "none",
                "resource": "-",
                "version": "-",
            },
            {
                "key": "release",
                "label": "版本发布",
                "supported": True,
                "mode": "workflow",
                "resource": "game_deploy",
                "version": "v2.0",
            },
        ],
    },
    {
        "code": "aoqi",
        "name": "梦幻西游",
        "owner": "ops",
        "environment": Environment.PROD,
        "backend": {
            "baseUrl": "https://aoqi-api.example.com",
            "authType": "bearer",
            "credentialRef": "aoqi-game-prod",
            "timeoutSeconds": 10,
            "retryCount": 1,
            "tlsVerify": True,
            "connected": True,
            "lastCheckedAt": "",
        },
        "capabilities": [
            {
                "key": "zone_query",
                "label": "查询区服",
                "supported": True,
                "mode": "api",
                "resource": "/zones",
                "version": "-",
            },
            {
                "key": "open",
                "label": "开服",
                "supported": True,
                "mode": "workflow",
                "resource": "game_open",
                "version": "v1.2",
            },
            {
                "key": "close",
                "label": "关服",
                "supported": True,
                "mode": "workflow",
                "resource": "game_close",
                "version": "v1.1",
            },
            {
                "key": "restart",
                "label": "重启",
                "supported": False,
                "mode": "none",
                "resource": "-",
                "version": "-",
            },
            {
                "key": "merge",
                "label": "合服",
                "supported": False,
                "mode": "none",
                "resource": "-",
                "version": "-",
            },
            {
                "key": "release",
                "label": "版本发布",
                "supported": False,
                "mode": "none",
                "resource": "-",
                "version": "-",
            },
        ],
    },
]

ZONES = [
    ("aola", "s1", "1服-开天辟地", "game-logic-01", "/data/game/zone_1", 9001, "running"),
    (
        "aola",
        "s2",
        "2服-女娲补天",
        "game-logic-02",
        "/data/game/zone_2",
        9002,
        "pending_open",
    ),
    (
        "aola",
        "s3",
        "3服-后羿射日",
        "game-logic-03",
        "/data/game/zone_3",
        9003,
        "maintaining",
    ),
    ("aola", "s4", "4服-嫦娥奔月", "game-logic-04", "/data/game/zone_4", 9004, "running"),
    ("aoqi", "m1", "梦幻一区", "aoqi-logic-01", "/data/game/zone_1", 9101, "running"),
    ("aoqi", "m2", "梦幻二区", "aoqi-logic-02", "/data/game/zone_2", 9102, "pending_open"),
]

TEMPLATES = [
    {
        "name": "游戏主配置",
        "code": "game-server",
        "file_type": ConfigFileType.YAML,
        "file_path": "/data/game/conf/server.yaml",
        "description": "游戏逻辑服主配置，包含端口、区服 ID、数据库连接等变量。",
        "content": "\n".join(
            [
                "# 游戏逻辑服主配置（发布前由平台按区服变量渲染）",
                "server:",
                "  zoneId: ${zone.id}",
                "  zoneName: ${zone.name}",
                "  port: ${game.port}",
                "  mode: ${server.mode}",
                "database:",
                "  host: ${db.host}",
                "  name: ${db.name}",
                "logging:",
                "  level: ${log.level}",
            ]
        ),
        "variables": [
            {
                "key": "game.port",
                "defaultValue": "9001",
                "description": "游戏进程监听端口",
                "required": True,
            },
            {
                "key": "server.mode",
                "defaultValue": "prod",
                "description": "运行模式：prod / test",
                "required": True,
            },
            {
                "key": "db.host",
                "defaultValue": "db-game-01",
                "description": "游戏数据库主机",
                "required": True,
            },
            {
                "key": "db.name",
                "defaultValue": "game_zone",
                "description": "游戏数据库名称",
                "required": True,
            },
            {
                "key": "log.level",
                "defaultValue": "info",
                "description": "日志级别",
                "required": False,
            },
        ],
    },
    {
        "name": "缓存服务配置",
        "code": "redis",
        "file_type": ConfigFileType.PROPERTIES,
        "file_path": "/data/game/conf/redis.conf",
        "description": "区服缓存服务配置，按区服分配独立 DB 编号。",
        "content": "\n".join(
            [
                "# Redis 缓存配置",
                "bind 0.0.0.0",
                "port ${redis.port}",
                "requirepass ${redis.password}",
                "database ${redis.database}",
                "maxmemory ${redis.maxmemory}",
            ]
        ),
        "variables": [
            {
                "key": "redis.port",
                "defaultValue": "6379",
                "description": "Redis 监听端口",
                "required": True,
            },
            {
                "key": "redis.password",
                "defaultValue": "",
                "description": "访问密码，来自凭据",
                "required": True,
            },
            {
                "key": "redis.database",
                "defaultValue": "0",
                "description": "区服独立 DB 编号",
                "required": True,
            },
            {
                "key": "redis.maxmemory",
                "defaultValue": "1gb",
                "description": "最大内存",
                "required": False,
            },
        ],
    },
    {
        "name": "区服网关配置",
        "code": "zone-gateway",
        "file_type": ConfigFileType.YAML,
        "file_path": "/data/game/conf/gateway.yaml",
        "description": "区服网关转发配置，验证后接入开服任务模板。",
        "content": "\n".join(
            [
                "# 区服网关配置",
                "gateway:",
                "  listen: ${gateway.port}",
                "  upstream: ${zone.host}:${game.port}",
                "  timeout: ${gateway.timeout}",
            ]
        ),
        "variables": [
            {
                "key": "gateway.port",
                "defaultValue": "8080",
                "description": "网关监听端口",
                "required": True,
            },
            {
                "key": "game.port",
                "defaultValue": "9001",
                "description": "游戏进程端口",
                "required": True,
            },
            {
                "key": "gateway.timeout",
                "defaultValue": "30s",
                "description": "转发超时时间",
                "required": False,
            },
        ],
    },
]


class Command(BaseCommand):
    help = "初始化游戏运维演示数据（项目、区服、配置模板）"

    def handle(self, *args, **options):
        for item in PROJECTS:
            GameProject.objects.update_or_create(
                code=item["code"],
                defaults={
                    "name": item["name"],
                    "owner": item["owner"],
                    "environment": item["environment"],
                    "backend_config": item["backend"],
                    "capabilities": item["capabilities"],
                },
            )

        now = timezone.now()
        for project_code, zone_id, name, host, deploy_path, port, game_status in ZONES:
            project = GameProject.objects.get(code=project_code)
            GameZone.objects.update_or_create(
                project=project,
                zone_id=zone_id,
                defaults={
                    "name": name,
                    "host": host,
                    "deploy_path": deploy_path,
                    "port": port,
                    "environment": project.environment,
                    "game_status": game_status,
                    "source": "api",
                    "synced_at": now,
                    "health_status": "healthy" if host else "unknown",
                },
            )

        for item in TEMPLATES:
            first_project = GameProject.objects.first()
            # 清理迁移 0010 之前遗留的无项目归属旧行，避免同 code 重复
            GameConfigTemplate.objects.filter(
                code=item["code"], project__isnull=True
            ).delete()
            GameConfigTemplate.objects.update_or_create(
                project=first_project,
                code=item["code"],
                defaults={**item, "project": first_project},
            )

        self.stdout.write(self.style.SUCCESS("游戏运维演示数据已初始化"))
