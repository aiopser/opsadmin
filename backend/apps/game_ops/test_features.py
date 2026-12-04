import json

import pytest

from apps.cmdb.models import AssetHost
from apps.game_ops import services
from apps.game_ops.models import (
    GameConfigTemplate,
    GameProject,
    GameZone,
    GameZoneBinding,
)


@pytest.fixture
def project():
    return GameProject.objects.create(
        code="feature-game",
        name="功能测试游戏",
        environment="prod",
        capabilities=[
            {
                "key": "open",
                "label": "开服",
                "supported": True,
                "mode": "api",
                "resource": "/zones/{id}/open",
                "version": "-",
            }
        ],
    )


@pytest.fixture
def zone(project):
    return GameZone.objects.create(
        project=project,
        zone_id="s1",
        name="一区",
        host="game-1",
        game_status="pending_open",
        source="api",
    )


@pytest.mark.django_db
def test_config_template_render(project, zone):
    template = GameConfigTemplate.objects.create(
        project=project,
        name="主配置",
        code="main-config",
        file_path="/data/game/conf/server.yaml",
        file_type="yaml",
        content="zone: ${zone.id}\nport: ${game.port}",
        variables=[{"key": "game.port", "defaultValue": "9001", "required": True}],
    )
    rendered = services.render_template_content(template, zone, {"game.port": "9100"})
    assert "zone: s1" in rendered
    assert "port: 9100" in rendered


@pytest.mark.django_db
def test_config_template_nested_and_context_variables(project, zone):
    host = AssetHost.objects.create(hostname="game-node-1", internal_ip="192.168.12.10")
    GameZoneBinding.objects.create(
        project=project, zone=zone, host=host, is_primary=True, enabled=True
    )

    template = GameConfigTemplate.objects.create(
        project=project,
        name="区服变量",
        code="zone-vars",
        file_type="json",
        content=(
            '{"server_id": "${zone.id}", "host": "${zone.ip}", '
            '"redis": ${redis}, "ports": ${service.ports}}'
        ),
        variables=[
            {
                "key": "redis",
                "defaultValue": {"ip": "192.168.12.10", "port": 6379},
                "required": True,
            },
            {"key": "service.ports", "defaultValue": [52001, 52002], "required": True},
        ],
    )
    rendered = services.render_template_content(template, zone)
    assert '"server_id": "s1"' in rendered
    assert '"host": "192.168.12.10"' in rendered
    assert '"redis": {"ip": "192.168.12.10", "port": 6379}' in rendered
    assert '"ports": [52001, 52002]' in rendered
    # 渲染结果必须是合法 JSON（嵌套值序列化正确）
    json.loads(rendered)
