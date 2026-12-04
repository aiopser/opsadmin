<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue';
import { useIntervalFn } from '@vueuse/core';
import { ElMessageBox } from 'element-plus';
import { fetchResourceApplication, fetchResourceEvents, resourceAction } from '@/service/api/provisioning';
import type { ResourceApplication, ResourceEvent } from '@/service/api/provisioning';
import { useAuth } from '@/hooks/business/auth';
import { $t } from '@/locales';
import { statusLabel } from './shared';
import StateProtection from './state-protection.vue';
import ManualResolution from './manual-resolution.vue';

defineOptions({ name: 'ResourceApplicationDetail' });
const props = defineProps<{ requestId?: number }>();
const emit = defineEmits<{ updated: [] }>();
const visible = defineModel<boolean>({ default: false });
const { hasAuth } = useAuth();
const record = shallowRef<ResourceApplication>();
const loading = ref(false);
const busy = ref(false);
const events = shallowRef<ResourceEvent[]>([]);
const executionKey = ref('');
const loadSequence = ref(0);
const plan = computed(() =>
  record.value?.plans.reduce<ResourceApplication['plans'][number] | undefined>(
    (latest, item) => (!latest || item.id > latest.id ? item : latest),
    undefined
  )
);
const canAct = (action: string) =>
  Boolean(record.value?.allowed_actions.includes(action)) && hasAuth(`provisioning.request:${action}`);
const running = computed(
  () =>
    ['queued', 'running'].includes(plan.value?.status ?? '') ||
    ['queued', 'running'].includes(record.value?.execution_status ?? '') ||
    record.value?.inventory_status === 'pending'
);

async function load() {
  if (!props.requestId || loading.value) return;
  const id = props.requestId;
  const sequence = loadSequence.value + 1;
  loadSequence.value = sequence;
  loading.value = true;
  try {
    const { data, error } = await fetchResourceApplication(id);
    if (sequence !== loadSequence.value) return;
    if (!error && data) record.value = data;
    const history = await fetchResourceEvents(id);
    if (sequence !== loadSequence.value) return;
    if (!history.error) events.value = history.data ?? [];
  } finally {
    if (sequence === loadSequence.value) loading.value = false;
  }
}

async function act(action: 'plan' | 'confirm' | 'approve' | 'reject' | 'execute' | 'reconcile') {
  if (!record.value || busy.value) return;
  if (action === 'execute') {
    try {
      await ElMessageBox.confirm(
        $t('page.task.provisioning.detail.executeConfirm', {
          source: record.value.source_name,
          region: record.value.region,
          count: record.value.parameters.count
        }),
        $t('page.task.provisioning.detail.executeConfirmTitle'),
        {
          type: 'warning',
          confirmButtonText: $t('page.task.provisioning.detail.executeConfirmAction'),
          cancelButtonText: $t('common.cancel')
        }
      );
    } catch {
      return;
    }
  }
  busy.value = true;
  try {
    const { error } = await resourceAction(record.value.id, action, { plan: plan.value, key: executionKey.value });
    if (!error) {
      await load();
      emit('updated');
    }
  } finally {
    busy.value = false;
  }
}

async function resolutionUpdated() {
  loadSequence.value += 1;
  loading.value = false;
  await load();
  emit('updated');
}

useIntervalFn(() => {
  if (visible.value && running.value) load();
}, 4000);

watch([visible, () => props.requestId], ([value]) => {
  if (value) {
    loadSequence.value += 1;
    loading.value = false;
    record.value = undefined;
    events.value = [];
    executionKey.value = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
    load();
  }
});
</script>

<template>
  <ElDrawer v-model="visible" :title="$t('page.task.provisioning.detail.title')" size="900px">
    <ElSkeleton v-if="!record" :loading="loading" animated :rows="8" />
    <div v-else class="flex-col gap-24px">
      <div class="flex items-center justify-between gap-16px">
        <span>{{ record.name }} · #{{ record.id }}</span>
        <ElButton :loading="loading" @click="load">{{ $t('common.refresh') }}</ElButton>
      </div>
      <ElDescriptions :column="2" border>
        <ElDescriptionsItem :label="$t('page.task.provisioning.cloudAccount')">
          {{ record.source_name }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.region')">{{ record.region }}</ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.resourceTemplate')">
          {{ record.template_name }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.count')">
          {{ $t('page.task.provisioning.hostCount', { count: record.parameters.count }) }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.approval')">
          {{ statusLabel(record.approval_status) }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.execution')">
          {{ statusLabel(record.execution_status) }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.inventory')">
          {{ statusLabel(record.inventory_status) }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.systemDisk')">
          {{ record.parameters.system_disk_gb }} GiB
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.instanceType')">
          {{ record.parameters.instance_type }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.image')">
          {{ record.parameters.image_id }}
        </ElDescriptionsItem>
        <ElDescriptionsItem label="VPC">{{ record.parameters.vpc_id }}</ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.subnet')">
          {{ record.parameters.subnet_id }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.securityGroup')" :span="2">
          {{ record.parameters.security_group_ids.join($t('page.task.provisioning.listSeparator')) }}
        </ElDescriptionsItem>
      </ElDescriptions>
      <StateProtection :record="record" @updated="load" />
      <ElAlert
        v-if="plan?.attempt?.error_message"
        :title="plan.attempt.error_message"
        type="error"
        :closable="false"
        show-icon
      />
      <ElDescriptions v-if="plan?.attempt?.instance_ids.length" :column="1" border>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.cloudInstanceIds')">
          {{ plan.attempt.instance_ids.join($t('page.task.provisioning.listSeparator')) }}
        </ElDescriptionsItem>
        <ElDescriptionsItem :label="$t('page.task.provisioning.detail.assetIds')">
          {{
            plan.attempt.asset_ids.join($t('page.task.provisioning.listSeparator')) ||
            $t('page.task.provisioning.detail.awaitingInventory')
          }}
        </ElDescriptionsItem>
      </ElDescriptions>
      <div class="flex-col gap-12px">
        <div class="flex items-center justify-between gap-12px">
          <span>
            {{ $t('page.task.provisioning.detail.changePlan') }}
            <span v-if="plan" class="text-color-secondary ml-12px">{{ statusLabel(plan.status) }}</span>
          </span>
          <ElButton
            v-if="canAct('plan')"
            :disabled="running || record.execution_status !== 'not_started'"
            :loading="busy"
            @click="act('plan')"
          >
            {{ $t('page.task.provisioning.detail.generatePlan') }}
          </ElButton>
        </div>
        <ElAlert v-if="plan?.error_message" :title="plan.error_message" type="error" :closable="false" show-icon />
        <ElTable v-if="plan?.summary.length" :data="plan.summary" border>
          <ElTableColumn
            prop="address"
            :label="$t('page.task.provisioning.detail.resource')"
            min-width="240"
            show-overflow-tooltip
          />
          <ElTableColumn
            prop="type"
            :label="$t('page.task.provisioning.detail.resourceType')"
            min-width="160"
            align="center"
          />
          <ElTableColumn :label="$t('page.task.provisioning.detail.change')" width="100" align="center">
            <template #default>
              <ElTag type="success" size="small">{{ $t('page.task.provisioning.detail.changeCreate') }}</ElTag>
            </template>
          </ElTableColumn>
        </ElTable>
        <ElEmpty v-else-if="!plan" :description="$t('page.task.provisioning.detail.noPlan')" :image-size="64" />
        <span v-if="plan?.status === 'ready'" class="text-color-secondary">
          {{ $t('page.task.provisioning.detail.planExpiry', { expiresAt: plan.expires_at }) }}
        </span>
      </div>
      <ElAlert
        v-if="record.execution_status === 'needs_reconciliation'"
        :title="$t('page.task.provisioning.detail.needsReconciliation')"
        type="warning"
        :closable="false"
        show-icon
      />
      <ManualResolution :key="record.id" :record="record" @updated="resolutionUpdated" />
      <ElAlert
        v-if="record.execution_status === 'success' && record.inventory_status !== 'success'"
        :title="$t('page.task.provisioning.detail.inventoryPending')"
        type="warning"
        :closable="false"
        show-icon
      />
      <div class="flex flex-wrap justify-end gap-8px">
        <ElButton
          v-if="canAct('confirm') && plan?.status === 'ready' && !plan.confirmed_by"
          :loading="busy"
          @click="act('confirm')"
        >
          {{ $t('page.task.provisioning.detail.confirmPlan') }}
        </ElButton>
        <ElButton
          v-if="canAct('reject') && plan?.confirmed_by && record.approval_status === 'pending'"
          :loading="busy"
          @click="act('reject')"
        >
          {{ $t('page.task.provisioning.detail.reject') }}
        </ElButton>
        <ElButton
          v-if="canAct('approve') && plan?.confirmed_by && record.approval_status === 'pending'"
          type="primary"
          :loading="busy"
          @click="act('approve')"
        >
          {{ $t('page.task.provisioning.detail.approve') }}
        </ElButton>
        <ElButton
          v-if="
            canAct('execute') &&
            ['approved', 'not_required'].includes(record.approval_status) &&
            record.execution_status === 'not_started'
          "
          type="primary"
          :loading="busy"
          @click="act('execute')"
        >
          {{ $t('page.task.provisioning.detail.execute') }}
        </ElButton>
        <ElButton
          v-if="canAct('reconcile') && ['success', 'needs_reconciliation'].includes(record.execution_status)"
          :loading="busy"
          @click="act('reconcile')"
        >
          {{ $t('page.task.provisioning.detail.reconcile') }}
        </ElButton>
      </div>
      <ElCollapse v-if="events.length">
        <ElCollapseItem :title="$t('page.task.provisioning.detail.events')" name="events">
          <ElTimeline>
            <ElTimelineItem v-for="item in events" :key="item.id" :timestamp="item.created_at">
              {{ item.message }}
            </ElTimelineItem>
          </ElTimeline>
        </ElCollapseItem>
      </ElCollapse>
    </div>
  </ElDrawer>
</template>
