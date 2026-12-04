<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import GameOpsDemoNotice from '../components/demo-notice.vue';
import GameProjectSelect from '../components/project-select.vue';
import GameZoneSource from '../components/zone-source.vue';
import {
  findCapability,
  futureWindowText,
  gameStatusText,
  modeText,
  notifyTemplateLabel,
  nowText
} from '../shared/shared';
import { useGameOpsStore } from '../shared/store';

defineOptions({ name: 'GameOpsMerge' });

interface MergeCheckResult {
  allowed: boolean;
  migration: string;
  conflicts: string;
  checkedAt: string;
}

const { zones, activeProject, activeProjectCode } = useGameOpsStore();

const mainZoneId = ref('');
const slaveZoneId = ref('');
const executeWindow = ref(futureWindowText(1, 3));
const downtimeMinutes = ref(30);
const notifyTemplate = ref('merge-done');
const checking = ref(false);
const checkResult = ref<MergeCheckResult | null>(null);

let checkTimer: ReturnType<typeof setTimeout> | undefined;

const mergeCapability = computed(() => findCapability(activeProject.value, 'merge'));

const projectZones = computed(() =>
  zones.value.filter(
    zone => zone.projectCode === activeProject.value.code && zone.source === 'api' && zone.gameStatus !== 'merged'
  )
);

const mainZone = computed(() => projectZones.value.find(zone => zone.id === mainZoneId.value) ?? null);

const slaveZone = computed(() => projectZones.value.find(zone => zone.id === slaveZoneId.value) ?? null);

const slaveZoneOptions = computed(() => projectZones.value.filter(zone => zone.id !== mainZoneId.value));

const canCheck = computed(
  () => Boolean(mainZone.value) && Boolean(slaveZone.value) && mainZoneId.value !== slaveZoneId.value
);

function resetCheck() {
  if (checkTimer) {
    clearTimeout(checkTimer);
    checkTimer = undefined;
  }
  checking.value = false;
  checkResult.value = null;
}

function handleCheck() {
  if (checking.value) return;
  if (!canCheck.value) {
    window.$message?.warning('请先选择能力已配置的项目，并选择不同的主服与从服');
    return;
  }

  checking.value = true;
  checkResult.value = null;
  checkTimer = setTimeout(() => {
    checking.value = false;
    checkResult.value = {
      allowed: true,
      migration: '通过，预计 12 分钟',
      conflicts: '无冲突',
      checkedAt: nowText()
    };
    window.$message?.success('游戏后台校验完成');
  }, 500);
}

function resetForm() {
  mainZoneId.value = '';
  slaveZoneId.value = '';
  executeWindow.value = futureWindowText(1, 3);
  downtimeMinutes.value = 30;
  notifyTemplate.value = 'merge-done';
  resetCheck();
}

function mergeCapabilityModeLabel(): string {
  const mode = mergeCapability.value?.mode;
  return mode && mode !== 'none' ? modeText[mode] : '未配置';
}

watch(activeProjectCode, resetForm);

watch([mainZoneId, slaveZoneId, executeWindow, downtimeMinutes, notifyTemplate], resetCheck);

onBeforeUnmount(() => {
  if (checkTimer) clearTimeout(checkTimer);
});
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <GameOpsDemoNotice />
    <ElAlert type="error" :closable="false" show-icon>
      <template #title>
        <span>
          合服属于高风险操作：必须由游戏后台完成资格校验，平台仅触发和记录，不直接修改游戏数据库；合服过程中不要重复提交，失败或超时后先核实真实状态。
        </span>
      </template>
    </ElAlert>
    <ElAlert type="info" :closable="false" show-icon>
      <template #title>
        <span>平台侧合服执行通道已随执行记录模块下线，本页面仅保留合服配置维护与游戏后台资格校验。</span>
      </template>
    </ElAlert>

    <ElRow :gutter="16" class="gap-y-16px">
      <ElCol :lg="14" :xs="24">
        <ElCard class="h-full card-wrapper">
          <template #header>
            <div class="flex flex-wrap items-center justify-between gap-8px">
              <div class="flex items-baseline gap-8px">
                <p>合服配置</p>
                <span class="text-13px text-gray-500">执行方式：{{ mergeCapabilityModeLabel() }}</span>
              </div>
              <div class="flex flex-wrap items-center gap-12px">
                <GameZoneSource />
                <GameProjectSelect />
              </div>
            </div>
          </template>

          <ElForm label-width="100px" label-suffix="：" require-asterisk-position="left" class="responsive-form">
            <ElRow :gutter="16">
              <ElCol :md="12" :xs="24">
                <ElFormItem label="主服" required>
                  <ElSelect v-model="mainZoneId" filterable placeholder="选择主服" class="w-full">
                    <ElOption
                      v-for="zone in projectZones"
                      :key="zone.id"
                      :label="`${zone.id} · ${zone.name}（${gameStatusText[zone.gameStatus]}）`"
                      :value="zone.id"
                    />
                  </ElSelect>
                </ElFormItem>
              </ElCol>
              <ElCol :md="12" :xs="24">
                <ElFormItem label="从服" required>
                  <ElSelect v-model="slaveZoneId" filterable placeholder="选择从服" class="w-full">
                    <ElOption
                      v-for="zone in slaveZoneOptions"
                      :key="zone.id"
                      :label="`${zone.id} · ${zone.name}（${gameStatusText[zone.gameStatus]}）`"
                      :value="zone.id"
                    />
                  </ElSelect>
                </ElFormItem>
              </ElCol>
              <ElCol :md="12" :xs="24">
                <ElFormItem label="执行窗口">
                  <ElDatePicker
                    v-model="executeWindow"
                    type="datetime"
                    value-format="YYYY-MM-DD HH:mm:ss"
                    class="w-full"
                  />
                </ElFormItem>
              </ElCol>
              <ElCol :md="12" :xs="24">
                <ElFormItem label="预计停机">
                  <ElInputNumber v-model="downtimeMinutes" :min="5" :max="240" :step="5" />
                  <span class="ml-8px text-13px text-[var(--el-text-color-secondary)]">分钟</span>
                </ElFormItem>
              </ElCol>
              <ElCol :md="12" :xs="24">
                <ElFormItem label="通知模板">
                  <ElSelect v-model="notifyTemplate" class="w-full">
                    <ElOption label="合服完成通知" value="merge-done" />
                    <ElOption label="不通知" value="none" />
                  </ElSelect>
                </ElFormItem>
              </ElCol>
            </ElRow>
          </ElForm>

          <div class="mt-8px">
            <div class="mb-8px flex flex-wrap items-center justify-between gap-8px">
              <p class="text-14px font-medium">游戏后台校验结果</p>
              <ElButton :loading="checking" @click="handleCheck">执行校验</ElButton>
            </div>
            <ElDescriptions v-if="checkResult" :column="2" border size="small" :label-width="120">
              <ElDescriptionsItem label="是否允许合服">
                <ElTag :type="checkResult.allowed ? 'success' : 'danger'" effect="plain">
                  {{ checkResult.allowed ? '允许' : '不允许' }}
                </ElTag>
              </ElDescriptionsItem>
              <ElDescriptionsItem label="数据迁移预检">{{ checkResult.migration }}</ElDescriptionsItem>
              <ElDescriptionsItem label="冲突检查">{{ checkResult.conflicts }}</ElDescriptionsItem>
              <ElDescriptionsItem label="校验时间">{{ checkResult.checkedAt }}</ElDescriptionsItem>
            </ElDescriptions>
            <div
              v-else
              class="border border-[var(--el-border-color)] rounded-6px border-dashed px-16px py-24px text-center text-13px text-[var(--el-text-color-secondary)]"
            >
              尚未校验。合服资格、数据迁移和冲突检查均由游戏后台返回。
            </div>
          </div>
        </ElCard>
      </ElCol>

      <ElCol :lg="10" :xs="24">
        <ElCard class="h-full card-wrapper">
          <template #header>
            <p>高风险确认</p>
          </template>

          <div>
            <p class="mb-8px text-14px font-medium">影响范围</p>
            <ElTimeline>
              <ElTimelineItem type="warning">
                <p class="text-13px font-medium">
                  主服：{{ mainZone ? `${mainZone.id} · ${mainZone.name}` : '未选择' }}
                </p>
                <p class="mt-2px text-12px text-[var(--el-text-color-secondary)]">保留区服，接收从服数据</p>
              </ElTimelineItem>
              <ElTimelineItem type="warning">
                <p class="text-13px font-medium">
                  从服：{{ slaveZone ? `${slaveZone.id} · ${slaveZone.name}` : '未选择' }}
                </p>
                <p class="mt-2px text-12px text-[var(--el-text-color-secondary)]">合服后由游戏后台标记为已合服</p>
              </ElTimelineItem>
              <ElTimelineItem>
                <p class="text-13px font-medium">玩家影响</p>
                <p class="mt-2px text-12px text-[var(--el-text-color-secondary)]">
                  窗口 {{ executeWindow }}，预计停机 {{ downtimeMinutes }} 分钟，由游戏后台处理
                </p>
                <p class="mt-2px text-12px text-[var(--el-text-color-secondary)]">
                  通知：{{ notifyTemplateLabel(notifyTemplate) }}
                </p>
              </ElTimelineItem>
            </ElTimeline>
          </div>
        </ElCard>
      </ElCol>
    </ElRow>
  </div>
</template>
