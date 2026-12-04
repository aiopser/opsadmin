from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.game_ops.models import (
    GameConfigTemplate,
    GameProject,
    GameZone,
    GameZoneBinding,
)


@pytest.fixture
def admin_client(authenticated_client, user):
    user.is_superuser = True
    user.save(update_fields=["is_superuser"])
    return authenticated_client


@pytest.fixture
def project():
    return GameProject.objects.create(
        code="aola",
        name="王者传奇",
        owner="ops",
        environment="prod",
        backend_config={
            "baseUrl": "https://game-api.example.com",
            "authType": "bearer",
            "credentialRef": "game-api-prod",
            "timeoutSeconds": 10,
            "retryCount": 1,
            "tlsVerify": True,
            "connected": True,
            "lastCheckedAt": "2026-11-19 10:30:00",
        },
        capabilities=[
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
                "mode": "api",
                "resource": "game_open",
                "version": "v1.8",
            },
            {
                "key": "close",
                "label": "关服",
                "supported": True,
                "mode": "api",
                "resource": "game_close",
                "version": "v1.6",
            },
            {
                "key": "restart",
                "label": "重启",
                "supported": True,
                "mode": "api",
                "resource": "restart_game.sh",
                "version": "-",
            },
        ],
    )


@pytest.fixture
def zone(project):
    return GameZone.objects.create(
        project=project,
        zone_id="s1",
        name="1服-开天辟地",
        host="game-logic-01",
        deploy_path="/data/game/zone_1",
        port=9001,
        game_status="pending_open",
        source="api",
    )


@pytest.fixture
def host():
    from apps.cmdb.models import AssetHost

    return AssetHost.objects.create(
        hostname="game-logic-01",
        internal_ip="10.0.0.11",
        os_family="linux",
        connection_type="ssh",
        status="active",
    )


@pytest.fixture
def zone_binding(project, zone, host):
    return GameZoneBinding.objects.create(
        project=project,
        zone=zone,
        host=host,
        port=9001,
        deploy_path="/data/game/zone_1",
        is_primary=True,
        enabled=True,
    )


@pytest.fixture
def zone_ticket_url(admin_client, project, zone, zone_binding, host):
    from apps.automation.models import ApiEndpoint, WorkflowTemplate, WorkflowVersion
    from apps.automation.workflow_graph import replace_graph
    from apps.jobs.models import WorkerPool

    second = GameZone.objects.create(project=project, zone_id="s2", name="2服")
    GameZoneBinding.objects.create(
        project=project,
        zone=second,
        host=host,
        is_primary=True,
        enabled=True,
    )
    endpoint = ApiEndpoint.objects.create(
        name="测试区服接口",
        url="https://game-api.example.test/check",
        method="POST",
        body_type="json",
        body='{{ inputs.gameOpsTargets.stepZoneIds["check"] | tojson }}',
    )
    template = WorkflowTemplate.objects.create(
        code="zone_ticket", name="测试区服流程", status="published"
    )
    version = WorkflowVersion.objects.create(
        workflow=template,
        version=1,
        target_selector_schema={"kind": "zone", "stepOverrides": ["check"]},
    )
    assert (
        replace_graph(
            version,
            {
                "nodes": [
                    {"id": "start", "type": "start", "name": "开始"},
                    {
                        "id": "check",
                        "type": "api",
                        "name": "检查",
                        "resourceId": endpoint.pk,
                    },
                    {"id": "end", "type": "end", "name": "结束"},
                ],
                "edges": [
                    {"id": "first", "source": "start", "target": "check"},
                    {"id": "last", "source": "check", "target": "end"},
                ],
            },
        )
        == []
    )
    version.publish(None)
    pool = WorkerPool.objects.create(
        code="zone_ticket", name="Zone ticket", queue_name="test.zone-ticket"
    )
    payload = {
        "name": "区服任务单",
        "workflowVersionId": version.pk,
        "workerPoolId": pool.pk,
        "zoneTargets": {
            "projectCode": project.code,
            "zoneIds": ["s1", "s2"],
            "stepZoneIds": {"check": ["s2"]},
        },
    }
    response = admin_client.post("/api/v1/tasks/tickets", payload, format="json")
    assert response.status_code == 200, response.data
    ticket = response.data["data"]
    assert ticket["zoneTargets"] == payload["zoneTargets"]
    assert ticket["hostIds"] == []
    return f"/api/v1/tasks/tickets/{ticket['id']}"


def _zone_ticket_confirmation(client, url):
    response = client.get(f"{url}/preview")
    assert response.status_code == 200, response.data
    preview = response.data["data"]
    return preview, {
        "expectedTargetIds": [target["hostId"] for target in preview["targets"]],
        "expectedTargetFingerprint": preview["targetFingerprint"],
        "expectedConfirmationFingerprint": preview["confirmationFingerprint"],
    }


@pytest.mark.django_db
def test_zone_task_ticket_passes_step_targets_to_published_api_resource(
    admin_client, zone_ticket_url, host, django_capture_on_commit_callbacks
):
    from apps.jobs.execution.snapshots import execution_resource
    from apps.jobs.models import WorkflowRun
    from apps.jobs.node_executors import execute_api_endpoint
    from apps.jobs.workflow_engine import runtime_context

    preview, confirmation = _zone_ticket_confirmation(admin_client, zone_ticket_url)
    assert preview["targetCount"] == 1
    assert {item["id"] for item in preview["zoneTargets"]["zones"]} == {"s1", "s2"}
    assert preview["zoneTargets"]["stepZoneIds"] == {"check": ["s2"]}
    with (
        patch("apps.jobs.views.enqueue_workflow_run") as dispatch,
        patch("apps.jobs.realtime.publisher.publish_events_available"),
    ):
        with django_capture_on_commit_callbacks(execute=True):
            response = admin_client.post(
                f"{zone_ticket_url}/run", confirmation, format="json"
            )
        assert response.status_code == 200, response.data
        run = WorkflowRun.objects.get(pk=response.data["data"]["id"])
        dispatch.assert_called_once_with(run.pk)

    assert [item["host_id"] for item in run.target_snapshot] == [host.pk]
    assert run.input_vars["gameOpsTargets"]["zoneIds"] == ["s1", "s2"]
    endpoint = execution_resource(SimpleNamespace(workflow_run=run, node_key="check"))
    with patch(
        "apps.jobs.node_executors._request", return_value=(200, {}, "{}")
    ) as request:
        execute_api_endpoint(endpoint, runtime_context(run, {}))
    assert request.call_args.args[3] == b'["s2"]'


@pytest.mark.django_db
def test_zone_task_ticket_rejects_changed_zone_binding_after_preview(
    admin_client, zone_ticket_url, zone_binding
):
    from apps.jobs.models import WorkflowRun

    _, confirmation = _zone_ticket_confirmation(admin_client, zone_ticket_url)
    zone_binding.port += 1
    zone_binding.save(update_fields=["port"])

    response = admin_client.post(f"{zone_ticket_url}/run", confirmation, format="json")

    assert response.status_code == 400, response.data
    assert not WorkflowRun.objects.exists()


@pytest.mark.django_db
def test_zone_binding_port_preview_and_reservation(admin_client, project, zone, host):
    from apps.game_ops.models import GameZonePortBlock

    project.port_policy = {
        "start": 20000,
        "end": 20059,
        "blockSize": 20,
        "offsets": {"login.port": 1},
    }
    project.save(update_fields=["port_policy"])
    other_project = GameProject.objects.create(
        code="other-ports", name="另一个项目", port_policy=project.port_policy
    )
    other_zone = GameZone.objects.create(
        project=other_project, zone_id="s1", name="另一个区服"
    )
    base = "/api/v1/game-ops/zone-bindings"
    first = {"projectCode": project.code, "zoneId": zone.zone_id, "hostId": host.pk}
    second = {
        "projectCode": other_project.code,
        "zoneId": other_zone.zone_id,
        "hostId": host.pk,
    }

    def preview(payload):
        response = admin_client.post(f"{base}/port-preview", payload, format="json")
        assert response.status_code == 200, response.data
        return response.data["data"]

    first_candidate = preview(first)
    second_candidate = preview(second)
    assert first_candidate["start"] == second_candidate["start"] == 20000
    assert not GameZonePortBlock.objects.exists()
    template = GameConfigTemplate.objects.create(
        project=project, name="端口配置", code="ports", content="port=${login.port}"
    )
    render_url = f"/api/v1/game-ops/config-templates/{template.pk}/render"
    render_payload = {**first, "overrides": {"login.port": "9999"}}
    assert (
        admin_client.post(render_url, render_payload, format="json").status_code == 400
    )
    saved = admin_client.post(
        base,
        {**first, "portConfirmation": first_candidate["confirmation"]},
        format="json",
    )
    assert saved.status_code == 200, saved.data
    assert saved.data["data"]["allocatedPorts"] == {"login.port": 20001}
    stale = admin_client.post(
        base,
        {**second, "portConfirmation": second_candidate["confirmation"]},
        format="json",
    )
    assert stale.status_code == 400, stale.data
    fresh = preview(second)
    assert fresh["start"] == 20020
    second_saved = admin_client.post(
        base, {**second, "portConfirmation": fresh["confirmation"]}, format="json"
    )
    assert second_saved.status_code == 200, second_saved.data
    assert preview(first)["existing"] is True
    assert GameZonePortBlock.objects.count() == 2

    rendered = admin_client.post(
        render_url,
        render_payload,
        format="json",
    )
    assert rendered.status_code == 200, rendered.data
    assert rendered.data["data"]["content"] == "port=20001"


@pytest.mark.django_db
def test_config_template_port_allocation_uses_default_range_and_host_conflicts(
    admin_client, project, zone, zone_binding
):
    from apps.game_ops.models import GameZonePortBlock

    zone_binding.port = 20005
    zone_binding.save(update_fields=["port"])
    base = "/api/v1/game-ops/config-templates"
    inputs = {"projectCode": project.code, "zoneId": zone.zone_id}

    def make_template(code):
        result = admin_client.post(
            base,
            {
                "projectCode": project.code,
                "code": code,
                "name": code,
                "fileType": "plaintext",
                "content": "port=${login.port}",
                "portPolicy": {"blockSize": 20, "offsets": {"login.port": 1}},
            },
            format="json",
        )
        assert result.status_code == 200, result.data
        return f"{base}/{result.data['data']['id']}"

    def preview(url):
        result = admin_client.post(f"{url}/render", inputs, format="json")
        assert result.status_code == 200, result.data
        return result.data["data"]

    def reserve(url, snapshot):
        return admin_client.post(
            f"{url}/port-reserve",
            {**inputs, "confirmation": snapshot["portBlock"]["confirmation"]},
            format="json",
        )

    first = make_template("first-ports")
    second = make_template("second-ports")
    first_preview = preview(first)
    second_preview = preview(second)
    assert first_preview["content"] == "port=20021"
    assert second_preview["portBlock"]["start"] == 20020
    assert not GameZonePortBlock.objects.exists()
    assert reserve(first, first_preview).status_code == 200
    assert reserve(first, first_preview).status_code == 200
    assert reserve(second, second_preview).status_code == 400
    assert GameZonePortBlock.objects.count() == 1
    assert preview(first)["portBlock"]["existing"] is True
    assert preview(second)["content"] == "port=20041"
    assert admin_client.delete(first).status_code == 400


@pytest.mark.django_db
def test_seed_demo_data():
    call_command("seed_game_ops")
    assert GameProject.objects.count() == 2
    assert GameZone.objects.count() == 6
    assert GameConfigTemplate.objects.count() == 3


@pytest.mark.django_db
def test_bootstrap_and_project_connection(admin_client, project, zone):
    response = admin_client.get("/api/v1/game-ops/bootstrap")
    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == "00000"
    assert payload["data"]["projects"][0]["code"] == "aola"
    assert payload["data"]["zones"][0]["id"] == "s1"
    assert payload["data"]["stats"]["zoneCount"] == 1

    with patch("apps.game_ops.services.GameBackendClient") as client_cls:
        client_cls.return_value.health.return_value = {"status": "ok"}
        response = admin_client.post("/api/v1/game-ops/projects/aola/test-connection")
    assert response.status_code == 200
    assert response.json()["data"]["connected"] is True


@pytest.mark.django_db
def test_config_template_crud(admin_client, project):
    response = admin_client.post(
        "/api/v1/game-ops/config-templates",
        {
            "projectCode": project.code,
            "name": "游戏主配置",
            "code": "game-server",
            "filePath": "/data/game/conf/server.yaml",
            "fileType": "yaml",
            "description": "测试模板",
            "content": "server:\n  port: ${game.port}",
            "variables": [
                {
                    "key": "game.port",
                    "defaultValue": "9001",
                    "description": "端口",
                    "required": True,
                }
            ],
        },
        format="json",
    )
    assert response.status_code == 200
    template = response.json()["data"]
    assert template["code"] == "game-server"
    assert template["filePath"] == "/data/game/conf/server.yaml"
    assert template["projectCode"] == project.code


@pytest.mark.django_db
def test_config_template_bundle_renders_shared_inputs_and_checks_paths(
    admin_client, project, zone
):
    base = "/api/v1/game-ops/config-templates"
    payload = {
        "name": "新区服配置",
        "code": "zone-config",
        "projectCode": project.code,
        "variables": [
            {"key": "game.port", "defaultValue": "9001", "valueType": "integer"},
        ],
        "files": [
            {
                "filePath": "login/${zone.id}.conf",
                "fileType": "plaintext",
                "content": "port=${game.port}",
            },
            {
                "filePath": "proxy/route.json",
                "fileType": "json",
                "content": '{"port": ${game.port}}',
            },
        ],
    }
    response = admin_client.post(base, payload, format="json")
    assert response.status_code == 200, response.data
    template = response.data["data"]
    assert template["files"] == payload["files"]
    url = f"{base}/{template['id']}/render"
    inputs = {"projectCode": project.code, "zoneId": zone.zone_id}
    rendered = admin_client.post(
        url,
        {**inputs, "overrides": {"game.port": "9100", "zone.id": "wrong"}},
        format="json",
    )
    assert rendered.status_code == 200, rendered.data
    files = rendered.data["data"]["files"]
    assert [(file["filePath"], file["content"]) for file in files] == [
        ("login/s1.conf", "port=9100"),
        ("proxy/route.json", '{"port": 9100}'),
    ]
    assert all(file["validationError"] == "" for file in files)
    assert (
        admin_client.post(
            url, {**inputs, "overrides": {"game.port": "text"}}, format="json"
        ).status_code
        == 400
    )
    other = GameProject.objects.create(code="other", name="其他项目")
    GameZone.objects.create(project=other, zone_id=zone.zone_id, name="同名区服")
    assert (
        admin_client.post(
            url, {**inputs, "projectCode": other.code}, format="json"
        ).status_code
        == 400
    )
    assert (
        admin_client.post(
            base,
            {
                **payload,
                "code": "unsafe-path",
                "files": [{**payload["files"][0], "filePath": "../server.conf"}],
            },
            format="json",
        ).status_code
        == 400
    )


@pytest.mark.django_db
def test_sync_zones_uses_game_backend(admin_client, project, zone):
    with patch("apps.game_ops.services.GameBackendClient") as client_cls:
        client_cls.return_value.fetch_zones.return_value = [
            {
                "id": "s9",
                "name": "9服-新区",
                "host": "game-logic-09",
                "deployPath": "/data/game/zone_9",
                "port": 9009,
                "environment": "prod",
                "gameStatus": "running",
                "onlinePlayers": 128,
                "gameVersion": "v1.8.3",
            }
        ]
        response = admin_client.post(
            "/api/v1/game-ops/zones/sync",
            {"projectCode": "aola"},
            format="json",
        )

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["record"]["status"] == "succeeded"
    assert payload["record"]["created"] == 1
    synced = GameZone.objects.get(project=project, zone_id="s9")
    assert synced.name == "9服-新区"
    assert synced.online_players == 128
    assert synced.source == "api"
    zone.refresh_from_db()
    assert zone.source == "unavailable"


@pytest.mark.django_db
def test_zone_binding_crud_and_zone_status(admin_client, project, zone, host):
    from apps.cmdb.models import AssetHost

    response = admin_client.post(
        "/api/v1/game-ops/zone-bindings",
        {
            "projectCode": "aola",
            "zoneId": "s1",
            "hostId": host.pk,
            "port": 9001,
            "deployPath": "/data/game/zone_1",
            "isPrimary": True,
            "enabled": True,
        },
        format="json",
    )
    assert response.status_code == 200
    binding = response.json()["data"]
    assert binding["projectCode"] == "aola"
    assert binding["zoneId"] == "s1"
    assert binding["hostId"] == host.pk
    assert binding["hostName"] == "game-logic-01"
    assert binding["hostIp"] == "10.0.0.11"
    assert binding["isPrimary"] is True

    response = admin_client.get("/api/v1/game-ops/zones?projectCode=aola")
    assert response.status_code == 200
    zone_payload = response.json()["data"][0]
    assert zone_payload["bindingStatus"] == "bound"
    assert zone_payload["bindingCount"] == 1
    assert zone_payload["primaryHost"] == "game-logic-01"

    other_host = AssetHost.objects.create(
        hostname="game-logic-02",
        internal_ip="10.0.0.12",
        os_family="linux",
        connection_type="ssh",
        status="active",
    )
    response = admin_client.post(
        "/api/v1/game-ops/zone-bindings",
        {
            "projectCode": "aola",
            "zoneId": "s1",
            "hostId": other_host.pk,
            "isPrimary": True,
        },
        format="json",
    )
    assert response.status_code == 400
    assert "主绑定" in str(response.json()["msg"])

    GameZone.objects.create(project=project, zone_id="s2", name="2服-女娲补天", source="api")
    response = admin_client.post(
        "/api/v1/game-ops/zone-bindings",
        {
            "projectCode": "aola",
            "zoneId": "s2",
            "hostId": host.pk,
            "isPrimary": True,
        },
        format="json",
    )
    assert response.status_code == 200
    second_binding = response.json()["data"]
    assert second_binding["zoneId"] == "s2"
    assert second_binding["hostId"] == host.pk

    response = admin_client.put(
        f"/api/v1/game-ops/zone-bindings/{binding['id']}",
        {"port": 9002},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["data"]["port"] == 9002

    response = admin_client.delete(f"/api/v1/game-ops/zone-bindings/{binding['id']}")
    assert response.status_code == 200
    assert GameZoneBinding.objects.filter(zone=zone).count() == 0
    assert GameZoneBinding.objects.filter(zone__zone_id="s2").count() == 1
