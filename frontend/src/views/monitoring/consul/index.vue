<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef } from 'vue';
import type { FormInstance } from 'element-plus';
import type { ConsulConnection, ConsulConnectionInput, ConsulService } from '@/service/api/monitoring';
import {
  deleteConsulConnection,
  getConsulConnections,
  getConsulServices,
  saveConsulConnection,
  testConsulConnection
} from '@/service/api/monitoring';
import { useAuth } from '@/hooks/business/auth';
import { $t } from '@/locales';
import CatalogDrawer from './modules/catalog-drawer.vue';
import KvDrawer from './modules/kv-drawer.vue';

defineOptions({ name: 'MonitoringConsul' });

const { hasAuth } = useAuth();
const catalogVisible = ref(false);
const catalogConnection = shallowRef<ConsulConnection>();
const kvVisible = ref(false);
const kvConnection = shallowRef<ConsulConnection>();
let serviceSequence = 0;

const keyword = ref('');
const query = ref('');
const rows = shallowRef<ConsulConnection[]>([]);
const loading = ref(false);
const visibleRows = computed(() =>
  rows.value.filter(row => `${row.name} ${row.endpoint}`.toLowerCase().includes(query.value.toLowerCase()))
);
const page = ref(1);
const pageSize = ref(20);
const pagedRows = computed(() =>
  visibleRows.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value)
);

const columnChecks = ref<UI.TableColumnCheck[]>([
  { prop: 'name', label: $t('page.monitoring.consul.name'), checked: true, visible: true },
  { prop: 'endpoint', label: $t('page.monitoring.consul.endpoint'), checked: true, visible: true },
  { prop: 'datacenter', label: 'Datacenter', checked: true, visible: true },
  { prop: 'token', label: 'Token', checked: true, visible: true },
  { prop: 'status', label: $t('page.monitoring.consul.status'), checked: true, visible: true },
  { prop: 'operate', label: $t('common.operate'), checked: true, visible: true }
]);

function isColumnVisible(prop: string) {
  return columnChecks.value.some(column => column.prop === prop && column.checked);
}
const editor = ref(false);
const editingId = ref<number>();
const saving = ref(false);
const formRef = shallowRef<FormInstance>();
const form = ref<ConsulConnectionInput>(emptyForm());
const tokenSaved = ref(false);
const rules = {
  name: [{ required: true, message: $t('page.monitoring.consul.form.nameRequired'), trigger: 'blur' }],
  endpoint: [{ required: true, message: $t('page.monitoring.consul.form.endpointRequired'), trigger: 'blur' }]
};
const testingId = ref<number>();
const servicesVisible = ref(false);
const services = shallowRef<ConsulService[]>([]);
const servicesLoading = ref(false);
const serviceError = ref(false);
const selectedName = ref('');
const detail = ref('');
const detailVisible = ref(false);

function emptyForm(): ConsulConnectionInput {
  return {
    name: '',
    endpoint: '',
    datacenter: '',
    description: '',
    token: '',
    is_active: true
  };
}
async function load() {
  loading.value = true;
  try {
    const { data, error } = await getConsulConnections();
    if (!error && data) rows.value = data;
  } finally {
    loading.value = false;
  }
}
function search() {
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
function add() {
  editingId.value = undefined;
  tokenSaved.value = false;
  form.value = emptyForm();
  editor.value = true;
}
function edit(row: ConsulConnection) {
  editingId.value = row.id;
  tokenSaved.value = row.has_token;
  form.value = {
    name: row.name,
    endpoint: row.endpoint,
    datacenter: row.datacenter,
    description: row.description,
    token: '',
    is_active: row.is_active
  };
  editor.value = true;
}
async function save() {
  if (!(await formRef.value?.validate().catch(() => false))) return;
  saving.value = true;
  try {
    const { error } = await saveConsulConnection(editingId.value, form.value);
    if (!error) {
      editor.value = false;
      window.$notification?.success($t('page.monitoring.consul.saveSuccess'));
      await load();
    }
  } finally {
    saving.value = false;
  }
}
async function remove(row: ConsulConnection) {
  const { error } = await deleteConsulConnection(row.id);
  if (!error) await load();
}
async function test(row: ConsulConnection) {
  testingId.value = row.id;
  try {
    const { data, error } = await testConsulConnection(row.id);
    if (!error && data)
      window.$notification?.success(
        $t('page.monitoring.consul.testSuccess', {
          agent: data.agent || $t('page.monitoring.consul.defaultAgent'),
          datacenter: data.datacenter || $t('page.monitoring.consul.defaultDatacenterName')
        })
      );
  } finally {
    testingId.value = undefined;
  }
}
async function viewServices(row: ConsulConnection) {
  serviceSequence += 1;
  const sequence = serviceSequence;
  selectedName.value = row.name;
  services.value = [];
  serviceError.value = false;
  servicesVisible.value = true;
  servicesLoading.value = true;
  try {
    const { data, error } = await getConsulServices(row.id);
    if (sequence !== serviceSequence) return;
    serviceError.value = Boolean(error);
    if (!error && data) services.value = data;
  } finally {
    if (sequence === serviceSequence) servicesLoading.value = false;
  }
}
const healthTextMap: Record<string, string> = {
  passing: $t('page.monitoring.consul.health.passing'),
  warning: $t('page.monitoring.consul.health.warning'),
  critical: $t('page.monitoring.consul.health.critical'),
  unknown: $t('page.monitoring.consul.health.unknown')
};

function healthText(value: string) {
  return healthTextMap[value] || $t('page.monitoring.consul.health.unrecognized');
}
function showDetail(row: ConsulService) {
  detail.value = JSON.stringify({ tags: row.tags, meta: row.meta }, null, 2);
  detailVisible.value = true;
}
function closeEditor() {
  editor.value = false;
  form.value.token = '';
}
function viewCatalog(row: ConsulConnection) {
  catalogConnection.value = row;
  catalogVisible.value = true;
}
function viewKv(row: ConsulConnection) {
  kvConnection.value = row;
  kvVisible.value = true;
}

onMounted(load);
onUnmounted(() => {
  serviceSequence += 1;
});
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <SearchPanel @reset="reset" @search="search">
      <ElForm label-width="80px" @submit.prevent="search">
        <ElFormItem :label="$t('page.monitoring.consul.keyword')">
          <ElInput
            v-model="keyword"
            clearable
            :placeholder="$t('page.monitoring.consul.keywordPlaceholder')"
            @keyup.enter="search"
          />
        </ElFormItem>
      </ElForm>
    </SearchPanel>
    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex items-center justify-between">
          <p>{{ $t('page.monitoring.consul.title') }}</p>
          <TableHeaderOperation
            v-model:columns="columnChecks"
            :loading="loading"
            :show-add="hasAuth('consul.connection:create')"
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
            :label="$t('page.monitoring.consul.name')"
            min-width="140"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('endpoint')"
            prop="endpoint"
            :label="$t('page.monitoring.consul.endpoint')"
            min-width="220"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('datacenter')"
            prop="datacenter"
            label="Datacenter"
            min-width="120"
            align="center"
          >
            <template #default="{ row }">
              {{ row.datacenter || $t('page.monitoring.consul.defaultDatacenter') }}
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('token')" label="Token" width="100" align="center">
            <template #default="{ row }">
              {{
                row.has_token
                  ? $t('page.monitoring.consul.tokenConfigured')
                  : $t('page.monitoring.consul.tokenNotConfigured')
              }}
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('status')"
            :label="$t('page.monitoring.consul.status')"
            width="90"
            align="center"
          >
            <template #default="{ row }">
              <ElTag :type="row.is_active ? 'success' : 'info'">
                {{ row.is_active ? $t('page.monitoring.consul.enabled') : $t('page.monitoring.consul.disabled') }}
              </ElTag>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('operate')"
            :label="$t('common.operate')"
            width="430"
            align="center"
            fixed="right"
          >
            <template #default="{ row }">
              <ElButton
                v-if="hasAuth('consul.connection:test')"
                link
                type="primary"
                :disabled="!row.is_active || testingId !== undefined"
                :loading="testingId === row.id"
                @click="test(row)"
              >
                {{ $t('page.monitoring.consul.test') }}
              </ElButton>
              <ElButton link type="primary" :disabled="!row.is_active" @click="viewServices(row)">
                Agent Services
              </ElButton>
              <ElButton link type="primary" :disabled="!row.is_active" @click="viewCatalog(row)">Catalog</ElButton>
              <ElButton
                v-if="hasAuth('consul.connection:kv')"
                link
                type="primary"
                :disabled="!row.is_active"
                @click="viewKv(row)"
              >
                KV
              </ElButton>
              <ElButton v-if="hasAuth('consul.connection:update')" link type="primary" @click="edit(row)">
                {{ $t('common.edit') }}
              </ElButton>
              <ElPopconfirm
                v-if="hasAuth('consul.connection:delete')"
                :title="$t('page.monitoring.consul.deleteConfirm')"
                @confirm="remove(row)"
              >
                <template #reference>
                  <ElButton link type="danger">{{ $t('common.delete') }}</ElButton>
                </template>
              </ElPopconfirm>
            </template>
          </ElTableColumn>
          <template #empty>
            <ElEmpty :description="$t('page.monitoring.consul.empty')">
              <ElButton v-if="hasAuth('consul.connection:create')" @click="add">
                {{ $t('page.monitoring.consul.addConnection') }}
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
      :title="editingId ? $t('page.monitoring.consul.editTitle') : $t('page.monitoring.consul.addTitle')"
      size="560px"
      :close-on-click-modal="false"
      @closed="closeEditor"
    >
      <ElForm
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="120px"
        label-suffix="："
        require-asterisk-position="left"
      >
        <ElFormItem prop="name">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.consul.form.name')"
              :help="[$t('page.monitoring.consul.form.nameHelp')]"
            />
          </template>
          <ElInput
            v-model="form.name"
            maxlength="128"
            :placeholder="$t('page.monitoring.consul.form.namePlaceholder')"
          />
        </ElFormItem>
        <ElFormItem prop="endpoint">
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.consul.endpoint')"
              :help="[$t('page.monitoring.consul.form.endpointHelp1'), $t('page.monitoring.consul.form.endpointHelp2')]"
            />
          </template>
          <ElInput v-model="form.endpoint" placeholder="http://consul.example.com:8500" maxlength="512" />
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp label="Datacenter" :help="[$t('page.monitoring.consul.form.datacenterHelp')]" />
          </template>
          <ElInput
            v-model="form.datacenter"
            :placeholder="$t('page.monitoring.consul.form.datacenterPlaceholder')"
            maxlength="128"
          />
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              label="ACL Token"
              :help="[$t('page.monitoring.consul.form.tokenHelp1'), $t('page.monitoring.consul.form.tokenHelp2')]"
            />
          </template>
          <ElInput
            v-model="form.token"
            type="password"
            show-password
            autocomplete="new-password"
            :placeholder="
              tokenSaved
                ? $t('page.monitoring.consul.form.tokenPlaceholderSaved')
                : $t('page.monitoring.consul.form.tokenPlaceholderEmpty')
            "
          />
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.consul.status')"
              :help="[$t('page.monitoring.consul.form.statusHelp')]"
            />
          </template>
          <ElRadioGroup v-model="form.is_active">
            <ElRadio :value="true">{{ $t('page.monitoring.consul.enabled') }}</ElRadio>
            <ElRadio :value="false">{{ $t('page.monitoring.consul.disabled') }}</ElRadio>
          </ElRadioGroup>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.consul.form.remark')">
          <ElInput v-model="form.description" type="textarea" :rows="3" maxlength="512" />
        </ElFormItem>
      </ElForm>
      <template #footer>
        <ElButton :disabled="saving" @click="closeEditor">{{ $t('common.cancel') }}</ElButton>
        <ElButton type="primary" :loading="saving" @click="save">{{ $t('page.monitoring.consul.save') }}</ElButton>
      </template>
    </ElDrawer>
    <ElDrawer
      v-model="servicesVisible"
      :title="$t('page.monitoring.consul.services.title', { name: selectedName })"
      size="80%"
    >
      <p class="mb-16px text-12px text-[var(--el-text-color-secondary)]">
        {{ $t('page.monitoring.consul.services.description') }}
      </p>
      <ElAlert
        v-if="serviceError"
        :title="$t('page.monitoring.consul.services.loadFailed')"
        type="error"
        :closable="false"
        class="mb-16px"
      />
      <ElTable v-loading="servicesLoading" :data="services" border>
        <ElTableColumn prop="name" label="Services" min-width="130" align="center" show-overflow-tooltip />
        <ElTableColumn prop="id" label="Instance ID" min-width="180" align="center" show-overflow-tooltip />
        <ElTableColumn
          prop="address"
          :label="$t('page.monitoring.consul.address')"
          min-width="140"
          align="center"
          show-overflow-tooltip
        />
        <ElTableColumn prop="port" :label="$t('page.monitoring.consul.port')" width="80" align="center" />
        <ElTableColumn label="Health" width="130" align="center">
          <template #default="{ row }">{{ healthText(row.health) }}</template>
        </ElTableColumn>
        <ElTableColumn :label="$t('page.monitoring.consul.services.manageMode')" width="110" align="center">
          <template #default="{ row }">
            {{
              row.managed
                ? $t('page.monitoring.consul.services.managed')
                : $t('page.monitoring.consul.services.external')
            }}
          </template>
        </ElTableColumn>
        <ElTableColumn :label="$t('common.operate')" width="100" align="center">
          <template #default="{ row }">
            <ElButton link type="primary" @click="showDetail(row)">
              {{ $t('page.monitoring.consul.tagsAndMeta') }}
            </ElButton>
          </template>
        </ElTableColumn>
      </ElTable>
    </ElDrawer>
    <CatalogDrawer v-model:visible="catalogVisible" :connection="catalogConnection" />
    <KvDrawer v-model:visible="kvVisible" :connection="kvConnection" />
    <ElDialog v-model="detailVisible" :title="$t('page.monitoring.consul.tagsAndMeta')" width="640px">
      <ElInput :model-value="detail" type="textarea" :rows="15" readonly />
    </ElDialog>
  </div>
</template>
