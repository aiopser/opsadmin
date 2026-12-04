<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue';
import { useRoute } from 'vue-router';
import type { FormInstance } from 'element-plus';
import { fetchGetHostGroupList } from '@/service/api/cmdb';
import { getConsulConnections } from '@/service/api/monitoring';
import type { ConsulConnection } from '@/service/api/monitoring';
import type {
  EnrollmentPolicy,
  EnrollmentPolicyInput,
  EnrollmentPreview,
  EnrollmentRun
} from '@/service/api/enrollment';
import {
  confirmEnrollmentPolicy,
  deleteEnrollmentPolicy,
  getEnrollmentPolicies,
  getEnrollmentRuns,
  pauseEnrollmentPolicy,
  previewEnrollmentPolicy,
  saveEnrollmentPolicy
} from '@/service/api/enrollment';
import { useAuth } from '@/hooks/business/auth';
import { $t } from '@/locales';

defineOptions({ name: 'MonitoringPolicies' });

const { hasAuth } = useAuth();
const route = useRoute();
const keyword = ref(typeof route.query.search === 'string' ? route.query.search : '');
const query = ref(keyword.value);
const page = ref(1);
const pageSize = ref(20);
const total = ref(0);
const rows = shallowRef<EnrollmentPolicy[]>([]);
const connections = shallowRef<ConsulConnection[]>([]);
const groups = shallowRef<Api.Cmdb.HostGroupRecord[]>([]);
const loading = ref(false);

const columnChecks = ref<UI.TableColumnCheck[]>([
  { prop: 'name', label: $t('page.monitoring.policies.name'), checked: true, visible: true },
  { prop: 'connection', label: $t('page.monitoring.policies.connection'), checked: true, visible: true },
  { prop: 'scope', label: $t('page.monitoring.policies.scope'), checked: true, visible: true },
  { prop: 'status', label: $t('page.monitoring.policies.status'), checked: true, visible: true },
  { prop: 'interval', label: $t('page.monitoring.policies.interval'), checked: true, visible: true },
  { prop: 'actor', label: $t('page.monitoring.policies.actor'), checked: true, visible: true },
  { prop: 'operate', label: $t('common.operate'), checked: true, visible: true }
]);

function isColumnVisible(prop: string) {
  return columnChecks.value.some(column => column.prop === prop && column.checked);
}
const editor = ref(false);
const saving = ref(false);
const editingId = ref<number>();
const formRef = shallowRef<FormInstance>();
const form = ref<EnrollmentPolicyInput>(emptyForm());
const ruleJson = ref('{"os_family":"linux"}');
const ruleError = ref('');
const rules = {
  name: [{ required: true, message: $t('page.monitoring.policies.form.nameRequired'), trigger: 'blur' }],
  connection: [{ required: true, message: $t('page.monitoring.policies.form.connectionRequired'), trigger: 'change' }]
};
const preview = shallowRef<EnrollmentPreview>();
const selected = shallowRef<EnrollmentPolicy>();
const previewVisible = ref(false);
const previewLoading = ref(false);
const confirming = ref(false);
const previewPage = ref(1);
const previewPageSize = ref(20);
const previewRows = computed(
  () =>
    preview.value?.rows.slice(
      (previewPage.value - 1) * previewPageSize.value,
      previewPage.value * previewPageSize.value
    ) || []
);
const historyVisible = ref(false);
const history = shallowRef<EnrollmentRun[]>([]);
const historyPage = ref(1);
const historyPageSize = ref(20);
const historyTotal = ref(0);
let requestSequence = 0;
let historySequence = 0;
let listSequence = 0;

function emptyForm(): EnrollmentPolicyInput {
  return {
    name: '',
    connection: undefined,
    scope: 'group',
    group: null,
    include_descendants: true,
    match_rule: {},
    address_source: 'internal',
    port: 9100,
    interval_minutes: 5,
    target_sync_interval_minutes: 5,
    follow_host_address: true
  };
}
async function load() {
  listSequence += 1;
  const sequence = listSequence;
  loading.value = true;
  try {
    const { data, error } = await getEnrollmentPolicies(page.value, query.value, pageSize.value);
    if (sequence === listSequence && !error && data) {
      rows.value = data.list;
      total.value = data.total;
    }
  } finally {
    if (sequence === listSequence) loading.value = false;
  }
}
async function search() {
  query.value = keyword.value.trim();
  page.value = 1;
  await load();
}
async function reset() {
  keyword.value = '';
  await search();
}
function handleSizeChange() {
  page.value = 1;
  load();
}
async function choices() {
  const results = await Promise.all([getConsulConnections(), fetchGetHostGroupList({ current: 1, size: 1000 })]);
  if (!results[0].error && results[0].data) connections.value = results[0].data;
  if (!results[1].error && results[1].data) groups.value = results[1].data.records;
}
async function add() {
  await choices();
  editingId.value = undefined;
  form.value = emptyForm();
  ruleJson.value = '{"os_family":"linux"}';
  ruleError.value = '';
  editor.value = true;
}
async function edit(row: EnrollmentPolicy) {
  await choices();
  editingId.value = row.id;
  form.value = {
    name: row.name,
    connection: row.connection,
    scope: row.scope,
    group: row.group,
    include_descendants: row.include_descendants,
    match_rule: row.match_rule,
    address_source: row.address_source,
    port: row.port,
    interval_minutes: row.interval_minutes,
    target_sync_interval_minutes: row.target_sync_interval_minutes,
    follow_host_address: row.follow_host_address
  };
  ruleJson.value = JSON.stringify(row.match_rule, null, 2);
  ruleError.value = '';
  editor.value = true;
}
function parseRules(): EnrollmentPolicyInput['match_rule'] | undefined {
  try {
    const data: unknown = JSON.parse(ruleJson.value);
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('invalid');
    const entries = Object.entries(data);
    if (
      entries.some(
        ([, value]) =>
          !(
            typeof value === 'string' ||
            typeof value === 'number' ||
            (Array.isArray(value) && value.every(item => typeof item === 'string' || typeof item === 'number'))
          )
      )
    )
      throw new Error('invalid');
    return Object.fromEntries(entries) as EnrollmentPolicyInput['match_rule'];
  } catch {
    ruleError.value = $t('page.monitoring.policies.form.ruleInvalid');
    return undefined;
  }
}
async function save() {
  ruleError.value = '';
  if (!(await formRef.value?.validate().catch(() => false))) return;
  if (form.value.scope === 'group' && !form.value.group) {
    window.$message?.warning($t('page.monitoring.policies.form.groupRequired'));
    return;
  }
  const matchRule = form.value.scope === 'rule' ? parseRules() : {};
  if (!matchRule) return;
  saving.value = true;
  try {
    const { error } = await saveEnrollmentPolicy(editingId.value, { ...form.value, match_rule: matchRule });
    if (!error) {
      editor.value = false;
      window.$notification?.success($t('page.monitoring.policies.saveSuccess'));
      await load();
    }
  } finally {
    saving.value = false;
  }
}
async function showPreview(row: EnrollmentPolicy) {
  requestSequence += 1;
  const sequence = requestSequence;
  selected.value = row;
  preview.value = undefined;
  previewVisible.value = true;
  previewLoading.value = true;
  previewPage.value = 1;
  try {
    const { data, error } = await previewEnrollmentPolicy(row.id);
    if (sequence === requestSequence && previewVisible.value && !error && data) preview.value = data;
  } finally {
    if (sequence === requestSequence) previewLoading.value = false;
  }
}
async function confirm(operation: 'run' | 'enable') {
  if (!selected.value || !preview.value || confirming.value) return;
  confirming.value = true;
  try {
    const { error } = await confirmEnrollmentPolicy(selected.value.id, {
      preview_token: preview.value.preview_token,
      operation
    });
    if (!error) {
      previewVisible.value = false;
      window.$notification?.success($t('page.monitoring.policies.submitted'));
      await load();
    } else preview.value = undefined;
  } finally {
    confirming.value = false;
  }
}
async function runOnce() {
  await confirm('run');
}
async function enable() {
  await confirm('enable');
}
async function pause(row: EnrollmentPolicy) {
  const { error } = await pauseEnrollmentPolicy(row.id);
  if (!error) await load();
}
async function remove(row: EnrollmentPolicy) {
  const { error } = await deleteEnrollmentPolicy(row.id);
  if (!error) await load();
}
async function loadHistory() {
  if (!selected.value) return;
  historySequence += 1;
  const sequence = historySequence;
  const { data, error } = await getEnrollmentRuns(selected.value.id, historyPage.value, historyPageSize.value);
  if (sequence === historySequence && historyVisible.value && !error && data) {
    history.value = data.list;
    historyTotal.value = data.total;
  }
}
function handleHistorySizeChange() {
  historyPage.value = 1;
  loadHistory();
}
function handlePreviewSizeChange() {
  previewPage.value = 1;
}
async function showHistory(row: EnrollmentPolicy) {
  selected.value = row;
  historyPage.value = 1;
  history.value = [];
  historyVisible.value = true;
  await loadHistory();
}
const runStatusTextMap: Record<string, string> = {
  queued: $t('page.monitoring.policies.runStatus.queued'),
  running: $t('page.monitoring.policies.runStatus.running'),
  succeeded: $t('page.monitoring.policies.runStatus.succeeded'),
  failed: $t('page.monitoring.policies.runStatus.failed')
};

function statusLabel(value: string) {
  return runStatusTextMap[value] || value;
}
function closeEditor() {
  editor.value = false;
}

watch(
  () => route.query.search,
  async value => {
    if (route.name !== 'monitoring_policies') return;
    keyword.value = typeof value === 'string' ? value : '';
    await search();
  }
);
onMounted(load);
onUnmounted(() => {
  requestSequence += 1;
  historySequence += 1;
  listSequence += 1;
});
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <SearchPanel @reset="reset" @search="search">
      <ElForm label-width="80px" @submit.prevent="search">
        <ElFormItem :label="$t('page.monitoring.policies.keyword')">
          <ElInput
            v-model="keyword"
            :placeholder="$t('page.monitoring.policies.keywordPlaceholder')"
            clearable
            @keyup.enter="search"
          />
        </ElFormItem>
      </ElForm>
    </SearchPanel>
    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex items-center justify-between">
          <p>{{ $t('page.monitoring.policies.title') }}</p>
          <TableHeaderOperation
            v-model:columns="columnChecks"
            :loading="loading"
            :show-add="hasAuth('monitoring.enrollment:create')"
            :show-batch-delete="false"
            @add="add"
            @refresh="load"
          />
        </div>
      </template>
      <div class="h-[calc(100%-52px)]">
        <ElTable v-loading="loading" height="100%" border class="sm:h-full" :data="rows">
          <ElTableColumn
            v-if="isColumnVisible('name')"
            prop="name"
            :label="$t('page.monitoring.policies.name')"
            min-width="140"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('connection')"
            prop="connection_name"
            :label="$t('page.monitoring.policies.connection')"
            min-width="140"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('scope')"
            :label="$t('page.monitoring.policies.scope')"
            min-width="140"
            align="center"
            show-overflow-tooltip
          >
            <template #default="{ row }">
              {{
                row.scope === 'group'
                  ? row.group_name || $t('page.monitoring.policies.groupMissing')
                  : $t('page.monitoring.policies.matchRule')
              }}
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('status')"
            :label="$t('page.monitoring.policies.status')"
            width="100"
            align="center"
          >
            <template #default="{ row }">
              <ElTag :type="row.is_active ? 'success' : 'info'">
                {{ row.is_active ? $t('page.monitoring.policies.enabled') : $t('page.monitoring.policies.paused') }}
              </ElTag>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('interval')"
            :label="$t('page.monitoring.policies.interval')"
            width="120"
            align="center"
          >
            <template #default="{ row }">
              {{ $t('page.monitoring.policies.intervalMinutes', { minutes: row.interval_minutes }) }}
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('actor')"
            prop="actor_name"
            :label="$t('page.monitoring.policies.actor')"
            min-width="120"
            align="center"
          />
          <ElTableColumn
            v-if="isColumnVisible('operate')"
            :label="$t('common.operate')"
            width="320"
            align="center"
            fixed="right"
          >
            <template #default="{ row }">
              <ElButton v-if="hasAuth('monitoring.enrollment:update')" link type="primary" @click="edit(row)">
                {{ $t('common.edit') }}
              </ElButton>
              <ElButton v-if="hasAuth('monitoring.enrollment:run')" link type="primary" @click="showPreview(row)">
                {{ $t('page.monitoring.policies.preview') }}
              </ElButton>
              <ElButton link type="primary" @click="showHistory(row)">
                {{ $t('page.monitoring.policies.records') }}
              </ElButton>
              <ElButton
                v-if="hasAuth('monitoring.enrollment:run') && row.is_active"
                link
                type="primary"
                @click="pause(row)"
              >
                {{ $t('page.monitoring.policies.pause') }}
              </ElButton>
              <ElPopconfirm
                v-if="hasAuth('monitoring.enrollment:delete')"
                :title="$t('page.monitoring.policies.deleteConfirm')"
                @confirm="remove(row)"
              >
                <template #reference>
                  <ElButton link type="danger" :disabled="row.is_active">{{ $t('common.delete') }}</ElButton>
                </template>
              </ElPopconfirm>
            </template>
          </ElTableColumn>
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
      :title="editingId ? $t('page.monitoring.policies.editTitle') : $t('page.monitoring.policies.addTitle')"
      size="660px"
      :close-on-click-modal="false"
    >
      <ElForm
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="168px"
        label-suffix="："
        require-asterisk-position="left"
      >
        <ElFormItem :label="$t('page.monitoring.policies.form.name')" prop="name">
          <ElInput v-model="form.name" maxlength="128" />
        </ElFormItem>
        <ElFormItem prop="connection">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.policies.form.connection')"
              :help="[$t('page.monitoring.policies.form.connectionHelp')]"
            />
          </template>
          <ElSelect v-model="form.connection" class="w-full">
            <ElOption
              v-for="item in connections"
              :key="item.id"
              :label="item.name"
              :value="item.id"
              :disabled="!item.is_active"
            />
          </ElSelect>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.policies.form.scope')"
              :help="[$t('page.monitoring.policies.form.scopeHelp1'), $t('page.monitoring.policies.form.scopeHelp2')]"
            />
          </template>
          <ElRadioGroup v-model="form.scope">
            <ElRadio value="group">{{ $t('page.monitoring.policies.form.scopeGroup') }}</ElRadio>
            <ElRadio value="rule">{{ $t('page.monitoring.policies.form.scopeRule') }}</ElRadio>
          </ElRadioGroup>
        </ElFormItem>
        <template v-if="form.scope === 'group'">
          <ElFormItem :label="$t('page.monitoring.policies.form.group')" required>
            <ElSelect v-model="form.group" filterable class="w-full">
              <ElOption
                v-for="group in groups"
                :key="group.id"
                :value="group.id"
                :label="$t('page.monitoring.policies.form.groupOption', { name: group.name, id: group.id })"
                :disabled="!group.is_active"
              />
            </ElSelect>
          </ElFormItem>
          <ElFormItem>
            <template #label>
              <FormLabelHelp
                :label="$t('page.monitoring.policies.form.includeDescendants')"
                :help="[$t('page.monitoring.policies.form.includeDescendantsHelp')]"
              />
            </template>
            <ElSwitch v-model="form.include_descendants" />
          </ElFormItem>
        </template>
        <ElFormItem v-else :label="$t('page.monitoring.policies.form.matchRule')" required :error="ruleError">
          <div class="w-full">
            <ElInput v-model="ruleJson" type="textarea" :rows="5" />
            <p class="mt-6px text-12px text-[var(--el-text-color-secondary)]">
              {{ $t('page.monitoring.policies.form.matchRuleHint') }}
            </p>
          </div>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.policies.form.interval')"
              :help="[$t('page.monitoring.policies.form.intervalHelp')]"
            />
          </template>
          <ElInputNumber v-model="form.interval_minutes" :min="1" :max="10080" controls-position="right" />
          <span class="ml-8px">{{ $t('page.monitoring.policies.form.intervalUnit') }}</span>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.policies.form.targetAddress')"
              :help="[$t('page.monitoring.policies.form.targetAddressHelp')]"
            />
          </template>
          <ElRadioGroup v-model="form.address_source">
            <ElRadio value="internal">{{ $t('page.monitoring.policies.form.internalIp') }}</ElRadio>
            <ElRadio value="external">{{ $t('page.monitoring.policies.form.externalIp') }}</ElRadio>
          </ElRadioGroup>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.policies.form.targetPort')"
              :help="[$t('page.monitoring.policies.form.targetPortHelp')]"
            />
          </template>
          <ElInputNumber v-model="form.port" :min="1" :max="65535" controls-position="right" />
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.policies.form.targetSyncInterval')"
              :help="[$t('page.monitoring.policies.form.targetSyncIntervalHelp')]"
            />
          </template>
          <ElInputNumber v-model="form.target_sync_interval_minutes" :min="0" :max="10080" controls-position="right" />
          <span class="ml-8px">{{ $t('page.monitoring.policies.form.targetSyncIntervalUnit') }}</span>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.policies.form.targetFollowIp')"
              :help="[$t('page.monitoring.policies.form.targetFollowIpHelp')]"
            />
          </template>
          <ElSwitch v-model="form.follow_host_address" />
        </ElFormItem>
      </ElForm>
      <p class="text-12px text-[var(--el-text-color-secondary)]">
        {{ $t('page.monitoring.policies.form.footerHint') }}
      </p>
      <template #footer>
        <ElButton :disabled="saving" @click="closeEditor">{{ $t('common.cancel') }}</ElButton>
        <ElButton type="primary" :loading="saving" @click="save">{{ $t('page.monitoring.policies.save') }}</ElButton>
      </template>
    </ElDrawer>
    <ElDrawer
      v-model="previewVisible"
      :title="$t('page.monitoring.policies.previewDrawer.title', { name: selected?.name || '' })"
      size="75%"
      :close-on-click-modal="false"
      :show-close="!confirming"
    >
      <div v-loading="previewLoading" class="flex-col gap-16px">
        <p>
          {{
            $t('page.monitoring.policies.previewDrawer.summary', {
              matched: preview?.matched_count || 0,
              existing: preview?.existing_count || 0,
              created: preview?.create_count || 0,
              invalid: preview?.invalid_count || 0,
              remaining: preview?.remaining_count || 0
            })
          }}
        </p>
        <p class="text-12px text-[var(--el-text-color-secondary)]">
          {{ $t('page.monitoring.policies.previewDrawer.hint') }}
        </p>
        <ElTable :data="previewRows" border>
          <ElTableColumn
            prop="name"
            :label="$t('page.monitoring.policies.host')"
            min-width="160"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            prop="address"
            :label="$t('page.monitoring.policies.address')"
            min-width="160"
            align="center"
          />
        </ElTable>
        <div class="mt-20px flex justify-end">
          <ElPagination
            v-if="preview?.rows.length"
            v-model:current-page="previewPage"
            v-model:page-size="previewPageSize"
            :total="preview.rows.length"
            :page-sizes="[10, 20, 50, 100]"
            layout="total,prev,pager,next,sizes"
            @size-change="handlePreviewSizeChange"
          />
        </div>
      </div>
      <template #footer>
        <ElButton v-if="hasAuth('monitoring.enrollment:run')" :disabled="!preview || confirming" @click="runOnce">
          {{ $t('page.monitoring.policies.runOnce') }}
        </ElButton>
        <ElButton
          v-if="hasAuth('monitoring.enrollment:run')"
          type="primary"
          :disabled="!preview"
          :loading="confirming"
          @click="enable"
        >
          {{ $t('page.monitoring.policies.enableAndRun') }}
        </ElButton>
      </template>
    </ElDrawer>
    <ElDrawer v-model="historyVisible" :title="$t('page.monitoring.policies.historyDrawer.title')" size="80%">
      <ElTable :data="history" border>
        <ElTableColumn
          prop="policy_name"
          :label="$t('page.monitoring.policies.historyDrawer.policy')"
          min-width="130"
          align="center"
        />
        <ElTableColumn :label="$t('page.monitoring.policies.status')" width="100" align="center">
          <template #default="{ row }">{{ statusLabel(row.status) }}</template>
        </ElTableColumn>
        <ElTableColumn :label="$t('page.monitoring.policies.historyDrawer.created')" width="120" align="center">
          <template #default="{ row }">{{ row.summary.created ?? '—' }}</template>
        </ElTableColumn>
        <ElTableColumn
          prop="error"
          :label="$t('page.monitoring.policies.historyDrawer.error')"
          min-width="240"
          align="center"
          show-overflow-tooltip
        />
        <ElTableColumn
          prop="created_at"
          :label="$t('page.monitoring.policies.historyDrawer.time')"
          min-width="170"
          align="center"
        />
      </ElTable>
      <div class="mt-20px flex justify-end">
        <ElPagination
          v-if="historyTotal"
          v-model:current-page="historyPage"
          v-model:page-size="historyPageSize"
          :total="historyTotal"
          :page-sizes="[10, 20, 50, 100]"
          layout="total,prev,pager,next,sizes"
          @current-change="loadHistory"
          @size-change="handleHistorySizeChange"
        />
      </div>
    </ElDrawer>
  </div>
</template>
