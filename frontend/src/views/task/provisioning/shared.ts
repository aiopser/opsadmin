import { $t } from '@/locales';

export const statusLabels: Readonly<Record<string, string>> = {
  not_started: $t('page.task.provisioning.status.not_started'),
  pending: $t('page.task.provisioning.status.pending'),
  queued: $t('page.task.provisioning.status.queued'),
  running: $t('page.task.provisioning.status.running'),
  ready: $t('page.task.provisioning.status.ready'),
  approved: $t('page.task.provisioning.status.approved'),
  rejected: $t('page.task.provisioning.status.rejected'),
  not_required: $t('page.task.provisioning.status.not_required'),
  success: $t('page.task.provisioning.status.success'),
  failed: $t('page.task.provisioning.status.failed'),
  needs_reconciliation: $t('page.task.provisioning.status.needs_reconciliation'),
  partial: $t('page.task.provisioning.status.partial'),
  superseded: $t('page.task.provisioning.status.superseded')
};

export function statusLabel(status: string): string {
  return statusLabels[status] ?? status;
}
