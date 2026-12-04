<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { getConsulTemplates } from '@/service/api/monitoring';
import type { ConsulTemplateFile } from '@/service/api/monitoring';
import { useAuth } from '@/hooks/business/auth';
import { $t } from '@/locales';
import KvDrawer from '../consul/modules/kv-drawer.vue';

defineOptions({ name: 'MonitoringRules' });

interface RuleEntry {
  id: string;
  connection: { id: number; name: string };
  active: boolean;
  key: string;
  templates: ConsulTemplateFile[];
}

const { hasAuth } = useAuth();
const canRead = computed(() => hasAuth('consul.connection:kv'));
const canEdit = computed(() => hasAuth('consul.connection:kv_edit'));
const templates = shallowRef<ConsulTemplateFile[]>([]);
const selected = shallowRef<RuleEntry>();
const loading = ref(false);
const failed = ref(false);
const drawerVisible = ref(false);
const route = useRoute();
const router = useRouter();
const canOpenTemplates = computed(() => router.hasRoute('monitoring_consul-template'));
const search = ref('');
const connectionFilter = ref('');
const page = ref(1);
const pageSize = ref(20);
watch(
  () => [route.query.search, route.query.connection],
  ([key, connection]) => {
    search.value = typeof key === 'string' ? key : '';
    connectionFilter.value = typeof connection === 'string' ? connection : '';
  },
  { immediate: true }
);

const columnChecks = ref<UI.TableColumnCheck[]>([
  { prop: 'key', label: 'Consul Key', checked: true, visible: true },
  { prop: 'connection', label: $t('page.monitoring.rules.connection'), checked: true, visible: true },
  { prop: 'templates', label: $t('page.monitoring.rules.templates'), checked: true, visible: true },
  { prop: 'operate', label: $t('common.operate'), checked: true, visible: true }
]);

function isColumnVisible(prop: string) {
  return columnChecks.value.some(column => column.prop === prop && column.checked);
}

function clearConnectionFilter() {
  connectionFilter.value = '';
}

const rules = computed(() => {
  const entries = new Map<string, RuleEntry>();
  templates.value.forEach(template => {
    const { kv_connection: connectionId, kv_key: key } = template;
    if (!connectionId || !key) return;

    const id = JSON.stringify([connectionId, key]);
    const entry = entries.get(id);
    if (entry) {
      entry.templates.push(template);
      return;
    }
    entries.set(id, {
      id,
      connection: { id: connectionId, name: template.kv_connection_name || String(connectionId) },
      active: Boolean(template.kv_connection_active),
      key,
      templates: [template]
    });
  });
  const keyword = search.value.trim().toLowerCase();
  return Array.from(entries.values()).filter(
    entry =>
      (!connectionFilter.value || String(entry.connection.id) === connectionFilter.value) &&
      [entry.key, entry.connection.name, ...entry.templates.map(template => template.name)].some(value =>
        value.toLowerCase().includes(keyword)
      )
  );
});

const pagedRules = computed(() => rules.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value));

async function loadRules() {
  loading.value = true;
  try {
    const { data, error } = await getConsulTemplates();
    failed.value = Boolean(error);
    if (!error && data) templates.value = data;
  } finally {
    loading.value = false;
  }
}

function handleSearch() {
  clearConnectionFilter();
}

function resetSearch() {
  search.value = '';
  clearConnectionFilter();
}

function handleSizeChange() {
  page.value = 1;
}

function openRule(rule: RuleEntry) {
  if (!canRead.value || !rule.active) return;
  selected.value = rule;
  drawerVisible.value = true;
}

watch([search, connectionFilter], () => {
  page.value = 1;
});

onMounted(loadRules);
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <SearchPanel @reset="resetSearch" @search="handleSearch">
      <ElForm label-width="80px" @submit.prevent="handleSearch">
        <ElFormItem :label="$t('page.monitoring.rules.keyword')">
          <ElInput
            v-model="search"
            clearable
            :placeholder="$t('page.monitoring.rules.keywordPlaceholder')"
            :aria-label="$t('page.monitoring.rules.searchAriaLabel')"
            @input="clearConnectionFilter"
          />
        </ElFormItem>
      </ElForm>
    </SearchPanel>

    <ElAlert v-if="failed" :title="$t('page.monitoring.rules.loadFailed')" type="error" :closable="false" />

    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex items-center justify-between">
          <p>{{ $t('page.monitoring.rules.title') }}</p>
          <TableHeaderOperation
            v-model:columns="columnChecks"
            :loading="loading"
            :show-add="false"
            :show-batch-delete="false"
            @refresh="loadRules"
          />
        </div>
      </template>
      <div class="h-[calc(100%-52px)]">
        <ElTable v-loading="loading" height="100%" border class="sm:h-full" :data="pagedRules" row-key="id">
          <ElTableColumn
            v-if="isColumnVisible('key')"
            prop="key"
            label="Consul Key"
            min-width="200"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('connection')"
            prop="connection.name"
            :label="$t('page.monitoring.rules.connection')"
            min-width="140"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('templates')"
            :label="$t('page.monitoring.rules.templates')"
            min-width="280"
          >
            <template #default="{ row }">
              <div v-for="template in row.templates" :key="template.id" class="py-4px">
                <RouterLink
                  v-if="canOpenTemplates"
                  class="text-primary"
                  :to="{ name: 'monitoring_consul-template', query: { template: String(template.id) } }"
                >
                  {{ template.name }}
                </RouterLink>
                <div v-else>{{ template.name }}</div>
                <div v-if="template.rendered_path" class="break-all text-12px">{{ template.rendered_path }}</div>
                <div v-if="template.reload_target" class="break-all text-12px">{{ template.reload_target }}</div>
              </div>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('operate')" :label="$t('common.operate')" width="120" fixed="right">
            <template #default="{ row }">
              <ElButton v-if="canRead && row.active" link type="primary" @click="openRule(row)">
                {{ $t(canEdit ? 'page.monitoring.rules.editRule' : 'page.monitoring.rules.viewRule') }}
              </ElButton>
              <span v-else-if="!row.active">{{ $t('page.monitoring.rules.connectionDisabled') }}</span>
            </template>
          </ElTableColumn>
          <template #empty>
            <ElEmpty :description="search ? $t('page.monitoring.rules.noMatch') : $t('page.monitoring.rules.empty')">
              <RouterLink v-if="!search && canOpenTemplates && !failed" :to="{ name: 'monitoring_consul-template' }">
                <ElButton>{{ $t('page.monitoring.rules.goToTemplateDeploy') }}</ElButton>
              </RouterLink>
            </ElEmpty>
          </template>
        </ElTable>
      </div>
      <div class="mt-20px flex justify-end">
        <ElPagination
          v-if="rules.length"
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="rules.length"
          :page-sizes="[10, 20, 50, 100]"
          layout="total,prev,pager,next,sizes"
          @size-change="handleSizeChange"
        />
      </div>
    </ElCard>
    <KvDrawer v-model:visible="drawerVisible" :connection="selected?.connection" :initial-key="selected?.key" />
  </div>
</template>
