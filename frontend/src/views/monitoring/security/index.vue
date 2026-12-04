<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef } from 'vue';
import type { TableInstance } from 'element-plus';
import { fetchGetNotificationTemplateList } from '@/service/api/automation';
import {
  collectSecuritySubscription,
  getSecurityAdvisories,
  getSecurityCollections,
  getSecuritySubscriptions,
  saveSecuritySubscription
} from '@/service/api/security';
import type {
  SecurityAdvisory,
  SecurityAdvisorySortField,
  SecurityCollection,
  SecuritySubscription
} from '@/service/api/security';
import { useAuth } from '@/hooks/business/auth';
import { $t } from '@/locales';

defineOptions({ name: 'MonitoringSecurity' });
const { hasAuth } = useAuth();
const subscriptions = shallowRef<SecuritySubscription[]>([]);
const advisories = shallowRef<SecurityAdvisory[]>([]);
const collections = shallowRef<SecurityCollection[]>([]);
const templates = shallowRef<Api.Automation.NotificationTemplateRecord[]>([]);
const loading = ref(false);
const saving = ref(false);
const dialog = ref(false);
const historyDrawer = ref(false);
const historyRows = shallowRef<SecurityCollection[]>([]);
const historyTotal = ref(0);
const historyPage = ref(1);
const historyPageSize = ref(10);
const editId = ref<number>();
const collectingId = ref<number>();
let pollSequence = 0;
const page = ref(1);
const pageSize = ref(10);
const total = ref(0);
const advisoryTableRef = shallowRef<TableInstance>();
const sortBy = ref<SecurityAdvisorySortField>('published');
const sortOrder = ref<'asc' | 'desc'>('desc');
const keywords = ref('');

const subscriptionColumns = ref<UI.TableColumnCheck[]>([
  { prop: 'name', label: $t('page.monitoring.security.name'), checked: true, visible: true },
  { prop: 'enabled', label: $t('page.monitoring.security.enabledStatus'), checked: true, visible: true },
  { prop: 'baseline', label: $t('page.monitoring.security.baseline'), checked: true, visible: true },
  { prop: 'interval', label: $t('page.monitoring.security.intervalMinutes'), checked: true, visible: true },
  { prop: 'latest', label: $t('page.monitoring.security.latestCollection'), checked: true, visible: true },
  { prop: 'operate', label: $t('common.operate'), checked: true, visible: true }
]);

const advisoryColumns = ref<UI.TableColumnCheck[]>([
  { prop: 'stable_id', label: $t('page.monitoring.security.advisoryId'), checked: true, visible: true },
  { prop: 'title', label: $t('page.monitoring.security.advisoryName'), checked: true, visible: true },
  { prop: 'category', label: $t('page.monitoring.security.advisoryCategory'), checked: true, visible: true },
  { prop: 'source_status', label: $t('page.monitoring.security.advisoryStatus'), checked: true, visible: true },
  { prop: 'published', label: $t('page.monitoring.security.publishedAt'), checked: true, visible: true }
]);

function isSubscriptionColumnVisible(prop: string) {
  return subscriptionColumns.value.some(column => column.prop === prop && column.checked);
}

function isAdvisoryColumnVisible(prop: string) {
  return advisoryColumns.value.some(column => column.prop === prop && column.checked);
}
const form = ref({
  name: '',
  enabled: false,
  interval_minutes: 60,
  severities: [] as string[],
  templateId: undefined as number | undefined,
  receivers: ''
});
const severityOptions = [
  { label: $t('page.monitoring.security.severities.unknown'), value: 'unknown' },
  { label: $t('page.monitoring.security.severities.critical'), value: 'critical' },
  { label: $t('page.monitoring.security.severities.high'), value: 'high' },
  { label: $t('page.monitoring.security.severities.medium'), value: 'medium' },
  { label: $t('page.monitoring.security.severities.low'), value: 'low' }
];
const latestCollections = computed(() => {
  const map: Record<number, SecurityCollection> = {};
  for (const item of collections.value) {
    if (map[item.subscription] === undefined) map[item.subscription] = item;
  }
  return map;
});
const POLL_INTERVAL = 1500;
const POLL_MAX_ATTEMPTS = 20;
const DEFAULT_ADVISORY_SORT = { prop: 'published', order: 'descending' } as const;
const ADVISORY_SORT_FIELDS: ReadonlySet<string> = new Set([
  'stable_id',
  'title',
  'category',
  'source_status',
  'published'
]);
interface AdvisorySortChange {
  prop: string;
  order: 'ascending' | 'descending' | null;
}
function isAdvisorySortField(value: string): value is SecurityAdvisorySortField {
  return ADVISORY_SORT_FIELDS.has(value);
}
function advisoryStatusLabel(value: string): string {
  const firstLine = value.split('\n')[0]?.trim() ?? '';
  const status = firstLine.replace(/^CVE-\d{4}-\d+\s*/i, '');
  return status || '—';
}
function handleAdvisorySortChange({ prop, order }: AdvisorySortChange) {
  const nextSortBy = order && isAdvisorySortField(prop) ? prop : DEFAULT_ADVISORY_SORT.prop;
  const nextSortOrder: 'asc' | 'desc' = order === 'ascending' ? 'asc' : 'desc';
  if (!order) advisoryTableRef.value?.sort(DEFAULT_ADVISORY_SORT.prop, DEFAULT_ADVISORY_SORT.order);
  if (nextSortBy === sortBy.value && nextSortOrder === sortOrder.value) return;
  sortBy.value = nextSortBy;
  sortOrder.value = nextSortOrder;
  page.value = 1;
  loadAdvisories();
}
const collectionStatusLabels: Record<string, string> = {
  queued: $t('page.monitoring.security.collectionStatus.queued'),
  running: $t('page.monitoring.security.collectionStatus.running'),
  success: $t('page.monitoring.security.collectionStatus.success'),
  failed: $t('page.monitoring.security.collectionStatus.failed')
};
function statusLabel(value: string): string {
  return collectionStatusLabels[value] ?? value;
}
function statusTagType(value: SecurityCollection['status']): 'info' | 'warning' | 'success' | 'danger' {
  const tags = { queued: 'info', running: 'warning', success: 'success', failed: 'danger' } as const;
  return tags[value];
}
async function loadAdvisories() {
  const { data, error } = await getSecurityAdvisories({
    page: page.value,
    pageSize: pageSize.value,
    sortBy: sortBy.value,
    order: sortOrder.value
  });
  if (!error && data) {
    advisories.value = data.list;
    total.value = data.total;
  }
}
function handlePageChange(next: number) {
  page.value = next;
  loadAdvisories();
}
function handlePageSizeChange(size: number) {
  pageSize.value = size;
  page.value = 1;
  loadAdvisories();
}
async function refresh() {
  loading.value = true;
  try {
    const [subs, history] = await Promise.all([getSecuritySubscriptions(), getSecurityCollections(), loadAdvisories()]);
    if (subs.data) subscriptions.value = subs.data;
    if (history.data) collections.value = history.data.list;
  } finally {
    loading.value = false;
  }
}
async function openHistoryDrawer() {
  historyDrawer.value = true;
  historyPage.value = 1;
  await loadHistory();
}
async function loadHistory() {
  const { data } = await getSecurityCollections(historyPage.value, historyPageSize.value);
  if (data) {
    historyRows.value = data.list;
    historyTotal.value = data.total;
  }
}
function handleHistorySizeChange() {
  historyPage.value = 1;
  loadHistory();
}
function openEditor(row?: SecuritySubscription) {
  editId.value = row?.id;
  keywords.value = row?.keywords.join(', ') ?? '';
  form.value = {
    name: row?.name ?? $t('page.monitoring.security.defaultName'),
    enabled: row?.enabled ?? false,
    interval_minutes: row?.interval_minutes ?? 60,
    severities: row?.severities ?? [],
    templateId: row?.notification.templateId,
    receivers: row?.notification.receivers ?? ''
  };
  dialog.value = true;
}
function createSubscription() {
  openEditor();
}
async function save() {
  if (saving.value) return;
  if (form.value.enabled && !hasAuth('security.subscription:collect')) {
    window.$message?.warning($t('page.monitoring.security.enabledSaveDenied'));
    return;
  }
  if (!form.value.name.trim() || (form.value.enabled && !form.value.templateId)) {
    window.$message?.warning($t('page.monitoring.security.nameOrTemplateRequired'));
    return;
  }
  saving.value = true;
  try {
    const isCreate = editId.value === undefined;
    const { data, error } = await saveSecuritySubscription(
      {
        name: form.value.name,
        enabled: form.value.enabled,
        interval_minutes: form.value.interval_minutes,
        severities: form.value.severities,
        keywords: keywords.value
          .split(',')
          .map(value => value.trim())
          .filter(Boolean),
        notification: form.value.templateId
          ? { templateId: form.value.templateId, receivers: form.value.receivers }
          : {}
      },
      editId.value
    );
    if (error || !data) return;
    dialog.value = false;
    if (isCreate && hasAuth('security.subscription:collect')) {
      await refresh();
      window.$notification?.success($t('page.monitoring.security.createdAndCollecting'));
      await collect(data);
      return;
    }
    window.$notification?.success($t('page.monitoring.security.saved'));
    await refresh();
  } finally {
    saving.value = false;
  }
}
function delay(ms: number) {
  return new Promise<void>(resolve => {
    window.setTimeout(resolve, ms);
  });
}
async function pollCollection(recordId: number, sequence: number, attempt = 0): Promise<void> {
  if (attempt >= POLL_MAX_ATTEMPTS) {
    window.$message?.warning($t('page.monitoring.security.queuedTooLong'));
    return;
  }
  await delay(POLL_INTERVAL);
  if (sequence !== pollSequence) return;
  const { data, error } = await getSecurityCollections();
  if (sequence !== pollSequence || error || !data) return;
  collections.value = data.list;
  const record = data.list.find(item => item.id === recordId);
  if (record && record.status !== 'queued' && record.status !== 'running') {
    await loadAdvisories();
    if (record.status === 'success') {
      window.$notification?.success($t('page.monitoring.security.collectCompleted', { count: record.count }));
    } else {
      window.$message?.error(record.error || $t('page.monitoring.security.collectFailed'));
    }
    return;
  }
  await pollCollection(recordId, sequence, attempt + 1);
}
async function collect(row: SecuritySubscription) {
  if (collectingId.value !== undefined) return;
  pollSequence += 1;
  const sequence = pollSequence;
  collectingId.value = row.id;
  try {
    const { data, error } = await collectSecuritySubscription(row.id);
    if (error || !data) return;
    window.$notification?.success($t('page.monitoring.security.collectSubmitted'));
    await refresh();
    await pollCollection(data.id, sequence);
  } finally {
    if (sequence === pollSequence) collectingId.value = undefined;
  }
}
async function init() {
  await refresh();
  const { data } = await fetchGetNotificationTemplateList({ current: 1, size: 100 });
  if (data) templates.value = data.records;
}
onMounted(init);
onUnmounted(() => {
  pollSequence += 1;
});
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <ElAlert :title="$t('page.monitoring.security.intro')" type="info" :closable="false" />
    <ElCard v-loading="loading" class="card-wrapper">
      <template #header>
        <div class="flex items-center justify-between">
          <p>{{ $t('page.monitoring.security.title') }}</p>
          <TableHeaderOperation
            v-model:columns="subscriptionColumns"
            :loading="loading"
            :show-add="hasAuth('security.subscription:manage')"
            :show-batch-delete="false"
            @add="createSubscription"
            @refresh="refresh"
          />
        </div>
      </template>
      <ElTable :data="subscriptions" border>
        <ElTableColumn
          v-if="isSubscriptionColumnVisible('name')"
          align="center"
          prop="name"
          :label="$t('page.monitoring.security.name')"
          min-width="180"
        />
        <ElTableColumn
          v-if="isSubscriptionColumnVisible('enabled')"
          align="center"
          :label="$t('page.monitoring.security.enabledStatus')"
          width="100"
        >
          <template #default="{ row }">
            <ElTag>
              {{ row.enabled ? $t('page.monitoring.security.enabled') : $t('page.monitoring.security.disabled') }}
            </ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn
          v-if="isSubscriptionColumnVisible('baseline')"
          align="center"
          :label="$t('page.monitoring.security.baseline')"
          width="140"
        >
          <template #default="{ row }">
            {{
              row.initialized_at
                ? $t('page.monitoring.security.baselineEstablished')
                : $t('page.monitoring.security.baselineMissing')
            }}
          </template>
        </ElTableColumn>
        <ElTableColumn
          v-if="isSubscriptionColumnVisible('interval')"
          prop="interval_minutes"
          :label="$t('page.monitoring.security.intervalMinutes')"
          width="130"
          align="center"
        />
        <ElTableColumn
          v-if="isSubscriptionColumnVisible('latest')"
          align="center"
          :label="$t('page.monitoring.security.latestCollection')"
          min-width="200"
        >
          <template #default="{ row }">
            <div v-if="latestCollections[row.id]" class="flex items-center justify-center gap-8px">
              <ElTag :type="statusTagType(latestCollections[row.id].status)" size="small">
                {{ statusLabel(latestCollections[row.id].status) }}
              </ElTag>
              <span class="text-12px text-[var(--el-text-color-secondary)]">{{ row.last_attempt_at }}</span>
            </div>
            <span v-else>{{ $t('page.monitoring.security.notCollected') }}</span>
          </template>
        </ElTableColumn>
        <ElTableColumn
          v-if="isSubscriptionColumnVisible('operate')"
          align="center"
          :label="$t('common.operate')"
          width="180"
        >
          <template #default="{ row }">
            <ElButton v-if="hasAuth('security.subscription:manage')" link @click="openEditor(row)">
              {{ $t('common.config') }}
            </ElButton>
            <ElButton
              v-if="hasAuth('security.subscription:collect')"
              link
              :loading="collectingId === row.id"
              :disabled="collectingId !== undefined && collectingId !== row.id"
              @click="collect(row)"
            >
              {{ $t('page.monitoring.security.collectNow') }}
            </ElButton>
          </template>
        </ElTableColumn>
      </ElTable>
    </ElCard>
    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex items-center justify-between">
          <p>{{ $t('page.monitoring.security.advisoryTitle') }}</p>
          <div class="flex items-center gap-8px">
            <ElButton @click="openHistoryDrawer">{{ $t('page.monitoring.security.records') }}</ElButton>
            <TableHeaderOperation
              v-model:columns="advisoryColumns"
              :loading="loading"
              :show-add="false"
              :show-batch-delete="false"
              @refresh="refresh"
            />
          </div>
        </div>
      </template>
      <div class="h-[calc(100%-52px)]">
        <ElTable
          ref="advisoryTableRef"
          v-loading="loading"
          height="100%"
          border
          class="sm:h-full"
          :data="advisories"
          :default-sort="DEFAULT_ADVISORY_SORT"
          @sort-change="handleAdvisorySortChange"
        >
          <ElTableColumn
            v-if="isAdvisoryColumnVisible('stable_id')"
            align="center"
            prop="stable_id"
            :label="$t('page.monitoring.security.advisoryId')"
            width="180"
            sortable="custom"
          />
          <ElTableColumn
            v-if="isAdvisoryColumnVisible('title')"
            align="center"
            prop="title"
            :label="$t('page.monitoring.security.advisoryName')"
            min-width="320"
            sortable="custom"
          >
            <template #default="{ row }">
              <ElTooltip :content="row.title" placement="top" :show-after="200">
                <ElLink class="max-w-full" type="primary" :href="row.url" target="_blank" rel="noopener noreferrer">
                  <span class="block min-w-0 truncate">{{ row.title }}</span>
                </ElLink>
              </ElTooltip>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isAdvisoryColumnVisible('category')"
            align="center"
            prop="category"
            :label="$t('page.monitoring.security.advisoryCategory')"
            min-width="220"
            sortable="custom"
          >
            <template #default="{ row }">
              <ElTooltip :content="row.category" placement="top" :show-after="200">
                <span class="block truncate">{{ row.category }}</span>
              </ElTooltip>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isAdvisoryColumnVisible('source_status')"
            align="center"
            prop="source_status"
            :label="$t('page.monitoring.security.advisoryStatus')"
            min-width="160"
            sortable="custom"
          >
            <template #default="{ row }">
              <ElTooltip :content="advisoryStatusLabel(row.source_status)" placement="top" :show-after="200">
                <span class="block truncate">{{ advisoryStatusLabel(row.source_status) }}</span>
              </ElTooltip>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isAdvisoryColumnVisible('published')"
            align="center"
            prop="published"
            :label="$t('page.monitoring.security.publishedAt')"
            width="140"
            sortable="custom"
          />
        </ElTable>
      </div>
      <div class="mt-20px flex justify-end">
        <ElPagination
          v-if="total"
          :current-page="page"
          :page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total,prev,pager,next,sizes"
          @current-change="handlePageChange"
          @size-change="handlePageSizeChange"
        />
      </div>
    </ElCard>
    <ElDrawer v-model="historyDrawer" :title="$t('page.monitoring.security.records')" size="70%" direction="rtl">
      <ElTable :data="historyRows" border>
        <ElTableColumn prop="id" :label="$t('page.monitoring.security.history.record')" width="90" align="center" />
        <ElTableColumn
          prop="subscription"
          :label="$t('page.monitoring.security.history.subscriptionId')"
          width="100"
          align="center"
        />
        <ElTableColumn align="center" :label="$t('page.monitoring.security.history.status')" width="130">
          <template #default="{ row }">{{ statusLabel(row.status) }}</template>
        </ElTableColumn>
        <ElTableColumn prop="count" :label="$t('page.monitoring.security.history.count')" width="130" align="center" />
        <ElTableColumn
          prop="notifications"
          :label="$t('page.monitoring.security.history.notifications')"
          width="160"
          align="center"
        />
        <ElTableColumn
          align="center"
          prop="error"
          :label="$t('page.monitoring.security.history.error')"
          min-width="220"
          show-overflow-tooltip
        />
        <ElTableColumn
          align="center"
          prop="created_at"
          :label="$t('page.monitoring.security.history.createdAt')"
          min-width="200"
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
      <p class="mt-12px">{{ $t('page.monitoring.security.recordsNote') }}</p>
    </ElDrawer>
    <ElDialog
      v-model="dialog"
      :title="$t(editId ? 'page.monitoring.security.form.editTitle' : 'page.monitoring.security.form.addTitle')"
      width="600px"
    >
      <ElForm label-width="130px" label-suffix="：" require-asterisk-position="left">
        <ElFormItem :label="$t('page.monitoring.security.form.name')" required>
          <ElInput v-model="form.name" maxlength="128" />
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.security.form.source')">
          {{ $t('page.monitoring.security.form.sourceValue') }}
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.security.form.enabled')">
          <ElSwitch v-model="form.enabled" :disabled="!hasAuth('security.subscription:collect') && !form.enabled" />
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.security.form.interval')">
          <ElInputNumber v-model="form.interval_minutes" :min="5" :max="10080" />
          <span class="ml-8px">{{ $t('page.monitoring.security.form.intervalUnit') }}</span>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.security.form.keywords')">
          <ElInput v-model="keywords" :placeholder="$t('page.monitoring.security.form.keywordsPlaceholder')" />
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.security.form.severities')">
          <ElSelect
            v-model="form.severities"
            multiple
            :placeholder="$t('page.monitoring.security.form.severitiesPlaceholder')"
          >
            <ElOption v-for="item in severityOptions" :key="item.value" :label="item.label" :value="item.value" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.security.form.template')" :required="form.enabled">
          <ElSelect
            v-model="form.templateId"
            clearable
            :placeholder="$t('page.monitoring.security.form.templatePlaceholder')"
          >
            <ElOption v-for="item in templates" :key="item.id" :label="item.name" :value="item.id" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.security.form.receivers')">
          <ElInput
            v-model="form.receivers"
            :placeholder="$t('page.monitoring.security.form.receiversPlaceholder')"
            maxlength="1024"
          />
        </ElFormItem>
      </ElForm>
      <p
        v-if="!editId && hasAuth('security.subscription:collect')"
        class="text-12px text-[var(--el-text-color-secondary)]"
      >
        {{ $t('page.monitoring.security.form.createHint') }}
      </p>
      <template #footer>
        <ElButton @click="dialog = false">{{ $t('common.cancel') }}</ElButton>
        <ElButton type="primary" :loading="saving" @click="save">
          {{ $t('page.monitoring.security.form.save') }}
        </ElButton>
      </template>
    </ElDialog>
  </div>
</template>
