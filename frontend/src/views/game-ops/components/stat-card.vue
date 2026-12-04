<script setup lang="ts">
defineOptions({ name: 'GameOpsStatCard' });

interface Props {
  label: string;
  value: number | string;
  hint?: string;
  icon?: string;
  color?: string;
}

withDefaults(defineProps<Props>(), {
  hint: '',
  icon: '',
  color: 'var(--el-color-primary)'
});
</script>

<template>
  <ElCard class="min-h-110px card-wrapper">
    <div class="flex items-center justify-between gap-12px">
      <div class="min-w-0">
        <p class="text-14px text-gray-500">{{ label }}</p>
        <p class="mt-8px text-26px font-bold tabular-nums sm:text-28px">{{ value }}</p>
        <p v-if="hint" class="mt-4px text-12px text-gray-500">{{ hint }}</p>
      </div>
      <span v-if="icon" class="shrink-0 text-44px" :style="{ color }">
        <SvgIcon :icon="icon" />
      </span>
    </div>
  </ElCard>
</template>
