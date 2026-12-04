<script setup lang="ts">
/* eslint-disable no-template-curly-in-string */
import { computed, nextTick, reactive, ref, shallowRef } from 'vue';
import type { FormInstance, FormRules, InputInstance } from 'element-plus';
import { fetchRenderGameOpsConfigTemplate, fetchReserveGameOpsTemplatePorts } from '@/service/api';
import { useAuth } from '@/hooks/business/auth';
import CodeEditor from '@/components/common/code-editor/index.vue';
import GameOpsDemoNotice from '../components/demo-notice.vue';
import { configFileTypeOptions, configFileTypeText } from '../shared/shared';
import { useGameOpsStore } from '../shared/store';
import FileList from './modules/file-list.vue';

defineOptions({ name: 'GameOpsConfigTemplates' });

type TemplateFilters = {
  keyword: string;
  projectCode: string;
  fileType: Api.GameOps.ConfigFileType | undefined;
};

type EditorLanguage = 'yaml' | 'json' | 'shell' | 'plaintext';

const DEFAULT_CONTENT = ['# 示例：按区服变量渲染的游戏配置', 'zone:', '  id: ${zone.id}', '  name: ${zone.name}'].join(
  '\n'
);
const systemVariables = [
  'zone.id',
  'zone.name',
  'zone.host',
  'zone.ip',
  'zone.port',
  'zone.environment',
  'zone.deployPath'
];
const variableTypes = [
  { value: 'string', label: '文本' },
  { value: 'integer', label: '整数' },
  { value: 'boolean', label: '布尔' },
  { value: 'enum', label: '枚举' }
];

const { hasAuth } = useAuth();

const {
  configTemplates,
  projects,
  zones,
  activeProjectCode,
  dataSource,
  loadFromApi,
  saveConfigTemplate,
  removeConfigTemplate
} = useGameOpsStore();

const canManage = computed(() => hasAuth('game_ops.config_template:manage'));

function createFilters(): TemplateFilters {
  return {
    keyword: '',
    projectCode: activeProjectCode.value || '',
    fileType: undefined
  };
}

const filters = reactive<TemplateFilters>(createFilters());
const appliedFilters = ref<TemplateFilters>(createFilters());

const page = ref(1);
const pageSize = ref(10);
const loading = ref(false);

const columnChecks = ref<UI.TableColumnCheck[]>([
  { prop: 'name', label: '模板名称', checked: true, visible: true },
  { prop: 'project', label: '所属项目', checked: true, visible: true },
  { prop: 'code', label: '编码', checked: true, visible: true },
  { prop: 'filePath', label: '目标文件路径', checked: true, visible: true },
  { prop: 'fileType', label: '文件类型', checked: true, visible: true },
  { prop: 'variables', label: '变量数', checked: true, visible: true },
  { prop: 'updatedAt', label: '更新时间', checked: true, visible: true },
  { prop: 'updatedBy', label: '更新人', checked: true, visible: true },
  { prop: 'operate', label: '操作', checked: true, visible: true }
]);

function isColumnVisible(prop: string): boolean {
  return columnChecks.value.some(column => column.prop === prop && column.checked);
}

function projectLabel(code: string): string {
  return projects.value.find(project => project.code === code)?.name || code || '-';
}

const filteredTemplates = computed(() => {
  const keyword = appliedFilters.value.keyword.trim().toLowerCase();

  return configTemplates.value.filter(template => {
    if (appliedFilters.value.projectCode && template.projectCode !== appliedFilters.value.projectCode) return false;
    const types = template.files?.length ? template.files.map(file => file.fileType) : [template.fileType];
    if (appliedFilters.value.fileType && !types.includes(appliedFilters.value.fileType)) return false;
    if (!keyword) return true;

    return [template.name, template.code, template.description].some(value => value.toLowerCase().includes(keyword));
  });
});

const total = computed(() => filteredTemplates.value.length);

const pagedTemplates = computed(() =>
  filteredTemplates.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value)
);

interface TemplateForm {
  projectCode: string;
  name: string;
  code: string;
  filePath: string;
  fileType: Api.GameOps.ConfigFileType;
  description: string;
  content: string;
  variables: Api.GameOps.ConfigTemplateVariable[];
  extraFiles: Api.GameOps.ConfigTemplateFile[];
}

function createForm(): TemplateForm {
  return {
    projectCode: activeProjectCode.value || projects.value[0]?.code || '',
    name: '',
    code: '',
    filePath: 'conf/server.yaml',
    fileType: 'yaml',
    description: '',
    content: DEFAULT_CONTENT,
    variables: [],
    extraFiles: []
  };
}

const drawerVisible = ref(false);
const templateSaving = ref(false);
const helpExpanded = ref(false);
const editingId = ref<string | null>(null);
const formRef = ref<FormInstance>();
const configEditorRef = ref<InstanceType<typeof CodeEditor>>();
const form = reactive<TemplateForm>(createForm());
const portMode = ref<'manual' | 'auto'>('manual');
const portBlockSize = ref(20);
const portRows = ref<Array<{ key: string; offset: number | undefined }>>([]);
const portPickerOpen = ref(false);
const selectedPortKeys = ref<string[]>([]);
const allocatedVariableKeys = computed(() => (portMode.value === 'auto' ? portRows.value.map(row => row.key) : []));
const editableVariables = computed(() => {
  const automatic = new Set(allocatedVariableKeys.value);
  return form.variables
    .map((variable, index) => ({ variable, index }))
    .filter(({ variable }) => !automatic.has(variable.key.trim()));
});
const portCandidates = computed(() => {
  const used = new Set(portRows.value.map(row => row.key));
  return referencedVariables().filter(key => !key.startsWith('zone.') && /^[\w.-]+$/.test(key) && !used.has(key));
});
const projectPortStart = computed(
  () => projects.value.find(project => project.code === form.projectCode)?.portPolicy?.start ?? 20000
);
/** 用户手动改过的起始端口；未改时跟随项目端口策略 */
const portStartDraft = ref<number | undefined>(undefined);
const examplePortStart = computed({
  get: () => portStartDraft.value ?? projectPortStart.value,
  set: value => {
    portStartDraft.value = value;
  }
});

function resetPortPolicy(policy?: Api.GameOps.ConfigTemplate['portPolicy']) {
  portMode.value = policy ? 'auto' : 'manual';
  portBlockSize.value = policy?.blockSize ?? 20;
  portRows.value = Object.entries(policy?.offsets ?? {}).map(([key, offset]) => ({ key, offset }));
  portStartDraft.value = undefined;
  portPickerOpen.value = false;
  selectedPortKeys.value = [];
}

function offsetError(offset: number | undefined) {
  if (offset === undefined || !Number.isInteger(offset) || offset < 0 || offset >= portBlockSize.value) {
    return '偏移须为小于每服端口数的非负整数';
  }
  if (portRows.value.filter(row => row.offset === offset).length > 1) return '此偏移已重复';
  return '';
}

function readPortOffsets() {
  const size = portBlockSize.value;
  if (!Number.isInteger(size) || size < 1 || size > 65535) return null;
  const entries = portRows.value.flatMap(({ key, offset }) =>
    offset === undefined || offsetError(offset) ? [] : [[key, offset] as const]
  );
  return entries.length && entries.length === portRows.value.length ? Object.fromEntries(entries) : null;
}

function openPortPicker() {
  selectedPortKeys.value = portCandidates.value.filter(key => /(?:^|[._-])ports?(?:[._-]?\d+)?$/i.test(key));
  portPickerOpen.value = true;
}

function applyPortCandidates() {
  const keys = portCandidates.value.filter(key => selectedPortKeys.value.includes(key));
  if (!keys.length) return;
  const size = portBlockSize.value;
  if (!Number.isInteger(size) || size < 1 || size > 65535 || (portRows.value.length && !readPortOffsets())) {
    window.$message?.warning('请先修正每服端口数和表格中的偏移');
    return;
  }
  const used = new Set(portRows.value.map(row => row.offset));
  const available = Array.from({ length: size }, (_, index) => (index + 1) % size).filter(offset => !used.has(offset));
  if (keys.length > available.length) {
    window.$message?.warning('剩余端口偏移不足，请增大每服端口数');
    return;
  }
  portRows.value = [...portRows.value, ...keys.map((key, index) => ({ key, offset: available[index] }))].sort(
    (a, b) => (a.offset ?? 0) - (b.offset ?? 0)
  );
  portPickerOpen.value = false;
  selectedPortKeys.value = [];
}

function removePortKey(key: string) {
  portRows.value = portRows.value.filter(row => row.key !== key);
}

const activeFileIndex = ref(0);
const legacySingleFile = ref(false);
const editingFiles = computed(() => [form, ...form.extraFiles]);
const activeFile = computed(() => editingFiles.value[activeFileIndex.value] ?? form);
const filePathInputRef = ref<InputInstance>();

function addFile() {
  form.extraFiles.push({ filePath: '', fileType: 'plaintext', content: '' });
  activeFileIndex.value = form.extraFiles.length;
  nextTick(() => filePathInputRef.value?.focus());
}

async function removeFileAt(index: number) {
  const file = editingFiles.value[index];
  if (!file) return;
  if (file.filePath.trim() || file.content.trim()) {
    const confirmed = await ElMessageBox.confirm(
      `确认移除文件「${file.filePath.trim() || '未命名'}」？移除后其内容不会保存。`,
      '移除文件',
      { type: 'warning' }
    )
      .then(() => true)
      .catch(() => false);
    if (!confirmed) return;
  }
  if (!form.extraFiles.length) return;
  if (index === 0) Object.assign(form, form.extraFiles.shift());
  else form.extraFiles.splice(index - 1, 1);
  if (activeFileIndex.value === index) activeFileIndex.value = 0;
  else if (activeFileIndex.value > index) activeFileIndex.value -= 1;
}

function variableDefaultText(value: unknown) {
  if (typeof value === 'string') return value;
  return value === null ? '' : (JSON.stringify(value) ?? '');
}

const formRules: FormRules = {
  projectCode: [{ required: true, message: '请选择所属项目', trigger: 'change' }],
  name: [{ required: true, message: '请输入模板名称', trigger: 'blur' }],
  code: [
    { required: true, message: '请输入模板编码', trigger: 'blur' },
    {
      pattern: /^[a-z][a-z0-9-]*$/,
      message: '小写字母开头，仅允许小写字母、数字和连字符',
      trigger: 'blur'
    }
  ],
  fileType: [{ required: true, message: '请选择文件类型', trigger: 'change' }]
};

const drawerTitle = computed(() => (editingId.value ? '编辑配置模板' : '新建配置模板'));

const formEditorLanguage = computed(() => editorLanguageOf(activeFile.value.fileType));

function fileTypeLabel(fileType: Api.GameOps.ConfigFileType): string {
  return configFileTypeText[fileType] ?? '-';
}

function editorLanguageOf(fileType: Api.GameOps.ConfigFileType): EditorLanguage {
  if (fileType === 'yaml') return 'yaml';
  if (fileType === 'json') return 'json';
  if (fileType === 'shell') return 'shell';
  return 'plaintext';
}

function validateVariables(): string | null {
  const variables = editableVariables.value.map(({ variable }) => variable);
  const keys = variables.map(variable => variable.key.trim());

  if (keys.some(key => !key)) return '变量名不能为空';
  if (keys.some(key => key.startsWith('zone.'))) return 'zone.* 是系统变量，不能重新定义';
  if (new Set(keys).size !== keys.length) return '变量名不能重复';
  if (variables.some(variable => variable.valueType === 'enum' && !variable.options?.length))
    return '请为枚举变量至少填写一个选项';

  const available = new Set([...systemVariables, ...allocatedVariableKeys.value, ...keys]);
  const missing = referencedVariables().filter(key => !available.has(key));
  if (missing.length) return `未定义的模板变量：${missing.join('、')}。请补充变量或修改相关文件。`;

  return null;
}

function handleSearch() {
  appliedFilters.value = { ...filters };
  page.value = 1;
}

function handleReset() {
  Object.assign(filters, createFilters());
  appliedFilters.value = createFilters();
  page.value = 1;
}

async function handleRefresh() {
  loading.value = true;
  if (dataSource.value === 'api') await loadFromApi();
  handleSearch();
  loading.value = false;
  window.$message?.success('列表已刷新');
}

function handleSizeChange() {
  page.value = 1;
}

function openCreate() {
  if (!canManage.value) {
    window.$message?.warning('当前账号没有配置模板管理权限');
    return;
  }

  editingId.value = null;
  activeFileIndex.value = 0;
  legacySingleFile.value = false;
  Object.assign(form, createForm());
  resetPortPolicy();
  helpExpanded.value = false;
  drawerVisible.value = true;
  nextTick(() => formRef.value?.clearValidate());
}

function openEdit(template: Api.GameOps.ConfigTemplate) {
  if (!canManage.value) {
    window.$message?.warning('当前账号没有配置模板管理权限');
    return;
  }

  editingId.value = template.id;
  resetPortPolicy(template.portPolicy);
  activeFileIndex.value = 0;
  legacySingleFile.value = !template.files?.length;
  const [primary, ...extraFiles] = template.files ?? [];
  Object.assign(form, {
    projectCode: template.projectCode,
    name: template.name,
    code: template.code,
    filePath: primary?.filePath ?? template.filePath,
    fileType: primary?.fileType ?? template.fileType,
    description: template.description,
    content: primary?.content ?? template.content,
    variables: template.variables
      .filter(variable => !variable.key.startsWith('zone.'))
      .map(variable => ({ ...variable, defaultValue: variableDefaultText(variable.defaultValue) })),
    extraFiles: extraFiles.map(file => ({ ...file }))
  });
  helpExpanded.value = false;
  drawerVisible.value = true;
  nextTick(() => formRef.value?.clearValidate());
}

function addVariable() {
  form.variables.push({ key: '', defaultValue: '', description: '', required: false });
}

async function removeVariable(index: number) {
  const key = form.variables[index]?.key.trim();
  if (key) {
    const usingFiles = editingFiles.value
      .filter(file => `${file.filePath}\n${file.content}`.includes(`\${${key}}`))
      .map(file => file.filePath);
    if (usingFiles.length) {
      const confirmed = await ElMessageBox.confirm(
        `变量 ${key} 正被以下文件引用：${usingFiles.join('、')}。删除后保存会提示变量未定义，确认删除？`,
        '删除变量',
        { type: 'warning' }
      )
        .then(() => true)
        .catch(() => false);
      if (!confirmed) return;
    }
  }
  form.variables.splice(index, 1);
}

function insertVariable(variable: Api.GameOps.ConfigTemplateVariable) {
  const key = variable.key.trim();
  if (!key) {
    window.$message?.warning('请先填写变量名');
    return;
  }

  configEditorRef.value?.insertText(`\${${key}}`);
  window.$message?.success(`已插入变量 \${${key}}`);
}

function referencedVariables() {
  const pattern = /\$\{([^}]+)\}/g;
  const keys = new Set<string>();
  editingFiles.value.forEach(file => {
    const matches = `${file.filePath}\n${file.content}`.matchAll(pattern);
    for (const match of matches) {
      const key = match[1].trim();
      if (key) keys.add(key);
    }
  });

  return [...keys];
}

/** 未被任何文件引用的变量才是需要处理的异常状态；正常引用关系不打扰，删除时的确认框会列出引用文件 */
function isVariableUnreferenced(key: string): boolean {
  const trimmed = key.trim();
  if (!trimmed) return false;
  return !editingFiles.value.some(file => `${file.filePath}\n${file.content}`.includes(`\${${trimmed}}`));
}

function detectVariablesFromContent() {
  const existing = new Set(form.variables.map(variable => variable.key.trim()).filter(Boolean));
  const added = referencedVariables().filter(
    key => !key.startsWith('zone.') && !allocatedVariableKeys.value.includes(key) && !existing.has(key)
  );

  if (!added.length) {
    window.$message?.info('没有新的项目变量，系统变量和已分配的端口无需重复添加');
    return;
  }

  added.forEach(key => {
    form.variables.push({ key, defaultValue: '', description: '', required: false });
  });
  window.$message?.success(`已从模板内容补充 ${added.length} 个变量`);
}

function ensureCodeAvailable(code: string): boolean {
  const duplicated = configTemplates.value.some(
    template => template.code === code && template.projectCode === form.projectCode && template.id !== editingId.value
  );
  if (duplicated) {
    window.$message?.error('该项目下模板编码已存在');
    return false;
  }

  return true;
}

function buildTemplatePayload(): Api.GameOps.ConfigTemplate | null {
  const code = form.code.trim();
  if (!ensureCodeAvailable(code)) return null;
  const offsets = portMode.value === 'auto' ? readPortOffsets() : null;
  if (portMode.value === 'auto' && !offsets) {
    window.$message?.warning(portRows.value.length ? '请修正端口偏移表格中的错误' : '请先从文件识别并添加端口变量');
    return null;
  }
  const files = editingFiles.value.map(file => ({
    filePath: file.filePath.trim(),
    fileType: file.fileType,
    content: file.content
  }));
  const useFileList = !legacySingleFile.value || files.length > 1;
  if (
    useFileList &&
    files.some(
      file =>
        !file.filePath ||
        file.filePath.split('/').some(part => !part || part === '..' || part === '.') ||
        /[\\:]/.test(file.filePath)
    )
  ) {
    window.$message?.warning('请为每个文件填写相对路径，例如 conf/server.yaml');
    return null;
  }
  if (new Set(files.map(file => file.filePath)).size !== files.length) {
    window.$message?.warning('文件路径不能重复');
    return null;
  }

  return {
    id: editingId.value ?? '',
    projectCode: form.projectCode,
    filePath: form.filePath.trim(),
    name: form.name.trim(),
    code,
    fileType: form.fileType,
    description: form.description.trim(),
    content: form.content,
    files: useFileList ? files : [],
    portPolicy: offsets ? { blockSize: portBlockSize.value, offsets } : null,
    variables: editableVariables.value.map(({ variable }) => ({
      key: variable.key.trim(),
      defaultValue: variable.defaultValue.trim(),
      description: variable.description.trim(),
      required: variable.required,
      valueType: variable.valueType,
      options: variable.valueType === 'enum' ? variable.options : undefined
    })),
    updatedAt: '',
    updatedBy: 'admin'
  };
}

async function handleSave() {
  if (templateSaving.value) return;
  if (!canManage.value) {
    window.$message?.warning('当前账号没有配置模板管理权限');
    return;
  }

  templateSaving.value = true;
  try {
    const valid = await formRef.value?.validate().catch(() => false);
    if (!valid) return;

    const variableError = validateVariables();
    if (variableError) {
      window.$message?.warning(variableError);
      return;
    }

    const payload = buildTemplatePayload();
    if (!payload) return;

    await saveConfigTemplate(payload);
    drawerVisible.value = false;
    window.$message?.success(editingId.value ? '配置模板已更新' : '配置模板已创建');
  } catch {
    window.$message?.error('配置模板保存失败，请检查填写内容');
  } finally {
    templateSaving.value = false;
  }
}

async function handleDelete(template: Api.GameOps.ConfigTemplate) {
  if (!canManage.value) {
    window.$message?.warning('当前账号没有配置模板管理权限');
    return;
  }

  try {
    await ElMessageBox.confirm(`确认删除配置模板「${template.name}」？删除后不可恢复。`, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    });
  } catch {
    return;
  }

  await removeConfigTemplate(template.id);
  window.$message?.success('配置模板已删除');
}

const previewVisible = ref(false);
const previewTemplate = ref<Api.GameOps.ConfigTemplate | null>(null);
const previewFileIndex = ref(0);
/** 兼容旧的单文件模板：没有文件清单时把自身当作唯一文件 */
const previewFiles = computed<Api.GameOps.ConfigTemplateFile[]>(() => {
  const template = previewTemplate.value;
  if (!template) return [];
  return template.files?.length
    ? template.files
    : [{ filePath: template.filePath, fileType: template.fileType, content: template.content }];
});
const previewFile = computed(() => previewFiles.value[previewFileIndex.value]);

/** 引用了该变量的文件路径列表 */
function variableFileLabels(key: string): string[] {
  return previewFiles.value
    .filter(file => `${file.filePath}\n${file.content}`.includes(`\${${key}}`))
    .map(file => file.filePath);
}

function openPreview(template: Api.GameOps.ConfigTemplate) {
  previewTemplate.value = template;
  previewFileIndex.value = 0;
  previewVisible.value = true;
}

const previewEditorLanguage = computed(() =>
  previewFile.value ? editorLanguageOf(previewFile.value.fileType) : 'plaintext'
);

interface PreviewDetailItem {
  label: string;
  value: string;
  mono?: boolean;
  full?: boolean;
}

const previewBasicItems = computed<PreviewDetailItem[]>(() => {
  const template = previewTemplate.value;
  if (!template) return [];
  return [
    { label: '所属项目', value: projectLabel(template.projectCode) },
    { label: '模板名称', value: template.name || '-' },
    { label: '模板编码', value: template.code || '-', mono: true },
    { label: '文件路径', value: template.filePath || '-', mono: true },
    { label: '文件类型', value: fileTypeLabel(template.fileType) },
    { label: '变量数', value: String(template.variables.length) },
    { label: '更新人', value: template.updatedBy || '-' },
    { label: '更新时间', value: template.updatedAt || '-' },
    { label: '描述', value: template.description || '-', full: true }
  ];
});

const renderVisible = ref(false);
const renderTemplate = ref<Api.GameOps.ConfigTemplate | null>(null);
const renderProjectCode = ref('');
const renderZoneId = ref('');
const renderOverrides = ref<Record<string, string>>({});
const renderedFiles = ref<NonNullable<Api.GameOps.ConfigTemplateRender['files']>>([]);
const renderedFileIndex = ref(0);
const renderedFile = computed(() => renderedFiles.value?.[renderedFileIndex.value]);
const renderedErrors = computed(() => renderedFiles.value?.map(file => file.validationError));
const renderLoading = ref(false);
const renderPortBlock = shallowRef<Api.GameOps.PortPreview | null>(null);
const canReservePorts = computed(
  () => canManage.value && Boolean(renderPortBlock.value?.confirmation) && !renderedErrors.value.some(Boolean)
);
const renderEditorLanguage = computed(() => editorLanguageOf(renderedFile.value?.fileType ?? 'plaintext'));
const renderVariables = computed(() => {
  const offsets =
    renderTemplate.value?.portPolicy?.offsets ??
    projects.value.find(project => project.code === renderProjectCode.value)?.portPolicy?.offsets ??
    {};
  return (
    renderTemplate.value?.variables.filter(
      variable => !variable.key.startsWith('zone.') && !Object.hasOwn(offsets, variable.key)
    ) ?? []
  );
});

const renderZoneOptions = computed(() =>
  zones.value.filter(zone => !renderProjectCode.value || zone.projectCode === renderProjectCode.value)
);
const selectedRenderZone = computed(() => renderZoneOptions.value.find(zone => zone.id === renderZoneId.value));

function openRender(template: Api.GameOps.ConfigTemplate) {
  renderTemplate.value = template;
  renderProjectCode.value = template.projectCode || projects.value[0]?.code || '';
  renderZoneId.value = zones.value.find(zone => zone.projectCode === renderProjectCode.value)?.id ?? '';
  renderOverrides.value = {};
  for (const variable of template.variables.filter(item => !item.key.startsWith('zone.'))) {
    renderOverrides.value[variable.key] = variableDefaultText(variable.defaultValue);
  }
  clearRenderedFiles();
  renderVisible.value = true;
}

function handleRenderProjectChange() {
  renderZoneId.value = zones.value.find(zone => zone.projectCode === renderProjectCode.value)?.id ?? '';
  clearRenderedFiles();
}

function clearRenderedFiles() {
  renderedFiles.value = [];
  renderedFileIndex.value = 0;
  renderPortBlock.value = null;
}

function handleRender() {
  return submitRender();
}

function confirmPortReservation() {
  if (canReservePorts.value) return submitRender(renderPortBlock.value?.confirmation);
  return undefined;
}

async function submitRender(confirmation?: string) {
  if (!renderTemplate.value || !renderProjectCode.value || !renderZoneId.value) {
    window.$message?.warning('请选择项目和区服');
    return;
  }

  const template = renderTemplate.value;
  const projectCode = renderProjectCode.value;
  const zoneId = renderZoneId.value;
  const overrides = { ...renderOverrides.value };
  clearRenderedFiles();
  renderLoading.value = true;
  const request = { projectCode, zoneId, overrides };
  const { data, error } = confirmation
    ? await fetchReserveGameOpsTemplatePorts(template.id, { ...request, confirmation })
    : await fetchRenderGameOpsConfigTemplate(template.id, request);
  renderLoading.value = false;
  if (error || !data) {
    return;
  }
  if (
    template !== renderTemplate.value ||
    projectCode !== renderProjectCode.value ||
    zoneId !== renderZoneId.value ||
    Object.entries(overrides).some(([key, value]) => value !== renderOverrides.value[key])
  )
    return;
  renderPortBlock.value = data.portBlock ?? null;
  renderedFiles.value = data.files ?? [
    { filePath: template.filePath, fileType: template.fileType, content: data.content, checksum: data.checksum }
  ];
}
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <GameOpsDemoNotice />
    <SearchPanel @reset="handleReset" @search="handleSearch">
      <ElForm :model="filters" label-width="80px" @submit.prevent="handleSearch">
        <ElFormItem label="所属项目">
          <ElSelect v-model="filters.projectCode" clearable placeholder="全部项目">
            <ElOption v-for="project in projects" :key="project.code" :label="project.name" :value="project.code" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="关键词">
          <ElInput v-model="filters.keyword" clearable placeholder="名称 / 编码 / 描述" @keyup.enter="handleSearch" />
        </ElFormItem>
        <ElFormItem label="文件类型">
          <ElSelect v-model="filters.fileType" clearable placeholder="全部类型">
            <ElOption
              v-for="option in configFileTypeOptions"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </ElSelect>
        </ElFormItem>
      </ElForm>
    </SearchPanel>

    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex flex-wrap items-center justify-between gap-8px">
          <div class="flex items-baseline gap-8px">
            <p>配置模板</p>
            <span class="text-13px text-[var(--el-text-color-secondary)]">
              项目级配置文件基线：模板内容 + 变量，按区服渲染生成真实配置
            </span>
          </div>
          <div class="flex items-center gap-8px">
            <ElButton v-if="canManage" type="primary" @click="openCreate">新建模板</ElButton>
            <TableHeaderOperation
              v-model:columns="columnChecks"
              :loading="loading"
              :show-add="false"
              :show-batch-delete="false"
              @refresh="handleRefresh"
            />
          </div>
        </div>
      </template>
      <div class="h-[calc(100%-52px)] min-w-0 overflow-x-auto">
        <ElTable
          v-loading="loading"
          :data="pagedTemplates"
          row-key="id"
          border
          height="100%"
          class="min-w-1200px sm:h-full"
        >
          <ElTableColumn
            v-if="isColumnVisible('name')"
            prop="name"
            label="模板名称"
            min-width="160"
            show-overflow-tooltip
          />
          <ElTableColumn v-if="isColumnVisible('project')" label="所属项目" min-width="120">
            <template #default="{ row }">{{ projectLabel(row.projectCode) }}</template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('code')" label="编码" min-width="140">
            <template #default="{ row }">
              <span class="font-mono">{{ row.code }}</span>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('filePath')" label="目标文件路径" min-width="200">
            <template #default="{ row }">
              <ElPopover v-if="row.files?.length > 1" trigger="hover" placement="top" :width="360">
                <template #reference>
                  <span class="inline-flex cursor-pointer items-center gap-6px">
                    <span class="font-mono">{{ row.files[0].filePath }}</span>
                    <ElTag size="small" type="info" effect="plain">+{{ row.files.length - 1 }}</ElTag>
                  </span>
                </template>
                <p class="mb-8px text-13px text-[var(--el-text-color-secondary)]">共 {{ row.files.length }} 份文件</p>
                <div class="flex-col gap-6px">
                  <div v-for="file in row.files" :key="file.filePath" class="flex items-center gap-8px">
                    <span class="min-w-0 flex-1 break-all text-13px font-mono">{{ file.filePath }}</span>
                    <ElTag size="small" type="info" effect="plain">{{ fileTypeLabel(file.fileType) }}</ElTag>
                  </div>
                </div>
              </ElPopover>
              <span v-else class="font-mono">{{ row.files?.[0]?.filePath || row.filePath || '-' }}</span>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('fileType')" label="文件类型" width="110" align="center">
            <template #default="{ row }">
              <ElTag type="info" effect="plain">
                {{ row.files?.length > 1 ? '多文件' : fileTypeLabel(row.fileType) }}
              </ElTag>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('variables')" label="变量数" width="90" align="center">
            <template #default="{ row }">
              <span class="tabular-nums">{{ row.variables.length }}</span>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('updatedAt')" prop="updatedAt" label="更新时间" width="170" />
          <ElTableColumn v-if="isColumnVisible('updatedBy')" prop="updatedBy" label="更新人" width="100" />
          <ElTableColumn v-if="isColumnVisible('operate')" label="操作" width="280" align="center" fixed="right">
            <template #default="{ row }">
              <div class="flex flex-wrap justify-center gap-4px">
                <ElButton type="primary" plain size="small" @click="openPreview(row)">预览</ElButton>
                <ElButton v-if="canManage" type="primary" plain size="small" @click="openRender(row)">渲染</ElButton>
                <ElButton v-if="canManage" type="primary" plain size="small" @click="openEdit(row)">编辑</ElButton>
                <ElButton v-if="canManage" type="danger" plain size="small" @click="handleDelete(row)">删除</ElButton>
              </div>
            </template>
          </ElTableColumn>
          <template #empty>
            <ElEmpty description="暂无配置模板" :image-size="80" />
          </template>
        </ElTable>
      </div>

      <div class="mt-20px flex justify-end">
        <ElPagination
          v-if="total"
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total,prev,pager,next,sizes"
          @size-change="handleSizeChange"
        />
      </div>
    </ElCard>

    <ElDrawer v-model="drawerVisible" :title="drawerTitle" size="min(900px, 100%)" :close-on-click-modal="false">
      <section
        aria-labelledby="config-template-help-heading"
        class="mb-20px border border-[var(--el-color-primary-light-7)] bg-[var(--el-color-primary-light-9)]"
      >
        <div class="min-h-44px flex items-center justify-between gap-12px px-16px py-8px">
          <h3 id="config-template-help-heading" class="m-0 inline-flex items-center gap-8px text-14px font-500">
            <icon-ep-info-filled class="text-16px text-[var(--el-color-primary)]" aria-hidden="true" />
            帮助文档
          </h3>
          <ElSwitch
            v-model="helpExpanded"
            inline-prompt
            active-text="显示"
            inactive-text="隐藏"
            :width="58"
            aria-label="显示配置模板帮助文档"
            aria-controls="config-template-help-content"
          />
        </div>
        <ElCollapseTransition>
          <div v-show="helpExpanded" id="config-template-help-content" class="px-16px pb-16px pt-4px">
            <ul class="m-0 list-disc pl-20px text-13px text-[var(--el-text-color-regular)] leading-22px">
              <li>
                在「文件清单」添加配置文件，输出路径填写部署目录下的相对路径，例如
                <code>login/conf/bind.conf</code>
                。
              </li>
              <li>
                文件路径和正文均可用
                <code>${变量名}</code>
                引用变量。多份文件可以共用同一个变量。
              </li>
              <li>
                <code>${zone.name}</code>
                来自所选区服，
                <code>${zone.ip}</code>
                来自启用的主绑定主机内网 IP。
              </li>
              <li>
                例如正文使用
                <code>${login.port}</code>
                时，在「变量定义」里添加
                <code>login.port</code>
                ，选整数类型并填写默认值。
              </li>
              <li>遇到「未定义的模板变量」，可点「从模板内容探测变量」，补齐定义或修正引用。</li>
              <li>保存后点列表中的「渲染」，选区服并核对生成文件的路径和内容。</li>
            </ul>
          </div>
        </ElCollapseTransition>
      </section>
      <ElForm
        ref="formRef"
        :model="form"
        :rules="formRules"
        label-width="120px"
        label-suffix="："
        require-asterisk-position="left"
        class="responsive-form"
      >
        <ElRow :gutter="16">
          <ElCol :md="12" :xs="24">
            <ElFormItem label="所属项目" prop="projectCode">
              <ElSelect v-model="form.projectCode" class="w-full">
                <ElOption v-for="project in projects" :key="project.code" :label="project.name" :value="project.code" />
              </ElSelect>
            </ElFormItem>
          </ElCol>
        </ElRow>
        <ElRow :gutter="16">
          <ElCol :md="12" :xs="24">
            <ElFormItem label="模板名称" prop="name">
              <ElInput v-model="form.name" placeholder="例如：游戏主配置" />
            </ElFormItem>
          </ElCol>
        </ElRow>
        <ElRow :gutter="16">
          <ElCol :md="12" :xs="24">
            <ElFormItem label="模板编码" prop="code">
              <ElInput v-model="form.code" placeholder="例如：game-server" />
            </ElFormItem>
          </ElCol>
          <ElCol :span="24">
            <ElFormItem label="描述">
              <ElInput v-model="form.description" type="textarea" :rows="2" placeholder="说明模板用途与适用场景" />
            </ElFormItem>
          </ElCol>
        </ElRow>
        <ElFormItem label="系统变量">
          <div class="flex flex-wrap gap-6px">
            <ElTag v-for="key in systemVariables" :key="key" effect="plain" type="info">{{ key }}</ElTag>
          </div>
        </ElFormItem>
        <ElFormItem label="端口分配">
          <ElRadioGroup v-model="portMode">
            <ElRadio value="manual">手填端口</ElRadio>
            <ElRadio value="auto">自动分配端口段</ElRadio>
          </ElRadioGroup>
        </ElFormItem>
        <template v-if="portMode === 'auto'">
          <ElFormItem>
            <template #label>
              起始端口
              <ElTooltip
                placement="top"
                content="预计端口 = 起始端口 + 偏移，仅用于编辑时预览。实际端口以所选区服的主机端口预留为准，渲染预览后可确认预留。"
              >
                <span class="inline-flex text-14px text-[var(--el-text-color-secondary)]">
                  <SvgIcon icon="mdi:help-circle-outline" />
                </span>
              </ElTooltip>
              ：
            </template>
            <ElInputNumber v-model="examplePortStart" :min="1" :max="65535" controls-position="right" />
          </ElFormItem>
          <ElFormItem label="每服端口数">
            <ElInputNumber v-model="portBlockSize" :min="1" :max="65535" />
          </ElFormItem>
          <ElFormItem label="服务端口偏移">
            <div class="w-full">
              <ElButton @click="openPortPicker">从文件识别端口变量</ElButton>
              <div v-if="portPickerOpen" class="mt-8px flex flex-col gap-8px">
                <ElCheckboxGroup v-if="portCandidates.length" v-model="selectedPortKeys" aria-label="候选端口变量">
                  <ElCheckbox v-for="key in portCandidates" :key="key" :value="key">{{ key }}</ElCheckbox>
                </ElCheckboxGroup>
                <p v-else class="text-12px text-[var(--el-text-color-secondary)]">
                  请先在文件路径或正文中引用待分配的变量。
                </p>
                <div class="flex gap-8px">
                  <ElButton :disabled="!selectedPortKeys.length" @click="applyPortCandidates">加入选中变量</ElButton>
                  <ElButton text @click="portPickerOpen = false">取消</ElButton>
                </div>
              </div>
              <ElTable v-if="portRows.length" :data="portRows" row-key="key" border size="small" class="mt-8px w-full">
                <ElTableColumn prop="key" label="端口变量" min-width="140" show-overflow-tooltip>
                  <template #default="{ row }">
                    <span class="font-mono">{{ row.key }}</span>
                  </template>
                </ElTableColumn>
                <ElTableColumn label="偏移" min-width="130">
                  <template #default="{ row }">
                    <ElInputNumber
                      v-model="row.offset"
                      :min="0"
                      :max="65534"
                      size="small"
                      controls-position="right"
                      :aria-label="row.key + ' 偏移'"
                    />
                    <p v-if="offsetError(row.offset)" class="text-12px text-[var(--el-color-danger)]" role="alert">
                      {{ offsetError(row.offset) }}
                    </p>
                  </template>
                </ElTableColumn>
                <ElTableColumn label="预计端口" width="100" align="center">
                  <template #default="{ row }">
                    <span class="tabular-nums">
                      {{ offsetError(row.offset) ? '—' : examplePortStart + row.offset }}
                    </span>
                  </template>
                </ElTableColumn>
                <ElTableColumn label="操作" width="70" align="center">
                  <template #default="{ row }">
                    <ElButton link type="danger" @click="removePortKey(row.key)">移除</ElButton>
                  </template>
                </ElTableColumn>
              </ElTable>
            </div>
          </ElFormItem>
        </template>
        <ElFormItem v-if="allocatedVariableKeys.length" label="自动端口">
          <div class="flex flex-wrap items-center gap-6px">
            <ElTag v-for="key in allocatedVariableKeys" :key="key" effect="plain">{{ key }}</ElTag>
            <ElTooltip placement="top" content="取值来自所选区服的主机端口预留。">
              <span class="inline-flex text-14px text-[var(--el-text-color-secondary)]">
                <SvgIcon icon="mdi:help-circle-outline" />
              </span>
            </ElTooltip>
          </div>
        </ElFormItem>

        <div class="mb-12px flex flex-wrap items-center justify-between gap-8px">
          <div class="flex items-center gap-6px">
            <p class="text-14px font-medium">变量定义</p>
            <ElTooltip
              placement="top"
              content="在模板内容中使用 ${变量名} 引用变量；支持嵌套 key（如 redis.ip）与对象/数组默认值。zone.* 为平台自动注入（zone.id / zone.name / zone.ip / zone.host / zone.port / zone.environment），无需在此定义。"
            >
              <span class="inline-flex text-14px text-[var(--el-text-color-secondary)]">
                <SvgIcon icon="mdi:help-circle-outline" />
              </span>
            </ElTooltip>
          </div>
        </div>

        <div v-if="editableVariables.length" class="mb-12px flex-col gap-10px">
          <div v-for="{ variable, index } in editableVariables" :key="index" class="flex-col gap-4px">
            <div class="flex flex-wrap items-center gap-6px">
              <ElInput v-model="variable.key" placeholder="变量名" class="w-180px shrink-0" />
              <ElSelect v-model="variable.valueType" placeholder="文本" aria-label="变量类型" class="w-100px">
                <ElOption v-for="type in variableTypes" :key="type.value" :label="type.label" :value="type.value" />
              </ElSelect>
              <ElSelect
                v-if="variable.valueType === 'enum'"
                v-model="variable.options"
                multiple
                filterable
                allow-create
                default-first-option
                aria-label="枚举选项"
                placeholder="输入选项后回车"
                class="min-w-160px flex-1"
              >
                <ElOption v-for="option in variable.options ?? []" :key="option" :label="option" :value="option" />
              </ElSelect>
              <ElInput v-model="variable.defaultValue" placeholder="默认值或表达式" class="min-w-160px flex-1" />
              <ElInput v-model="variable.description" placeholder="说明（可选）" class="w-200px shrink-0" />
              <div class="flex items-center gap-6px">
                <ElCheckbox v-model="variable.required">必填</ElCheckbox>
                <ElButton link type="primary" :disabled="!variable.key.trim()" @click="insertVariable(variable)">
                  插入变量
                </ElButton>
                <ElButton link type="danger" @click="removeVariable(index)">删除</ElButton>
              </div>
            </div>
            <p
              v-if="isVariableUnreferenced(variable.key)"
              class="text-12px text-[var(--el-text-color-secondary)]"
              role="status"
            >
              未被任何文件引用，请确认是否还需要
            </p>
          </div>
        </div>
        <div
          v-else
          class="mb-12px border border-[var(--el-border-color)] rounded-6px border-dashed px-16px py-20px text-center text-13px text-[var(--el-text-color-secondary)]"
        >
          暂无需要手填的项目变量
        </div>
        <div class="mb-16px flex flex-wrap items-center gap-8px">
          <ElButton size="small" @click="addVariable">＋ 添加变量</ElButton>
          <ElButton size="small" @click="detectVariablesFromContent">从模板内容探测变量</ElButton>
          <ElTooltip placement="top" content="探测会检查所有文件的路径和正文，只补充尚未定义的项目变量。">
            <span class="inline-flex text-14px text-[var(--el-text-color-secondary)]">
              <SvgIcon icon="mdi:help-circle-outline" />
            </span>
          </ElTooltip>
        </div>

        <div class="mb-12px flex items-center justify-between gap-8px">
          <p class="text-14px font-medium">文件清单</p>
          <ElButton size="small" @click="addFile">添加文件</ElButton>
        </div>
        <div class="flex flex-col gap-16px md:flex-row">
          <div class="shrink-0 md:w-220px">
            <FileList v-model="activeFileIndex" :files="editingFiles" removable @remove="removeFileAt" />
          </div>
          <div class="min-w-0 flex-1">
            <ElRow :gutter="16">
              <ElCol :md="14" :xs="24">
                <ElFormItem label="目标文件路径">
                  <ElInput ref="filePathInputRef" v-model="activeFile.filePath" placeholder="例如：conf/server.yaml" />
                </ElFormItem>
              </ElCol>
              <ElCol :md="10" :xs="24">
                <ElFormItem label="文件类型">
                  <ElSelect v-model="activeFile.fileType" class="w-full">
                    <ElOption
                      v-for="option in configFileTypeOptions"
                      :key="option.value"
                      :label="option.label"
                      :value="option.value"
                    />
                  </ElSelect>
                </ElFormItem>
              </ElCol>
            </ElRow>
            <ElFormItem label="模板内容">
              <div class="code-editor-wrapper w-full">
                <CodeEditor
                  ref="configEditorRef"
                  v-model="activeFile.content"
                  :language="formEditorLanguage"
                  height="360px"
                />
              </div>
            </ElFormItem>
          </div>
        </div>
      </ElForm>

      <template #footer>
        <div class="flex justify-end gap-8px">
          <ElButton @click="drawerVisible = false">取消</ElButton>
          <ElButton type="primary" :loading="templateSaving" @click="handleSave">保存</ElButton>
        </div>
      </template>
    </ElDrawer>

    <ElDrawer v-model="previewVisible" title="配置模板预览" size="min(900px, 100%)">
      <div v-if="previewTemplate" class="flex-col gap-24px">
        <section class="flex-col gap-14px">
          <p class="flex items-center gap-4px text-14px text-[var(--el-color-primary)] font-medium">基本信息</p>
          <div class="grid grid-cols-1 gap-x-32px gap-y-12px sm:grid-cols-2">
            <div
              v-for="item in previewBasicItems"
              :key="item.label"
              class="min-w-0 flex items-center gap-8px"
              :class="item.full ? 'sm:col-span-2' : ''"
            >
              <span class="w-70px shrink-0 whitespace-nowrap text-right text-13px text-[var(--el-text-color-regular)]">
                {{ item.label }}
              </span>
              <span class="w-10px shrink-0 text-center text-13px text-[var(--el-text-color-regular)]">:</span>
              <div
                class="h-32px min-w-0 flex flex-1 items-center overflow-hidden border border-[var(--el-border-color)] rounded-4px bg-[var(--el-fill-color-blank)] px-12px"
              >
                <span class="truncate text-13px" :class="item.mono ? 'font-mono' : ''">
                  {{ item.value }}
                </span>
              </div>
            </div>
          </div>
        </section>

        <section class="flex-col gap-14px">
          <p class="flex items-center gap-4px text-14px text-[var(--el-color-primary)] font-medium">变量定义</p>
          <ElTable :data="previewTemplate.variables" border size="small">
            <ElTableColumn label="变量名" min-width="170">
              <template #default="{ row }">
                <span class="font-mono">{{ row.key }}</span>
              </template>
            </ElTableColumn>
            <ElTableColumn label="默认值" min-width="150">
              <template #default="{ row }">
                <span class="break-all font-mono">{{ variableDefaultText(row.defaultValue) }}</span>
              </template>
            </ElTableColumn>
            <ElTableColumn prop="description" label="说明" min-width="200" />
            <ElTableColumn label="引用文件" min-width="180" show-overflow-tooltip>
              <template #default="{ row }">
                <span class="text-13px font-mono">{{ variableFileLabels(row.key).join('、') || '未引用' }}</span>
              </template>
            </ElTableColumn>
            <ElTableColumn label="必填" width="80" align="center">
              <template #default="{ row }">
                <ElTag :type="row.required ? 'warning' : 'info'" effect="plain" size="small">
                  {{ row.required ? '是' : '否' }}
                </ElTag>
              </template>
            </ElTableColumn>
            <template #empty>
              <ElEmpty description="该模板没有变量定义" :image-size="60" />
            </template>
          </ElTable>
        </section>

        <section class="flex-col gap-14px">
          <p class="flex items-center gap-4px text-14px text-[var(--el-color-primary)] font-medium">模板文件</p>
          <div class="flex flex-col gap-16px md:flex-row">
            <div class="shrink-0 md:w-220px">
              <FileList v-model="previewFileIndex" :files="previewFiles" />
            </div>
            <div class="min-w-0 flex-col flex-1 gap-8px">
              <p class="break-all text-13px font-mono">{{ previewFile?.filePath || '-' }}</p>
              <div class="code-editor-wrapper">
                <CodeEditor
                  :model-value="previewFile?.content ?? ''"
                  :language="previewEditorLanguage"
                  height="420px"
                  readonly
                />
              </div>
            </div>
          </div>
        </section>
      </div>
    </ElDrawer>

    <ElDrawer v-model="renderVisible" title="按区服渲染预览" size="min(900px, 100%)">
      <ElForm label-width="104px" label-suffix="：" class="responsive-form">
        <ElRow :gutter="16">
          <ElCol :md="12" :xs="24">
            <ElFormItem label="项目">
              <ElSelect
                v-model="renderProjectCode"
                :disabled="!!renderTemplate?.projectCode"
                class="w-full"
                @change="handleRenderProjectChange"
              >
                <ElOption v-for="project in projects" :key="project.code" :label="project.name" :value="project.code" />
              </ElSelect>
            </ElFormItem>
          </ElCol>
          <ElCol :md="12" :xs="24">
            <ElFormItem label="区服">
              <ElSelect v-model="renderZoneId" class="w-full" @change="clearRenderedFiles">
                <ElOption
                  v-for="zone in renderZoneOptions"
                  :key="zone.id"
                  :label="`${zone.id} · ${zone.name}`"
                  :value="zone.id"
                />
              </ElSelect>
            </ElFormItem>
          </ElCol>
        </ElRow>
        <ElFormItem v-if="renderVariables.length" label="项目变量">
          <div class="w-full flex-col gap-8px">
            <label v-for="variable in renderVariables" :key="variable.key" class="flex flex-col gap-4px">
              <span>{{ variable.key }}{{ variable.required ? '（必填）' : '' }}</span>
              <ElSelect
                v-if="variable.valueType === 'enum' || variable.valueType === 'boolean'"
                v-model="renderOverrides[variable.key]"
                clearable
                @change="clearRenderedFiles"
              >
                <ElOption
                  v-for="option in variable.valueType === 'boolean' ? ['true', 'false'] : (variable.options ?? [])"
                  :key="option"
                  :label="option"
                  :value="option"
                />
              </ElSelect>
              <ElInput
                v-else
                v-model="renderOverrides[variable.key]"
                :placeholder="variable.description"
                @input="clearRenderedFiles"
              />
            </label>
          </div>
        </ElFormItem>
        <div class="flex justify-end gap-8px">
          <ElButton v-if="canManage" type="primary" :loading="renderLoading" @click="handleRender">渲染预览</ElButton>
          <ElButton v-if="canReservePorts" :disabled="renderLoading" @click="confirmPortReservation">确认预留</ElButton>
        </div>
      </ElForm>
      <div v-if="renderPortBlock" class="mt-12px flex flex-wrap items-center gap-8px">
        <span v-if="selectedRenderZone">{{ selectedRenderZone.id }} · {{ selectedRenderZone.name }}</span>
        <span v-if="selectedRenderZone?.primaryHost">主机 {{ selectedRenderZone.primaryHost }}</span>
        <ElTag :type="renderPortBlock.existing ? 'success' : 'info'" effect="plain">
          {{ renderPortBlock.existing ? '已预留' : '候选端口段' }} {{ renderPortBlock.start }}–{{ renderPortBlock.end }}
        </ElTag>
        <span v-for="(port, key) in renderPortBlock.ports" :key="key" class="text-12px font-mono">
          {{ key }}={{ port }}
        </span>
      </div>
      <div v-if="renderedFile" class="mt-16px flex flex-col gap-16px md:flex-row">
        <div class="flex-col shrink-0 gap-8px md:w-220px">
          <span class="text-13px text-[var(--el-text-color-regular)]">生成文件（{{ renderedFiles.length }}）</span>
          <FileList v-model="renderedFileIndex" :files="renderedFiles" :errors="renderedErrors" />
        </div>
        <div class="code-editor-wrapper min-w-0 flex-col flex-1 gap-8px">
          <p class="break-all text-13px font-mono">{{ renderedFile.filePath }}</p>
          <ElAlert
            v-if="renderedFile.validationError"
            :title="renderedFile.validationError"
            type="warning"
            :closable="false"
          />
          <CodeEditor :model-value="renderedFile.content" :language="renderEditorLanguage" height="420px" readonly />
        </div>
      </div>
    </ElDrawer>
  </div>
</template>
