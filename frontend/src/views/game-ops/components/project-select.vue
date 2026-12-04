<script setup lang="ts">
import { useGameOpsStore } from '../shared/store';

defineOptions({ name: 'GameProjectSelect' });

interface Props {
  label?: string;
  disabled?: boolean;
}

const props = withDefaults(defineProps<Props>(), {
  label: '项目',
  disabled: false
});

const { projects, activeProjectCode } = useGameOpsStore();
</script>

<template>
  <div class="flex items-center gap-8px">
    <span class="shrink-0 text-13px text-[var(--el-text-color-secondary)]">{{ props.label }}</span>
    <ElSelect v-model="activeProjectCode" class="w-160px" :disabled="props.disabled">
      <ElOption v-for="project in projects" :key="project.code" :label="project.name" :value="project.code" />
    </ElSelect>
  </div>
</template>
