from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.http import content_disposition_header
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser

from common.api.responses import api_ok_response
from common.api.viewsets import StandardModelViewSet

from .backup import MAX_BACKUP_BYTES, import_backup, read_backup, write_markdown_archive
from .models import WikiPage
from .serializers import WikiPageSerializer, WikiPageTreeSerializer


class WikiPageViewSet(StandardModelViewSet):
    queryset = WikiPage.objects.all()
    serializer_class = WikiPageSerializer

    @extend_schema(summary="获取知识库目录树", tags=["知识库"])
    @action(methods=["GET"], detail=False, url_path="tree")
    def tree(self, request, *args, **kwargs):
        """返回扁平节点列表（含 parent），由前端组装成树，避免大树深递归。"""
        queryset = self.get_queryset().order_by("sort", "id")
        serializer = WikiPageTreeSerializer(queryset, many=True)
        return api_ok_response(serializer.data)

    @extend_schema(
        summary="导出知识库 Markdown 备份",
        tags=["知识库"],
        parameters=[OpenApiParameter("page_id", int, description="指定要导出的文档")],
        responses={
            (200, "application/zip"): OpenApiTypes.BINARY,
            (200, "text/markdown"): OpenApiTypes.BINARY,
        },
    )
    @action(methods=["GET"], detail=False, url_path="export")
    def export(self, request, *args, **kwargs):
        page_id = request.query_params.get("page_id")
        if page_id is not None:
            page_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1).run_validation(page_id)
            page = get_object_or_404(self.get_queryset(), pk=page_id, is_folder=False)
            content = page.content.encode("utf-8")
            if len(content) > MAX_BACKUP_BYTES:
                raise serializers.ValidationError("文档超过 20 MB 备份文件大小限制")
            response = HttpResponse(content, content_type="text/markdown; charset=utf-8")
            response["Content-Disposition"] = content_disposition_header(True, f"wiki-{page.pk}.md")
            return response

        archive = write_markdown_archive(self.get_queryset())
        response = HttpResponse(archive, content_type="application/zip")
        response["Content-Disposition"] = 'attachment; filename="wiki-markdown.zip"'
        return response

    @extend_schema(summary="导入知识库备份", tags=["知识库"])
    @action(methods=["POST"], detail=False, url_path="import", parser_classes=[MultiPartParser])
    def import_file(self, request, *args, **kwargs):
        upload = request.FILES.get("file")
        if upload is None:
            raise serializers.ValidationError("请选择知识库备份文件")
        nodes = read_backup(upload)
        now = timezone.now()
        if timezone.is_aware(now):
            now = timezone.localtime(now)
        folder_title = now.strftime("导入备份 %Y-%m-%d %H:%M:%S")
        return api_ok_response(import_backup(nodes, request.user, folder_title))
