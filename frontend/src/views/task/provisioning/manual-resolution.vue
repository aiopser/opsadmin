<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue';
import { useNow } from '@vueuse/core';
import type { FormInstance, FormRules } from 'element-plus';
import { confirmResourceResolution, previewResourceResolution } from '@/service/api/provisioning';
import type { ResolutionConfirmation, ResolutionPreview, ResourceApplication } from '@/service/api/provisioning';
import { useAuth } from '@/hooks/business/auth';
import { formatLocalDateTime } from '@/utils/common';
import { $t } from '@/locales';

defineOptions({ name: 'ProvisioningManualResolution' });

const props = defineProps<{ record: ResourceApplication }>();
const emit = defineEmits<{ updated: [] }>();
const { hasAuth } = useAuth();

const now = useNow({ interval: 1000 });
const visible = ref(false);
const preview = shallowRef<ResolutionPreview>();
const errorMessage = ref('');
const previewLoading = ref(false);
const submitting = ref(false);
const sequence = ref(0);
const form = shallowRef<FormInstance>();
const evidenceReference = ref('');
const comment = ref('');
const acknowledged = ref(false);
const formModel = computed(() => ({ evidenceReference: evidenceReference.value, comment: comment.value }));
const rules: FormRules<Pick<ResolutionConfirmation, 'evidenceReference' | 'comment'>> = {
  evidenceReference: [
    {
      required: true,
      whitespace: true,
      max: 300,
      message: $t('page.task.provisioning.resolution.evidenceReferenceRequired'),
      trigger: 'blur'
    }
  ],
  comment: [
    {
      required: true,
      whitespace: true,
      max: 500,
      message: $t('page.task.provisioning.resolution.commentRequired'),
      trigger: 'blur'
    }
  ]
};
const canResolve = computed(
  () =>
    hasAuth('provisioning.request:resolution') &&
    props.record.execution_status === 'needs_reconciliation' &&
    props.record.allowed_actions.includes('resolution-preview') &&
    props.record.allowed_actions.includes('resolution-confirm')
);
const expired = computed(() => {
  if (!preview.value) return false;
  const expiresAt = Date.parse(preview.value.expiresAt);
  return !Number.isFinite(expiresAt) || expiresAt <= now.value.getTime();
});
const canConfirm = computed(
  () =>
    visible.value &&
    canResolve.value &&
    Boolean(preview.value) &&
    !expired.value &&
    acknowledged.value &&
    !previewLoading.value &&
    !submitting.value
);

function isCurrent(id: number, current: number): boolean {
  return visible.value && props.record.id === id && current === sequence.value;
}

function invalidate() {
  sequence.value += 1;
  preview.value = undefined;
  errorMessage.value = '';
  acknowledged.value = false;
  previewLoading.value = false;
  submitting.value = false;
}

async function loadPreview() {
  if (!visible.value || !canResolve.value || submitting.value) return;
  invalidate();
  const id = props.record.id;
  const current = sequence.value;
  previewLoading.value = true;
  try {
    const result = await previewResourceResolution(id);
    if (!isCurrent(id, current)) return;
    if (result.error) {
      errorMessage.value = result.error.response?.data?.msg || $t('page.task.provisioning.resolution.previewFailed');
      return;
    }
    preview.value = result.data;
  } catch {
    if (isCurrent(id, current)) errorMessage.value = $t('page.task.provisioning.resolution.previewInterrupted');
  } finally {
    if (isCurrent(id, current)) previewLoading.value = false;
  }
}

async function open() {
  if (!canResolve.value) return;
  evidenceReference.value = '';
  comment.value = '';
  visible.value = true;
  await loadPreview();
}

function close() {
  if (!submitting.value) visible.value = false;
}

async function confirm() {
  if (!canConfirm.value || !preview.value || !form.value) return;
  const valid = await form.value.validate().catch(() => false);
  if (!valid || !canConfirm.value || !preview.value) return;
  const id = props.record.id;
  const current = sequence.value;
  const payload: ResolutionConfirmation = {
    previewId: preview.value.previewId,
    digest: preview.value.digest,
    evidenceReference: evidenceReference.value.trim(),
    comment: comment.value.trim()
  };
  submitting.value = true;
  errorMessage.value = '';
  try {
    const result = await confirmResourceResolution(id, payload);
    if (!isCurrent(id, current)) return;
    if (result.error) {
      preview.value = undefined;
      acknowledged.value = false;
      errorMessage.value = result.error.response?.data?.msg || $t('page.task.provisioning.resolution.confirmFailed');
      return;
    }
    visible.value = false;
    window.$notification?.success($t('page.task.provisioning.resolution.success'));
    emit('updated');
  } catch {
    if (!isCurrent(id, current)) return;
    preview.value = undefined;
    acknowledged.value = false;
    errorMessage.value = $t('page.task.provisioning.resolution.confirmInterrupted');
  } finally {
    if (isCurrent(id, current)) submitting.value = false;
  }
}

watch(visible, value => {
  if (!value) invalidate();
});
watch([() => props.record.id, canResolve], () => {
  visible.value = false;
  invalidate();
});
onScopeDispose(invalidate);
</script>

<template>
  <div v-if="canResolve" class="flex justify-end">
    <ElButton @click="open">{{ $t('page.task.provisioning.resolution.trigger') }}</ElButton>
    <ElDialog
      v-model="visible"
      :title="$t('page.task.provisioning.resolution.title')"
      width="min(920px, calc(100vw - 48px))"
      append-to-body
      :close-on-click-modal="false"
      :close-on-press-escape="!submitting"
      :show-close="!submitting"
    >
      <div class="flex-col gap-20px">
        <ElAlert
          :title="$t('page.task.provisioning.resolution.alertTitle')"
          :description="$t('page.task.provisioning.resolution.alertDescription')"
          type="warning"
          :closable="false"
          show-icon
        />
        <ElDescriptions :column="2" border>
          <ElDescriptionsItem :label="$t('page.task.provisioning.resolution.request')">
            {{ record.name }} · #{{ record.id }}
          </ElDescriptionsItem>
          <ElDescriptionsItem :label="$t('page.task.provisioning.cloudAccount')">
            {{ record.source_name }}
          </ElDescriptionsItem>
          <ElDescriptionsItem :label="$t('page.task.provisioning.region')">{{ record.region }}</ElDescriptionsItem>
          <ElDescriptionsItem :label="$t('page.task.provisioning.resolution.requestCount')">
            {{ $t('page.task.provisioning.hostCount', { count: record.parameters.count }) }}
          </ElDescriptionsItem>
        </ElDescriptions>
        <ElSkeleton v-if="previewLoading" :rows="5" animated />
        <ElAlert
          v-if="errorMessage"
          :title="errorMessage"
          :description="$t('page.task.provisioning.resolution.errorDescription')"
          type="error"
          :closable="false"
          show-icon
        />
        <template v-if="preview">
          <ElDescriptions :column="2" border>
            <ElDescriptionsItem :label="$t('page.task.provisioning.resolution.stateVersionId')">
              #{{ preview.stateVersionId }}
            </ElDescriptionsItem>
            <ElDescriptionsItem :label="$t('page.task.provisioning.resolution.stateSerial')">
              {{ preview.serial }}
            </ElDescriptionsItem>
            <ElDescriptionsItem :label="$t('page.task.provisioning.resolution.stateDigest')" :span="2">
              <span class="break-all text-12px font-mono">{{ preview.stateDigest }}</span>
            </ElDescriptionsItem>
            <ElDescriptionsItem :label="$t('page.task.provisioning.resolution.previewExpiresAt')" :span="2">
              {{ formatLocalDateTime(preview.expiresAt) }}
            </ElDescriptionsItem>
          </ElDescriptions>
          <div class="flex-col gap-8px">
            <span>
              {{ $t('page.task.provisioning.resolution.verifiedInstances', { count: preview.instanceIds.length }) }}
            </span>
            <ElTable :data="preview.observedAssets" border max-height="280">
              <ElTableColumn
                prop="instanceId"
                :label="$t('page.task.provisioning.resolution.instanceId')"
                min-width="170"
                show-overflow-tooltip
              />
              <ElTableColumn
                prop="hostname"
                :label="$t('page.task.provisioning.resolution.hostname')"
                min-width="130"
                show-overflow-tooltip
              />
              <ElTableColumn
                prop="internal_ip"
                :label="$t('page.task.provisioning.resolution.internalIp')"
                min-width="140"
                align="center"
              />
              <ElTableColumn
                prop="os_family"
                :label="$t('page.task.provisioning.resolution.os')"
                width="100"
                align="center"
              />
              <ElTableColumn
                prop="cloud_state"
                :label="$t('page.task.provisioning.resolution.cloudState')"
                min-width="110"
                align="center"
              />
            </ElTable>
          </div>
          <ElAlert
            v-if="expired"
            :title="$t('page.task.provisioning.resolution.expired')"
            type="warning"
            :closable="false"
            show-icon
          />
        </template>
        <ElForm
          ref="form"
          :model="formModel"
          :rules="rules"
          :disabled="!preview || previewLoading || submitting || expired"
          label-width="120px"
          label-suffix="："
          require-asterisk-position="left"
        >
          <ElFormItem :label="$t('page.task.provisioning.resolution.evidenceReference')" prop="evidenceReference">
            <ElInput
              v-model="evidenceReference"
              maxlength="300"
              :placeholder="$t('page.task.provisioning.resolution.evidenceReferencePlaceholder')"
            />
          </ElFormItem>
          <ElFormItem :label="$t('page.task.provisioning.resolution.comment')" prop="comment">
            <ElInput
              v-model="comment"
              type="textarea"
              :rows="3"
              maxlength="500"
              show-word-limit
              :placeholder="$t('page.task.provisioning.resolution.commentPlaceholder')"
            />
          </ElFormItem>
          <ElFormItem>
            <ElCheckbox v-model="acknowledged">
              {{ $t('page.task.provisioning.resolution.acknowledged') }}
            </ElCheckbox>
          </ElFormItem>
        </ElForm>
      </div>
      <template #footer>
        <ElButton :disabled="submitting" @click="close">{{ $t('common.cancel') }}</ElButton>
        <ElButton :disabled="submitting" :loading="previewLoading" @click="loadPreview">
          {{ $t('page.task.provisioning.resolution.recheck') }}
        </ElButton>
        <ElButton type="primary" :disabled="!canConfirm" :loading="submitting" @click="confirm">
          {{ $t('page.task.provisioning.resolution.confirm') }}
        </ElButton>
      </template>
    </ElDialog>
  </div>
</template>
