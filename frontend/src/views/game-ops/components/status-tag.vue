<script setup lang="ts">
import type { StatusMeta } from '../shared/shared';

defineOptions({ name: 'GameOpsStatusTag' });

interface Props extends StatusMeta {
  plain?: boolean;
  size?: 'small' | 'default' | 'large';
}

const props = withDefaults(defineProps<Props>(), {
  plain: false,
  size: 'default'
});
</script>

<template>
  <ElTag :type="props.type" :effect="props.plain ? 'plain' : 'light'" :size="props.size">{{ props.text }}</ElTag>
</template>
