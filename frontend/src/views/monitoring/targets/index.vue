<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef } from 'vue';
import { useRouter } from 'vue-router';
import type { FormInstance } from 'element-plus';
import { fetchGetHostList } from '@/service/api/cmdb';
import type {
  ConsulConnection,
  MonitoringSyncRecord,
  MonitoringTarget,
  MonitoringTargetInput,
  TargetKind
} from '@/service/api/monitoring';
import {
  deleteMonitoringTarget,
  getConsulConnections,
  getMonitoringAlertRules,
  getMonitoringRecords,
  getMonitoringTargets,
  getPrometheusConfig,
  previewMonitoringTarget,
  saveMonitoringTarget,
  syncMonitoringTarget
} from '@/service/api/monitoring';
import { useAuth } from '@/hooks/business/auth';
import { $t } from '@/locales';
import HostImportDrawer from './modules/host-import-drawer.vue';

defineOptions({ name: 'MonitoringTargets' });

const { hasAuth } = useAuth();
const router = useRouter();
const hasPoliciesRoute = computed(() => router.hasRoute('monitoring_policies'));
const importVisible = ref(false);
const hostOptions = shallowRef<Api.Cmdb.HostRecord[]>([]);
const hostLoading = ref(false);
let hostSequence = 0;
let recordSequence = 0;

const keyword = ref('');
const query = ref('');
const page = ref(1);
const pageSize = ref(20);
const total = ref(0);
const rows = shallowRef<MonitoringTarget[]>([]);
const connections = shallowRef<ConsulConnection[]>([]);
const loading = ref(false);

const columnChecks = ref<UI.TableColumnCheck[]>([
  { prop: 'name', label: $t('page.monitoring.targets.name'), checked: true, visible: true },
  { prop: 'kind', label: $t('page.monitoring.targets.kind'), checked: true, visible: true },
  { prop: 'connection', label: $t('page.monitoring.targets.connection'), checked: true, visible: true },
  { prop: 'address', label: $t('page.monitoring.targets.address'), checked: true, visible: true },
  { prop: 'probe', label: $t('page.monitoring.targets.probe'), checked: true, visible: true },
  { prop: 'source', label: $t('page.monitoring.targets.source'), checked: true, visible: true },
  { prop: 'state', label: $t('page.monitoring.targets.syncState'), checked: true, visible: true },
  { prop: 'interval', label: $t('page.monitoring.targets.interval'), checked: true, visible: true },
  { prop: 'operate', label: $t('common.operate'), checked: true, visible: true }
]);

function isColumnVisible(prop: string) {
  return columnChecks.value.some(column => column.prop === prop && column.checked);
}
const editor = ref(false);
const editingId = ref<number>();
const saving = ref(false);
const formRef = shallowRef<FormInstance>();
const form = ref<MonitoringTargetInput>(emptyForm());
const missingSelectedHost = computed(
  () => form.value.host && !hostOptions.value.some(item => item.id === form.value.host)
);
const metaText = ref('{}');
const metaError = ref('');
const rules = {
  name: [{ required: true, message: $t('page.monitoring.targets.form.nameRequired'), trigger: 'blur' }],
  connection: [{ required: true, message: $t('page.monitoring.targets.form.connectionRequired'), trigger: 'change' }],
  address: [{ required: true, message: $t('page.monitoring.targets.form.addressRequired'), trigger: 'blur' }],
  probe_target: [{ required: true, message: $t('page.monitoring.targets.form.probeTargetRequired'), trigger: 'blur' }]
};
const kinds: { value: TargetKind; label: string }[] = [
  { value: 'host', label: $t('page.monitoring.targets.kinds.host') },
  { value: 'mysql', label: $t('page.monitoring.targets.kinds.mysql') },
  { value: 'redis', label: $t('page.monitoring.targets.kinds.redis') },
  { value: 'blackbox', label: $t('page.monitoring.targets.kinds.blackbox') }
];
const busyId = ref<number>();
const previewVisible = ref(false);
const previewTitle = ref($t('page.monitoring.targets.registerPreview'));
const previewContent = ref('');
const previewNote = ref('');
const recordsVisible = ref(false);
const records = shallowRef<MonitoringSyncRecord[]>([]);
const recordsTotal = ref(0);
const recordsPage = ref(1);
const recordsPageSize = ref(20);
const selectedTarget = shallowRef<MonitoringTarget>();
const recordsLoading = ref(false);
let timer: ReturnType<typeof setTimeout> | undefined;
let loadSequence = 0;
let disposed = false;

function emptyForm(): MonitoringTargetInput {
  return {
    name: '',
    connection: undefined,
    kind: 'host',
    address: '',
    port: 9100,
    tags: [],
    meta: {},
    check_enabled: false,
    probe_target: '',
    probe_module: 'http_2xx',
    sync_interval_minutes: 0,
    follow_host_address: false,
    address_source: 'internal'
  };
}
async function load() {
  loadSequence += 1;
  const sequence = loadSequence;
  loading.value = true;
  if (timer) clearTimeout(timer);
  try {
    const { data, error } = await getMonitoringTargets(page.value, query.value, pageSize.value);
    if (disposed || sequence !== loadSequence) return;
    if (!error && data) {
      rows.value = data.list;
      total.value = data.total;
      if (rows.value.some(row => ['queued', 'running'].includes(row.sync_state))) timer = setTimeout(load, 5000);
    }
  } finally {
    if (sequence === loadSequence) loading.value = false;
  }
}
async function init() {
  const { data, error } = await getConsulConnections();
  if (!error && data) connections.value = data;
  await load();
}
async function search() {
  page.value = 1;
  query.value = keyword.value.trim();
  await load();
}
function reset() {
  keyword.value = '';
  search();
}
function handleSizeChange() {
  page.value = 1;
  load();
}
function kindLabel(value: string) {
  return kinds.find(item => item.value === value)?.label || value;
}
const stateTextMap: Record<string, string> = {
  queued: $t('page.monitoring.targets.states.queued'),
  running: $t('page.monitoring.targets.states.running'),
  succeeded: $t('page.monitoring.targets.states.succeeded'),
  failed: $t('page.monitoring.targets.states.failed'),
  synced: $t('page.monitoring.targets.states.synced'),
  pending: $t('page.monitoring.targets.states.pending'),
  unregistered: $t('page.monitoring.targets.states.unregistered')
};

function stateLabel(value: string) {
  return stateTextMap[value] || value;
}
function stateType(value: string): 'success' | 'danger' | 'warning' | 'info' {
  if (value === 'synced' || value === 'succeeded') return 'success';
  if (value === 'failed') return 'danger';
  if (value === 'pending' || value === 'running' || value === 'queued') return 'warning';
  return 'info';
}
function isBusy(row: MonitoringTarget) {
  return ['queued', 'running'].includes(row.sync_state) || busyId.value === row.id;
}
function add() {
  editingId.value = undefined;
  form.value = emptyForm();
  metaText.value = '{}';
  metaError.value = '';
  editor.value = true;
  hostOptions.value = [];
}
function edit(row: MonitoringTarget) {
  editingId.value = row.id;
  form.value = {
    name: row.name,
    connection: row.connection,
    host: row.host,
    kind: row.kind,
    address: row.address,
    port: row.port,
    tags: [...row.tags],
    meta: { ...row.meta },
    check_enabled: row.check_enabled,
    probe_target: row.probe_target,
    probe_module: row.probe_module,
    sync_interval_minutes: row.sync_interval_minutes,
    follow_host_address: row.follow_host_address,
    address_source: row.address_source
  };
  metaText.value = JSON.stringify(row.meta, null, 2);
  metaError.value = '';
  editor.value = true;
  hostOptions.value = [];
}
function changeKind() {
  const ports: Record<TargetKind, number> = {
    host: 9100,
    mysql: 9104,
    redis: 9121,
    blackbox: 9115
  };
  form.value.port = ports[form.value.kind];
}
function parseMeta(): Record<string, string> | undefined {
  try {
    const parsed: unknown = JSON.parse(metaText.value || '{}');
    if (
      !parsed ||
      typeof parsed !== 'object' ||
      Array.isArray(parsed) ||
      Object.values(parsed).some(value => typeof value !== 'string')
    )
      throw new Error('invalid');
    return Object.fromEntries(Object.entries(parsed).map(([key, value]) => [key, String(value)]));
  } catch {
    metaError.value = $t('page.monitoring.targets.form.metaInvalid');
    return undefined;
  }
}
async function save() {
  metaError.value = '';
  const meta = parseMeta();
  if (!meta || !(await formRef.value?.validate().catch(() => false))) return;
  saving.value = true;
  try {
    const { error } = await saveMonitoringTarget(editingId.value, {
      ...form.value,
      meta
    });
    if (!error) {
      editor.value = false;
      window.$notification?.success($t('page.monitoring.targets.saveSuccess'));
      await load();
    }
  } finally {
    saving.value = false;
  }
}
async function preview(row: MonitoringTarget) {
  const { data, error } = await previewMonitoringTarget(row.id);
  if (!error && data) {
    previewTitle.value = $t('page.monitoring.targets.registerPreview');
    previewContent.value = JSON.stringify(data, null, 2);
    previewNote.value = $t('page.monitoring.targets.registerPreviewNote');
    previewVisible.value = true;
  }
}
async function config(row: MonitoringTarget) {
  const { data, error } = await getPrometheusConfig(row.connection);
  if (!error && data) {
    previewTitle.value = $t('page.monitoring.targets.prometheusConfig');
    previewContent.value = data.config;
    previewNote.value = data.note;
    previewVisible.value = true;
  }
}
async function showRules(row: MonitoringTarget) {
  const { data, error } = await getMonitoringAlertRules(row.connection);
  if (!error && data) {
    previewTitle.value = $t('page.monitoring.targets.baseAlertRules');
    previewContent.value = data.config;
    previewNote.value = data.note;
    previewVisible.value = true;
  }
}
async function operate(row: MonitoringTarget, operation: 'sync' | 'deregister') {
  busyId.value = row.id;
  try {
    const { error } = await syncMonitoringTarget(row.id, operation);
    if (!error) {
      window.$notification?.success($t('page.monitoring.targets.submitted'));
      await load();
    }
  } finally {
    busyId.value = undefined;
  }
}
async function register(row: MonitoringTarget) {
  await operate(row, 'sync');
}
async function deregister(row: MonitoringTarget) {
  await operate(row, 'deregister');
}
async function remove(row: MonitoringTarget) {
  const { error } = await deleteMonitoringTarget(row.id);
  if (!error) await load();
}
async function loadRecords() {
  const target = selectedTarget.value;
  if (!target) return;
  recordSequence += 1;
  const sequence = recordSequence;
  recordsLoading.value = true;
  try {
    const { data, error } = await getMonitoringRecords(target.id, recordsPage.value, recordsPageSize.value);
    if (disposed || sequence !== recordSequence) return;
    if (!error && data) {
      records.value = data.list;
      recordsTotal.value = data.total;
    }
  } finally {
    if (sequence === recordSequence) recordsLoading.value = false;
  }
}
function handleRecordsSizeChange() {
  recordsPage.value = 1;
  loadRecords();
}
async function showRecords(row: MonitoringTarget) {
  selectedTarget.value = row;
  records.value = [];
  recordsTotal.value = 0;
  recordsPage.value = 1;
  recordsVisible.value = true;
  await loadRecords();
}
function closeEditor() {
  editor.value = false;
}
async function openImport() {
  const { data, error } = await getConsulConnections();
  if (!error && data) {
    connections.value = data;
    importVisible.value = true;
  }
}
const triggerTextMap: Record<string, string> = {
  manual: $t('page.monitoring.targets.triggers.manual'),
  batch: $t('page.monitoring.targets.triggers.batch'),
  automatic: $t('page.monitoring.targets.triggers.automatic')
};

function triggerLabel(value: string) {
  return triggerTextMap[value] || value;
}

async function searchHosts(hostQuery: string) {
  hostSequence += 1;
  const sequence = hostSequence;
  hostLoading.value = true;
  try {
    const { data, error } = await fetchGetHostList({
      current: 1,
      size: 20,
      search: hostQuery
    });
    if (!disposed && sequence === hostSequence && !error && data) hostOptions.value = data.records;
  } finally {
    if (sequence === hostSequence) hostLoading.value = false;
  }
}
function selectHost(id: number | null | undefined) {
  form.value.host = id || null;
  if (!id) form.value.follow_host_address = false;
  const host = hostOptions.value.find(item => item.id === id);
  if (host && !form.value.address) form.value.address = host.internalIp || host.externalIp || '';
}
function hostOptionLabel(host: Api.Cmdb.HostRecord) {
  return $t('page.monitoring.targets.form.hostOption', {
    hostname: host.hostname,
    address: host.internalIp || host.externalIp || $t('page.monitoring.targets.form.noIp')
  });
}

onMounted(init);
onUnmounted(() => {
  disposed = true;
  recordSequence += 1;
  hostSequence += 1;
  loadSequence += 1;
  if (timer) clearTimeout(timer);
});
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <SearchPanel @reset="reset" @search="search">
      <ElForm label-width="80px" @submit.prevent="search">
        <ElFormItem :label="$t('page.monitoring.targets.keyword')">
          <ElInput
            v-model="keyword"
            clearable
            :placeholder="$t('page.monitoring.targets.keywordPlaceholder')"
            @keyup.enter="search"
          />
        </ElFormItem>
      </ElForm>
    </SearchPanel>
    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex items-center justify-between">
          <p>{{ $t('page.monitoring.targets.title') }}</p>
          <div class="flex items-center gap-8px">
            <ElButton v-if="hasAuth('monitoring.target:host_import')" @click="openImport">
              {{ $t('page.monitoring.targets.importFromAssets') }}
            </ElButton>
            <TableHeaderOperation
              v-model:columns="columnChecks"
              :loading="loading"
              :show-add="hasAuth('monitoring.target:create')"
              :show-batch-delete="false"
              @add="add"
              @refresh="load"
            />
          </div>
        </div>
      </template>
      <div class="h-[calc(100%-52px)]">
        <ElTable v-loading="loading" height="100%" border class="sm:h-full" :data="rows">
          <ElTableColumn
            v-if="isColumnVisible('name')"
            prop="name"
            :label="$t('page.monitoring.targets.name')"
            min-width="130"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('kind')"
            :label="$t('page.monitoring.targets.kind')"
            width="100"
            align="center"
          >
            <template #default="{ row }">{{ kindLabel(row.kind) }}</template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('connection')"
            prop="connection_name"
            :label="$t('page.monitoring.targets.connection')"
            min-width="130"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('address')"
            :label="$t('page.monitoring.targets.address')"
            min-width="180"
            align="center"
            show-overflow-tooltip
          >
            <template #default="{ row }">{{ row.address }}:{{ row.port }}</template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('probe')"
            prop="probe_target"
            :label="$t('page.monitoring.targets.probe')"
            min-width="170"
            align="center"
            show-overflow-tooltip
          >
            <template #default="{ row }">{{ row.kind === 'blackbox' ? row.probe_target : '—' }}</template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('source')" :label="$t('page.monitoring.targets.source')" min-width="130">
            <template #default="{ row }">
              <RouterLink
                v-if="row.enrollment_policy_name && hasPoliciesRoute"
                class="text-primary"
                :to="{ name: 'monitoring_policies', query: { search: row.enrollment_policy_name } }"
              >
                {{ row.enrollment_policy_name }}
              </RouterLink>
              <span v-else>{{ row.enrollment_policy_name || $t('page.monitoring.targets.manualOrBatch') }}</span>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('state')"
            :label="$t('page.monitoring.targets.syncState')"
            width="140"
            align="center"
          >
            <template #default="{ row }">
              <ElTag :type="stateType(row.sync_state)">{{ stateLabel(row.sync_state) }}</ElTag>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('interval')"
            :label="$t('page.monitoring.targets.interval')"
            width="130"
            align="center"
          >
            <template #default="{ row }">
              {{
                row.sync_interval_minutes
                  ? $t('page.monitoring.targets.intervalMinutes', { minutes: row.sync_interval_minutes })
                  : $t('page.monitoring.targets.intervalOff')
              }}
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('operate')"
            :label="$t('common.operate')"
            width="360"
            align="center"
            fixed="right"
          >
            <template #default="{ row }">
              <ElButton
                v-if="hasAuth('monitoring.target:update')"
                link
                type="primary"
                :disabled="isBusy(row)"
                @click="edit(row)"
              >
                {{ $t('common.edit') }}
              </ElButton>
              <ElButton link type="primary" @click="preview(row)">
                {{ $t('page.monitoring.targets.preview') }}
              </ElButton>
              <ElButton
                v-if="hasAuth('monitoring.target:sync')"
                link
                type="primary"
                :disabled="isBusy(row)"
                @click="register(row)"
              >
                {{ $t('page.monitoring.targets.sync') }}
              </ElButton>
              <ElButton link type="primary" @click="showRecords(row)">
                {{ $t('page.monitoring.targets.records') }}
              </ElButton>
              <ElDropdown trigger="click">
                <ElButton link type="primary" class="ml-12px">{{ $t('page.monitoring.targets.more') }}</ElButton>
                <template #dropdown>
                  <ElDropdownMenu>
                    <ElDropdownItem @click="config(row)">
                      {{ $t('page.monitoring.targets.prometheusConfig') }}
                    </ElDropdownItem>
                    <ElDropdownItem @click="showRules(row)">
                      {{ $t('page.monitoring.targets.baseAlertRules') }}
                    </ElDropdownItem>
                    <ElDropdownItem v-if="hasAuth('monitoring.target:deregister')" :disabled="isBusy(row)">
                      <ElPopconfirm :title="$t('page.monitoring.targets.deregisterConfirm')" @confirm="deregister(row)">
                        <template #reference>
                          <span>{{ $t('page.monitoring.targets.deregisterService') }}</span>
                        </template>
                      </ElPopconfirm>
                    </ElDropdownItem>
                    <ElDropdownItem
                      v-if="hasAuth('monitoring.target:delete')"
                      :disabled="row.registered || row.registration_uncertain || isBusy(row)"
                    >
                      <ElPopconfirm :title="$t('page.monitoring.targets.deleteConfirm')" @confirm="remove(row)">
                        <template #reference>
                          <span>{{ $t('page.monitoring.targets.deleteTarget') }}</span>
                        </template>
                      </ElPopconfirm>
                    </ElDropdownItem>
                  </ElDropdownMenu>
                </template>
              </ElDropdown>
            </template>
          </ElTableColumn>
          <template #empty>
            <ElEmpty :description="$t('page.monitoring.targets.empty')">
              <ElButton v-if="hasAuth('monitoring.target:create')" @click="add">
                {{ $t('page.monitoring.targets.addTarget') }}
              </ElButton>
            </ElEmpty>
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
          @current-change="load"
          @size-change="handleSizeChange"
        />
      </div>
    </ElCard>
    <ElDrawer
      v-model="editor"
      :title="editingId ? $t('page.monitoring.targets.editTitle') : $t('page.monitoring.targets.addTitle')"
      size="640px"
      :close-on-click-modal="false"
    >
      <ElForm
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="132px"
        label-suffix="："
        require-asterisk-position="left"
      >
        <ElFormItem :label="$t('page.monitoring.targets.form.name')" prop="name">
          <ElInput v-model="form.name" maxlength="128" />
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.form.host')"
              :help="[$t('page.monitoring.targets.form.hostHelp')]"
            />
          </template>
          <ElSelect
            v-model="form.host"
            filterable
            remote
            clearable
            :remote-method="searchHosts"
            :loading="hostLoading"
            class="w-full"
            :placeholder="$t('page.monitoring.targets.form.hostPlaceholder')"
            @change="selectHost"
          >
            <ElOption
              v-if="form.host && missingSelectedHost"
              :value="form.host"
              :label="$t('page.monitoring.targets.form.linkedHostOption', { id: form.host })"
            />
            <ElOption v-for="host in hostOptions" :key="host.id" :value="host.id" :label="hostOptionLabel(host)" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem prop="connection">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.form.connection')"
              :help="[$t('page.monitoring.targets.form.connectionHelp')]"
            />
          </template>
          <ElSelect
            v-model="form.connection"
            class="w-full"
            :placeholder="$t('page.monitoring.targets.form.connectionPlaceholder')"
          >
            <ElOption
              v-for="item in connections"
              :key="item.id"
              :value="item.id"
              :label="item.name"
              :disabled="!item.is_active"
            />
          </ElSelect>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.form.kind')"
              :help="[$t('page.monitoring.targets.form.kindHelp1'), $t('page.monitoring.targets.form.kindHelp2')]"
            />
          </template>
          <ElRadioGroup v-model="form.kind" @change="changeKind">
            <ElRadio v-for="kind in kinds" :key="kind.value" :value="kind.value">{{ kind.label }}</ElRadio>
          </ElRadioGroup>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.targets.form.address')" prop="address">
          <div class="w-full">
            <ElInput
              v-model="form.address"
              :placeholder="$t('page.monitoring.targets.form.addressPlaceholder')"
              maxlength="255"
            />
            <p class="mt-6px text-12px text-[var(--el-text-color-secondary)]">
              {{
                form.kind === 'blackbox'
                  ? $t('page.monitoring.targets.form.addressHintBlackbox')
                  : $t('page.monitoring.targets.form.addressHint')
              }}
            </p>
          </div>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.form.port')"
              :help="[$t('page.monitoring.targets.form.portHelp')]"
            />
          </template>
          <ElInputNumber v-model="form.port" :min="1" :max="65535" controls-position="right" />
        </ElFormItem>
        <template v-if="form.kind === 'blackbox'">
          <ElFormItem :label="$t('page.monitoring.targets.form.probeTarget')" prop="probe_target">
            <ElInput v-model="form.probe_target" placeholder="https://example.com/health" maxlength="2048" />
          </ElFormItem>
          <ElFormItem :label="$t('page.monitoring.targets.form.probeModule')">
            <ElInput v-model="form.probe_module" placeholder="http_2xx" maxlength="128" />
          </ElFormItem>
        </template>
        <ElFormItem :label="$t('page.monitoring.targets.form.healthCheck')">
          <div>
            <ElRadioGroup v-model="form.check_enabled">
              <ElRadio :value="false">{{ $t('page.monitoring.targets.form.healthCheckNone') }}</ElRadio>
              <ElRadio :value="true">{{ $t('page.monitoring.targets.form.healthCheckTcp') }}</ElRadio>
            </ElRadioGroup>
            <p class="mt-6px text-12px text-[var(--el-text-color-secondary)]">
              {{ $t('page.monitoring.targets.form.healthCheckHint') }}
            </p>
          </div>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.form.tags')"
              :help="[$t('page.monitoring.targets.form.tagsHelp')]"
            />
          </template>
          <ElSelect
            v-model="form.tags"
            multiple
            filterable
            allow-create
            default-first-option
            class="w-full"
            :placeholder="$t('page.monitoring.targets.form.tagsPlaceholder')"
          />
        </ElFormItem>
        <ElFormItem :error="metaError">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.form.meta')"
              :help="[$t('page.monitoring.targets.form.metaHelp1'), $t('page.monitoring.targets.form.metaHelp2')]"
            />
          </template>
          <ElInput v-model="metaText" type="textarea" :rows="4" placeholder='{"environment": "production"}' />
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.targets.form.interval')">
          <div>
            <ElInputNumber v-model="form.sync_interval_minutes" :min="0" :max="10080" controls-position="right" />
            <span class="ml-8px">{{ $t('page.monitoring.targets.form.intervalUnit') }}</span>
            <p class="mt-6px text-12px text-[var(--el-text-color-secondary)]">
              {{ $t('page.monitoring.targets.form.intervalHint') }}
            </p>
          </div>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.targets.form.followHostAddress')">
          <div>
            <ElRadioGroup v-model="form.follow_host_address">
              <ElRadio :value="false">{{ $t('page.monitoring.targets.form.keepAddress') }}</ElRadio>
              <ElRadio :value="true" :disabled="!form.host">
                {{ $t('page.monitoring.targets.form.followHost') }}
              </ElRadio>
            </ElRadioGroup>
            <p class="mt-6px text-12px text-[var(--el-text-color-secondary)]">
              {{ $t('page.monitoring.targets.form.followHostAddressHint') }}
            </p>
          </div>
        </ElFormItem>
        <ElFormItem v-if="form.follow_host_address">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.form.addressSource')"
              :help="[$t('page.monitoring.targets.form.addressSourceHelp')]"
            />
          </template>
          <ElRadioGroup v-model="form.address_source">
            <ElRadio value="internal">{{ $t('page.monitoring.targets.form.internalIp') }}</ElRadio>
            <ElRadio value="external">{{ $t('page.monitoring.targets.form.externalIp') }}</ElRadio>
          </ElRadioGroup>
        </ElFormItem>
      </ElForm>
      <template #footer>
        <ElButton :disabled="saving" @click="closeEditor">{{ $t('common.cancel') }}</ElButton>
        <ElButton type="primary" :loading="saving" @click="save">{{ $t('page.monitoring.targets.save') }}</ElButton>
      </template>
    </ElDrawer>
    <ElDialog v-model="previewVisible" :title="previewTitle" width="760px">
      <p class="mb-12px text-12px text-[var(--el-text-color-secondary)]">
        {{ previewNote }}
      </p>
      <ElInput :model-value="previewContent" type="textarea" :rows="22" readonly />
    </ElDialog>
    <ElDrawer
      v-model="recordsVisible"
      :title="$t('page.monitoring.targets.recordsDrawer.title', { name: selectedTarget?.name || '' })"
      size="80%"
    >
      <div class="mb-16px flex justify-end">
        <ElButton :loading="recordsLoading" @click="loadRecords">{{ $t('common.refresh') }}</ElButton>
      </div>
      <ElTable v-loading="recordsLoading" :data="records" border>
        <ElTableColumn prop="id" label="ID" width="80" align="center" />
        <ElTableColumn :label="$t('page.monitoring.targets.recordsDrawer.trigger')" width="110" align="center">
          <template #default="{ row }">{{ triggerLabel(row.trigger) }}</template>
        </ElTableColumn>
        <ElTableColumn :label="$t('common.operate')" width="100" align="center">
          <template #default="{ row }">
            {{
              row.operation === 'register'
                ? $t('page.monitoring.targets.recordsDrawer.registerOrUpdate')
                : $t('page.monitoring.targets.recordsDrawer.deregister')
            }}
          </template>
        </ElTableColumn>
        <ElTableColumn :label="$t('page.monitoring.targets.recordsDrawer.status')" width="100" align="center">
          <template #default="{ row }">
            <ElTag :type="stateType(row.status)">{{ stateLabel(row.status) }}</ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn
          prop="created_at"
          :label="$t('page.monitoring.targets.recordsDrawer.createdAt')"
          min-width="170"
          align="center"
          show-overflow-tooltip
        />
        <ElTableColumn
          prop="error"
          :label="$t('page.monitoring.targets.recordsDrawer.error')"
          min-width="260"
          align="center"
          show-overflow-tooltip
        >
          <template #default="{ row }">{{ row.error || '—' }}</template>
        </ElTableColumn>
      </ElTable>
      <div class="mt-20px flex justify-end">
        <ElPagination
          v-if="recordsTotal"
          v-model:current-page="recordsPage"
          v-model:page-size="recordsPageSize"
          :total="recordsTotal"
          :page-sizes="[10, 20, 50, 100]"
          layout="total,prev,pager,next,sizes"
          @current-change="loadRecords"
          @size-change="handleRecordsSizeChange"
        />
      </div>
    </ElDrawer>
    <HostImportDrawer v-model:visible="importVisible" :connections="connections" @completed="load" />
  </div>
</template>
