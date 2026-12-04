from django.db import models

from common.authmodel import AuthorModelMixin
from common.models import StandardModelMixin


class Environment(models.TextChoices):
    PROD = "prod", "Production"
    STAGING = "staging", "Staging"
    TEST = "test", "Test"


class GameStatus(models.TextChoices):
    RUNNING = "running", "Running"
    PENDING_OPEN = "pending_open", "Pending open"
    MAINTAINING = "maintaining", "Maintaining"
    MERGED = "merged", "Merged"
    UNKNOWN = "unknown", "Unknown"


class AuthType(models.TextChoices):
    BEARER = "bearer", "Bearer token"
    AKSK = "aksk", "AK/SK"
    NONE = "none", "No auth"


class ConfigFileType(models.TextChoices):
    YAML = "yaml", "YAML"
    JSON = "json", "JSON"
    PROPERTIES = "properties", "Properties"
    SHELL = "shell", "Shell"
    PLAINTEXT = "plaintext", "Plain text"


class ZoneSource(models.TextChoices):
    API = "api", "Game backend API"
    UNAVAILABLE = "unavailable", "Unavailable"


class ZoneHealthStatus(models.TextChoices):
    UNKNOWN = "unknown", "Unknown"
    HEALTHY = "healthy", "Healthy"
    UNHEALTHY = "unhealthy", "Unhealthy"


class GameProject(AuthorModelMixin, StandardModelMixin):
    """游戏项目及其游戏后台接入配置。"""

    code = models.CharField(max_length=64, unique=True, verbose_name="项目编码")
    name = models.CharField(max_length=128, verbose_name="项目名称")
    owner = models.CharField(max_length=64, blank=True, default="", verbose_name="负责人")
    environment = models.CharField(
        max_length=16,
        choices=Environment.choices,
        default=Environment.PROD,
        verbose_name="环境",
    )
    backend_config = models.JSONField(default=dict, blank=True, verbose_name="游戏后台配置")
    capabilities = models.JSONField(default=list, blank=True, verbose_name="能力矩阵")
    port_policy = models.JSONField(null=True, blank=True, default=None)

    def __str__(self):
        return f"{self.name}({self.code})"

    class Meta:
        db_table = "game_ops_project"
        ordering = ["code"]
        indexes = [
            models.Index(fields=["environment"], name="game_ops_project_env_idx"),
        ]


class GameZone(StandardModelMixin):
    """游戏后台区服只读快照。"""

    project = models.ForeignKey(
        GameProject,
        on_delete=models.CASCADE,
        related_name="zones",
        verbose_name="所属项目",
    )
    zone_id = models.CharField(max_length=64, verbose_name="区服 ID")
    name = models.CharField(max_length=128, verbose_name="区服名称")
    host = models.CharField(max_length=255, blank=True, default="", verbose_name="主机")
    deploy_path = models.CharField(
        max_length=255, blank=True, default="", verbose_name="部署路径"
    )
    port = models.PositiveIntegerField(null=True, blank=True, verbose_name="端口")
    environment = models.CharField(
        max_length=16,
        choices=Environment.choices,
        default=Environment.PROD,
        verbose_name="环境",
    )
    game_status = models.CharField(
        max_length=32,
        choices=GameStatus.choices,
        default=GameStatus.UNKNOWN,
        verbose_name="游戏状态",
    )
    source = models.CharField(
        max_length=16,
        choices=ZoneSource.choices,
        default=ZoneSource.API,
        verbose_name="数据来源",
    )
    synced_at = models.DateTimeField(null=True, blank=True, verbose_name="最后同步时间")
    health_status = models.CharField(
        max_length=16,
        choices=ZoneHealthStatus.choices,
        default=ZoneHealthStatus.UNKNOWN,
        verbose_name="健康状态",
    )
    online_players = models.PositiveIntegerField(default=0, verbose_name="在线人数")
    game_version = models.CharField(
        max_length=64, blank=True, default="", verbose_name="游戏版本"
    )

    def __str__(self):
        return f"{self.zone_id} · {self.name}"

    class Meta:
        db_table = "game_ops_zone"
        ordering = ["zone_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "zone_id"],
                name="game_ops_zone_proj_zone_uniq",
            )
        ]
        indexes = [
            models.Index(
                fields=["project", "game_status"], name="game_ops_zone_status_idx"
            ),
            models.Index(fields=["project", "source"], name="game_ops_zone_source_idx"),
        ]


class GameZoneBinding(AuthorModelMixin, StandardModelMixin):
    """区服-主机绑定：平台维护的动作执行主机与部署信息。"""

    project = models.ForeignKey(
        GameProject,
        on_delete=models.CASCADE,
        related_name="zone_bindings",
        verbose_name="所属项目",
    )
    zone = models.ForeignKey(
        GameZone,
        on_delete=models.CASCADE,
        related_name="bindings",
        verbose_name="区服",
    )
    host = models.ForeignKey(
        "cmdb.AssetHost",
        on_delete=models.PROTECT,
        related_name="game_zone_bindings",
        verbose_name="主机",
    )
    port = models.PositiveIntegerField(null=True, blank=True, verbose_name="端口")
    deploy_path = models.CharField(
        max_length=255, blank=True, default="", verbose_name="部署路径"
    )
    is_primary = models.BooleanField(default=True, verbose_name="是否主绑定")
    enabled = models.BooleanField(default=True, verbose_name="是否启用")
    credential_ref = models.CharField(
        max_length=64, blank=True, default="", verbose_name="凭据引用"
    )
    remark = models.TextField(blank=True, default="", verbose_name="备注")

    def __str__(self):
        return f"{self.zone} -> {self.host}"

    class Meta:
        db_table = "game_ops_zone_binding"
        ordering = ["zone_id", "-is_primary", "id"]
        indexes = [
            models.Index(
                fields=["project", "enabled"], name="game_ops_binding_proj_idx"
            ),
            models.Index(fields=["zone"], name="game_ops_binding_zone_idx"),
            models.Index(fields=["host"], name="game_ops_binding_host_idx"),
        ]


class GameZonePortBlock(StandardModelMixin):
    zone = models.ForeignKey(
        GameZone, on_delete=models.PROTECT, related_name="port_blocks"
    )
    host = models.ForeignKey("cmdb.AssetHost", on_delete=models.PROTECT)
    template = models.ForeignKey(
        "GameConfigTemplate",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="port_blocks",
    )
    start = models.PositiveIntegerField()
    end = models.PositiveIntegerField()
    ports = models.JSONField(default=dict)

    class Meta:
        db_table = "game_ops_zone_port_block"
        constraints = [
            models.UniqueConstraint(
                fields=["host", "zone", "template"],
                name="game_ops_zone_tpl_port_block_uniq",
            ),
        ]


class GameConfigTemplate(AuthorModelMixin, StandardModelMixin):
    """游戏服务端配置文件基线（项目级）。"""

    project = models.ForeignKey(
        GameProject,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="config_templates",
        verbose_name="所属项目",
    )
    name = models.CharField(max_length=128, verbose_name="模板名称")
    code = models.CharField(max_length=64, verbose_name="模板编码")
    file_path = models.CharField(
        max_length=255, blank=True, default="", verbose_name="目标文件路径"
    )
    file_type = models.CharField(
        max_length=16,
        choices=ConfigFileType.choices,
        default=ConfigFileType.YAML,
        verbose_name="文件类型",
    )
    description = models.TextField(blank=True, default="", verbose_name="描述")
    content = models.TextField(blank=True, default="", verbose_name="模板内容")
    variables = models.JSONField(default=list, blank=True, verbose_name="变量定义")
    files = models.JSONField(default=list, blank=True, verbose_name="文件清单")
    port_policy = models.JSONField(null=True, blank=True, default=None)

    def __str__(self):
        return f"{self.name} ({self.code})"

    class Meta:
        db_table = "game_ops_config_template"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "code"], name="game_ops_tpl_project_code_uniq"
            )
        ]


class GameZoneSyncRecord(StandardModelMixin):
    """区服同步记录。"""

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    project = models.ForeignKey(
        GameProject,
        on_delete=models.CASCADE,
        related_name="zone_sync_records",
        verbose_name="所属项目",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.RUNNING,
        verbose_name="同步状态",
    )
    started_at = models.DateTimeField(verbose_name="开始时间")
    finished_at = models.DateTimeField(null=True, blank=True, verbose_name="结束时间")
    total = models.PositiveIntegerField(default=0, verbose_name="总区服数")
    created = models.PositiveIntegerField(default=0, verbose_name="新增数")
    updated = models.PositiveIntegerField(default=0, verbose_name="更新数")
    failed = models.PositiveIntegerField(default=0, verbose_name="失败数")
    message = models.TextField(blank=True, default="", verbose_name="结果说明")
    raw = models.JSONField(default=dict, blank=True, verbose_name="原始响应")

    class Meta:
        db_table = "game_ops_zone_sync_record"
        ordering = ["-started_at", "-id"]
