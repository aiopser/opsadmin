from unittest.mock import patch

import pytest

from apps.game_ops.client import GameBackendClient, GameBackendError
from apps.game_ops.models import GameProject


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.status_code = status_code
        self.content = b"response"
        self._payload = payload

    def json(self):
        return self._payload


@pytest.fixture
def project():
    return GameProject.objects.create(
        code="contract",
        name="契约测试游戏",
        environment="prod",
        backend_config={
            "baseUrl": "https://game-api.example.com",
            "authType": "none",
            "timeoutSeconds": 5,
            "retryCount": 0,
            "tlsVerify": True,
        },
    )


def _public_dns(*args, **kwargs):
    return [(2, 1, 6, "", ("93.184.216.34", 443))]


@pytest.mark.django_db
def test_fetch_zones_accepts_common_response_shapes(project):
    payloads = [
        [{"id": "s1", "name": "一区", "status": "running"}],
        {"data": [{"zoneId": "s2", "zoneName": "二区", "game_status": "pending_open"}]},
        {"list": [{"zone_id": "s3", "name": "三区", "onlinePlayers": 9}]},
        {"zones": [{"zoneCode": "s4", "name": "四区", "port": "9004"}]},
    ]

    for payload in payloads:
        with (
            patch("apps.game_ops.client.socket.getaddrinfo", side_effect=_public_dns),
            patch(
                "apps.game_ops.client.requests.Session.request",
                return_value=FakeResponse(payload),
            ),
        ):
            zones = GameBackendClient(project).fetch_zones()
        assert len(zones) == 1
        assert zones[0]["source"] == "api"
        assert zones[0]["id"].startswith("s")


@pytest.mark.django_db
def test_fetch_zones_maps_fields(project):
    payload = {
        "data": [
            {
                "zone_id": "z1",
                "name": "战区一",
                "hostname": "game-1",
                "deploy_path": "/data/game/z1",
                "port": 9001,
                "game_status": "running",
                "online_players": 128,
                "game_version": "v1.0",
            }
        ]
    }
    with (
        patch("apps.game_ops.client.socket.getaddrinfo", side_effect=_public_dns),
        patch(
            "apps.game_ops.client.requests.Session.request",
            return_value=FakeResponse(payload),
        ),
    ):
        zone = GameBackendClient(project).fetch_zones()[0]

    assert zone == {
        "id": "z1",
        "name": "战区一",
        "host": "game-1",
        "deployPath": "/data/game/z1",
        "port": 9001,
        "environment": "prod",
        "gameStatus": "running",
        "source": "api",
        "onlinePlayers": 128,
        "gameVersion": "v1.0",
    }


@pytest.mark.django_db
def test_fetch_zones_supports_command_api_and_maps_state():
    project = GameProject.objects.create(
        code="nba",
        name="NBA",
        environment="prod",
        backend_config={
            "baseUrl": "https://game-api.example.com",
            "apiStyle": "command",
            "appId": "nba",
            "commandPath": "/command",
            "zoneListCommand": "GetGameAreaList",
            "authType": "none",
            "timeoutSeconds": 5,
            "retryCount": 0,
            "tlsVerify": True,
        },
    )
    payload = {
        "code": 0,
        "message": "success",
        "data": {
            "list": [
                {
                    "key": 543369197518848,
                    "appId": "nba",
                    "center": 1,
                    "id": 7,
                    "name": "7区",
                    "openServerTime": 1794758400000,
                    "openTime": "2026-11-16 00:00:00",
                    "serverIndex": 7,
                    "state": 2,
                },
                {
                    "key": 888170178850111,
                    "appId": "nba",
                    "center": 9,
                    "id": 0,
                    "name": "白名单区",
                    "serverIndex": 0,
                    "state": 4,
                },
            ],
            "count": 2,
        },
    }

    with (
        patch("apps.game_ops.client.socket.getaddrinfo", side_effect=_public_dns),
        patch(
            "apps.game_ops.client.requests.Session.request",
            return_value=FakeResponse(payload),
        ) as request,
    ):
        zones = GameBackendClient(project).fetch_zones()

    assert request.call_args.args[0] == "POST"
    assert request.call_args.args[1].endswith("/command")
    assert request.call_args.kwargs["json"] == {
        "appId": "nba",
        "cmd": "GetGameAreaList",
        "param": {},
    }
    assert zones[0]["id"] == "7"
    assert zones[0]["name"] == "7区"
    assert zones[0]["gameStatus"] == "running"
    assert zones[1]["id"] == "0"
    assert zones[1]["gameStatus"] == "running"


@pytest.mark.django_db
def test_fetch_zones_prefers_integration_endpoint_reference():
    from apps.automation.models import ApiEndpoint
    from apps.game_ops.models import GameZone

    project = GameProject.objects.create(
        code="nba",
        name="NBA",
        environment="prod",
        backend_config={
            "baseUrl": "https://game-api.example.com",
            "apiStyle": "command",
            "appId": "nba",
            "zoneListEndpointId": None,
            "authType": "none",
        },
    )
    endpoint = ApiEndpoint.objects.create(
        name="游戏区服命令",
        url="http://10.0.0.126:6003/command",
        method="POST",
        body_type="json",
        body='{"appId": "{{ inputs.appId }}", "cmd": "GetGameAreaList", "param": {}}',
        output_extractors=[{"name": "zones", "path": "$.data.list"}],
    )
    project.backend_config["zoneListEndpointId"] = endpoint.pk
    project.save(update_fields=["backend_config"])

    with patch(
        "apps.jobs.node_executors._request",
        return_value=(
            200,
            {},
            '{"code":0,"data":{"list":[{"id":7,"name":"7区","state":2}]}}',
        ),
    ):
        zones = GameBackendClient(project).fetch_zones()

    assert GameZone.objects.count() == 0
    assert [zone["id"] for zone in zones] == ["7"]
    assert zones[0]["name"] == "7区"
    assert zones[0]["gameStatus"] == "running"


@pytest.mark.django_db
def test_zone_endpoint_reference_missing_raises(project):
    project.backend_config = {
        **project.backend_config,
        "zoneListEndpointId": 9999,
    }
    with pytest.raises(GameBackendError) as exc:
        GameBackendClient(project).fetch_zones()

    assert "不存在或已停用" in str(exc.value)


@pytest.mark.django_db
def test_command_api_non_zero_code_raises_error():
    project = GameProject.objects.create(
        code="nba",
        name="NBA",
        environment="prod",
        backend_config={
            "baseUrl": "https://game-api.example.com",
            "apiStyle": "command",
            "appId": "nba",
            "commandPath": "/command",
            "authType": "none",
            "timeoutSeconds": 5,
            "retryCount": 0,
            "tlsVerify": True,
        },
    )

    with (
        patch("apps.game_ops.client.socket.getaddrinfo", side_effect=_public_dns),
        patch(
            "apps.game_ops.client.requests.Session.request",
            return_value=FakeResponse(
                {"code": 1001, "message": "invalid appId", "data": {}}
            ),
        ),
    ):
        with pytest.raises(GameBackendError) as exc:
            GameBackendClient(project).fetch_zones()

    assert "invalid appId" in str(exc.value)


@pytest.mark.django_db
def test_http_error_is_mapped_without_upstream_body(project):
    with (
        patch("apps.game_ops.client.socket.getaddrinfo", side_effect=_public_dns),
        patch(
            "apps.game_ops.client.requests.Session.request",
            return_value=FakeResponse({"secret": "do-not-leak"}, status_code=500),
        ),
    ):
        with pytest.raises(GameBackendError) as exc:
            GameBackendClient(project).fetch_zones()

    assert "HTTP 500" in str(exc.value)
    assert "do-not-leak" not in str(exc.value)


@pytest.mark.django_db
def test_metadata_address_is_rejected(project):
    project.backend_config = {
        **project.backend_config,
        "baseUrl": "http://169.254.169.254",
    }
    with pytest.raises(GameBackendError):
        GameBackendClient(project).fetch_zones()


@pytest.mark.django_db
def test_bearer_auth_header(project):
    project.backend_config = {
        **project.backend_config,
        "authType": "bearer",
        "credentialRef": "game-api",
    }

    with (
        patch("apps.game_ops.client.socket.getaddrinfo", side_effect=_public_dns),
        patch("apps.game_ops.client.decrypt_secret", return_value="token-123"),
        patch("apps.game_ops.client.CredentialRef.objects.filter") as filter_mock,
        patch(
            "apps.game_ops.client.requests.Session.request",
            return_value=FakeResponse([]),
        ) as request_mock,
    ):
        credential = filter_mock.return_value.first.return_value
        credential.encrypted_secret = "encrypted"
        GameBackendClient(project).fetch_zones()

    assert (
        request_mock.call_args.kwargs["headers"]["Authorization"] == "Bearer token-123"
    )
