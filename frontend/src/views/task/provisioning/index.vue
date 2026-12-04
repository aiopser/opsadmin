<script setup lang="ts">
import { onMounted, ref, shallowRef } from 'vue';
import { fetchResourceApplications } from '@/service/api/provisioning';
import type { ResourceApplication } from '@/service/api/provisioning';
import { useAuth } from '@/hooks/business/auth';
import { $t } from '@/locales';
import SearchPanel from '@/components/advanced/search-panel.vue';
import ApplicationDrawer from './request-drawer.vue';
import ResourceDetail from './detail.vue';
import { statusLabel } from './shared';

defineOptions({ name: 'TaskProvisioning' });

const { hasAuth } = useAuth();

const keyword = ref('');
const current = ref(1);
const pageSize = ref(10);
const total = ref(0);
const loading = ref(false);
const records = shallowRef<ResourceApplication[]>([]);
const createVisible = ref(false);
const detailId = ref<number>();
const detailVisible = ref(false);

const columnChecks = ref<UI.TableColumnCheck[]>([
  { prop: 'id', label: 'ID', checked: true, visible: true },
  { prop: 'name', label: $t('page.task.provisioning.name'), checked: true, visible: true },
  { prop: 'source', label: $t('page.task.provisioning.cloudAccount'), checked: true, visible: true },
  { prop: 'region', label: $t('page.task.provisioning.region'), checked: true, visible: true },
  { prop: 'count', label: $t('page.task.provisioning.count'), checked: true, visible: true },
  { prop: 'approval', label: $t('page.task.provisioning.approvalStatus'), checked: true, visible: true },
  { prop: 'execution', label: $t('page.task.provisioning.executionStatus'), checked: true, visible: true },
  { prop: 'inventory', label: $t('page.task.provisioning.inventoryStatus'), checked: true, visible: true },
  { prop: 'operate', label: $t('common.operate'), checked: true, visible: true }
]);

function isColumnVisible(prop: string) {
  return columnChecks.value.some(column => column.prop === prop && column.checked);
}

async function load() {
  loading.value = true;
  try {
    const { data, error } = await fetchResourceApplications(current.value, keyword.value, pageSize.value);
    if (!error && data) {
      records.value = data.list;
      total.value = data.total;
    }
  } finally {
    loading.value = false;
  }
}

function search() {
  current.value = 1;
  load();
}

function reset() {
  keyword.value = '';
  search();
}

function handleSizeChange() {
  current.value = 1;
  load();
}

function openCreate() {
  createVisible.value = true;
}

function openDetail(row: ResourceApplication) {
  detailId.value = row.id;
  detailVisible.value = true;
}

function created(id: number) {
  createVisible.value = false;
  detailId.value = id;
  detailVisible.value = true;
  load();
}

onMounted(load);
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <SearchPanel @reset="reset" @search="search">
      <ElForm label-width="80px" @submit.prevent="search">
        <ElFormItem :label="$t('page.task.provisioning.keyword')">
          <ElInput
            v-model="keyword"
            clearable
            :placeholder="$t('page.task.provisioning.namePlaceholder')"
            @keyup.enter="search"
          />
        </ElFormItem>
      </ElForm>
    </SearchPanel>
    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex items-center justify-between">
          <p>{{ $t('page.task.provisioning.title') }}</p>
          <TableHeaderOperation v-model:columns="columnChecks" :loading="loading" @refresh="load">
            <ElButton v-if="hasAuth('provisioning.request:create')" type="primary" plain @click="openCreate">
              {{ $t('page.task.provisioning.applyHost') }}
            </ElButton>
          </TableHeaderOperation>
        </div>
      </template>
      <div class="h-[calc(100%-52px)]">
        <ElTable v-loading="loading" height="100%" border class="sm:h-full" :data="records">
          <ElTableColumn v-if="isColumnVisible('id')" prop="id" label="ID" width="80" align="center" />
          <ElTableColumn
            v-if="isColumnVisible('name')"
            prop="name"
            :label="$t('page.task.provisioning.name')"
            min-width="160"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('source')"
            prop="source_name"
            :label="$t('page.task.provisioning.cloudAccount')"
            min-width="150"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            v-if="isColumnVisible('region')"
            prop="region"
            :label="$t('page.task.provisioning.region')"
            min-width="140"
            align="center"
          />
          <ElTableColumn
            v-if="isColumnVisible('count')"
            :label="$t('page.task.provisioning.count')"
            width="80"
            align="center"
          >
            <template #default="{ row }">{{ row.parameters.count }}</template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('approval')"
            :label="$t('page.task.provisioning.approvalStatus')"
            width="110"
            align="center"
          >
            <template #default="{ row }">{{ statusLabel(row.approval_status) }}</template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('execution')"
            :label="$t('page.task.provisioning.executionStatus')"
            width="120"
            align="center"
          >
            <template #default="{ row }">{{ statusLabel(row.execution_status) }}</template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('inventory')"
            :label="$t('page.task.provisioning.inventoryStatus')"
            width="110"
            align="center"
          >
            <template #default="{ row }">{{ statusLabel(row.inventory_status) }}</template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('operate')" :label="$t('common.operate')" width="90" align="center">
            <template #default="{ row }">
              <ElButton link type="primary" @click="openDetail(row)">{{ $t('common.detail') }}</ElButton>
            </template>
          </ElTableColumn>
        </ElTable>
      </div>
      <div class="mt-20px flex justify-end">
        <ElPagination
          v-if="total"
          v-model:current-page="current"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total,prev,pager,next,sizes"
          @current-change="load"
          @size-change="handleSizeChange"
        />
      </div>
    </ElCard>
    <ApplicationDrawer v-model="createVisible" @created="created" />
    <ResourceDetail v-model="detailVisible" :request-id="detailId" @updated="load" />
  </div>
</template>
