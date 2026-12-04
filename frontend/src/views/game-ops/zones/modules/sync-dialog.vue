<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { fetchPreviewGameOpsZones, fetchSyncGameOpsZones } from '@/service/api';
import { useAuth } from '@/hooks/business/auth';
import { gameStatusText } from '../../shared/shared';
import { useGameOpsStore } from '../../shared/store';

defineOptions({ name: 'GameZoneSyncDialog' });

interface Props {
  visible: boolean;
}

const props = defineProps<Props>();

const emit = defineEmits<{
  (e: 'update:visible', value: boolean): void;
  (e: 'synced'): void;
}>();

interface SyncResult {
  name: string;
  success: boolean;
  zoneCount: number;
  message: string;
}

const store = useGameOpsStore();

const { hasAuth } = useAuth();

const canSync = computed(() => hasAuth('game_ops.zone:sync'));

const currentStep = ref(1);
const selectedProjectCode = ref('');
const previewLoading = ref(false);
const previewError = ref('');
const previewZones = ref<Api.GameOps.ZonePreviewItem[]>([]);
const importing = ref(false);
const syncResult = ref<SyncResult | null>(null);

const stepMeta = [
  { step: 1, label: '选择项目' },
  { step: 2, label: '拉取数据' },
  { step: 3, label: '导入结果' }
];

const connectedProjects = computed<Api.GameOps.Project[]>(() =>
  ((store.projects.value ?? []) as Api.GameOps.Project[]).filter(project => project.backend.connected !== false)
);

const selectedProject = computed(() =>
  connectedProjects.value.find(project => project.code === selectedProjectCode.value)
);

const stepState = computed(() => (step: number) => {
  if (currentStep.value > step) return 'done';
  if (currentStep.value === step) return 'active';
  return 'waiting';
});

watch(
  () => props.visible,
  visible => {
    if (!visible) return;
    currentStep.value = 1;
    selectedProjectCode.value = connectedProjects.value[0]?.code ?? '';
    previewLoading.value = false;
    previewError.value = '';
    previewZones.value = [];
    importing.value = false;
    syncResult.value = null;
  }
);

function close() {
  emit('update:visible', false);
}

function endpointText(project: Api.GameOps.Project): string {
  if (project.backend.zoneListEndpointId) return `集成资源接口 #${project.backend.zoneListEndpointId}`;
  return `Base URL ${project.backend.baseUrl || '未配置'}`;
}

function goNext() {
  if (currentStep.value === 1 && selectedProjectCode.value) {
    currentStep.value = 2;
    loadPreview();
  }
}

function goPrev() {
  if (currentStep.value === 2) currentStep.value = 1;
}

async function loadPreview() {
  previewLoading.value = true;
  previewError.value = '';
  previewZones.value = [];
  const { data, error } = await fetchPreviewGameOpsZones(selectedProjectCode.value);
  previewLoading.value = false;
  if (error || !data) {
    previewError.value = '拉取区服数据失败，请检查同步接口配置与网络';
    return;
  }
  previewZones.value = data.zones;
}

function gameStatusTextOf(status: string | undefined): string {
  if (!status) return '-';
  return (gameStatusText as Record<string, string>)[status] ?? status;
}

async function startImport() {
  const project = selectedProject.value;
  if (!project) return;

  importing.value = true;
  const { data, error } = await fetchSyncGameOpsZones(project.code);
  importing.value = false;
  syncResult.value = {
    name: project.name,
    success: !error && Boolean(data) && data.record.status === 'succeeded',
    zoneCount: data?.zones.length ?? 0,
    message: data?.record.message || (error ? '同步接口调用失败，请检查游戏后台连接与权限' : '')
  };
  currentStep.value = 3;
}

function finish() {
  emit('synced');
  close();
}
</script>

<template>
  <ElDialog :model-value="props.visible" title="同步数据" width="680px" @update:model-value="close">
    <div class="mb-16px flex items-center">
      <template v-for="(meta, index) in stepMeta" :key="meta.step">
        <div
          v-if="index > 0"
          class="mx-12px h-1px w-56px"
          :class="currentStep > meta.step - 1 ? 'bg-primary' : 'bg-gray-200'"
        />
        <div class="flex items-center gap-6px">
          <span
            class="h-24px w-24px flex items-center justify-center rounded-full text-13px"
            :class="{
              'bg-primary text-white': stepState(meta.step) === 'active' || stepState(meta.step) === 'done',
              'bg-gray-200 text-gray-500': stepState(meta.step) === 'waiting'
            }"
          >
            {{ stepState(meta.step) === 'done' && meta.step < 3 ? '✓' : meta.step }}
          </span>
          <span :class="stepState(meta.step) === 'waiting' ? 'text-gray-400' : 'text-dark'">{{ meta.label }}</span>
        </div>
      </template>
    </div>

    <div v-if="currentStep === 1" class="flex-col gap-12px">
      <div v-if="!connectedProjects.length" class="rounded-4px bg-[var(--el-color-warning-light-9)] p-16px">
        <p class="m-0 text-13px">暂无已接入的游戏项目，请先在「游戏项目」中配置同步接口并测试连接。</p>
      </div>
      <template v-else>
        <ElForm label-width="80px" label-suffix="：">
          <ElFormItem label="游戏项目">
            <ElSelect v-model="selectedProjectCode" placeholder="请选择要同步的游戏项目">
              <ElOption
                v-for="project in connectedProjects"
                :key="project.code"
                :label="`${project.name}（${project.code}）`"
                :value="project.code"
              />
            </ElSelect>
          </ElFormItem>
        </ElForm>
        <p v-if="selectedProject" class="m-0 text-13px text-gray-500">
          已接入接口：{{ endpointText(selectedProject) }}
        </p>
      </template>
    </div>

    <div v-else-if="currentStep === 2" v-loading="previewLoading" class="min-h-160px flex-col gap-12px">
      <p class="m-0 text-13px text-gray-500">
        从游戏后台拉取「{{ selectedProject?.name }}」的区服数据，确认无误后开始导入（预览数据不会写入平台）
      </p>
      <div v-if="previewError" class="rounded-4px bg-[var(--el-color-danger-light-9)] p-16px">
        <p class="m-0 mb-8px text-13px text-[var(--el-color-danger)]">{{ previewError }}</p>
        <ElButton size="small" type="primary" plain @click="loadPreview">重新拉取</ElButton>
      </div>
      <template v-else-if="!previewLoading">
        <p class="m-0 text-13px">
          游戏后台返回
          <span class="font-medium">{{ previewZones.length }}</span>
          个区服
        </p>
        <ElTable :data="previewZones" border max-height="320px" size="small">
          <ElTableColumn prop="id" label="区服 ID" width="90">
            <template #default="{ row }">
              <span class="font-mono">{{ row.id }}</span>
            </template>
          </ElTableColumn>
          <ElTableColumn prop="name" label="区服名称" min-width="130" show-overflow-tooltip />
          <ElTableColumn label="环境" width="80" align="center">
            <template #default="{ row }">{{ row.environment || '-' }}</template>
          </ElTableColumn>
          <ElTableColumn label="游戏状态" width="90" align="center">
            <template #default="{ row }">{{ gameStatusTextOf(row.gameStatus) }}</template>
          </ElTableColumn>
          <ElTableColumn prop="host" label="主机" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">{{ row.host || '-' }}</template>
          </ElTableColumn>
          <ElTableColumn label="端口" width="70" align="center">
            <template #default="{ row }">{{ row.port ?? '-' }}</template>
          </ElTableColumn>
        </ElTable>
      </template>
    </div>

    <div v-else class="flex flex-col gap-8px">
      <div
        v-if="syncResult"
        class="flex items-center justify-between border border-[var(--el-border-color-lighter)] rounded-4px border-solid px-12px py-8px"
      >
        <div>
          <p class="m-0 font-medium">{{ syncResult.name }}（{{ selectedProjectCode }}）</p>
          <p v-if="!syncResult.success" class="m-0 text-12px text-[var(--el-color-danger)]">
            {{ syncResult.message || '同步失败' }}
          </p>
          <p v-else class="m-0 text-12px text-gray-500">{{ syncResult.message || '区服数据已更新' }}</p>
        </div>
        <ElTag
          :type="syncResult.success && syncResult.zoneCount > 0 ? 'success' : syncResult.success ? 'warning' : 'danger'"
          effect="plain"
        >
          {{ syncResult.success ? `已同步 ${syncResult.zoneCount} 个区服` : '失败' }}
        </ElTag>
      </div>
    </div>

    <template #footer>
      <ElButton :disabled="importing" @click="close">取消</ElButton>
      <ElButton v-if="currentStep === 2" :disabled="importing" @click="goPrev">上一步</ElButton>
      <ElButton v-if="currentStep === 1" type="primary" :disabled="!selectedProjectCode" @click="goNext">
        下一步
      </ElButton>
      <ElButton v-else-if="currentStep === 2 && canSync" type="primary" :loading="importing" @click="startImport">
        开始导入
      </ElButton>
      <ElButton v-else type="primary" @click="finish">完成</ElButton>
    </template>
  </ElDialog>
</template>
