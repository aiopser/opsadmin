<script setup lang="ts">
import { onMounted } from 'vue';
import { useGameOpsStore } from '../shared/store';

defineOptions({ name: 'GameOpsDemoNotice' });

const { dataSource, loading, loadError, loadFromApi, ensureLoaded } = useGameOpsStore();

onMounted(() => {
  ensureLoaded();
});

async function connectBackend() {
  const connected = await loadFromApi();
  if (connected) {
    window.$message?.success('已加载游戏运维后端数据');
  } else {
    window.$message?.error('连接游戏运维后端失败，请确认后端已启动并执行 seed_game_ops');
  }
}
</script>

<template>
  <ElAlert v-if="dataSource !== 'api'" type="info" :closable="false" show-icon>
    <template #title>
      <span>
        当前为演示数据：区服、执行记录与发布结果均来自本地演示数据，不会调用真实游戏后台。
        <ElButton class="ml-8px" text type="primary" :loading="loading" @click="connectBackend">加载后端数据</ElButton>
      </span>
      <span v-if="loadError" class="ml-8px text-[var(--el-color-warning)]">连接失败，请检查后端服务。</span>
    </template>
  </ElAlert>
</template>
