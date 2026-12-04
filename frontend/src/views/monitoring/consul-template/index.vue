<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessageBox } from 'element-plus';
import type { FormInstance, FormRules } from 'element-plus';
import type {
  ConsulConnection,
  ConsulRemoteRead,
  ConsulRemoteReadInput,
  ConsulTemplateFile,
  ConsulTemplateFileInput
} from '@/service/api/monitoring';
import {
  compareConsulRemoteRead,
  deleteConsulTemplate,
  deployConsulTemplate,
  getConsulConnections,
  getConsulTemplates,
  saveConsulTemplate
} from '@/service/api/monitoring';
import { fetchGetHostOptions } from '@/service/api/jobs';
import { useAuth } from '@/hooks/business/auth';
import { $t } from '@/locales';
import CodeEditor from '@/components/common/code-editor/index.vue';
import { useRemoteRead } from './use-remote-read';

defineOptions({ name: 'MonitoringConsulTemplate' });

const { hasAuth } = useAuth();
const { reading, readRemote, cancelRead } = useRemoteRead();
const canReadRemote = computed(() => hasAuth('consul.template:read_remote') || hasAuth('consul.template:deploy'));
const router = useRouter();
const route = useRoute();
const hasRulesRoute = computed(() => router.hasRoute('monitoring_rules'));
const connections = shallowRef<ConsulConnection[]>([]);
async function loadConnections() {
  const { data, error } = await getConsulConnections();
  if (!error && data) connections.value = data;
}

const keyword = ref('');
const query = ref('');
const templateFilter = ref('');
const rows = shallowRef<ConsulTemplateFile[]>([]);
const loading = ref(false);
const visibleRows = computed(() =>
  rows.value.filter(
    row =>
      (!templateFilter.value || String(row.id) === templateFilter.value) &&
      `${row.name} ${row.path} ${row.kv_key || ''}`.toLowerCase().includes(query.value.toLowerCase())
  )
);
const page = ref(1);
const pageSize = ref(20);
const pagedRows = computed(() =>
  visibleRows.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value)
);

const columnChecks = ref<UI.TableColumnCheck[]>([
  { prop: 'name', label: $t('page.monitoring.consulTemplate.name'), checked: true, visible: true },
  { prop: 'host', label: $t('page.monitoring.consulTemplate.host'), checked: true, visible: true },
  { prop: 'path', label: $t('page.monitoring.consulTemplate.path'), checked: true, visible: true },
  { prop: 'rule', label: $t('page.monitoring.consulTemplate.rule'), checked: true, visible: true },
  { prop: 'deploy', label: $t('page.monitoring.consulTemplate.lastDeploy'), checked: true, visible: true },
  { prop: 'message', label: $t('page.monitoring.consulTemplate.deployMessage'), checked: true, visible: true },
  { prop: 'operate', label: $t('common.operate'), checked: true, visible: true }
]);

function isColumnVisible(prop: string) {
  return columnChecks.value.some(column => column.prop === prop && column.checked);
}

const deployStatusMeta: Record<string, { label: string; tag: 'info' | 'success' | 'danger' }> = {
  pending: { label: $t('page.monitoring.consulTemplate.deployStatus.pending'), tag: 'info' },
  queued: { label: $t('page.monitoring.consulTemplate.deployStatus.queued'), tag: 'info' },
  running: { label: $t('page.monitoring.consulTemplate.deployStatus.running'), tag: 'info' },
  canceled: { label: $t('page.monitoring.consulTemplate.deployStatus.canceled'), tag: 'info' },
  success: { label: $t('page.monitoring.consulTemplate.deployStatus.success'), tag: 'success' },
  failure: { label: $t('page.monitoring.consulTemplate.deployStatus.failure'), tag: 'danger' }
};

function deployTag(status: string) {
  return (
    deployStatusMeta[status] || {
      label: $t('page.monitoring.consulTemplate.deployStatus.unknown'),
      tag: 'info' as const
    }
  );
}

function formatTime(value?: string | null) {
  return value ? value.replace('T', ' ').slice(0, 19) : '—';
}

async function load() {
  loading.value = true;
  try {
    const { data, error } = await getConsulTemplates();
    if (!error && data) rows.value = data;
  } finally {
    loading.value = false;
  }
}

function search() {
  templateFilter.value = '';
  query.value = keyword.value.trim();
  page.value = 1;
}

function reset() {
  keyword.value = '';
  search();
}

function handleSizeChange() {
  page.value = 1;
}

const editor = ref(false);
const editingId = ref<number>();
const saving = ref(false);
const formRef = shallowRef<FormInstance>();
const form = ref<ConsulTemplateFileInput>(emptyForm());
let editorSequence = 0;
const fileKind = computed<{ label: string; tag: 'success' | 'primary' | 'info' }>(() => {
  const path = form.value.path.trim().toLowerCase();
  if (path.endsWith('.ctmpl')) return { label: $t('page.monitoring.consulTemplate.fileKind.ctmpl'), tag: 'success' };
  if (path.endsWith('.hcl')) return { label: $t('page.monitoring.consulTemplate.fileKind.hcl'), tag: 'primary' };
  return { label: $t('page.monitoring.consulTemplate.fileKind.bySuffix'), tag: 'info' };
});

const PATH_PATTERN = /^\/[A-Za-z0-9_./-]{1,500}$/;
const RELOAD_TOKEN_PATTERN = /^[A-Za-z0-9_@%+=:,./-]{1,256}$/;
const RELOAD_BIN_ALLOWLIST = new Set([
  'systemctl',
  'service',
  'killall',
  'pkill',
  '/bin/systemctl',
  '/usr/bin/systemctl',
  '/sbin/service',
  '/usr/sbin/service',
  '/usr/bin/pkill',
  '/usr/bin/killall',
  '/usr/bin/consul-template',
  '/usr/local/bin/consul-template'
]);

type ValidateCallback = (error?: Error) => void;

function validatePath(_rule: unknown, value: string, callback: ValidateCallback) {
  const path = (value || '').trim();
  if (!path) {
    callback();
    return;
  }
  if (!PATH_PATTERN.test(path)) {
    callback(new Error($t('page.monitoring.consulTemplate.form.pathInvalid')));
    return;
  }
  if (path.includes('..') || path.endsWith('/')) {
    callback(new Error($t('page.monitoring.consulTemplate.form.pathTraversal')));
    return;
  }
  callback();
}

function validateReloadCommand(_rule: unknown, value: string, callback: ValidateCallback) {
  const command = (value || '').trim().split(/\s+/).filter(Boolean).join(' ');
  if (!command) {
    callback();
    return;
  }
  const tokens = command.split(' ');
  if (tokens.some(token => !RELOAD_TOKEN_PATTERN.test(token))) {
    callback(new Error($t('page.monitoring.consulTemplate.form.reloadCommandInvalidChars')));
    return;
  }
  const binary = tokens[0].split('/').pop() || '';
  const allowed =
    (binary === 'systemctl' &&
      tokens.length === 3 &&
      ['reload', 'restart'].includes(tokens[1]) &&
      ['consul-template', 'consul-template.service'].includes(tokens[2])) ||
    (binary === 'service' &&
      tokens.length === 3 &&
      ['reload', 'restart'].includes(tokens[1]) &&
      tokens[2] === 'consul-template') ||
    (binary === 'pkill' && tokens.slice(1).join(' ') === '-HUP -x consul-template') ||
    (binary === 'killall' && tokens.slice(1).join(' ') === '-HUP consul-template');
  if (!RELOAD_BIN_ALLOWLIST.has(tokens[0]) || !allowed) {
    callback(new Error($t('page.monitoring.consulTemplate.form.reloadCommandNotAllowed')));
    return;
  }
  callback();
}

const rules: FormRules = {
  name: [{ required: true, message: $t('page.monitoring.consulTemplate.form.nameRequired'), trigger: 'blur' }],
  host: [{ required: true, message: $t('page.monitoring.consulTemplate.form.hostRequired'), trigger: 'change' }],
  path: [
    { required: true, message: $t('page.monitoring.consulTemplate.form.pathRequired'), trigger: 'blur' },
    { validator: validatePath, trigger: 'blur' }
  ],
  reload_command: [{ validator: validateReloadCommand, trigger: 'blur' }]
};

const baseline = ref('');
const dirty = computed(() => editor.value && baseline.value !== formSnapshot(form.value));

function formSnapshot(value: ConsulTemplateFileInput) {
  return JSON.stringify(value);
}

function emptyForm(): ConsulTemplateFileInput {
  return { name: '', host: undefined, path: '', content: '', reload_command: 'systemctl reload consul-template' };
}

function confirmDiscard() {
  return ElMessageBox.confirm(
    $t('page.monitoring.consulTemplate.discardMessage'),
    $t('page.monitoring.consulTemplate.discardTitle'),
    {
      type: 'warning',
      confirmButtonText: $t('page.monitoring.consulTemplate.discardConfirm'),
      cancelButtonText: $t('page.monitoring.consulTemplate.discardCancel')
    }
  )
    .then(() => true)
    .catch(() => false);
}

function handleBeforeClose(done: () => void) {
  if (!dirty.value) {
    done();
    return;
  }
  confirmDiscard().then(confirm => {
    if (confirm) done();
  });
}

async function requestClose() {
  if (dirty.value && !(await confirmDiscard())) return;
  editor.value = false;
}

const hostOptions = shallowRef<Api.Jobs.HostOption[]>([]);
const hostLoading = ref(false);

async function searchHosts(keywordValue: string) {
  hostLoading.value = true;
  try {
    const { data, error } = await fetchGetHostOptions(keywordValue.trim() || undefined, {
      os_family: 'linux',
      status: 'active'
    });
    if (!error && data) hostOptions.value = data.list;
  } finally {
    hostLoading.value = false;
  }
}

function hostLabel(option: Api.Jobs.HostOption) {
  return `${option.hostname} (${option.internalIp})`;
}

function ensureHostOption(row: ConsulTemplateFile) {
  if (!hostOptions.value.some(item => item.id === row.host)) {
    hostOptions.value = [
      { id: row.host, hostname: row.host_name, internalIp: row.host_ip, osFamily: 'linux' },
      ...hostOptions.value
    ];
  }
}

function add() {
  editorSequence += 1;
  editingId.value = undefined;
  form.value = emptyForm();
  baseline.value = formSnapshot(form.value);
  editor.value = true;
  loadConnections();
  if (!hostOptions.value.length) searchHosts('');
}

function edit(row: ConsulTemplateFile) {
  editorSequence += 1;
  editingId.value = row.id;
  form.value = {
    name: row.name,
    host: row.host,
    path: row.path,
    content: row.content,
    reload_command: row.reload_command,
    kv_connection: row.kv_connection ?? null,
    kv_key: row.kv_key ?? '',
    rendered_path: row.rendered_path ?? '',
    reload_target: row.reload_target ?? ''
  };
  baseline.value = formSnapshot(form.value);
  editor.value = true;
  loadConnections();
  ensureHostOption(row);
}

function closeEditor() {
  editorSequence += 1;
  cancelRead();
  editor.value = false;
}

function isCurrentDraft(snapshot: { host: number; path: string; content: string; sequence: number }): boolean {
  return (
    editor.value &&
    editorSequence === snapshot.sequence &&
    form.value.host === snapshot.host &&
    form.value.path === snapshot.path &&
    form.value.content === snapshot.content
  );
}

async function readFromHost() {
  const { host, path, content } = form.value;
  if (!host || !path.trim()) {
    window.$message?.warning($t('page.monitoring.consulTemplate.selectHostAndPath'));
    return;
  }
  const sequence = editorSequence;
  const snapshot = { host, path, content, sequence };
  const result = await readRemote({ host, path });
  if (!result || sequence !== editorSequence || !editor.value) return;
  if (!isCurrentDraft(snapshot)) {
    window.$message?.warning($t('page.monitoring.consulTemplate.draftChanged'));
    return;
  }
  if (!result.exists || result.content === null) {
    window.$message?.warning($t('page.monitoring.consulTemplate.remoteMissing'));
    return;
  }
  if (content && content !== result.content) {
    try {
      await ElMessageBox.confirm(
        $t('page.monitoring.consulTemplate.replaceDraftConfirm'),
        $t('page.monitoring.consulTemplate.replaceDraftTitle'),
        {
          type: 'warning'
        }
      );
    } catch {
      return;
    }
  }
  if (isCurrentDraft(snapshot)) {
    form.value.content = result.content;
    window.$notification?.success($t('page.monitoring.consulTemplate.draftRead'));
  }
}

async function save() {
  if (saving.value) return;
  form.value.path = form.value.path.trim();
  form.value.reload_command = form.value.reload_command.trim().split(/\s+/).filter(Boolean).join(' ');
  if (!(await formRef.value?.validate().catch(() => false))) return;
  saving.value = true;
  try {
    const { error } = await saveConsulTemplate(editingId.value, {
      ...form.value,
      kv_connection: form.value.kv_connection ?? null
    });
    if (!error) {
      editor.value = false;
      window.$notification?.success($t('page.monitoring.consulTemplate.saveSuccess'));
      await load();
    }
  } finally {
    saving.value = false;
  }
}

async function remove(row: ConsulTemplateFile) {
  const { error } = await deleteConsulTemplate(row.id);
  if (!error) {
    window.$notification?.success($t('page.monitoring.consulTemplate.deleteSuccess'));
    await load();
  }
}

const deployingId = ref<number>();
const comparisonVisible = ref(false);
const comparisonRead = shallowRef<ConsulRemoteRead>();
const comparisonRow = shallowRef<ConsulTemplateFile>();
const comparisonContent = ref('');
const comparisonDiff = ref('');
const comparisonError = ref('');
const comparisonPath = ref('');
const comparisonHost = ref('');
const comparing = ref(false);
let comparisonSequence = 0;

async function compareFile(input: ConsulRemoteReadInput, content: string, row?: ConsulTemplateFile) {
  comparisonSequence += 1;
  const sequence = comparisonSequence;
  comparisonRow.value = row;
  comparisonPath.value = input.path;
  comparisonHost.value = row
    ? `${row.host_name} (${row.host_ip})`
    : $t('page.monitoring.consulTemplate.hostFallback', { id: input.host });
  comparisonRead.value = undefined;
  comparisonContent.value = content;
  comparisonDiff.value = '';
  comparisonError.value = '';
  comparisonVisible.value = true;
  comparing.value = true;
  try {
    const remote = await readRemote(input);
    if (sequence !== comparisonSequence || !comparisonVisible.value) return;
    if (!remote) {
      comparisonError.value = $t('page.monitoring.consulTemplate.readIncomplete');
      return;
    }
    const { data, error } = await compareConsulRemoteRead(remote.id, content);
    if (sequence !== comparisonSequence || !comparisonVisible.value) return;
    if (error || !data) {
      comparisonError.value = $t('page.monitoring.consulTemplate.compareFailed');
      return;
    }
    comparisonRead.value = remote;
    comparisonDiff.value =
      data.diff ||
      (data.changed
        ? $t('page.monitoring.consulTemplate.diffCreateEmpty')
        : $t('page.monitoring.consulTemplate.diffIdentical'));
  } finally {
    if (sequence === comparisonSequence) comparing.value = false;
  }
}

function showDraftDiff() {
  if (!form.value.host || !form.value.path.trim()) {
    window.$message?.warning($t('page.monitoring.consulTemplate.selectHostAndPath'));
    return;
  }
  compareFile({ host: form.value.host, path: form.value.path }, form.value.content);
}

function closeComparison() {
  comparisonSequence += 1;
  cancelRead();
  comparisonRead.value = undefined;
  comparing.value = false;
}

function deploy(row: ConsulTemplateFile) {
  compareFile({ host: row.host, path: row.path, template_id: row.id, revision: row.revision }, row.content, row);
}

async function confirmDeploy() {
  const row = comparisonRow.value;
  const remote = comparisonRead.value;
  if (!row || !remote || deployingId.value !== undefined) return;
  deployingId.value = row.id;
  try {
    await ElMessageBox.confirm(
      $t('page.monitoring.consulTemplate.deployConfirm', {
        name: row.name,
        host: row.host_name,
        path: row.path
      }),
      $t('page.monitoring.consulTemplate.deployConfirmTitle'),
      {
        type: 'warning',
        confirmButtonText: $t('page.monitoring.consulTemplate.deployAction'),
        cancelButtonText: $t('common.cancel')
      }
    );
  } catch {
    deployingId.value = undefined;
    return;
  }
  deployingId.value = row.id;
  try {
    const { data, error } = await deployConsulTemplate(row.id, remote.id);
    if (!error && data) {
      window.$notification?.success($t('page.monitoring.consulTemplate.deploySubmitted'));
      comparisonVisible.value = false;
      await load();
    } else comparisonRead.value = undefined;
  } finally {
    deployingId.value = undefined;
  }
}

watch(
  () => route.query.template,
  template => {
    if (route.name !== 'monitoring_consul-template') return;
    templateFilter.value = typeof template === 'string' ? template : '';
    keyword.value = '';
    query.value = '';
    page.value = 1;
  },
  { immediate: true }
);
onMounted(load);
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <SearchPanel @reset="reset" @search="search">
      <ElForm label-width="80px" @submit.prevent="search">
        <ElFormItem :label="$t('page.monitoring.consulTemplate.keyword')">
          <ElInput
            v-model="keyword"
            clearable
            :placeholder="$t('page.monitoring.consulTemplate.keywordPlaceholder')"
            @keyup.enter="search"
          />
        </ElFormItem>
      </ElForm>
    </SearchPanel>
    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex items-center justify-between">
          <p>{{ $t('page.monitoring.consulTemplate.title') }}</p>
          <TableHeaderOperation
            v-model:columns="columnChecks"
            :loading="loading"
            :show-add="hasAuth('consul.template:create')"
            :show-batch-delete="false"
            @add="add"
            @refresh="load"
          />
        </div>
      </template>
      <div class="h-[calc(100%-52px)]">
        <ElTable v-loading="loading" height="100%" border class="sm:h-full" :data="pagedRows">
          <ElTableColumn
            v-if="isColumnVisible('name')"
            prop="name"
            :label="$t('page.monitoring.consulTemplate.name')"
            min-width="140"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('host')"
            :label="$t('page.monitoring.consulTemplate.host')"
            min-width="180"
            align="center"
            show-overflow-tooltip
          >
            <template #default="{ row }">{{ row.host_name }} ({{ row.host_ip }})</template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('path')"
            prop="path"
            :label="$t('page.monitoring.consulTemplate.path')"
            min-width="220"
            align="center"
            show-overflow-tooltip
          >
            <template #default="{ row }">
              <span class="font-mono">{{ row.path }}</span>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('rule')"
            :label="$t('page.monitoring.consulTemplate.rule')"
            min-width="235"
          >
            <template #default="{ row }">
              <div v-if="row.kv_key" class="flex flex-col items-start gap-4px">
                <RouterLink
                  v-if="hasRulesRoute && row.kv_connection"
                  class="text-primary font-mono"
                  :to="{
                    name: 'monitoring_rules',
                    query: { search: row.kv_key, connection: String(row.kv_connection) }
                  }"
                >
                  {{ row.kv_key }}
                </RouterLink>
                <span v-else class="font-mono">{{ row.kv_key }}</span>
                <span class="break-all text-12px">
                  {{ row.kv_connection_name || $t('page.monitoring.consulTemplate.connectionRemoved')
                  }}{{ row.kv_connection_active ? '' : $t('page.monitoring.consulTemplate.connectionUnavailable') }}
                </span>
                <span v-if="row.rendered_path" class="break-all text-12px font-mono">{{ row.rendered_path }}</span>
                <span v-if="row.reload_target" class="break-all text-12px">{{ row.reload_target }}</span>
              </div>
              <span v-else>—</span>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('deploy')"
            :label="$t('page.monitoring.consulTemplate.lastDeploy')"
            min-width="200"
            align="center"
          >
            <template #default="{ row }">
              <div class="flex items-center justify-center gap-8px">
                <ElTag :type="deployTag(row.last_deploy_status).tag">
                  {{ deployTag(row.last_deploy_status).label }}
                </ElTag>
                <span class="text-12px text-[var(--el-text-color-secondary)]">
                  {{ formatTime(row.last_deploy_at) }}
                </span>
              </div>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('message')"
            :label="$t('page.monitoring.consulTemplate.deployMessage')"
            min-width="160"
            align="center"
            show-overflow-tooltip
          >
            <template #default="{ row }">{{ row.last_deploy_message || '—' }}</template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('operate')"
            :label="$t('common.operate')"
            width="230"
            align="center"
            fixed="right"
          >
            <template #default="{ row }">
              <ElButton
                v-if="canReadRemote"
                link
                type="primary"
                :loading="deployingId === row.id"
                :disabled="deployingId !== undefined"
                @click="deploy(row)"
              >
                {{
                  hasAuth('consul.template:deploy')
                    ? $t('page.monitoring.consulTemplate.compareAndDeploy')
                    : $t('page.monitoring.consulTemplate.viewDiff')
                }}
              </ElButton>
              <ElButton v-if="hasAuth('consul.template:update')" link type="primary" @click="edit(row)">
                {{ $t('common.edit') }}
              </ElButton>
              <ElPopconfirm
                v-if="hasAuth('consul.template:delete')"
                :title="$t('page.monitoring.consulTemplate.deleteConfirm')"
                @confirm="remove(row)"
              >
                <template #reference>
                  <ElButton link type="danger">{{ $t('common.delete') }}</ElButton>
                </template>
              </ElPopconfirm>
            </template>
          </ElTableColumn>
          <template #empty>
            <ElEmpty :description="$t('page.monitoring.consulTemplate.empty')">
              <ElButton v-if="hasAuth('consul.template:create')" @click="add">
                {{ $t('page.monitoring.consulTemplate.addTemplate') }}
              </ElButton>
            </ElEmpty>
          </template>
        </ElTable>
      </div>
      <div class="mt-20px flex justify-end">
        <ElPagination
          v-if="visibleRows.length"
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="visibleRows.length"
          :page-sizes="[10, 20, 50, 100]"
          layout="total,prev,pager,next,sizes"
          @size-change="handleSizeChange"
        />
      </div>
    </ElCard>
    <ElDrawer
      v-model="editor"
      :title="
        editingId ? $t('page.monitoring.consulTemplate.editTitle') : $t('page.monitoring.consulTemplate.addTitle')
      "
      size="min(960px, 100vw)"
      :close-on-click-modal="false"
      :before-close="handleBeforeClose"
      @close="closeEditor"
    >
      <ElForm
        ref="formRef"
        :model="form"
        :rules="rules"
        :disabled="saving"
        label-width="132px"
        label-suffix="："
        require-asterisk-position="left"
      >
        <ElFormItem prop="name">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.consulTemplate.form.name')"
              :help="[$t('page.monitoring.consulTemplate.form.nameHelp')]"
            />
          </template>
          <ElInput v-model="form.name" maxlength="128" />
        </ElFormItem>
        <ElFormItem prop="host">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.consulTemplate.host')"
              :help="[$t('page.monitoring.consulTemplate.form.hostHelp')]"
            />
          </template>
          <ElSelect
            v-model="form.host"
            filterable
            remote
            clearable
            :remote-method="searchHosts"
            :loading="hostLoading"
            :placeholder="$t('page.monitoring.consulTemplate.form.hostPlaceholder')"
            class="w-full"
          >
            <ElOption v-for="item in hostOptions" :key="item.id" :value="item.id" :label="hostLabel(item)" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem prop="path">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.consulTemplate.path')"
              :help="[
                $t('page.monitoring.consulTemplate.form.pathHelp1'),
                $t('page.monitoring.consulTemplate.form.pathHelp2')
              ]"
            />
          </template>
          <div class="w-full">
            <ElInput v-model="form.path" placeholder="/etc/consul-template/conf.d/app.hcl" maxlength="512" />
            <div class="mt-6px flex items-center gap-8px text-12px">
              <ElTag :type="fileKind.tag" size="small" effect="plain">{{ fileKind.label }}</ElTag>
            </div>
          </div>
        </ElFormItem>
        <ElFormItem prop="reload_command">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.consulTemplate.form.reloadCommand')"
              :help="[
                $t('page.monitoring.consulTemplate.form.reloadCommandHelp1'),
                $t('page.monitoring.consulTemplate.form.reloadCommandHelp2')
              ]"
            />
          </template>
          <ElInput v-model="form.reload_command" placeholder="systemctl reload consul-template" maxlength="512" />
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.consulTemplate.form.kvConnection')">
          <ElSelect
            v-model="form.kv_connection"
            clearable
            filterable
            class="w-full"
            :placeholder="$t('page.monitoring.consulTemplate.form.kvConnectionPlaceholder')"
          >
            <ElOption
              v-for="connection in connections"
              :key="connection.id"
              :label="connection.name"
              :value="connection.id"
            />
          </ElSelect>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.consulTemplate.form.kvKey')">
          <ElInput
            v-model="form.kv_key"
            maxlength="512"
            :placeholder="$t('page.monitoring.consulTemplate.form.kvKeyPlaceholder')"
          />
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.consulTemplate.form.renderedPath')">
          <ElInput
            v-model="form.rendered_path"
            maxlength="512"
            placeholder="/usr/local/prometheus/rules/nbaHostRules.yml"
          />
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.consulTemplate.form.reloadTarget')">
          <div class="w-full">
            <ElInput
              v-model="form.reload_target"
              maxlength="255"
              :placeholder="$t('page.monitoring.consulTemplate.form.reloadTargetPlaceholder')"
            />
            <p class="mt-6px text-12px text-[var(--el-text-color-regular)]">
              {{ $t('page.monitoring.consulTemplate.form.reloadTargetHint') }}
            </p>
          </div>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.consulTemplate.form.content')"
              :help="[
                $t('page.monitoring.consulTemplate.form.contentHelp1'),
                $t('page.monitoring.consulTemplate.form.contentHelp2')
              ]"
            />
          </template>
          <div class="w-full">
            <div v-if="canReadRemote" class="mb-12px flex gap-8px">
              <ElButton :loading="reading" :disabled="saving" @click="readFromHost">
                {{ $t('page.monitoring.consulTemplate.readFromHost') }}
              </ElButton>
              <ElButton :disabled="reading || saving" @click="showDraftDiff">
                {{ $t('page.monitoring.consulTemplate.compareRemoteDiff') }}
              </ElButton>
            </div>
            <CodeEditor
              v-model="form.content"
              language="plaintext"
              height="460px"
              :placeholder="$t('page.monitoring.consulTemplate.form.contentPlaceholder')"
            />
          </div>
        </ElFormItem>
      </ElForm>
      <template #footer>
        <ElButton :disabled="saving" @click="requestClose">{{ $t('common.cancel') }}</ElButton>
        <ElButton type="primary" :loading="saving" :disabled="reading" @click="save">
          {{ $t('page.monitoring.consulTemplate.saveDraft') }}
        </ElButton>
      </template>
    </ElDrawer>
    <ElDrawer
      v-model="comparisonVisible"
      :title="$t('page.monitoring.consulTemplate.diff.title')"
      size="min(1080px, 100vw)"
      :close-on-click-modal="false"
      @close="closeComparison"
    >
      <p class="mb-16px break-all text-[var(--el-text-color-regular)]">{{ comparisonHost }} · {{ comparisonPath }}</p>
      <ElAlert v-if="comparisonError" :title="comparisonError" type="error" :closable="false" class="mb-16px" />
      <ElAlert
        v-else-if="comparisonRead?.exists === false"
        :title="$t('page.monitoring.consulTemplate.diff.remoteMissing')"
        type="info"
        :closable="false"
        class="mb-16px"
      />
      <ElSkeleton v-if="comparing" :rows="8" animated />
      <div v-else-if="comparisonRead" class="flex flex-col gap-16px">
        <div class="grid grid-cols-1 gap-16px lg:grid-cols-2">
          <section>
            <p>{{ $t('page.monitoring.consulTemplate.diff.remoteFile') }}</p>
            <CodeEditor :model-value="comparisonRead.content ?? ''" readonly language="plaintext" height="300px" />
          </section>
          <section>
            <p>
              {{
                comparisonRow
                  ? $t('page.monitoring.consulTemplate.diff.savedConfig')
                  : $t('page.monitoring.consulTemplate.diff.draftSnapshot')
              }}
            </p>
            <CodeEditor :model-value="comparisonContent" readonly language="plaintext" height="300px" />
          </section>
        </div>
        <section>
          <p>{{ $t('page.monitoring.consulTemplate.diff.diffTitle') }}</p>
          <CodeEditor :model-value="comparisonDiff" readonly language="plaintext" height="220px" />
        </section>
        <p class="text-12px text-[var(--el-text-color-regular)]">
          {{ $t('page.monitoring.consulTemplate.diff.validityHint') }}
        </p>
      </div>
      <template #footer>
        <ElButton @click="comparisonVisible = false">{{ $t('common.close') }}</ElButton>
        <ElButton
          v-if="comparisonRow && hasAuth('consul.template:deploy')"
          type="primary"
          :loading="deployingId !== undefined"
          :disabled="!comparisonRead || comparing"
          @click="confirmDeploy"
        >
          {{
            comparisonRow?.reload_command
              ? $t('page.monitoring.consulTemplate.diff.deployAndReload')
              : $t('page.monitoring.consulTemplate.diff.deployOnly')
          }}
        </ElButton>
      </template>
    </ElDrawer>
  </div>
</template>
