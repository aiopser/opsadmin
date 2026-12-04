import json
import re
from io import BytesIO
from pathlib import PurePath
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile
from collections import defaultdict, deque

from django.db import transaction
from rest_framework import serializers

from .models import WikiPage


BACKUP_FORMAT = "opsadmin-wiki"
MANIFEST_NAME = "wiki-backup.json"
MAX_BACKUP_BYTES = 20 * 1024 * 1024


class BackupNodeSerializer(serializers.Serializer):
    id = serializers.IntegerField(min_value=1)
    parent = serializers.IntegerField(min_value=1, allow_null=True)
    title = serializers.CharField(max_length=128, trim_whitespace=False, allow_blank=True)
    is_folder = serializers.BooleanField()
    content = serializers.CharField(allow_blank=True, trim_whitespace=False)
    sort = serializers.IntegerField(min_value=-(2**31), max_value=2**31 - 1)
    is_active = serializers.BooleanField()


class WikiBackupSerializer(serializers.Serializer):
    format = serializers.ChoiceField(choices=[BACKUP_FORMAT])
    version = serializers.ChoiceField(choices=[1])
    nodes = BackupNodeSerializer(many=True)


def export_backup(queryset):
    return {
        "format": BACKUP_FORMAT,
        "version": 1,
        "nodes": list(
            queryset.order_by("sort", "id").values(
                "id", "parent", "title", "is_folder", "content", "sort", "is_active"
            )
        ),
    }


def read_backup(upload):
    if upload.size > MAX_BACKUP_BYTES:
        raise serializers.ValidationError("备份文件不能超过 20 MB")
    try:
        suffix = PurePath(upload.name).suffix.lower()
        if suffix in {".md", ".markdown"}:
            return [{
                "id": 1,
                "parent": None,
                "title": PurePath(upload.name).stem[:128],
                "is_folder": False,
                "content": upload.read().decode("utf-8-sig"),
                "sort": 0,
                "is_active": True,
            }]
        if suffix == ".zip":
            data = read_markdown_archive(upload)
        else:
            data = json.loads(upload.read().decode("utf-8-sig"))
    except (UnicodeError, ValueError, RecursionError, BadZipFile, KeyError, RuntimeError, NotImplementedError):
        raise serializers.ValidationError("备份无效，请选择 UTF-8 Markdown、知识库 ZIP 或旧版 JSON 备份") from None

    return validate_backup(data)


def validate_backup(data):
    serializer = WikiBackupSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    nodes = serializer.validated_data["nodes"]
    by_id = {node["id"]: node for node in nodes}
    if len(by_id) != len(nodes):
        raise serializers.ValidationError("备份中存在重复的节点编号")

    children = defaultdict(list)
    for node in nodes:
        parent = node["parent"]
        if parent is not None and parent not in by_id:
            raise serializers.ValidationError("备份中存在找不到父节点的文档")
        children[parent].append(node)

    queue = deque(children[None])
    ordered = []
    while queue:
        node = queue.popleft()
        ordered.append(node)
        queue.extend(children[node["id"]])
    if len(ordered) != len(nodes):
        raise serializers.ValidationError("备份目录存在循环引用")
    return ordered


def write_markdown_archive(queryset):
    backup = export_backup(queryset)
    nodes = validate_backup(backup)
    directories = {None: "docs/"}
    archive_bytes = BytesIO()
    total = 0
    with ZipFile(archive_bytes, "w", compression=ZIP_DEFLATED) as archive:
        for node in nodes:
            title = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", node["title"]).strip(" .")[:60]
            prefix = directories[node["parent"]]
            base = f"{node['id']}-{title or 'untitled'}"
            # Keep paths practical for unpacking deeply nested libraries on Windows.
            if len((prefix + base).encode("utf-8")) > 200:
                prefix = "docs/"
            path = prefix + base
            content = node.pop("content")
            if node["is_folder"]:
                directories[node["id"]] = path + "/"
                archive.writestr(path + "/", b"")
                path += "/index"
            else:
                directories[node["id"]] = path + "-children/"
            if content or not node["is_folder"]:
                md = content.encode("utf-8")
                total += len(md)
                if total > MAX_BACKUP_BYTES:
                    raise serializers.ValidationError("知识库超过 20 MB 备份大小限制")
                node["file"] = path + ".md"
                archive.writestr(node["file"], md)
        manifest = json.dumps(
            {"format": BACKUP_FORMAT, "version": 2, "nodes": nodes},
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")
        if total + len(manifest) > MAX_BACKUP_BYTES:
            raise serializers.ValidationError("知识库超过 20 MB 备份大小限制")
        archive.writestr(MANIFEST_NAME, manifest)
    contents = archive_bytes.getvalue()
    if len(contents) > MAX_BACKUP_BYTES:
        raise serializers.ValidationError("知识库超过 20 MB 备份大小限制")
    return contents


def read_markdown_archive(upload):
    with ZipFile(upload) as archive:
        entries = archive.infolist()
        names = {item.filename for item in entries}
        if len(names) != len(entries):
            raise serializers.ValidationError("ZIP 内存在重复文件路径")
        if sum(item.file_size for item in entries) > MAX_BACKUP_BYTES:
            raise serializers.ValidationError("ZIP 解压后不能超过 20 MB")
        manifest = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
        if (
            not isinstance(manifest, dict)
            or manifest.get("format") != BACKUP_FORMAT
            or manifest.get("version") != 2
            or not isinstance(manifest.get("nodes"), list)
        ):
            raise serializers.ValidationError("ZIP 缺少有效的知识库备份清单")
        used_files = set()
        for node in manifest["nodes"]:
            if not isinstance(node, dict):
                raise serializers.ValidationError("备份清单包含无效节点")
            path = node.get("file")
            if path is None and node.get("is_folder") is True:
                node["content"] = ""
                continue
            if (
                not isinstance(path, str)
                or not path.startswith("docs/")
                or not path.endswith(".md")
                or path in used_files
                or any(part in {"", ".", ".."} for part in path.split("/"))
                or "\\" in path
            ):
                raise serializers.ValidationError("备份清单包含无效 Markdown 路径")
            used_files.add(path)
            node["content"] = archive.read(path).decode("utf-8")
        manifest["version"] = 1
        return manifest


@transaction.atomic
def import_backup(nodes, user, folder_title):
    if not nodes:
        return {"count": 0, "folder_title": ""}

    folder = WikiPage.objects.create(
        title=folder_title, is_folder=True, created_by=user, updated_by=user
    )
    imported_ids = {None: folder.pk}
    for node in nodes:
        page = WikiPage.objects.create(
            parent_id=imported_ids[node["parent"]],
            title=node["title"],
            is_folder=node["is_folder"],
            content=node["content"],
            sort=node["sort"],
            is_active=node["is_active"],
            created_by=user,
            updated_by=user,
        )
        imported_ids[node["id"]] = page.pk
    return {"count": len(nodes), "folder_title": folder.title}
