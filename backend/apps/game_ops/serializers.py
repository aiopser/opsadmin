from rest_framework import serializers

from apps.cmdb.models import AssetHost
from common.api.serializers import StandardModelSerializer

from .models import (
    ConfigFileType,
    GameConfigTemplate,
    GameProject,
    GameZone,
    GameZoneBinding,
    GameZoneSyncRecord,
)
from .ports import binding_ports, save_binding_with_ports


class TemplatePortPolicySerializer(serializers.Serializer):
    blockSize = serializers.IntegerField(min_value=1, max_value=65535)
    offsets = serializers.DictField(
        child=serializers.IntegerField(min_value=0), allow_empty=False
    )

    def validate(self, attrs):
        offsets = attrs["offsets"]
        if any(
            not key or key.startswith("zone.") or key.strip() != key for key in offsets
        ):
            raise serializers.ValidationError({"offsets": "请使用有效且不以 zone. 开头的变量名"})
        if len(set(offsets.values())) != len(offsets):
            raise serializers.ValidationError({"offsets": "服务端口偏移不能重复"})
        if max(offsets.values()) >= attrs["blockSize"]:
            raise serializers.ValidationError({"offsets": "服务端口偏移必须小于端口段大小"})
        return attrs


class GamePortPolicySerializer(TemplatePortPolicySerializer):
    start = serializers.IntegerField(min_value=1, max_value=65535)
    end = serializers.IntegerField(min_value=1, max_value=65535)

    def validate(self, attrs):
        if attrs["end"] - attrs["start"] + 1 < attrs["blockSize"]:
            raise serializers.ValidationError("端口范围至少需要容纳一个完整端口段")
        return super().validate(attrs)


class GamePortPreviewSerializer(serializers.Serializer):
    projectCode = serializers.CharField(max_length=64)
    zoneId = serializers.CharField(max_length=64)
    hostId = serializers.IntegerField(min_value=1)
    bindingId = serializers.IntegerField(min_value=1, required=False)


class GameProjectSerializer(StandardModelSerializer):
    backend = serializers.JSONField(source="backend_config")
    capabilities = serializers.JSONField()
    updatedAt = serializers.DateTimeField(source="updated_at", read_only=True)
    portPolicy = GamePortPolicySerializer(
        source="port_policy", required=False, allow_null=True
    )

    class Meta:
        model = GameProject
        fields = (
            "code",
            "name",
            "owner",
            "environment",
            "backend",
            "capabilities",
            "portPolicy",
            "updatedAt",
        )


class GameZoneSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="zone_id", read_only=True)
    projectCode = serializers.CharField(source="project.code", read_only=True)
    deployPath = serializers.CharField(source="deploy_path", read_only=True)
    gameStatus = serializers.CharField(source="game_status", read_only=True)
    syncedAt = serializers.DateTimeField(source="synced_at", read_only=True)
    healthStatus = serializers.CharField(source="health_status", read_only=True)
    onlinePlayers = serializers.IntegerField(source="online_players", read_only=True)
    gameVersion = serializers.CharField(source="game_version", read_only=True)
    bindingStatus = serializers.SerializerMethodField()
    bindingCount = serializers.SerializerMethodField()
    primaryHost = serializers.SerializerMethodField()
    primaryHostIp = serializers.SerializerMethodField()
    primaryHostId = serializers.SerializerMethodField()

    class Meta:
        model = GameZone
        fields = (
            "id",
            "name",
            "projectCode",
            "host",
            "deployPath",
            "port",
            "environment",
            "gameStatus",
            "source",
            "syncedAt",
            "healthStatus",
            "onlinePlayers",
            "gameVersion",
            "bindingStatus",
            "bindingCount",
            "primaryHost",
            "primaryHostIp",
            "primaryHostId",
        )

    def _bindings(self, obj):
        return list(obj.bindings.all())

    def get_bindingStatus(self, obj) -> str:
        primaries = [binding for binding in self._bindings(obj) if binding.is_primary]
        if not primaries:
            return "unbound"
        return "bound" if any(binding.enabled for binding in primaries) else "disabled"

    def get_bindingCount(self, obj) -> int:
        return len(self._bindings(obj))

    def get_primaryHost(self, obj) -> str:
        binding = self._primary_binding(obj)
        return binding.host.hostname if binding else ""

    def get_primaryHostIp(self, obj) -> str:
        binding = self._primary_binding(obj)
        return binding.host.internal_ip if binding else ""

    def get_primaryHostId(self, obj):
        binding = self._primary_binding(obj)
        return binding.host_id if binding else None

    def _primary_binding(self, obj):
        for binding in self._bindings(obj):
            if binding.is_primary and binding.enabled:
                return binding
        return None


class GameZoneBindingSerializer(StandardModelSerializer):
    id = serializers.SerializerMethodField()
    projectCode = serializers.CharField(max_length=64, required=False, allow_blank=True)
    zoneId = serializers.CharField(max_length=64, required=False, allow_blank=True)
    hostId = serializers.IntegerField(required=False)
    zoneName = serializers.SerializerMethodField()
    hostName = serializers.SerializerMethodField()
    hostIp = serializers.SerializerMethodField()
    portConfirmation = serializers.CharField(
        required=False, allow_blank=True, max_length=64, write_only=True
    )
    allocatedPorts = serializers.SerializerMethodField()
    deployPath = serializers.CharField(
        source="deploy_path", required=False, allow_blank=True, default=""
    )
    isPrimary = serializers.BooleanField(
        source="is_primary", required=False, default=True
    )
    credentialRef = serializers.CharField(
        source="credential_ref", required=False, allow_blank=True, default=""
    )
    updatedAt = serializers.DateTimeField(source="updated_at", read_only=True)

    class Meta:
        model = GameZoneBinding
        fields = (
            "id",
            "projectCode",
            "zoneId",
            "zoneName",
            "hostId",
            "hostName",
            "hostIp",
            "portConfirmation",
            "allocatedPorts",
            "port",
            "deployPath",
            "isPrimary",
            "enabled",
            "credentialRef",
            "remark",
            "updatedAt",
        )

    def get_id(self, obj) -> str:
        return str(obj.pk)

    def get_zoneName(self, obj) -> str:
        return obj.zone.name

    def get_hostName(self, obj) -> str:
        return obj.host.hostname

    def get_hostIp(self, obj) -> str:
        return obj.host.internal_ip or ""

    def get_allocatedPorts(self, obj) -> dict[str, int]:
        return binding_ports(obj)

    def create(self, validated_data):
        return save_binding_with_ports(super().create, validated_data)

    def update(self, instance, validated_data):
        from functools import partial

        return save_binding_with_ports(
            partial(super().update, instance), validated_data, instance
        )

    def validate(self, attrs):
        instance = self.instance
        project_code = attrs.get("projectCode")
        zone_key = attrs.get("zoneId")
        host_id = attrs.get("hostId")

        if instance is None:
            missing = {}
            if not project_code:
                missing["projectCode"] = "该字段必填"
            if not zone_key:
                missing["zoneId"] = "该字段必填"
            if host_id in (None, ""):
                missing["hostId"] = "该字段必填"
            if missing:
                raise serializers.ValidationError(missing)

        project = instance.project if instance and not project_code else None
        if project is None:
            project = GameProject.objects.filter(code=project_code).first()
        if project is None:
            raise serializers.ValidationError({"projectCode": "项目不存在"})

        zone = instance.zone if instance and not zone_key else None
        if zone is None:
            zone = GameZone.objects.filter(project=project, zone_id=zone_key).first()
        if zone is None:
            raise serializers.ValidationError({"zoneId": "区服不存在或不属于该项目"})
        if zone.project_id != project.pk:
            raise serializers.ValidationError({"zoneId": "区服不属于该项目"})

        host = instance.host if instance and host_id is None else None
        if host is None:
            host = AssetHost.objects.filter(pk=host_id).first()
        if host is None:
            raise serializers.ValidationError({"hostId": "主机不存在"})
        if host.status != AssetHost.HostStatus.ACTIVE:
            raise serializers.ValidationError({"hostId": "主机不可用（非 active 状态）"})

        is_primary = attrs.get("is_primary", getattr(instance, "is_primary", True))
        if is_primary:
            siblings = GameZoneBinding.objects.filter(
                zone=zone, is_primary=True
            ).exclude(pk=getattr(instance, "pk", None))
            if siblings.exists():
                raise serializers.ValidationError({"isPrimary": "该区服已存在主绑定"})

        attrs["project"] = project
        attrs["zone"] = zone
        attrs["host"] = host
        attrs.pop("projectCode", None)
        attrs.pop("zoneId", None)
        attrs.pop("hostId", None)
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["projectCode"] = instance.project.code
        data["zoneId"] = instance.zone.zone_id
        data["hostId"] = instance.host_id
        data["zoneName"] = instance.zone.name
        data["hostName"] = instance.host.hostname
        data["hostIp"] = instance.host.internal_ip or ""
        return data


class ConfigTemplateFileSerializer(serializers.Serializer):
    filePath = serializers.CharField(max_length=255)
    fileType = serializers.ChoiceField(choices=ConfigFileType.choices)
    content = serializers.CharField(trim_whitespace=False, allow_blank=True)

    def validate_filePath(self, value):
        from .services import validate_config_relative_path

        validate_config_relative_path(value)
        return value


class GameConfigTemplateSerializer(StandardModelSerializer):
    id = serializers.SerializerMethodField()
    projectCode = serializers.CharField(max_length=64, required=False, allow_blank=True)
    filePath = serializers.CharField(
        source="file_path", max_length=255, required=False, allow_blank=True
    )
    fileType = serializers.CharField(source="file_type", required=False)
    files = ConfigTemplateFileSerializer(many=True, required=False, max_length=100)
    portPolicy = TemplatePortPolicySerializer(
        source="port_policy", required=False, allow_null=True
    )
    updatedAt = serializers.DateTimeField(source="updated_at", read_only=True)
    updatedBy = serializers.SerializerMethodField()

    class Meta:
        model = GameConfigTemplate
        fields = (
            "id",
            "projectCode",
            "name",
            "code",
            "filePath",
            "fileType",
            "description",
            "content",
            "variables",
            "files",
            "portPolicy",
            "updatedAt",
            "updatedBy",
        )

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["projectCode"] = instance.project.code if instance.project_id else ""
        return data

    def validate(self, attrs):
        instance = self.instance
        project_code = attrs.get("projectCode")
        if project_code:
            project = GameProject.objects.filter(code=project_code).first()
            if project is None:
                raise serializers.ValidationError({"projectCode": "项目不存在"})
        elif instance and instance.project:
            project = instance.project
        else:
            project = None

        files = attrs.get("files", getattr(instance, "files", []))
        paths = [entry["filePath"] for entry in files]
        if len(set(paths)) != len(paths):
            raise serializers.ValidationError({"files": "文件路径不能重复"})
        if files and "files" in attrs:
            first = files[0]
            attrs.update(
                file_path=first["filePath"],
                file_type=first["fileType"],
                content=first["content"],
            )
        siblings = GameConfigTemplate.objects.filter(
            project=project, code=attrs.get("code", getattr(instance, "code", ""))
        ).exclude(pk=getattr(instance, "pk", None))
        if siblings.exists():
            raise serializers.ValidationError({"code": "该项目下模板编码已存在"})

        attrs.pop("projectCode", None)
        if project is not None:
            attrs["project"] = project
        return attrs

    def get_id(self, obj) -> str:
        return str(obj.pk)

    def get_updatedBy(self, obj) -> str:
        if obj.updated_by_id:
            return obj.updated_by.username
        return "system"


class GameConfigTemplateRenderSerializer(serializers.Serializer):
    projectCode = serializers.CharField(max_length=64)
    zoneId = serializers.CharField(max_length=64)
    overrides = serializers.DictField(
        child=serializers.CharField(allow_blank=True), required=False, default=dict
    )


class GameConfigTemplatePortReserveSerializer(GameConfigTemplateRenderSerializer):
    confirmation = serializers.CharField(max_length=64)


class GameZoneSyncRecordSerializer(serializers.ModelSerializer):
    projectCode = serializers.CharField(source="project.code", read_only=True)
    startedAt = serializers.DateTimeField(source="started_at", read_only=True)
    finishedAt = serializers.DateTimeField(source="finished_at", read_only=True)

    class Meta:
        model = GameZoneSyncRecord
        fields = (
            "id",
            "projectCode",
            "status",
            "startedAt",
            "finishedAt",
            "total",
            "created",
            "updated",
            "failed",
            "message",
        )
