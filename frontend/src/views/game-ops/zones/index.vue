<script setup lang="ts">
import { computed, reactive, ref, shallowRef } from 'vue';
import {
  fetchCreateGameOpsZoneBinding,
  fetchDeleteGameOpsZoneBinding,
  fetchGetGameOpsZoneBindings,
  fetchGetHostOptions,
  fetchUpdateGameOpsZoneBinding
} from '@/service/api';
import { useAuth } from '@/hooks/business/auth';
import GameOpsDemoNotice from '../components/demo-notice.vue';
import GameOpsStatusTag from '../components/status-tag.vue';
import {
  bindingStatusMeta,
  bindingStatusText,
  environmentOptions,
  gameStatusMeta,
  gameStatusText,
  projectName
} from '../shared/shared';
import { useGameOpsStore } from '../shared/store';
import ZoneSyncDialog from './modules/sync-dialog.vue';

defineOptions({ name: 'GameOpsZones' });

interface ZoneFilters {
  projectCode: string | undefined;
  gameStatus: Api.GameOps.GameStatus | undefined;
  environment: Api.GameOps.Environment | undefined;
  bindingStatus: Api.GameOps.ZoneBindingStatus | undefined;
  keyword: string;
}

const { hasAuth } = useAuth();

const { projects, zones, dataSource, loadFromApi, activeProjectCode } = useGameOpsStore();

const canManageBinding = computed(() => hasAuth('game_ops.zone_binding:manage') && dataSource.value === 'api');

const canSync = computed(() => hasAuth('game_ops.zone:sync'));

const syncVisible = ref(false);

async function handleSynced() {
  await handleRefresh();
  window.$message?.success('区服数据已同步');
}

const loading = ref(false);

const columnChecks = ref<UI.TableColumnCheck[]>([
  { prop: 'id', label: '区服ID', checked: true, visible: true },
  { prop: 'name', label: '区服名称', checked: true, visible: true },
  { prop: 'project', label: '所属项目', checked: true, visible: true },
  { prop: 'host', label: '主机', checked: true, visible: true },
  { prop: 'binding', label: '主机绑定', checked: true, visible: true },
  { prop: 'gameStatus', label: '游戏状态', checked: true, visible: true },
  { prop: 'health', label: '健康状态', checked: true, visible: true },
  { prop: 'source', label: '数据来源', checked: true, visible: true },
  { prop: 'operate', label: '操作', checked: true, visible: true }
]);

function isColumnVisible(prop: string): boolean {
  return columnChecks.value.some(column => column.prop === prop && column.checked);
}

function createFilters(): ZoneFilters {
  return {
    projectCode: activeProjectCode.value || undefined,
    gameStatus: undefined,
    environment: undefined,
    bindingStatus: undefined,
    keyword: ''
  };
}

const filters = reactive<ZoneFilters>(createFilters());
const appliedFilters = ref<ZoneFilters>(createFilters());

const page = ref(1);
const pageSize = ref(10);

const projectOptions = computed(() => projects.value.map(project => ({ value: project.code, label: project.name })));

const gameStatusOptions = (Object.keys(gameStatusText) as Api.GameOps.GameStatus[]).map(value => ({
  value,
  label: gameStatusText[value]
}));

const bindingStatusOptions = (Object.keys(bindingStatusText) as Api.GameOps.ZoneBindingStatus[]).map(value => ({
  value,
  label: bindingStatusText[value]
}));

const filteredZones = computed(() => {
  const keyword = appliedFilters.value.keyword.trim().toLowerCase();

  return zones.value.filter(zone => {
    if (appliedFilters.value.projectCode && zone.projectCode !== appliedFilters.value.projectCode) {
      return false;
    }
    if (appliedFilters.value.gameStatus && zone.gameStatus !== appliedFilters.value.gameStatus) {
      return false;
    }
    if (appliedFilters.value.environment && zone.environment !== appliedFilters.value.environment) {
      return false;
    }
    if (appliedFilters.value.bindingStatus && zone.bindingStatus !== appliedFilters.value.bindingStatus) {
      return false;
    }
    if (!keyword) return true;
    return [zone.id, zone.name, zone.host].some(text => text.toLowerCase().includes(keyword));
  });
});

const total = computed(() => filteredZones.value.length);

const pagedZones = computed(() =>
  filteredZones.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value)
);

const detailVisible = ref(false);
const selectedZone = ref<Api.GameOps.Zone | null>(null);

interface DetailItem {
  label: string;
  value: string;
  mono?: boolean;
  status?: { text: string; type: UI.ThemeColor };
  plain?: boolean;
}

const detailBasicItems = computed<DetailItem[]>(() => {
  const zone = selectedZone.value;
  if (!zone) return [];
  return [
    { label: '区服ID', value: zone.id, mono: true },
    { label: '区服名称', value: zone.name },
    { label: '所属项目', value: projectName(projects.value, zone.projectCode) },
    { label: '环境', value: zone.environment },
    { label: '游戏状态', value: '', status: gameStatusMeta(zone.gameStatus), plain: true },
    { label: '数据来源', value: zone.source === 'api' ? '游戏后台' : '接口未返回' },
    { label: '最后同步', value: zone.syncedAt ?? '-' }
  ];
});

const detailSnapshotItems = computed<DetailItem[]>(() => {
  const zone = selectedZone.value;
  if (!zone) return [];
  return [
    { label: '主机', value: zone.host || '-' },
    { label: '部署路径', value: zone.deployPath },
    { label: '端口', value: zone.port ? String(zone.port) : '-' }
  ];
});

function handleProjectChange(value: string | undefined) {
  filters.projectCode = value;
  appliedFilters.value = { ...appliedFilters.value, projectCode: value };
  page.value = 1;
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

const bindings = shallowRef<Api.GameOps.ZoneBinding[]>([]);
const bindingsLoading = ref(false);
const bindingDrawerVisible = ref(false);
const bindingSaving = ref(false);
const editingBinding = ref<Api.GameOps.ZoneBinding | null>(null);
const hostOptions = shallowRef<Api.Jobs.HostOption[]>([]);
const hostLoading = ref(false);
const bindingForm = reactive({
  hostId: null as number | null,
  port: undefined as number | undefined,
  deployPath: '',
  isPrimary: true,
  enabled: true,
  credentialRef: '',
  remark: ''
});
function mockZoneBindings(zone: Api.GameOps.Zone): Api.GameOps.ZoneBinding[] {
  if (zone.bindingStatus === 'unbound' || !zone.primaryHost) return [];
  return [
    {
      id: `mock-${zone.id}`,
      projectCode: zone.projectCode,
      zoneId: zone.id,
      zoneName: zone.name,
      hostId: 0,
      hostName: zone.primaryHost,
      hostIp: '',
      port: zone.port,
      deployPath: zone.deployPath,
      isPrimary: true,
      enabled: zone.bindingStatus === 'bound',
      credentialRef: '',
      remark: '演示数据',
      allocatedPorts: {},
      updatedAt: zone.syncedAt ?? ''
    }
  ];
}

async function loadBindings(zone: Api.GameOps.Zone) {
  if (dataSource.value !== 'api') {
    bindings.value = mockZoneBindings(zone);
    return;
  }

  bindingsLoading.value = true;
  const { data, error } = await fetchGetGameOpsZoneBindings({
    projectCode: zone.projectCode,
    zoneId: zone.id
  });
  bindingsLoading.value = false;
  if (!error && data) bindings.value = data.records;
}

function openZoneDetail(zone: Api.GameOps.Zone) {
  selectedZone.value = zone;
  bindings.value = [];
  detailVisible.value = true;
  loadBindings(zone);
}

async function searchHosts(keyword = '') {
  if (dataSource.value !== 'api') return;
  hostLoading.value = true;
  const { data, error } = await fetchGetHostOptions(keyword, { status: 'active' });
  hostLoading.value = false;
  if (!error && data) hostOptions.value = data.list;
}

function openCreateBinding() {
  const zone = selectedZone.value;
  if (!zone) return;
  editingBinding.value = null;
  bindingForm.hostId = null;
  bindingForm.port = zone.port ?? undefined;
  bindingForm.deployPath = zone.deployPath === '—' ? '' : zone.deployPath;
  bindingForm.isPrimary = true;
  bindingForm.enabled = true;
  bindingForm.credentialRef = '';
  bindingForm.remark = '';
  hostOptions.value = [];
  bindingDrawerVisible.value = true;
  searchHosts();
}

function openEditBinding(binding: Api.GameOps.ZoneBinding) {
  editingBinding.value = binding;
  bindingForm.hostId = binding.hostId;
  bindingForm.port = binding.port ?? undefined;
  bindingForm.deployPath = binding.deployPath;
  bindingForm.isPrimary = binding.isPrimary;
  bindingForm.enabled = binding.enabled;
  bindingForm.credentialRef = binding.credentialRef;
  bindingForm.remark = binding.remark;
  hostOptions.value = [
    {
      id: binding.hostId,
      hostname: binding.hostName,
      internalIp: binding.hostIp,
      osFamily: ''
    }
  ];
  bindingDrawerVisible.value = true;
}

async function refreshZoneAfterBindingChange(zone: Api.GameOps.Zone) {
  if (dataSource.value !== 'api') return;
  await loadFromApi();
  const refreshed = zones.value.find(item => item.id === zone.id && item.projectCode === zone.projectCode);
  if (refreshed) selectedZone.value = refreshed;
}

async function submitBinding() {
  const zone = selectedZone.value;
  if (!zone) return;
  if (!bindingForm.hostId) {
    window.$message?.warning('请选择绑定主机');
    return;
  }

  bindingSaving.value = true;
  const payload: Api.GameOps.ZoneBindingPayload = {
    projectCode: zone.projectCode,
    zoneId: zone.id,
    hostId: bindingForm.hostId,
    port: bindingForm.port ?? null,
    deployPath: bindingForm.deployPath,
    isPrimary: bindingForm.isPrimary,
    enabled: bindingForm.enabled,
    credentialRef: bindingForm.credentialRef,
    remark: bindingForm.remark
  };
  const { error } = editingBinding.value
    ? await fetchUpdateGameOpsZoneBinding(editingBinding.value.id, payload)
    : await fetchCreateGameOpsZoneBinding(payload);
  bindingSaving.value = false;
  if (error) {
    return;
  }

  bindingDrawerVisible.value = false;
  window.$message?.success('主机绑定已保存');
  await loadBindings(zone);
  await refreshZoneAfterBindingChange(zone);
}

async function removeBinding(binding: Api.GameOps.ZoneBinding) {
  const zone = selectedZone.value;
  if (!zone) return;
  try {
    await ElMessageBox.confirm(`确认删除主机绑定「${binding.hostName}」？`, '删除主机绑定', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    });
  } catch {
    return;
  }

  const { error } = await fetchDeleteGameOpsZoneBinding(binding.id);
  if (error) {
    window.$message?.error('删除主机绑定失败');
    return;
  }
  window.$message?.success('主机绑定已删除');
  await loadBindings(zone);
  await refreshZoneAfterBindingChange(zone);
}
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <GameOpsDemoNotice />
    <SearchPanel @reset="handleReset" @search="handleSearch">
      <ElForm :model="filters" label-width="80px" @submit.prevent="handleSearch">
        <ElFormItem label="所属项目">
          <ElSelect v-model="filters.projectCode" clearable placeholder="全部项目">
            <ElOption
              v-for="option in projectOptions"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="游戏状态">
          <ElSelect v-model="filters.gameStatus" clearable placeholder="全部状态">
            <ElOption
              v-for="option in gameStatusOptions"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="环境">
          <ElSelect v-model="filters.environment" clearable placeholder="全部环境">
            <ElOption
              v-for="option in environmentOptions"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="绑定状态">
          <ElSelect v-model="filters.bindingStatus" clearable placeholder="全部状态">
            <ElOption
              v-for="option in bindingStatusOptions"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="关键词">
          <ElInput v-model="filters.keyword" clearable placeholder="区服ID / 名称 / 主机" @keyup.enter="handleSearch" />
        </ElFormItem>
      </ElForm>
    </SearchPanel>

    <ElCard class="card-wrapper sm:flex-1-hidden">
      <template #header>
        <div class="flex flex-wrap items-center justify-between gap-8px">
          <div class="flex items-baseline gap-8px">
            <p>区服列表</p>
          </div>
          <div class="flex flex-wrap items-center gap-8px">
            <ElSelect
              v-model="filters.projectCode"
              clearable
              placeholder="全部项目"
              class="w-180px"
              @change="handleProjectChange"
            >
              <ElOption
                v-for="option in projectOptions"
                :key="option.value"
                :label="option.label"
                :value="option.value"
              />
            </ElSelect>
            <ElButton v-if="canSync" type="primary" plain @click="syncVisible = true">同步数据</ElButton>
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
        <ElTable v-loading="loading" :data="pagedZones" border height="100%" class="min-w-1100px sm:h-full">
          <ElTableColumn v-if="isColumnVisible('id')" label="区服ID" width="90">
            <template #default="{ row }">
              <span class="font-mono">{{ row.id }}</span>
            </template>
          </ElTableColumn>
          <ElTableColumn
            v-if="isColumnVisible('name')"
            prop="name"
            label="区服名称"
            min-width="140"
            show-overflow-tooltip
          />
          <ElTableColumn v-if="isColumnVisible('project')" label="所属项目" width="120">
            <template #default="{ row }">{{ projectName(projects, row.projectCode) }}</template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('host')" label="主机" width="140" show-overflow-tooltip>
            <template #default="{ row }">
              <span
                :class="{
                  'text-[var(--el-text-color-placeholder)]': !row.primaryHostIp && !row.primaryHost && row.host === '—'
                }"
              >
                {{ row.primaryHostIp || row.primaryHost || row.host || '—' }}
              </span>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('binding')" label="主机绑定" width="110" align="center">
            <template #default="{ row }">
              <ElTooltip :content="row.primaryHost || '未绑定执行主机'" placement="top">
                <ElTag :type="bindingStatusMeta(row.bindingStatus).type" effect="plain">
                  {{ bindingStatusMeta(row.bindingStatus).text }}
                </ElTag>
              </ElTooltip>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('gameStatus')" label="游戏状态" width="100" align="center">
            <template #default="{ row }">
              <GameOpsStatusTag v-bind="gameStatusMeta(row.gameStatus)" plain />
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('health')" label="健康状态" width="100" align="center">
            <template #default="{ row }">
              <ElTag
                :type="
                  row.healthStatus === 'healthy' ? 'success' : row.healthStatus === 'unhealthy' ? 'danger' : 'info'
                "
                effect="plain"
              >
                {{ row.healthStatus === 'healthy' ? '健康' : row.healthStatus === 'unhealthy' ? '异常' : '未知' }}
              </ElTag>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('source')" label="数据来源" width="120" align="center">
            <template #default="{ row }">
              <ElTag :type="row.source === 'api' ? 'success' : 'warning'" effect="plain">
                {{ row.source === 'api' ? '游戏后台' : '接口未返回' }}
              </ElTag>
            </template>
          </ElTableColumn>
          <ElTableColumn v-if="isColumnVisible('operate')" label="操作" width="90" align="center" fixed="right">
            <template #default="{ row }">
              <ElButton type="primary" plain size="small" @click="openZoneDetail(row)">详情</ElButton>
            </template>
          </ElTableColumn>
          <template #empty>
            <ElEmpty description="没有匹配的区服，或游戏后台暂未返回数据" :image-size="80" />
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

    <ElDrawer v-model="detailVisible" title="区服详情" size="min(620px, 100%)">
      <div v-if="selectedZone" class="flex-col gap-24px">
        <section class="flex-col gap-14px">
          <p
            class="flex items-center gap-4px border-b border-[var(--el-border-color-lighter)] pb-8px text-14px text-[var(--el-color-primary)] font-medium"
          >
            基础配置
          </p>
          <div class="grid grid-cols-1 gap-x-32px gap-y-12px sm:grid-cols-2">
            <div v-for="item in detailBasicItems" :key="item.label" class="min-w-0 flex items-center gap-8px">
              <span class="w-70px shrink-0 text-right text-13px text-[var(--el-text-color-regular)]">
                {{ item.label }}:
              </span>
              <div
                class="h-32px min-w-0 flex flex-1 items-center overflow-hidden border border-[var(--el-border-color)] rounded-4px bg-[var(--el-fill-color-blank)] px-12px"
              >
                <GameOpsStatusTag v-if="item.status" v-bind="item.status" :plain="item.plain" />
                <span v-else class="truncate text-13px" :class="item.mono ? 'font-mono' : ''">
                  {{ item.value }}
                </span>
              </div>
            </div>
          </div>
        </section>

        <section class="flex-col gap-14px">
          <p
            class="flex items-center gap-4px border-b border-[var(--el-border-color-lighter)] pb-8px text-14px text-[var(--el-color-primary)] font-medium"
          >
            游戏后台快照
          </p>
          <div class="grid grid-cols-1 gap-x-32px gap-y-12px sm:grid-cols-2">
            <div v-for="item in detailSnapshotItems" :key="item.label" class="min-w-0 flex items-center gap-8px">
              <span class="w-70px shrink-0 text-right text-13px text-[var(--el-text-color-regular)]">
                {{ item.label }}:
              </span>
              <div
                class="h-32px min-w-0 flex flex-1 items-center overflow-hidden border border-[var(--el-border-color)] rounded-4px bg-[var(--el-fill-color-blank)] px-12px"
              >
                <span class="truncate text-13px">{{ item.value }}</span>
              </div>
            </div>
          </div>
        </section>

        <section class="flex-col gap-14px">
          <div class="flex items-center justify-between border-b border-[var(--el-border-color-lighter)] pb-8px">
            <p class="text-14px text-[var(--el-color-primary)] font-medium">主机绑定</p>
            <ElButton v-if="canManageBinding" type="primary" plain size="small" @click="openCreateBinding">
              新增绑定
            </ElButton>
          </div>
          <ElTable v-loading="bindingsLoading" :data="bindings" row-key="id" border size="small">
            <ElTableColumn label="主机IP" width="130" show-overflow-tooltip>
              <template #default="{ row }">
                <span class="font-mono">{{ row.hostIp || '-' }}</span>
              </template>
            </ElTableColumn>
            <ElTableColumn label="端口" width="70" align="center">
              <template #default="{ row }">{{ row.port ?? '-' }}</template>
            </ElTableColumn>
            <ElTableColumn prop="deployPath" label="部署路径" min-width="150" show-overflow-tooltip />
            <ElTableColumn label="主绑定" width="80" align="center">
              <template #default="{ row }">
                <ElTag :type="row.isPrimary ? 'primary' : 'info'" effect="plain" size="small">
                  {{ row.isPrimary ? '是' : '否' }}
                </ElTag>
              </template>
            </ElTableColumn>
            <ElTableColumn label="状态" width="80" align="center">
              <template #default="{ row }">
                <ElTag :type="row.enabled ? 'success' : 'info'" effect="plain" size="small">
                  {{ row.enabled ? '启用' : '禁用' }}
                </ElTag>
              </template>
            </ElTableColumn>
            <ElTableColumn v-if="canManageBinding" label="操作" width="110" align="center">
              <template #default="{ row }">
                <ElButton type="primary" plain size="small" @click="openEditBinding(row)">编辑</ElButton>
                <ElButton type="danger" plain size="small" @click="removeBinding(row)">删除</ElButton>
              </template>
            </ElTableColumn>
            <template #empty>
              <ElEmpty description="该区服未绑定执行主机，流程 / 脚本类动作会被阻断" :image-size="70" />
            </template>
          </ElTable>
          <p v-if="dataSource !== 'api'" class="text-12px text-[var(--el-text-color-secondary)]">
            当前为演示数据，主机绑定需连接后端后在接口模式维护。
          </p>
        </section>
      </div>

      <template #footer>
        <div class="flex justify-end">
          <ElButton @click="detailVisible = false">关闭</ElButton>
        </div>
      </template>
    </ElDrawer>

    <ElDrawer
      v-model="bindingDrawerVisible"
      :title="editingBinding ? '编辑主机绑定' : '新增主机绑定'"
      size="min(520px, 100%)"
    >
      <div v-if="selectedZone" class="flex-col gap-24px">
        <section class="flex-col gap-14px">
          <p
            class="flex items-center gap-4px border-b border-[var(--el-border-color-lighter)] pb-8px text-14px text-[var(--el-color-primary)] font-medium"
          >
            区服信息
          </p>
          <div class="grid grid-cols-1 gap-x-32px gap-y-12px sm:grid-cols-2">
            <div class="min-w-0 flex items-center gap-8px">
              <span class="w-70px shrink-0 text-right text-13px text-[var(--el-text-color-regular)]">区服:</span>
              <div
                class="h-32px min-w-0 flex flex-1 items-center overflow-hidden border border-[var(--el-border-color)] rounded-4px bg-[var(--el-fill-color-blank)] px-12px"
              >
                <span class="truncate text-13px">
                  <span class="font-mono">{{ selectedZone.id }}</span>
                  · {{ selectedZone.name }}
                </span>
              </div>
            </div>
            <div class="min-w-0 flex items-center gap-8px">
              <span class="w-70px shrink-0 text-right text-13px text-[var(--el-text-color-regular)]">所属项目:</span>
              <div
                class="h-32px min-w-0 flex flex-1 items-center overflow-hidden border border-[var(--el-border-color)] rounded-4px bg-[var(--el-fill-color-blank)] px-12px"
              >
                <span class="truncate text-13px">{{ projectName(projects, selectedZone.projectCode) }}</span>
              </div>
            </div>
          </div>
        </section>

        <ElForm :model="bindingForm" label-width="76px" label-suffix=":" class="flex-col gap-24px">
          <section class="flex-col gap-14px">
            <p
              class="flex items-center gap-4px border-b border-[var(--el-border-color-lighter)] pb-8px text-14px text-[var(--el-color-primary)] font-medium"
            >
              绑定配置
            </p>
            <ElRow :gutter="24">
              <ElCol :span="24">
                <ElFormItem label="主机" required>
                  <ElSelect
                    v-model="bindingForm.hostId"
                    filterable
                    remote
                    :remote-method="searchHosts"
                    :loading="hostLoading"
                    placeholder="搜索主机名 / IP"
                    class="w-full"
                  >
                    <ElOption
                      v-for="host in hostOptions"
                      :key="host.id"
                      :label="`${host.hostname} (${host.internalIp})`"
                      :value="host.id"
                    />
                  </ElSelect>
                </ElFormItem>
              </ElCol>
              <ElCol :span="12">
                <ElFormItem label="端口">
                  <ElInputNumber
                    v-model="bindingForm.port"
                    :min="1"
                    :max="65535"
                    controls-position="right"
                    class="w-full"
                  />
                </ElFormItem>
              </ElCol>
              <ElCol :span="12">
                <ElFormItem label="部署路径">
                  <ElInput v-model="bindingForm.deployPath" placeholder="如 /data/game/zone_1" />
                </ElFormItem>
              </ElCol>
              <ElCol :span="12">
                <ElFormItem label="凭据引用">
                  <ElInput v-model="bindingForm.credentialRef" placeholder="可选" />
                </ElFormItem>
              </ElCol>
            </ElRow>
          </section>

          <section class="flex-col gap-14px">
            <p
              class="flex items-center gap-4px border-b border-[var(--el-border-color-lighter)] pb-8px text-14px text-[var(--el-color-primary)] font-medium"
            >
              绑定设置
            </p>
            <ElRow :gutter="24">
              <ElCol :span="12">
                <ElFormItem label="主绑定">
                  <div class="flex-col gap-4px">
                    <ElSwitch v-model="bindingForm.isPrimary" />
                    <span class="text-12px text-[var(--el-text-color-secondary)]">每个区服仅一个主绑定</span>
                  </div>
                </ElFormItem>
              </ElCol>
              <ElCol :span="12">
                <ElFormItem label="启用">
                  <div class="flex-col gap-4px">
                    <ElSwitch v-model="bindingForm.enabled" />
                    <span class="text-12px text-[var(--el-text-color-secondary)]">禁用后执行会被阻断</span>
                  </div>
                </ElFormItem>
              </ElCol>
              <ElCol :span="24">
                <ElFormItem label="备注">
                  <ElInput v-model="bindingForm.remark" type="textarea" :rows="3" placeholder="可选" />
                </ElFormItem>
              </ElCol>
            </ElRow>
          </section>
        </ElForm>
      </div>
      <template #footer>
        <div class="flex justify-end gap-8px">
          <ElButton @click="bindingDrawerVisible = false">取消</ElButton>
          <ElButton type="primary" :loading="bindingSaving" @click="submitBinding">保存</ElButton>
        </div>
      </template>
    </ElDrawer>

    <ZoneSyncDialog v-model:visible="syncVisible" @synced="handleSynced" />
  </div>
</template>
