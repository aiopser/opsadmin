<script setup lang="ts">
import { computed, reactive, ref, shallowRef, watch } from 'vue';
import {
  fetchAddTaskTicket,
  fetchGameOpsBootstrap,
  fetchGetGatewayList,
  fetchGetHostList,
  fetchGetNotificationTemplate,
  fetchGetNotificationTemplateList,
  fetchGetWorkerPools,
  fetchPublishedWorkflowVersions,
  fetchUpdateTaskTicket
} from '@/service/api';
import { buildDefaultVars, getSchemaFields, missingRequiredFields, optLabel, optValue } from '@/views/task/schema-form';
import ExecutionSettingsFields from '@/components/business/execution-settings-fields/index.vue';
import HostSelectModal from '@/components/business/host-select-modal/index.vue';
import TargetSelectorFields from '@/components/business/target-selector-fields/index.vue';

defineOptions({ name: 'TicketCreateDrawer' });

interface Props {
  visible: boolean;
  /** 编辑目标；null 表示新增 */
  editTicket?: Api.Jobs.TaskTicketRecord | null;
  initialZoneTargets?: Api.Jobs.TaskTicketZoneTargets;
}

const props = withDefaults(defineProps<Props>(), {
  editTicket: null,
  initialZoneTargets: undefined
});

const emit = defineEmits<{
  (e: 'update:visible', value: boolean): void;
  (e: 'saved', ticket: Api.Jobs.TaskTicketRecord): void;
}>();

/** ============ 选项数据 ============ */

const versions = shallowRef<Api.Jobs.WorkflowVersionOption[]>([]);
const pools = shallowRef<Api.Jobs.WorkerPoolOption[]>([]);
const gateways = shallowRef<Api.Jobs.GatewayRecord[]>([]);
const alertTemplates = shallowRef<Api.Automation.NotificationTemplateRecord[]>([]);

/** ============ 表单 ============ */

type HostStrategy = 'inherit' | 'parallel' | 'serial' | 'rolling';

function getInitForm() {
  return {
    groupIds: [] as number[],
    tagIds: [] as number[],
    name: '',
    remark: '',
    alertMode: 'inherit' as 'inherit' | 'off' | 'custom',
    alertTemplateId: null as number | null,
    alertReceivers: '',
    version: null as number | null,
    pool: null as number | null,
    gateway: null as number | null,
    hostStrategy: 'inherit' as HostStrategy,
    forks: null as number | null,
    serialBatch: null as number | null,
    maxFailPercentage: null as number | null,
    timeoutSeconds: null as number | null
  };
}

const form = reactive(getInitForm());

let alertSearchSequence = 0;

async function loadAlertTemplates(search = '', selectedId = form.alertTemplateId ?? undefined) {
  alertSearchSequence += 1;
  const sequence = alertSearchSequence;
  const [listResult, selectedResult] = await Promise.all([
    fetchGetNotificationTemplateList({ current: 1, size: 20, search: search.trim() || null }),
    selectedId ? fetchGetNotificationTemplate(selectedId) : Promise.resolve(null)
  ]);
  if (sequence !== alertSearchSequence || listResult.error || !listResult.data) return;
  const selected = selectedResult && !selectedResult.error ? selectedResult.data : null;
  const options = listResult.data.records.filter(item => item.isActive);
  alertTemplates.value = selected && !options.some(item => item.id === selected.id) ? [selected, ...options] : options;
}

const formRef = ref();

const formRules = {
  name: [{ required: true, message: '请输入任务名称', trigger: 'blur' }],
  version: [{ required: true, message: '请选择流程版本', trigger: 'change' }]
};

/** 运行参数（按流程 inputSchema 动态渲染，整体替换以保持响应性） */
const inputVars = ref<Record<string, unknown>>({});

/** ============ 流程版本与动态参数 ============ */

const selectedVersion = computed(() => versions.value.find(item => item.id === form.version));

const schemaFields = computed(() => getSchemaFields(selectedVersion.value));
const zoneMode = computed(() => selectedVersion.value?.targetSelectorSchema?.kind === 'zone');
const versionOptions = computed(() =>
  props.initialZoneTargets
    ? versions.value.filter(version => version.targetSelectorSchema?.kind === 'zone')
    : versions.value
);
const gameProjects = shallowRef<Api.GameOps.Project[]>([]);
const gameZones = shallowRef<Api.GameOps.Zone[]>([]);
const gameSteps = computed(() => selectedVersion.value?.zoneTargetSteps ?? []);
const projectCode = ref('');
const zoneIds = shallowRef<string[]>([]);
const stepZoneIds = shallowRef<Record<string, string[]>>({});
const activeStep = ref('');
const zoneLoading = ref(false);
const zoneLoadFailed = ref(false);
const availableZones = computed(() => gameZones.value.filter(zone => zone.projectCode === projectCode.value));
const selectedZones = computed(() => availableZones.value.filter(zone => zoneIds.value.includes(zone.id)));
const activeStepOverrides = computed(() => stepZoneIds.value[activeStep.value]);
const effectiveStepZoneIds = computed(() => activeStepOverrides.value ?? zoneIds.value);
const activeStepAllowsOverride = computed(() =>
  gameSteps.value.some(step => step.id === activeStep.value && step.allowsOverride)
);
let zoneLoadSequence = 0;

function setZoneSelection(selection?: Api.Jobs.TaskTicketZoneTargets | null) {
  projectCode.value = selection?.projectCode ?? '';
  zoneIds.value = [...(selection?.zoneIds ?? [])];
  stepZoneIds.value = { ...(selection?.stepZoneIds ?? {}) };
}

function changeProject() {
  zoneIds.value = [];
  stepZoneIds.value = {};
}

function changeZoneIds(ids: string[]) {
  zoneIds.value = ids;
  stepZoneIds.value = Object.fromEntries(
    Object.entries(stepZoneIds.value).map(([key, targets]) => [key, targets.filter(id => ids.includes(id))])
  );
}

function changeStepZones(ids: string[]) {
  stepZoneIds.value = { ...stepZoneIds.value, [activeStep.value]: ids };
}

function setStepTargetMode(mode: string | number | boolean | undefined) {
  if (mode === 'custom') {
    changeStepZones([...zoneIds.value]);
    return;
  }
  const { [activeStep.value]: previous, ...remaining } = stepZoneIds.value;
  if (previous) stepZoneIds.value = remaining;
}

async function loadZoneOptions() {
  zoneLoadSequence += 1;
  const sequence = zoneLoadSequence;
  zoneLoading.value = true;
  zoneLoadFailed.value = false;
  try {
    const bootstrap = await fetchGameOpsBootstrap();
    if (sequence !== zoneLoadSequence) return;
    if (bootstrap.error || !bootstrap.data) {
      zoneLoadFailed.value = true;
      return;
    }
    gameProjects.value = bootstrap.data.projects;
    gameZones.value = bootstrap.data.zones;
    activeStep.value = gameSteps.value[0]?.id ?? '';
    stepZoneIds.value = Object.fromEntries(
      Object.entries(stepZoneIds.value).filter(([key]) => gameSteps.value.some(step => step.id === key))
    );
  } finally {
    if (sequence === zoneLoadSequence) zoneLoading.value = false;
  }
}

function retryZoneOptions() {
  if (form.version) loadZoneOptions();
}

/** 回填期间跳过「版本切换 → 重置参数」，避免覆盖任务单已存参数 */
let restoring = false;

watch(selectedVersion, version => {
  if (restoring) return;
  inputVars.value = buildDefaultVars(getSchemaFields(version));
});

/** ============ 目标主机（共享选择弹窗） ============ */

const selectedHosts = shallowRef<Api.Cmdb.HostRecord[]>([]);
const hostModalVisible = ref(false);

function onHostsConfirm(hosts: Api.Cmdb.HostRecord[]) {
  selectedHosts.value = hosts;
}

function removeHost(id: number) {
  selectedHosts.value = selectedHosts.value.filter(host => host.id !== id);
}

/** ============ 按区服选主机（解析主绑定主机） ============ */

const zonePickerVisible = ref(false);
const zonePickerProject = ref('');
const zonePickerIds = shallowRef<string[]>([]);
/** 已按区服带入的目标区服（提交时解析为主绑定主机并入 hostIds） */
const zoneSelection = shallowRef<Api.GameOps.Zone[]>([]);

function clearHosts() {
  selectedHosts.value = [];
  zoneSelection.value = [];
}

const zonePickerZones = computed(() => gameZones.value.filter(zone => zone.projectCode === zonePickerProject.value));

const zoneHostIds = computed(() => [
  ...new Set(zoneSelection.value.map(zone => zone.primaryHostId).filter((id): id is number => typeof id === 'number'))
]);

/** 手动选择的主机；与区服解析的主机重合时仅展示区服标签 */
const manualHosts = computed(() => selectedHosts.value.filter(host => !zoneHostIds.value.includes(host.id)));

const allHostIds = computed(() => [...new Set([...selectedHosts.value.map(host => host.id), ...zoneHostIds.value])]);

function openZonePicker() {
  zonePickerProject.value = '';
  zonePickerIds.value = [];
  if (!gameProjects.value.length) loadZoneOptions();
  zonePickerVisible.value = true;
}

function confirmZonePicker() {
  const picked = zonePickerZones.value.filter(zone => zonePickerIds.value.includes(zone.id));
  const boundZones = picked.filter(zone => typeof zone.primaryHostId === 'number');
  if (!boundZones.length) {
    window.$message?.warning('所选区服均未绑定执行主机，请先在游戏运维的区服绑定中配置');
    return;
  }
  if (boundZones.length !== picked.length) {
    window.$message?.warning('部分区服未绑定执行主机，已忽略；可在区服绑定中补配后再选');
  }
  zoneSelection.value = boundZones;
  zonePickerVisible.value = false;
}

function removeZone(zoneId: string) {
  zoneSelection.value = zoneSelection.value.filter(zone => zone.id !== zoneId);
}

/** 桩记录：查询失败时的兜底渲染（仅展示用，提交只依赖 id） */
function stubHostsByIds(ids: number[]): Api.Cmdb.HostRecord[] {
  return ids.map(id => ({ id, hostname: `主机 #${id}`, internalIp: '' }) as unknown as Api.Cmdb.HostRecord);
}

/** 编辑回填时仅有 hostIds：按 id 拉取真实主机信息渲染 chips；查询失败或主机缺失时回退桩记录 */
async function fillSelectedHosts(ids: number[]) {
  if (!ids.length) {
    selectedHosts.value = [];
    return;
  }
  const { data, error } = await fetchGetHostList({ current: 1, size: ids.length, ids: ids.join(',') });
  if (!error && data && data.records.length === ids.length) {
    selectedHosts.value = data.records;
  } else {
    selectedHosts.value = stubHostsByIds(ids);
  }
}

/** ============ 高级设置（默认折叠） ============ */

const advancedOpen = ref<string[]>([]);

/** ============ 加载与回填 ============ */

function defaultPoolId() {
  return pools.value.find(item => item.isDefault)?.id ?? pools.value[0]?.id ?? null;
}

function ticketAlertMode(alert: Api.Jobs.TaskTicketRecord['failureAlert']): 'inherit' | 'off' | 'custom' {
  if (alert === null) return 'inherit';
  return alert.templateId ? 'custom' : 'off';
}

function ticketFailureAlert(): Api.Jobs.TaskTicketPayload['failureAlert'] {
  if (form.alertMode === 'inherit') return null;
  if (form.alertMode === 'off') return {};
  return { templateId: form.alertTemplateId!, receivers: form.alertReceivers.trim() };
}

async function restoreTicket(ticket: Api.Jobs.TaskTicketRecord) {
  form.groupIds = [...ticket.groupIds];
  form.tagIds = [...ticket.tagIds];
  form.name = ticket.name;
  form.remark = ticket.remark ?? '';
  form.alertMode = ticketAlertMode(ticket.failureAlert);
  form.alertTemplateId = ticket.failureAlert?.templateId ?? null;
  form.alertReceivers = ticket.failureAlert?.receivers ?? '';
  form.version = ticket.workflowVersionId;
  form.hostStrategy = ticket.hostStrategy ?? 'inherit';
  form.forks = ticket.forks;
  form.serialBatch = ticket.serialBatch;
  form.maxFailPercentage = ticket.maxFailPercentage;
  form.timeoutSeconds = ticket.timeoutSeconds;
  form.pool = ticket.workerPoolId ?? defaultPoolId();
  form.gateway = ticket.gatewayId;
  inputVars.value = { ...(ticket.inputVars ?? {}) };
  await fillSelectedHosts(ticket.hostIds ?? []);
}

async function loadOptions(ticket: Api.Jobs.TaskTicketRecord | null) {
  restoring = true;
  const [versionResult, poolResult, gatewayResult] = await Promise.all([
    fetchPublishedWorkflowVersions(),
    fetchGetWorkerPools(),
    fetchGetGatewayList({ current: 1, size: 100 })
  ]);
  await loadAlertTemplates('', ticket?.failureAlert?.templateId);
  if (!versionResult.error) {
    versions.value = versionResult.data.list;
  }
  if (!poolResult.error) {
    pools.value = poolResult.data.list.filter(
      item => item.isActive && (!item.executionKinds.length || item.executionKinds.includes('workflow'))
    );
  }
  if (!gatewayResult.error && gatewayResult.data) {
    gateways.value = gatewayResult.data.records;
  }

  if (ticket) {
    await restoreTicket(ticket);
  } else {
    form.version =
      versionOptions.value.find(version => props.initialZoneTargets || version.targetSelectorSchema?.kind !== 'zone')
        ?.id ?? null;
    form.pool = defaultPoolId();
    form.gateway = null;
    inputVars.value = {};
    selectedHosts.value = [];
  }
  advancedOpen.value = [];
  restoring = false;
}

/** ============ 提交 ============ */

const submitting = ref(false);

function validateRequiredParams() {
  const missing = missingRequiredFields(schemaFields.value, inputVars.value);
  if (missing.length) {
    window.$message?.warning(`请填写必填参数：${missing.map(field => field.label || field.name).join('、')}`);
    return false;
  }
  return true;
}

function validateZoneSelection() {
  if (
    zoneMode.value &&
    (zoneLoading.value ||
      zoneLoadFailed.value ||
      !projectCode.value ||
      !zoneIds.value.length ||
      selectedZones.value.length !== zoneIds.value.length ||
      Object.values(stepZoneIds.value).some(ids => !ids.length))
  ) {
    window.$message?.warning('请检查目标区服和各步骤的目标范围');
    return false;
  }
  return true;
}

function buildTargetPayload(): Pick<Api.Jobs.TaskTicketPayload, 'hostIds' | 'groupIds' | 'tagIds' | 'zoneTargets'> {
  if (zoneMode.value) {
    return {
      hostIds: [],
      groupIds: [],
      tagIds: [],
      zoneTargets: { projectCode: projectCode.value, zoneIds: zoneIds.value, stepZoneIds: stepZoneIds.value }
    };
  }
  return {
    hostIds: allHostIds.value,
    groupIds: form.groupIds,
    tagIds: form.tagIds,
    ...(props.editTicket?.zoneTargets ? { zoneTargets: null } : {})
  };
}

async function submit() {
  await formRef.value?.validate();
  if (!validateRequiredParams() || !validateZoneSelection()) return;
  if (form.alertMode === 'custom' && !form.alertTemplateId) {
    window.$message?.warning('请选择失败告警模板');
    return;
  }

  submitting.value = true;
  try {
    const payload: Api.Jobs.TaskTicketPayload = {
      name: form.name.trim(),
      remark: form.remark.trim(),
      failureAlert: ticketFailureAlert(),
      workflowVersionId: form.version!,
      ...buildTargetPayload(),
      workerPoolId: form.pool,
      gatewayId: form.gateway,
      inputVars: { ...inputVars.value },
      hostStrategy: form.hostStrategy === 'inherit' ? null : form.hostStrategy,
      serialBatch: form.serialBatch ?? null,
      maxFailPercentage: form.maxFailPercentage ?? null,
      forks: form.forks ?? null,
      timeoutSeconds: form.timeoutSeconds ?? null
    };
    const result = props.editTicket
      ? await fetchUpdateTaskTicket(props.editTicket.id, payload)
      : await fetchAddTaskTicket(payload);
    const { data, error } = result;
    if (!error && data) {
      window.$notification?.success(props.editTicket ? '任务已更新' : '任务已创建，可在列表中运行');
      emit('saved', data);
      handleClose();
    }
  } finally {
    submitting.value = false;
  }
}

function handleClose() {
  emit('update:visible', false);
}

/** 打开抽屉：重置表单、加载选项并按需回填 */
watch(
  () => props.visible,
  visible => {
    if (!visible) {
      zoneLoadSequence += 1;
      zoneLoading.value = false;
      return;
    }
    Object.assign(form, getInitForm());
    setZoneSelection(props.editTicket?.zoneTargets ?? props.initialZoneTargets);
    selectedHosts.value = [];
    versions.value = [];
    loadOptions(props.editTicket);
  }
);

watch([() => props.visible, selectedVersion], ([visible, version], [, previous]) => {
  if (!visible || !version) return;
  if (previous && version.id !== previous.id) stepZoneIds.value = {};
  if (version.targetSelectorSchema?.kind === 'zone') loadZoneOptions();
  else {
    zoneLoadSequence += 1;
    zoneLoading.value = false;
    activeStep.value = '';
  }
});
</script>

<template>
  <ElDrawer
    :model-value="visible"
    :title="editTicket ? '编辑任务单' : '新增任务单'"
    size="640px"
    :close-on-click-modal="false"
    @update:model-value="handleClose"
  >
    <div v-loading="submitting" class="flex flex-col gap-16px">
      <!-- 基本信息（卡片风格与编排页一致） -->
      <ElCard class="card-wrapper" shadow="never">
        <template #header>
          <span>基本信息</span>
        </template>
        <ElForm
          ref="formRef"
          class="responsive-form"
          :model="form"
          :rules="formRules"
          label-width="110px"
          label-suffix="："
          require-asterisk-position="left"
        >
          <ElFormItem label="任务名称" prop="name">
            <ElInput v-model="form.name" placeholder="请输入任务名称" maxlength="128" />
          </ElFormItem>
          <ElFormItem prop="version">
            <template #label>
              <FormLabelHelp
                label="流程版本"
                :help="['只能选择已发布版本；任务单固定引用该版本，模板发布新版本后不会自动切换。']"
              />
            </template>
            <ElSelect v-model="form.version" filterable class="w-full" placeholder="选择已发布的流程版本">
              <ElOption
                v-for="version in versionOptions"
                :key="version.id"
                :value="version.id"
                :label="`${version.workflowName} · v${version.version}`"
              />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="备注">
            <ElInput v-model="form.remark" type="textarea" :rows="2" placeholder="选填" maxlength="255" />
          </ElFormItem>
        </ElForm>
      </ElCard>

      <ElCard class="card-wrapper" shadow="never">
        <template #header><span>失败告警</span></template>
        <ElForm class="responsive-form" label-width="110px" label-suffix="：" require-asterisk-position="left">
          <ElFormItem label="告警规则">
            <ElRadioGroup v-model="form.alertMode">
              <ElRadio value="inherit">继承流程</ElRadio>
              <ElRadio value="off">不发送</ElRadio>
              <ElRadio value="custom">任务单指定</ElRadio>
            </ElRadioGroup>
          </ElFormItem>
          <ElFormItem v-if="form.alertMode === 'custom'" label="通知模板" required>
            <ElSelect
              v-model="form.alertTemplateId"
              filterable
              remote
              :remote-method="loadAlertTemplates"
              class="w-full"
              placeholder="搜索失败通知模板"
            >
              <ElOption
                v-for="item in alertTemplates"
                :key="item.id"
                :label="item.isActive ? item.name : `${item.name}（已停用）`"
                :value="item.id"
                :disabled="!item.isActive"
              />
            </ElSelect>
          </ElFormItem>
          <ElFormItem v-if="form.alertMode === 'custom'" label="接收人">
            <ElInput
              v-model="form.alertReceivers"
              maxlength="1024"
              placeholder="可选；逗号分隔，留空使用通知模板配置"
            />
          </ElFormItem>
          <div class="ml-110px text-12px text-gray-500">
            运行失败或超时后发送；通知结果单独记录，不会改变步骤执行结果。
          </div>
        </ElForm>
      </ElCard>

      <!-- 任务单参数 -->
      <ElCard v-if="schemaFields.length" class="card-wrapper" shadow="never">
        <template #header>
          <span>任务单参数 extra_vars</span>
        </template>
        <ElForm class="responsive-form" label-width="110px" label-suffix="：" require-asterisk-position="left">
          <ElFormItem
            v-for="field in schemaFields"
            :key="field.name"
            :label="field.label || field.name"
            :required="field.required"
          >
            <ElInput
              v-if="field.type === 'string' || field.type === 'host'"
              v-model="inputVars[field.name] as string"
              :placeholder="field.type === 'host' ? '主机名 / IP' : `请输入 ${field.label || field.name}`"
            />
            <ElInput
              v-else-if="field.type === 'text'"
              v-model="inputVars[field.name] as string"
              type="textarea"
              :rows="3"
            />
            <ElInput v-else-if="field.type === 'secret'" v-model="inputVars[field.name] as string" show-password />
            <ElInputNumber
              v-else-if="field.type === 'number' || field.type === 'integer'"
              v-model="inputVars[field.name] as number"
              class="w-full"
              :step="field.type === 'integer' ? 1 : 0.1"
            />
            <ElSwitch v-else-if="field.type === 'boolean'" v-model="inputVars[field.name] as boolean" />
            <ElSelect
              v-else-if="(field.type === 'select' || field.type === 'multiselect') && field.options?.length"
              v-model="inputVars[field.name] as string | number | Array<string | number>"
              class="w-full"
              :multiple="field.type === 'multiselect'"
              clearable
              placeholder="请选择"
            >
              <ElOption
                v-for="opt in field.options"
                :key="String(optValue(opt))"
                :label="optLabel(opt)"
                :value="optValue(opt)"
              />
            </ElSelect>
            <ElInput v-else v-model="inputVars[field.name] as string" placeholder="请输入" />
          </ElFormItem>
        </ElForm>
      </ElCard>

      <!-- 执行配置（目标主机 + 高级设置） -->
      <ElCard class="card-wrapper" shadow="never">
        <template #header>
          <span>执行配置</span>
        </template>
        <ElForm class="responsive-form" label-width="110px" label-suffix="：" require-asterisk-position="left">
          <template v-if="zoneMode">
            <ElFormItem label="所属游戏项目" required>
              <ElSelect v-model="projectCode" class="w-full" filterable @change="changeProject">
                <ElOption
                  v-for="project in gameProjects"
                  :key="project.code"
                  :label="project.name"
                  :value="project.code"
                />
              </ElSelect>
              <p v-if="initialZoneTargets && !versionOptions.length" class="text-12px text-gray-500">
                暂无已发布的区服流程，请在模板管理中发布区服流程后再创建任务单。
              </p>
            </ElFormItem>
            <ElFormItem label="目标区服" required>
              <div class="w-full">
                <ElSelect
                  :model-value="zoneIds"
                  class="w-full"
                  multiple
                  filterable
                  collapse-tags
                  collapse-tags-tooltip
                  :disabled="!projectCode || zoneLoadFailed"
                  :loading="zoneLoading"
                  @update:model-value="changeZoneIds"
                >
                  <ElOption
                    v-for="zone in availableZones"
                    :key="zone.id"
                    :label="`${zone.id} · ${zone.name}`"
                    :value="zone.id"
                  >
                    <span>{{ zone.id }} · {{ zone.name }}</span>
                    <span v-if="zone.primaryHost" class="ml-8px text-12px text-gray-500">{{ zone.primaryHost }}</span>
                  </ElOption>
                </ElSelect>
                <ElButton v-if="zoneLoadFailed" link @click="retryZoneOptions">区服或步骤加载失败，重新加载</ElButton>
              </div>
            </ElFormItem>
            <ElFormItem v-if="gameSteps.length" label="运行步骤">
              <ElSelect v-model="activeStep" class="w-full">
                <ElOption v-for="step in gameSteps" :key="step.id" :label="step.name || step.id" :value="step.id" />
              </ElSelect>
            </ElFormItem>
            <ElFormItem v-if="activeStep" label="本步骤目标">
              <div class="w-full">
                <ElRadioGroup
                  v-if="activeStepAllowsOverride"
                  :model-value="activeStepOverrides ? 'custom' : 'inherit'"
                  @update:model-value="setStepTargetMode"
                >
                  <ElRadio value="inherit">继承本次选服</ElRadio>
                  <ElRadio value="custom">指定本步骤区服</ElRadio>
                </ElRadioGroup>
                <ElSelect
                  v-if="activeStepOverrides && activeStepAllowsOverride"
                  :model-value="activeStepOverrides"
                  class="w-full"
                  multiple
                  filterable
                  @update:model-value="changeStepZones"
                >
                  <ElOption
                    v-for="zone in selectedZones"
                    :key="zone.id"
                    :label="`${zone.id} · ${zone.name}`"
                    :value="zone.id"
                  />
                </ElSelect>
                <p class="text-12px text-gray-500">本步骤目标：{{ effectiveStepZoneIds.join('、') || '尚未选择' }}</p>
              </div>
            </ElFormItem>
          </template>
          <ElFormItem v-if="!zoneMode" label="目标主机">
            <div class="w-full">
              <div class="flex items-center gap-8px">
                <ElButton type="primary" plain @click="hostModalVisible = true">选择主机</ElButton>
                <ElButton plain @click="openZonePicker">选择区服</ElButton>
                <ElTag v-if="selectedHosts.length" size="small" type="success">
                  已选 {{ selectedHosts.length }} 台
                </ElTag>
                <ElTag v-if="zoneSelection.length" size="small" type="warning">
                  来自区服 {{ zoneSelection.length }} 个
                </ElTag>
                <ElButton v-if="selectedHosts.length || zoneSelection.length" link size="small" @click="clearHosts">
                  清空
                </ElButton>
              </div>
              <div
                v-if="manualHosts.length || zoneSelection.length"
                class="mt-8px max-h-120px flex flex-wrap gap-4px overflow-auto"
              >
                <ElTag v-for="host in manualHosts" :key="host.id" size="small" closable @close="removeHost(host.id)">
                  {{ host.internalIp ? `${host.hostname} · ${host.internalIp}` : host.hostname }}
                </ElTag>
                <ElTag
                  v-for="zone in zoneSelection"
                  :key="`zone-${zone.id}`"
                  size="small"
                  closable
                  type="warning"
                  @close="removeZone(zone.id)"
                >
                  {{ zone.id }} · {{ zone.name }} → {{ zone.primaryHost }}
                </ElTag>
              </div>
              <div v-else class="mt-4px text-12px text-gray-500">
                仅含 API / Jenkins / 通知步骤的流程可不选主机；也可按区服选择，自动带入其绑定的主机
              </div>
            </div>
          </ElFormItem>
          <TargetSelectorFields v-if="!zoneMode" v-model:group-ids="form.groupIds" v-model:tag-ids="form.tagIds" />
        </ElForm>

        <ElDialog v-model="zonePickerVisible" title="选择区服" width="560px">
          <ElForm class="responsive-form" label-width="110px" label-suffix="：" require-asterisk-position="left">
            <ElFormItem label="所属游戏项目" required>
              <ElSelect v-model="zonePickerProject" class="w-full" filterable>
                <ElOption
                  v-for="project in gameProjects"
                  :key="project.code"
                  :label="project.name"
                  :value="project.code"
                />
              </ElSelect>
            </ElFormItem>
            <ElFormItem label="目标区服">
              <div v-loading="zoneLoading" class="w-full">
                <ElCheckboxGroup v-model="zonePickerIds" class="zone-picker-list">
                  <ElCheckbox
                    v-for="zone in zonePickerZones"
                    :key="zone.id"
                    :value="zone.id"
                    :disabled="zone.primaryHostId === null"
                  >
                    {{ zone.id }} · {{ zone.name }}（{{ zone.primaryHost || '未绑定主机' }}）
                  </ElCheckbox>
                  <ElEmpty
                    v-if="zonePickerProject && !zonePickerZones.length"
                    description="该项目暂无区服，请先在游戏运维中同步"
                    :image-size="60"
                  />
                </ElCheckboxGroup>
                <p v-if="!zonePickerProject" class="mt-4px text-12px text-gray-500">请先选择游戏项目</p>
                <p v-else class="mt-4px text-12px text-gray-500">
                  勾选的区服按其主绑定的游戏逻辑主机带入目标主机，多区服共用主机时自动去重
                </p>
              </div>
            </ElFormItem>
          </ElForm>
          <template #footer>
            <ElButton @click="zonePickerVisible = false">取消</ElButton>
            <ElButton type="primary" :disabled="!zonePickerIds.length" @click="confirmZonePicker">确定</ElButton>
          </template>
        </ElDialog>

        <ElCollapse v-model="advancedOpen" class="advanced-collapse mt-12px">
          <ElCollapseItem name="advanced" title="高级设置">
            <ElForm class="responsive-form" label-width="180px" label-suffix="：" require-asterisk-position="left">
              <ElFormItem>
                <template #label>
                  <FormLabelHelp
                    label="执行节点池"
                    :help="['运行被投递到该池对应队列执行；池可限制并发数量与支持的执行类型。']"
                  />
                </template>
                <ElSelect v-model="form.pool" class="w-full" placeholder="选择执行池">
                  <ElOption v-for="pool in pools" :key="pool.id" :value="pool.id" :label="pool.name" />
                </ElSelect>
              </ElFormItem>
              <ElFormItem>
                <template #label>
                  <FormLabelHelp
                    label="连接网关"
                    :help="['指定后所有 SSH 主机统一经该网关代理；仅影响命令 / 脚本 / Playbook / 模块步骤。']"
                  />
                </template>
                <ElSelect v-model="form.gateway" class="w-full" clearable placeholder="不指定则全部直连">
                  <ElOption
                    v-for="gateway in gateways"
                    :key="gateway.id"
                    :value="gateway.id"
                    :label="`${gateway.name}（${gateway.address}）`"
                  />
                </ElSelect>
              </ElFormItem>
              <ExecutionSettingsFields
                v-model:host-strategy="form.hostStrategy"
                v-model:forks="form.forks"
                v-model:serial-batch="form.serialBatch"
                v-model:max-fail-percentage="form.maxFailPercentage"
                v-model:timeout-seconds="form.timeoutSeconds"
              />
            </ElForm>
          </ElCollapseItem>
        </ElCollapse>
      </ElCard>
    </div>

    <template #footer>
      <ElButton @click="handleClose">取消</ElButton>
      <ElButton type="primary" :loading="submitting" @click="submit">
        {{ editTicket ? '保存' : '创建任务单' }}
      </ElButton>
    </template>

    <HostSelectModal v-model:visible="hostModalVisible" :selected-hosts="selectedHosts" @confirm="onHostsConfirm" />
  </ElDrawer>
</template>

<style scoped>
.zone-picker-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 220px;
  padding: 8px 12px;
  overflow-y: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 4px;
}
</style>
