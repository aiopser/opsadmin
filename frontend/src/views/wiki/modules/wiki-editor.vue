<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, shallowRef, watch } from 'vue';
import Vditor from 'vditor';
import 'vditor/dist/index.css';
import { fetchGetWikiPage, fetchUpdateWikiPage, fetchUploadWikiFile } from '@/service/api';
import { useThemeStore } from '@/store/modules/theme';
import { useAuth } from '@/hooks/business/auth';

defineOptions({ name: 'WikiEditor' });

const RICH_EDIT_MAX_BYTES = 96 * 1024;

interface Props {
  node: Api.Wiki.PageNode | null;
}
const props = defineProps<Props>();

interface Emits {
  (e: 'saved'): void;
}

const emit = defineEmits<Emits>();

const { hasAuth } = useAuth();
const theme = useThemeStore();

const canUpdate = computed(() => hasAuth('wiki.page:update'));

/** ============ 文档状态 ============ */

const loading = ref(false);
const saving = ref(false);
/** 正文或标题有未保存的修改 */
const dirty = ref(false);
/** 标题单独用 ref 承载，避免依赖 shallowRef 内部字段的深层响应式 */
const title = ref('');
const detail = shallowRef<Api.Wiki.PageDetail | null>(null);
const editorDom = ref<HTMLElement>();
const vditor = shallowRef<Vditor>();
const sourceMode = ref(false);
const sourceContent = ref('');
const editingSource = ref(false);
const previewDom = ref<HTMLElement>();
const previewLoading = ref(false);
const previewFailed = ref(false);
let loadSequence = 0;
let previewSequence = 0;

const updatedLabel = computed(() => {
  const time = detail.value?.updated_at;
  if (!time) return '';
  const author = detail.value?.updated_by ? ` · ${detail.value.updated_by}` : '';
  return `最后更新：${time.replace('T', ' ').slice(0, 19)}${author}`;
});

/** ============ vditor 编辑器 ============ */

function renderVditor(content: string) {
  if (!editorDom.value) return;
  vditor.value?.destroy();
  vditor.value = new Vditor(editorDom.value, {
    value: content,
    mode: 'ir',
    minHeight: 420,
    theme: theme.darkMode ? 'dark' : 'classic',
    icon: 'material',
    cache: { enable: false },
    input: handleEditorInput,
    upload: { accept: 'image/*', handler: handleUploadFiles }
  });
}

function destroyEditor() {
  vditor.value?.destroy();
  vditor.value = undefined;
}

function handleEditorInput() {
  dirty.value = true;
}

function handleTitleInput() {
  dirty.value = true;
}

async function renderPreview() {
  const content = detail.value?.content ?? '';
  previewSequence += 1;
  const sequence = previewSequence;
  previewLoading.value = true;
  previewFailed.value = false;
  try {
    await nextTick();
    const target = previewDom.value;
    if (!target) return;
    const html = await Vditor.md2html(content, {
      mode: theme.darkMode ? 'dark' : 'light',
      markdown: { sanitize: true }
    });
    if (sequence !== previewSequence || target !== previewDom.value) return;

    const template = document.createElement('template');
    template.innerHTML = html;
    template.content.querySelectorAll('img').forEach(image => {
      image.loading = 'lazy';
      image.decoding = 'async';
    });
    target.replaceChildren(template.content);
  } catch {
    if (sequence === previewSequence) previewFailed.value = true;
  } finally {
    if (sequence === previewSequence) previewLoading.value = false;
  }
}

function editSource() {
  editingSource.value = true;
}

function finishEditingSource() {
  title.value = detail.value?.title ?? '';
  sourceContent.value = detail.value?.content ?? '';
  dirty.value = false;
  editingSource.value = false;
}

/** 返回 null 表示上传由业务自行处理（避免 vditor 默认上传逻辑覆盖鉴权头） */
function handleUploadFiles(files: File[]) {
  files.forEach(file => {
    uploadImage(file);
  });
  return null;
}

async function uploadImage(file: File) {
  const editor = vditor.value;
  const { data, error } = await fetchUploadWikiFile(file);
  if (error || !data) {
    window.$message?.error('图片上传失败');
    return;
  }
  if (!editor || vditor.value !== editor) return;
  editor.insertValue(`![${data.name}](${data.url})`);
  dirty.value = true;
}

/** ============ 数据加载与保存 ============ */

async function loadDetail(id: number) {
  loadSequence += 1;
  const sequence = loadSequence;
  loading.value = true;
  try {
    const { data, error } = await fetchGetWikiPage(id);
    if (sequence !== loadSequence || props.node?.id !== id || error || !data) return;

    const content = data.content ?? '';
    destroyEditor();
    previewSequence += 1;
    editingSource.value = false;
    sourceMode.value = new TextEncoder().encode(content).byteLength >= RICH_EDIT_MAX_BYTES;
    sourceContent.value = sourceMode.value ? content : '';
    detail.value = data;
    title.value = data.title ?? '';
    dirty.value = false;
    if (sourceMode.value) {
      await renderPreview();
    } else {
      await nextTick();
      if (sequence === loadSequence && props.node?.id === id) renderVditor(content);
    }
  } finally {
    if (sequence === loadSequence) loading.value = false;
  }
}

async function save() {
  const current = detail.value;
  if (!current) return;

  saving.value = true;
  const content = sourceMode.value ? sourceContent.value : (vditor.value?.getValue() ?? current.content);
  const savedTitle = title.value;
  const { error } = await fetchUpdateWikiPage(current.id, {
    title: savedTitle,
    content
  });
  saving.value = false;
  if (error) return;

  if (detail.value?.id === current.id) {
    const latestContent = sourceMode.value ? sourceContent.value : (vditor.value?.getValue() ?? current.content);
    dirty.value = title.value !== savedTitle || latestContent !== content;
    if (sourceMode.value) {
      detail.value = { ...current, title: savedTitle, content };
      if (!dirty.value) finishEditingSource();
      await renderPreview();
    }
  }
  window.$notification?.success('已保存');
  emit('saved');
}

/** ============ watch / 生命周期 ============ */

const stopThemeHandle = watch(
  () => theme.darkMode,
  value => {
    vditor.value?.setTheme(value ? 'dark' : 'classic');
  }
);

const stopNodeHandle = watch(
  () => props.node?.id,
  async id => {
    loadSequence += 1;
    previewSequence += 1;
    destroyEditor();
    detail.value = null;
    dirty.value = false;
    loading.value = false;
    if (id) await loadDetail(id);
  },
  { immediate: true }
);

onUnmounted(() => {
  stopThemeHandle();
  stopNodeHandle();
  loadSequence += 1;
  previewSequence += 1;
  destroyEditor();
});

defineExpose({
  isDirty: () => dirty.value,
  /** 节点被重命名等场景下同步详情（有未保存修改时跳过，避免覆盖编辑内容） */
  reload: async () => {
    if (props.node && !dirty.value) await loadDetail(props.node.id);
  }
});
</script>

<template>
  <div class="min-h-0 flex-col-stretch flex-1 gap-8px overflow-hidden">
    <ElEmpty v-if="!node" description="请选择左侧目录或文档">
      <span class="text-12px text-[var(--el-text-color-regular)]">或在左侧新建一份文档</span>
    </ElEmpty>

    <div v-else-if="!detail" v-loading="loading" class="min-h-300px" />

    <template v-else>
      <div class="flex items-center gap-8px">
        <ElInput
          v-model="title"
          placeholder="文档标题"
          :disabled="!canUpdate || (sourceMode && !editingSource)"
          @input="handleTitleInput"
        />
        <ElButton v-if="sourceMode && canUpdate && !editingSource" type="primary" @click="editSource">编辑</ElButton>
        <ElButton v-if="sourceMode && editingSource" :disabled="saving" @click="finishEditingSource">取消编辑</ElButton>
        <ElTooltip v-if="canUpdate && (!sourceMode || editingSource)" content="保存当前文档" placement="top">
          <ElButton type="primary" :disabled="!dirty" :loading="saving" @click="save">保存</ElButton>
        </ElTooltip>
        <ElTag v-if="!canUpdate" type="info" size="small">只读</ElTag>
      </div>

      <p v-if="updatedLabel" class="text-12px text-[var(--el-text-color-regular)]">{{ updatedLabel }}</p>

      <div v-loading="loading" class="min-h-0 flex flex-col flex-1 overflow-auto">
        <div v-if="sourceMode" v-show="!editingSource" v-loading="previewLoading" class="min-h-300px">
          <ElEmpty v-if="previewFailed" description="正文渲染失败">
            <ElButton @click="renderPreview">重试</ElButton>
          </ElEmpty>
          <div ref="previewDom" class="wiki-reading vditor-reset" :class="{ 'vditor--dark': theme.darkMode }"></div>
        </div>
        <textarea
          v-if="sourceMode && editingSource"
          v-model="sourceContent"
          aria-label="Markdown 正文"
          :readonly="!canUpdate"
          spellcheck="false"
          class="min-h-300px w-full flex-1 resize-none b b-[var(--el-border-color)] rounded b-solid bg-[var(--el-fill-color-blank)] p-12px text-[var(--el-text-color-primary)] font-mono"
          @input="handleEditorInput"
        />
        <div v-if="!sourceMode" ref="editorDom"></div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.wiki-reading :deep(pre),
.wiki-reading :deep(blockquote),
.wiki-reading :deep(ul),
.wiki-reading :deep(ol),
.wiki-reading :deep(table) {
  content-visibility: auto;
  contain-intrinsic-block-size: auto 8rem;
}
</style>
