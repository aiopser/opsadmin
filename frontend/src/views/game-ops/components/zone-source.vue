<script setup lang="ts">
import { computed } from 'vue';
import { useAuth } from '@/hooks/business/auth';
import { syncZoneSnapshot, useGameOpsStore } from '../shared/store';

defineOptions({ name: 'GameZoneSource' });

interface Props {
  source?: string;
  showSync?: boolean;
}

const props = withDefaults(defineProps<Props>(), {
  source: '游戏后台',
  showSync: true
});

const { hasAuth } = useAuth();

const { syncedAt } = useGameOpsStore();

const canSync = computed(() => hasAuth('game_ops.zone:sync'));

async function handleSync() {
  const result = await syncZoneSnapshot();
  if (!result) {
    window.$message?.warning('区服同步接口调用失败');
    return;
  }

  if (result.record.status !== 'succeeded') {
    window.$message?.error(result.record.message || '区服同步失败');
    return;
  }

  if (!result.zones.length) {
    window.$message?.warning(result.record.message || '游戏后台返回 0 个区服，请检查应用 ID 与区服命令');
    return;
  }

  window.$message?.success(`已同步 ${result.zones.length} 个区服`);
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-6px text-12px text-[var(--el-text-color-secondary)]">
    <ElTag size="small" type="success" effect="plain">数据来源 · {{ props.source }}</ElTag>
    <span v-if="props.showSync">同步于 {{ syncedAt }}</span>
    <ElButton v-if="props.showSync && canSync" link type="primary" size="small" @click="handleSync">
      同步区服数据
    </ElButton>
  </div>
</template>
