<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue';
import { ElMessageBox } from 'element-plus';
import { confirmStateRestore, fetchStateVersions, previewStateRestore } from '@/service/api/provisioning';
import type { ResourceApplication, StateVersion } from '@/service/api/provisioning';
import { useAuth } from '@/hooks/business/auth';
import { formatLocalDateTime } from '@/utils/common';
import { $t } from '@/locales';

defineOptions({ name: 'ProvisioningStateProtection' });
const props = defineProps<{ record: ResourceApplication }>();
const emit = defineEmits<{ updated: [] }>();
const { hasAuth } = useAuth();
const expanded = ref<string[]>([]);
const versions = shallowRef<StateVersion[]>([]);
const loading = ref(false);
const busy = ref(false);
const sequence = ref(0);
const labels: Record<string, string> = {
  protected: $t('page.task.provisioning.stateProtection.status.protected'),
  degraded: $t('page.task.provisioning.stateProtection.status.degraded'),
  pending: $t('page.task.provisioning.stateProtection.status.pending'),
  unverified: $t('page.task.provisioning.stateProtection.status.unverified'),
  not_applicable: $t('page.task.provisioning.stateProtection.status.not_applicable')
};
const summary = computed(
  () => labels[props.record.stateProtection.status] ?? $t('page.task.provisioning.stateProtection.status.unverified')
);
const canRestore = computed(
  () =>
    hasAuth('provisioning.request:restore') &&
    props.record.allowed_actions.includes('restore-preview') &&
    props.record.allowed_actions.includes('restore-confirm') &&
    !['queued', 'running', 'needs_reconciliation'].includes(props.record.execution_status)
);
const canRead = computed(() => props.record.allowed_actions.includes('state-versions'));

function statusLabel(status: string) {
  return labels[status] ?? status;
}

async function load() {
  const id = props.record.id;
  const current = sequence.value + 1;
  sequence.value = current;
  loading.value = true;
  try {
    const { data, error } = await fetchStateVersions(id);
    if (sequence.value === current && !error) versions.value = data ?? [];
  } finally {
    if (sequence.value === current) loading.value = false;
  }
}

async function restore(version: StateVersion) {
  if (busy.value) return;
  const id = props.record.id;
  busy.value = true;
  try {
    const { data, error } = await previewStateRestore(id, version.id);
    if (error || !data || props.record.id !== id) return;
    try {
      await ElMessageBox.confirm(
        $t('page.task.provisioning.stateProtection.restoreConfirm', {
          version: version.version,
          serial: data.serial,
          instances:
            data.instanceIds.join($t('page.task.provisioning.listSeparator')) ||
            $t('page.task.provisioning.stateProtection.noInstanceIds'),
          notice: data.notice,
          expiresAt: formatLocalDateTime(data.expiresAt)
        }),
        $t('page.task.provisioning.stateProtection.restoreConfirmTitle'),
        {
          type: 'warning',
          confirmButtonText: $t('page.task.provisioning.stateProtection.restoreConfirmAction'),
          cancelButtonText: $t('common.cancel')
        }
      );
    } catch {
      return;
    }
    if (props.record.id !== id) return;
    const result = await confirmStateRestore(id, data);
    if (!result.error) {
      await load();
      emit('updated');
    }
  } finally {
    busy.value = false;
  }
}

watch(
  () => props.record.id,
  () => {
    sequence.value += 1;
    expanded.value = [];
    versions.value = [];
  }
);
watch(expanded, value => {
  if (value.length && canRead.value) load();
});
</script>

<template>
  <div class="flex-col gap-12px">
    <div class="flex flex-wrap items-center gap-12px">
      <span>{{ $t('page.task.provisioning.stateProtection.title') }}</span>
      <ElTag :type="record.stateProtection.status === 'protected' ? 'success' : 'info'" size="small">
        {{ summary }}
      </ElTag>
      <span v-if="record.stateProtection.verifiedAt" class="text-color-secondary">
        {{ $t('page.task.provisioning.stateProtection.verifiedAt') }}
        {{ formatLocalDateTime(record.stateProtection.verifiedAt) }}
      </span>
    </div>
    <ElAlert
      v-if="
        record.stateProtection.message &&
        (record.stateProtection.status === 'degraded' ||
          (record.execution_status === 'success' && record.stateProtection.status === 'unverified'))
      "
      :title="record.stateProtection.message"
      type="warning"
      :closable="false"
      show-icon
    />
    <ElCollapse v-if="canRead" v-model="expanded">
      <ElCollapseItem :title="$t('page.task.provisioning.stateProtection.collapseTitle')" name="versions">
        <div class="flex-col gap-12px">
          <span class="text-color-secondary">{{ $t('page.task.provisioning.stateProtection.restoreNote') }}</span>
          <ElTable
            v-loading="loading"
            :data="versions"
            border
            :empty-text="$t('page.task.provisioning.stateProtection.empty')"
          >
            <ElTableColumn
              prop="version"
              :label="$t('page.task.provisioning.stateProtection.version')"
              width="80"
              align="center"
            />
            <ElTableColumn
              :label="$t('page.task.provisioning.stateProtection.protectionStatus')"
              width="110"
              align="center"
            >
              <template #default="{ row }">{{ statusLabel(row.status) }}</template>
            </ElTableColumn>
            <ElTableColumn
              :label="$t('page.task.provisioning.stateProtection.createdAt')"
              min-width="180"
              align="center"
            >
              <template #default="{ row }">{{ formatLocalDateTime(row.createdAt) }}</template>
            </ElTableColumn>
            <ElTableColumn
              prop="message"
              :label="$t('page.task.provisioning.stateProtection.message')"
              min-width="160"
              show-overflow-tooltip
            />
            <ElTableColumn v-if="canRestore" :label="$t('common.operate')" width="110" align="center">
              <template #default="{ row }">
                <ElButton
                  link
                  type="primary"
                  :disabled="!['protected', 'degraded'].includes(row.status)"
                  :loading="busy"
                  @click="restore(row)"
                >
                  {{ $t('page.task.provisioning.stateProtection.verifyAndRestore') }}
                </ElButton>
              </template>
            </ElTableColumn>
          </ElTable>
        </div>
      </ElCollapseItem>
    </ElCollapse>
  </div>
</template>
