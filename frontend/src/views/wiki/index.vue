<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue';
import { fetchExportWikiBackup, fetchImportWikiBackup } from '@/service/api/wiki';
import { useAuth } from '@/hooks/business/auth';
import WikiEditor from './modules/wiki-editor.vue';
import WikiTree from './modules/wiki-tree.vue';

defineOptions({ name: 'WikiDocs' });

const treeRef = ref<InstanceType<typeof WikiTree>>();
const editorRef = ref<InstanceType<typeof WikiEditor>>();
const { hasAuth } = useAuth();
const canExport = computed(() => hasAuth('wiki.page:export'));
const canImport = computed(() => hasAuth('wiki.page:import'));
const backupInput = ref<HTMLInputElement>();
const exporting = ref<'all' | 'page'>();
const importing = ref(false);

/** 当前打开的节点（null 表示未选中） */
const activeNode = shallowRef<Api.Wiki.PageNode | null>(null);

/** 切换节点前拦截未保存的修改 */
async function handleTreeSelect(node: Api.Wiki.PageNode | null) {
  const previous = activeNode.value;
  if ((node?.id ?? null) === (previous?.id ?? null)) return;

  if (previous && editorRef.value?.isDirty()) {
    try {
      await ElMessageBox.confirm('当前文档有未保存的修改，切换后将丢失，是否继续？', '未保存提示', { type: 'warning' });
    } catch {
      treeRef.value?.selectNode(previous);
      return;
    }
  }

  activeNode.value = node;
}

/** 树结构变化（重命名 / 删除 / 移动）后同步详情 */
async function handleTreeChanged() {
  if (!activeNode.value) return;
  await editorRef.value?.reload();
}

/** 保存成功后同步树上的标题 */
function handleSaved() {
  treeRef.value?.refresh();
}
function chooseBackup() {
  backupInput.value?.click();
}

async function handleImport(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.item(0);
  input.value = '';
  if (!file || importing.value) return;
  if (file.size > 20 * 1024 * 1024) {
    window.$message?.warning('备份文件不能超过 20 MB');
    return;
  }

  importing.value = true;
  try {
    const { data, error } = await fetchImportWikiBackup(file);
    if (error || !data) return;
    if (!data.count) {
      window.$message?.info('备份中没有目录或文档');
      return;
    }
    await treeRef.value?.refresh();
    window.$message?.success(`已导入 ${data.count} 项到「${data.folder_title}」`);
  } finally {
    importing.value = false;
  }
}

async function downloadBackup(filename: string, pageId?: number) {
  if (exporting.value) return;
  exporting.value = pageId === undefined ? 'all' : 'page';
  try {
    const blob = await fetchExportWikiBackup(pageId);
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    window.$message?.error(error instanceof Error ? error.message : '知识库导出失败');
  } finally {
    exporting.value = undefined;
  }
}

async function downloadLibrary() {
  const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
  await downloadBackup(`wiki-markdown-${timestamp}.zip`);
}

async function downloadCurrentPage() {
  const page = activeNode.value;
  if (!page || page.is_folder) return;
  const title = page.title
    .replace(/[<>:"/\\|?*]/g, '_')
    .trim()
    .replace(/\.+$/, '');
  await downloadBackup(`${title || `wiki-${page.id}`}.md`, page.id);
}
</script>

<template>
  <div class="min-h-500px flex-col-stretch overflow-hidden lt-sm:overflow-auto">
    <div v-if="canImport || canExport" class="mb-12px flex flex-wrap justify-end gap-8px">
      <input
        v-if="canImport"
        ref="backupInput"
        type="file"
        accept=".md,.markdown,.zip,.json"
        hidden
        @change="handleImport"
      />
      <ElTooltip v-if="canImport" content="导入 Markdown 文件、知识库 ZIP 或旧版 JSON">
        <ElButton :loading="importing" @click="chooseBackup">导入备份</ElButton>
      </ElTooltip>
      <ElTooltip v-if="canExport" content="下载包含 Markdown 和目录结构的 ZIP">
        <ElButton :loading="exporting === 'all'" :disabled="exporting === 'page'" @click="downloadLibrary">
          导出备份
        </ElButton>
      </ElTooltip>
      <ElTooltip v-if="canExport && activeNode && !activeNode.is_folder" content="下载当前文档已保存的 Markdown 正文">
        <ElButton :loading="exporting === 'page'" :disabled="exporting === 'all'" @click="downloadCurrentPage">
          导出当前文档
        </ElButton>
      </ElTooltip>
    </div>
    <div class="min-h-0 flex flex-1 gap-12px lt-sm:flex-col">
      <ElCard class="workspace-card min-h-0 w-300px shrink-0 card-wrapper lt-sm:w-full">
        <WikiTree ref="treeRef" class="min-h-0 flex-1" @select="handleTreeSelect" @changed="handleTreeChanged" />
      </ElCard>

      <ElCard class="workspace-card min-h-0 min-w-0 flex-1 card-wrapper">
        <WikiEditor ref="editorRef" :node="activeNode" @saved="handleSaved" />
      </ElCard>
    </div>
  </div>
</template>

<style scoped></style>
