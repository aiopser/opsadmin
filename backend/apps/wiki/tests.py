import json
from io import BytesIO
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from .models import WikiPage
from .views import WikiPageViewSet


class WikiPageApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin = get_user_model().objects.create_superuser(
            username="wiki-admin", password="wiki-pass-123"
        )
        self.visitor = get_user_model().objects.create_user(
            username="wiki-visitor", password="wiki-pass-123"
        )

    def _request(self, method, path, action_name, user, pk=None, data=None):
        request = getattr(self.factory, method)(
            path, data, format="json" if data is not None else None
        )
        force_authenticate(request, user=user)
        view = WikiPageViewSet.as_view({method: action_name})
        return view(request, pk=pk) if pk else view(request)

    def test_tree_returns_flat_nodes_with_parent(self):
        folder = WikiPage.objects.create(title="运维手册", is_folder=True)
        child = WikiPage.objects.create(title="上线流程", parent=folder)

        response = self._request(
            "get", "/api/v1/wiki/pages/tree", "tree", self.admin
        )

        self.assertEqual(response.status_code, 200)
        nodes = response.data["data"]
        self.assertEqual({node["title"] for node in nodes}, {"运维手册", "上线流程"})
        child_node = next(node for node in nodes if node["id"] == child.id)
        self.assertEqual(child_node["parent"], folder.id)

    def test_tree_requires_seeded_permission(self):
        response = self._request(
            "get", "/api/v1/wiki/pages/tree", "tree", self.visitor
        )

        self.assertEqual(response.status_code, 403)

    def test_move_to_own_descendant_is_rejected(self):
        folder = WikiPage.objects.create(title="手册", is_folder=True)
        child = WikiPage.objects.create(title="章节", parent=folder)

        response = self._request(
            "put",
            f"/api/v1/wiki/pages/{folder.id}",
            "update",
            self.admin,
            pk=folder.id,
            data={"title": "手册", "parent": child.id},
        )

        self.assertEqual(response.status_code, 400)
        folder.refresh_from_db()
        self.assertIsNone(folder.parent_id)

    def test_delete_removes_children(self):
        folder = WikiPage.objects.create(title="手册", is_folder=True)
        WikiPage.objects.create(title="章节", parent=folder)

        response = self._request(
            "delete", f"/api/v1/wiki/pages/{folder.id}", "destroy", self.admin, pk=folder.id
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(WikiPage.objects.count(), 0)

    def test_partial_move_preserves_document_title_and_content(self):
        folder = WikiPage.objects.create(title="运维手册", is_folder=True)
        document = WikiPage.objects.create(title="上线步骤", content="# 上线\n", sort=10)
        for destination in (folder.pk, None):
            response = self._request(
                "patch",
                f"/api/v1/wiki/pages/{document.pk}",
                "partial_update",
                self.admin,
                pk=document.pk,
                data={"parent": destination},
            )
            self.assertEqual(response.status_code, 200)
            document.refresh_from_db()
            self.assertEqual(document.parent_id, destination)
            self.assertEqual(document.title, "上线步骤")
            self.assertEqual(document.content, "# 上线\n")
            self.assertEqual(document.sort, 10)

    def _upload_backup(self, backup, user):
        return self._upload_file("wiki-backup.json", json.dumps(backup).encode("utf-8"), user)

    def _upload_file(self, filename, content, user):
        upload = SimpleUploadedFile(filename, content)
        request = self.factory.post(
            "/api/v1/wiki/pages/import", {"file": upload}, format="multipart"
        )
        force_authenticate(request, user=user)
        return WikiPageViewSet.as_view({"post": "import_file"})(request)

    def test_backup_round_trip_preserves_hierarchy_and_content(self):
        folder = WikiPage.objects.create(title="手册", is_folder=True, sort=10)
        content = "  # 发布流程\n\n![示意图](/media/sample.png)\n"
        child = WikiPage.objects.create(
            title="发布", parent=folder, content=content, sort=-1, is_active=False
        )
        exported = self._request("get", "/api/v1/wiki/pages/export", "export", self.admin)
        self.assertEqual(exported.status_code, 200)

        self.assertEqual(exported["Content-Type"], "application/zip")
        with ZipFile(BytesIO(exported.content)) as archive:
            md_path = f"docs/{folder.pk}-手册/{child.pk}-发布.md"
            self.assertEqual(archive.read(md_path).decode("utf-8"), content)

        result = self._upload_file("wiki-markdown.zip", exported.content, self.admin)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["data"]["count"], 2)
        restored_folder = WikiPage.objects.get(title="手册", parent__isnull=False)
        restored = restored_folder.children.get()
        self.assertEqual(restored.content, content)
        self.assertEqual(restored.sort, -1)
        self.assertFalse(restored.is_active)
        self.assertEqual(restored.created_by_id, self.admin.pk)
        self.assertEqual(WikiPage.objects.count(), 5)

    def test_import_plain_markdown(self):
        content = "# 值班手册\n\n处理流程\n"
        result = self._upload_file("值班手册.md", content.encode("utf-8"), self.admin)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(WikiPage.objects.get(title="值班手册").content, content)

    def test_export_selected_document_as_markdown(self):
        folder = WikiPage.objects.create(title="手册", is_folder=True)
        content = "  # 发布流程\n\n"
        page = WikiPage.objects.create(title="发布", parent=folder, content=content)
        WikiPage.objects.create(title="其他文档", content="其他内容")
        path = "/api/v1/wiki/pages/export?page_id="
        exported = self._request("get", path + str(page.pk), "export", self.admin)
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(exported["Content-Type"], "text/markdown; charset=utf-8")
        self.assertEqual(exported.content.decode("utf-8"), content)
        denied = self._request("get", path + str(page.pk), "export", self.visitor)
        self.assertEqual(denied.status_code, 403)
        folder_export = self._request("get", path + str(folder.pk), "export", self.admin)
        self.assertEqual(folder_export.status_code, 404)

    def test_import_rejects_cycle_without_creating_nodes(self):
        node = {
            "id": 1, "parent": 1, "title": "目录", "is_folder": True,
            "content": "", "sort": 0, "is_active": True,
        }
        result = self._upload_backup(
            {"format": "opsadmin-wiki", "version": 1, "nodes": [node]}, self.admin
        )
        self.assertEqual(result.status_code, 400)
        self.assertFalse(WikiPage.objects.exists())

    def test_backup_requires_permissions(self):
        result = self._request("get", "/api/v1/wiki/pages/export", "export", self.visitor)
        self.assertEqual(result.status_code, 403)
        result = self._upload_backup(
            {"format": "opsadmin-wiki", "version": 1, "nodes": []}, self.visitor
        )
        self.assertEqual(result.status_code, 403)
