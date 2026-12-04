from django.db.models.deletion import ProtectedError
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.audit_center.services import create_domain_audit_event
from apps.cmdb.models import AssetHost
from common.api.responses import api_ok_response
from common.api.viewsets import StandardModelViewSet

from . import services
from .ports import preview_port_block, preview_template_ports, reserve_template_ports
from .client import GameBackendClient, GameBackendError
from .models import (
    GameConfigTemplate,
    GameProject,
    GameZone,
    GameZoneBinding,
)
from .serializers import (
    GameConfigTemplateRenderSerializer,
    GameConfigTemplatePortReserveSerializer,
    GameConfigTemplateSerializer,
    GamePortPreviewSerializer,
    GameProjectSerializer,
    GameZoneBindingSerializer,
    GameZoneSerializer,
)


class GameProjectViewSet(StandardModelViewSet):
    queryset = GameProject.objects.all()
    serializer_class = GameProjectSerializer
    lookup_field = "code"
    search_fields = ("code", "name", "owner")
    filterset_fields = ("environment",)
    ordering_fields = ("code", "name", "updated_at")

    def perform_create(self, serializer, request=None):
        super().perform_create(serializer, request=request)
        create_domain_audit_event(
            actor=request.user,
            action="game_ops.project.create",
            resource_type="game_ops_project",
            resource_id=serializer.instance.code,
            after=serializer.data,
            request=request,
            domain="ops",
        )

    def perform_update(self, serializer, request=None):
        before = GameProjectSerializer(serializer.instance).data
        super().perform_update(serializer, request=request)
        create_domain_audit_event(
            actor=request.user,
            action="game_ops.project.update",
            resource_type="game_ops_project",
            resource_id=serializer.instance.code,
            before=before,
            after=serializer.data,
            request=request,
            domain="ops",
        )

    @extend_schema(summary="测试游戏后台连接", tags=["游戏运维"])
    @action(methods=["POST"], detail=True, url_path="test-connection")
    def test_connection(self, request, code=None):
        project = self.get_object()
        result = services.test_connection(project, request.user, request=request)
        return api_ok_response(result)


class GameZoneViewSet(StandardModelViewSet):
    queryset = (
        GameZone.objects.select_related("project")
        .prefetch_related("bindings__host")
        .all()
    )
    serializer_class = GameZoneSerializer
    http_method_names = ["get", "head", "options", "post"]
    filterset_fields = ("environment", "game_status", "source", "health_status")
    ordering_fields = ("zone_id", "name", "synced_at", "online_players")
    search_fields = ("zone_id", "name", "host")

    def get_queryset(self):
        queryset = super().get_queryset()
        project_code = self.request.query_params.get("projectCode")
        if project_code:
            queryset = queryset.filter(project__code=project_code)
        return queryset

    @extend_schema(summary="预览游戏后台区服数据", tags=["游戏运维"])
    @action(methods=["POST"], detail=False, url_path="preview")
    def preview(self, request):
        project_code = request.data.get("projectCode", "")
        project = services.get_project(project_code)
        zones = services.preview_zones(project)
        return api_ok_response({"zones": zones, "total": len(zones)})

    @extend_schema(summary="同步项目区服快照", tags=["游戏运维"])
    @action(methods=["POST"], detail=False, url_path="sync")
    def sync(self, request):
        project_code = request.data.get("projectCode", "")
        project = services.get_project(project_code)
        record = services.sync_zones(project, request.user, request=request)
        zones = (
            GameZone.objects.filter(project=project)
            .prefetch_related("bindings__host")
            .order_by("zone_id")
        )
        return api_ok_response(
            {
                "record": {
                    "id": record.pk,
                    "status": record.status,
                    "total": record.total,
                    "created": record.created,
                    "updated": record.updated,
                    "failed": record.failed,
                    "message": record.message,
                },
                "zones": GameZoneSerializer(zones, many=True).data,
            }
        )

    @extend_schema(summary="检查区服健康状态", tags=["游戏运维"])
    @action(methods=["POST"], detail=True, url_path="health")
    def health(self, request, pk=None):
        zone = self.get_object()
        try:
            result = GameBackendClient(zone.project).health()
            zone.health_status = (
                "healthy" if result.get("status") == "ok" else "unhealthy"
            )
        except GameBackendError:
            zone.health_status = "unhealthy"
        zone.synced_at = timezone.now()
        zone.save(update_fields=["health_status", "synced_at", "updated_at"])
        create_domain_audit_event(
            actor=request.user,
            action="game_ops.zone.health_check",
            resource_type="game_ops_zone",
            resource_id=zone.zone_id,
            after={"healthStatus": zone.health_status},
            request=request,
            domain="ops",
        )
        return api_ok_response(GameZoneSerializer(zone).data)


class GameZoneBindingViewSet(StandardModelViewSet):
    queryset = GameZoneBinding.objects.select_related("project", "zone", "host").all()
    serializer_class = GameZoneBindingSerializer
    filterset_fields = ("enabled", "is_primary")
    ordering_fields = ("zone_id", "updated_at")
    search_fields = (
        "zone__zone_id",
        "zone__name",
        "host__hostname",
        "host__internal_ip",
    )

    def get_queryset(self):
        queryset = super().get_queryset()
        project_code = self.request.query_params.get("projectCode")
        if project_code:
            queryset = queryset.filter(project__code=project_code)
        zone_id = self.request.query_params.get("zoneId")
        if zone_id:
            queryset = queryset.filter(zone__zone_id=zone_id)
        return queryset

    def perform_create(self, serializer, request=None):
        super().perform_create(serializer, request=request)
        create_domain_audit_event(
            actor=request.user,
            action="game_ops.zone_binding.create",
            resource_type="game_ops_zone_binding",
            resource_id=serializer.instance.pk,
            after=serializer.data,
            request=request,
            domain="ops",
        )

    @action(methods=["POST"], detail=False, url_path="port-preview")
    def port_preview(self, request):
        payload = GamePortPreviewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        project = services.get_project(data["projectCode"])
        zone = services.get_zone(project, data["zoneId"])
        host = AssetHost.objects.filter(
            pk=data["hostId"], status=AssetHost.HostStatus.ACTIVE
        ).first()
        if host is None:
            raise ValidationError({"hostId": "主机不存在或不可用"})
        binding_id = data.get("bindingId")
        if (
            binding_id
            and not GameZoneBinding.objects.filter(pk=binding_id, zone=zone).exists()
        ):
            raise ValidationError({"bindingId": "绑定不属于所选区服"})
        return api_ok_response(preview_port_block(project, zone, host, binding_id))

    def perform_update(self, serializer, request=None):
        before = GameZoneBindingSerializer(serializer.instance).data
        super().perform_update(serializer, request=request)
        create_domain_audit_event(
            actor=request.user,
            action="game_ops.zone_binding.update",
            resource_type="game_ops_zone_binding",
            resource_id=serializer.instance.pk,
            before=before,
            after=serializer.data,
            request=request,
            domain="ops",
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        snapshot = GameZoneBindingSerializer(instance).data
        instance.delete()
        create_domain_audit_event(
            actor=request.user,
            action="game_ops.zone_binding.delete",
            resource_type="game_ops_zone_binding",
            resource_id=snapshot.get("id"),
            before=snapshot,
            request=request,
            domain="ops",
        )
        return api_ok_response()


class GameConfigTemplateViewSet(StandardModelViewSet):
    queryset = GameConfigTemplate.objects.all()
    serializer_class = GameConfigTemplateSerializer
    filterset_fields = ("file_type", "project__code")
    ordering_fields = ("updated_at", "name", "code")
    search_fields = ("name", "code", "description")

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError as exc:
            raise ValidationError({"portPolicy": "该模板仍有关联的端口预留记录"}) from exc

    def perform_create(self, serializer, request=None):
        super().perform_create(serializer, request=request)
        create_domain_audit_event(
            actor=request.user,
            action="game_ops.config_template.create",
            resource_type="game_ops_config_template",
            resource_id=serializer.instance.pk,
            after=serializer.data,
            request=request,
            domain="ops",
        )

    def perform_update(self, serializer, request=None):
        before = GameConfigTemplateSerializer(serializer.instance).data
        super().perform_update(serializer, request=request)
        create_domain_audit_event(
            actor=request.user,
            action="game_ops.config_template.update",
            resource_type="game_ops_config_template",
            resource_id=serializer.instance.pk,
            before=before,
            after=serializer.data,
            request=request,
            domain="ops",
        )

    def _render_inputs(self, request, template, input_serializer):
        payload = input_serializer(data=request.data)
        payload.is_valid(raise_exception=True)
        project = services.get_project(payload.validated_data["projectCode"])
        zone = services.get_zone(project, payload.validated_data["zoneId"])
        if template.project_id and template.project_id != project.pk:
            raise ValidationError({"projectCode": "区服必须属于模板所在项目"})
        return zone, payload.validated_data

    def _render_response(self, zone, files, port_block):
        return api_ok_response(
            {
                "zoneId": zone.zone_id,
                "content": files[0]["content"],
                "checksum": files[0]["checksum"],
                "files": files,
                "portBlock": port_block,
            }
        )

    @extend_schema(summary="按区服渲染配置模板", tags=["游戏运维"])
    @action(methods=["POST"], detail=True, url_path="render")
    def render(self, request, pk=None):
        template = self.get_object()
        zone, data = self._render_inputs(
            request, template, GameConfigTemplateRenderSerializer
        )
        block = preview_template_ports(template, zone) if template.port_policy else None
        files = services.render_config_template_files(
            template,
            zone,
            data["overrides"],
            allocated_ports=block["ports"] if block else None,
        )
        return self._render_response(zone, files, block)

    @action(methods=["POST"], detail=True, url_path="port-reserve")
    def port_reserve(self, request, pk=None):
        template = self.get_object()
        zone, data = self._render_inputs(
            request, template, GameConfigTemplatePortReserveSerializer
        )
        block, files = reserve_template_ports(
            template, zone, data["confirmation"], data["overrides"]
        )
        return self._render_response(zone, files, block)


class GameOpsBootstrapView(APIView):
    @extend_schema(
        summary="获取游戏运维初始化数据",
        tags=["游戏运维"],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        return api_ok_response(services.bootstrap_payload())


class GameOpsOverviewView(APIView):
    @extend_schema(
        summary="获取游戏运维概览统计",
        tags=["游戏运维"],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        return api_ok_response(services.overview_stats())
