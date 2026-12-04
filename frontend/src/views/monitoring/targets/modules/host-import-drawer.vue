<script setup lang="ts">
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue';
import type { ConsulConnection, HostImportInput, HostImportPreview } from '@/service/api/monitoring';
import { commitHostImport, previewHostImport } from '@/service/api/monitoring';
import { $t } from '@/locales';

defineOptions({ name: 'MonitoringHostImportDrawer' });

interface Props {
  visible: boolean;
  connections: ConsulConnection[];
}
const props = defineProps<Props>();
const emit = defineEmits<{
  'update:visible': [value: boolean];
  completed: [];
}>();

const open = computed({
  get: () => props.visible,
  set: value => emit('update:visible', value)
});
const step = ref(0);
const connectionId = ref<number>();
const selectedHosts = shallowRef<Api.Cmdb.HostRecord[]>([]);
const hostsVisible = ref(false);
const addressSource = ref<'internal' | 'external'>('internal');
const port = ref(9100);
const interval = ref(0);
const followAddress = ref(false);
const preview = shallowRef<HostImportPreview>();
const confirmedInput = shallowRef<HostImportInput>();
const loading = ref(false);
const saving = ref(false);
const page = ref(1);
const previewRows = computed(() => preview.value?.rows.slice((page.value - 1) * 20, page.value * 20) || []);
let sequence = 0;

function reset() {
  sequence += 1;
  step.value = 0;
  selectedHosts.value = [];
  connectionId.value = undefined;
  addressSource.value = 'internal';
  port.value = 9100;
  interval.value = 0;
  followAddress.value = false;
  preview.value = undefined;
  confirmedInput.value = undefined;
  page.value = 1;
  loading.value = false;
}
function chooseHosts() {
  hostsVisible.value = true;
}
function confirmHosts(hosts: Api.Cmdb.HostRecord[]) {
  selectedHosts.value = hosts;
  hostsVisible.value = false;
}
function buildInput(): HostImportInput | undefined {
  if (!connectionId.value) return undefined;
  return {
    connection: connectionId.value,
    host_ids: selectedHosts.value.map(host => host.id),
    address_source: addressSource.value,
    port: port.value,
    sync_interval_minutes: interval.value,
    follow_host_address: followAddress.value
  };
}
function validNumericConfig() {
  return (
    Number.isInteger(port.value) &&
    port.value >= 1 &&
    port.value <= 65535 &&
    Number.isInteger(interval.value) &&
    interval.value >= 0 &&
    interval.value <= 10080
  );
}
async function readPreview() {
  if (!validNumericConfig()) {
    window.$message?.warning($t('page.monitoring.targets.import.invalidNumeric'));
    return;
  }
  if (!connectionId.value || !selectedHosts.value.length) {
    window.$message?.warning($t('page.monitoring.targets.import.selectConnectionAndHosts'));
    return;
  }
  if (selectedHosts.value.length > 200) {
    window.$message?.warning($t('page.monitoring.targets.import.tooManyHosts'));
    return;
  }
  sequence += 1;
  const requestId = sequence;
  const input = buildInput();
  if (!input) return;
  loading.value = true;
  try {
    const { data, error } = await previewHostImport(input);
    if (requestId !== sequence || !props.visible) return;
    if (JSON.stringify(input) !== JSON.stringify(buildInput())) {
      window.$message?.warning($t('page.monitoring.targets.import.configChanged'));
      return;
    }
    if (!error && data) {
      preview.value = data;
      confirmedInput.value = input;
      step.value = 1;
      page.value = 1;
    }
  } finally {
    if (requestId === sequence) loading.value = false;
  }
}
function back() {
  step.value = 0;
  preview.value = undefined;
  confirmedInput.value = undefined;
}
async function confirm() {
  if (saving.value || !confirmedInput.value || !preview.value?.create_count) return;
  saving.value = true;
  try {
    const { data, error } = await commitHostImport({
      ...confirmedInput.value,
      preview_token: preview.value.preview_token
    });
    if (error) {
      preview.value = undefined;
      confirmedInput.value = undefined;
      step.value = 0;
      return;
    }
    if (data) {
      if (data.delivery_failed)
        window.$message?.warning($t('page.monitoring.targets.import.createdPartialFailed', { created: data.created }));
      else
        window.$notification?.success(
          $t('page.monitoring.targets.import.createdSuccess', { created: data.created, skipped: data.skipped })
        );
      emit('completed');
      emit('update:visible', false);
    }
  } finally {
    saving.value = false;
  }
}
const actionTextMap: Record<string, string> = {
  create: $t('page.monitoring.targets.import.actions.create'),
  exists: $t('page.monitoring.targets.import.actions.exists'),
  duplicate: $t('page.monitoring.targets.import.actions.duplicate'),
  invalid: $t('page.monitoring.targets.import.actions.invalid')
};

function actionLabel(value: string) {
  return actionTextMap[value] || value;
}
function close() {
  if (!saving.value) emit('update:visible', false);
}

watch(
  () => props.visible,
  value => {
    if (value) reset();
    else {
      sequence += 1;
      hostsVisible.value = false;
    }
  }
);
onUnmounted(() => {
  sequence += 1;
});
</script>

<template>
  <ElDrawer
    v-model="open"
    :title="$t('page.monitoring.targets.import.title')"
    size="820px"
    :close-on-click-modal="false"
    :close-on-press-escape="!saving"
    :show-close="!saving"
  >
    <div class="flex-col gap-20px">
      <ElSteps :active="step" finish-status="success" simple>
        <ElStep :title="$t('page.monitoring.targets.import.stepSelect')" />
        <ElStep :title="$t('page.monitoring.targets.import.stepPreview')" />
      </ElSteps>
      <ElForm
        v-if="step === 0"
        :disabled="loading"
        label-width="132px"
        label-suffix="："
        require-asterisk-position="left"
      >
        <ElFormItem required>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.import.connection')"
              :help="[$t('page.monitoring.targets.import.connectionHelp')]"
            />
          </template>
          <ElSelect
            v-model="connectionId"
            class="w-full"
            :placeholder="$t('page.monitoring.targets.import.connectionPlaceholder')"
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
        <ElFormItem required>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.import.host')"
              :help="[$t('page.monitoring.targets.import.hostHelp')]"
            />
          </template>
          <div class="flex items-center gap-12px">
            <ElButton @click="chooseHosts">{{ $t('page.monitoring.targets.import.selectHosts') }}</ElButton>
            <span>{{ $t('page.monitoring.targets.import.selectedCount', { count: selectedHosts.length }) }}</span>
          </div>
        </ElFormItem>
        <ElFormItem>
          <template #label>
            <FormLabelHelp
              :label="$t('page.monitoring.targets.import.address')"
              :help="[$t('page.monitoring.targets.import.addressHelp')]"
            />
          </template>
          <ElRadioGroup v-model="addressSource">
            <ElRadio value="internal">{{ $t('page.monitoring.targets.import.internalIp') }}</ElRadio>
            <ElRadio value="external">{{ $t('page.monitoring.targets.import.externalIp') }}</ElRadio>
          </ElRadioGroup>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.targets.import.port')">
          <div>
            <ElInputNumber v-model="port" :min="1" :max="65535" controls-position="right" />
            <p class="mt-6px text-12px text-[var(--el-text-color-secondary)]">
              {{ $t('page.monitoring.targets.import.portHint') }}
            </p>
          </div>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.targets.import.interval')">
          <div>
            <ElInputNumber v-model="interval" :min="0" :max="10080" controls-position="right" />
            <span class="ml-8px">{{ $t('page.monitoring.targets.import.intervalUnit') }}</span>
            <p class="mt-6px text-12px text-[var(--el-text-color-secondary)]">
              {{ $t('page.monitoring.targets.import.intervalHint') }}
            </p>
          </div>
        </ElFormItem>
        <ElFormItem :label="$t('page.monitoring.targets.import.followHostAddress')">
          <div>
            <ElRadioGroup v-model="followAddress">
              <ElRadio :value="false">{{ $t('page.monitoring.targets.import.keepAddress') }}</ElRadio>
              <ElRadio :value="true">{{ $t('page.monitoring.targets.import.followSelectedIp') }}</ElRadio>
            </ElRadioGroup>
            <p class="mt-6px text-12px text-[var(--el-text-color-secondary)]">
              {{ $t('page.monitoring.targets.import.followHostAddressHint') }}
            </p>
          </div>
        </ElFormItem>
      </ElForm>
      <template v-else>
        <p class="text-12px text-[var(--el-text-color-secondary)]">
          {{
            $t('page.monitoring.targets.import.previewSummary', {
              create: preview?.create_count || 0,
              skip: preview?.skip_count || 0
            })
          }}
        </p>
        <ElTable :data="previewRows" border>
          <ElTableColumn
            prop="name"
            :label="$t('page.monitoring.targets.import.host')"
            min-width="150"
            align="center"
            show-overflow-tooltip
          />
          <ElTableColumn
            prop="address"
            :label="$t('page.monitoring.targets.import.address')"
            min-width="140"
            align="center"
          />
          <ElTableColumn :label="$t('page.monitoring.targets.import.action')" width="100" align="center">
            <template #default="{ row }">{{ actionLabel(row.action) }}</template>
          </ElTableColumn>
          <ElTableColumn
            prop="reason"
            :label="$t('page.monitoring.targets.import.reason')"
            min-width="230"
            align="center"
            show-overflow-tooltip
          />
        </ElTable>
        <ElPagination
          v-model:current-page="page"
          class="justify-end"
          :total="preview?.rows.length || 0"
          :page-size="20"
          layout="total, prev, pager, next"
        />
      </template>
    </div>
    <template #footer>
      <ElButton :disabled="saving" @click="close">{{ $t('common.cancel') }}</ElButton>
      <ElButton v-if="step === 1" :disabled="saving" @click="back">
        {{ $t('page.monitoring.targets.import.previous') }}
      </ElButton>
      <ElButton v-if="step === 0" type="primary" :loading="loading" @click="readPreview">
        {{ $t('page.monitoring.targets.import.readAndPreview') }}
      </ElButton>
      <ElButton v-else type="primary" :loading="saving" :disabled="!preview?.create_count" @click="confirm">
        {{ $t('page.monitoring.targets.import.confirmImport', { count: preview?.create_count || 0 }) }}
      </ElButton>
    </template>
    <HostSelectModal v-model:visible="hostsVisible" :selected-hosts="selectedHosts" @confirm="confirmHosts" />
  </ElDrawer>
</template>
