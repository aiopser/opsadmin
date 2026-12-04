<script setup lang="ts">
import { computed } from 'vue';
import { useRouterPush } from '@/hooks/common/router';
import GameOpsDemoNotice from '../components/demo-notice.vue';
import GameOpsStatusTag from '../components/status-tag.vue';
import { gameStatusMeta, gameStatusText, nowText, projectName } from '../shared/shared';
import { useGameOpsStore } from '../shared/store';

defineOptions({ name: 'GameOpsOverview' });

const { routerPushByKey } = useRouterPush();

const { projects, zones, configTemplates, syncedAt } = useGameOpsStore();

interface StatCard {
  key: string;
  label: string;
  value: number;
  hint: string;
}

const statCards = computed<StatCard[]>(() => [
  {
    key: 'projects',
    label: '游戏项目',
    value: projects.value.length,
    hint: '已接入游戏后台的项目数量'
  },
  {
    key: 'zones',
    label: '区服数量',
    value: zones.value.length,
    hint: '来自游戏后台的区服快照'
  },
  {
    key: 'pendingOpen',
    label: '待开服区服',
    value: zones.value.filter(zone => zone.gameStatus === 'pending_open').length,
    hint: '快照中处于待开服状态的区服'
  },
  {
    key: 'templates',
    label: '配置模板',
    value: configTemplates.value.length,
    hint: '项目级配置文件基线数量'
  }
]);

interface ZoneStatusRow {
  status: Api.GameOps.GameStatus;
  label: string;
  value: number;
}

const zoneStatusRows = computed<ZoneStatusRow[]>(() =>
  (Object.keys(gameStatusText) as Api.GameOps.GameStatus[]).map(status => ({
    status,
    label: gameStatusText[status],
    value: zones.value.filter(zone => zone.gameStatus === status).length
  }))
);

const pendingOpenZones = computed(() =>
  zones.value
    .filter(zone => zone.gameStatus === 'pending_open')
    .sort((a, b) => a.id.localeCompare(b.id))
    .slice(0, 6)
);

function goZones() {
  routerPushByKey('game-ops_zones');
}
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-hidden lt-sm:overflow-auto">
    <GameOpsDemoNotice />

    <ElRow :gutter="16" class="gap-y-16px">
      <ElCol v-for="card in statCards" :key="card.key" :lg="6" :md="12" :xs="24">
        <ElCard class="card-wrapper" shadow="hover">
          <div class="flex flex-col gap-8px">
            <div class="flex items-baseline justify-between gap-8px">
              <span class="text-13px text-gray-500">{{ card.label }}</span>
              <span class="text-13px text-gray-400">{{ card.hint }}</span>
            </div>
            <span class="text-30px font-medium font-mono tabular-nums">{{ card.value }}</span>
          </div>
        </ElCard>
      </ElCol>
    </ElRow>

    <ElRow :gutter="16" class="gap-y-16px">
      <ElCol :lg="14" :xs="24">
        <ElCard class="card-wrapper">
          <template #header>
            <div class="flex items-center justify-between gap-8px">
              <p>区服状态分布</p>
              <ElButton type="primary" plain size="small" @click="goZones">查看区服列表</ElButton>
            </div>
          </template>
          <div class="flex flex-col gap-12px">
            <div
              v-for="row in zoneStatusRows"
              :key="row.status"
              class="flex items-center justify-between gap-12px rounded-6px bg-[var(--el-fill-color-light)] px-12px py-10px"
            >
              <GameOpsStatusTag v-bind="gameStatusMeta(row.status)" />
              <span class="text-16px font-mono tabular-nums">{{ row.value }}</span>
            </div>
          </div>
        </ElCard>
      </ElCol>

      <ElCol :lg="10" :xs="24">
        <ElCard class="card-wrapper">
          <template #header>
            <div class="flex items-center justify-between gap-8px">
              <p>待开服区服</p>
              <span class="text-13px text-gray-400">快照时间 {{ syncedAt || nowText() }}</span>
            </div>
          </template>
          <ElTable v-if="pendingOpenZones.length" :data="pendingOpenZones" size="small" border>
            <ElTableColumn label="区服" min-width="150">
              <template #default="{ row }">
                <span class="font-mono">{{ row.id }}</span>
                <span class="ml-8px">{{ row.name }}</span>
              </template>
            </ElTableColumn>
            <ElTableColumn label="项目" min-width="110">
              <template #default="{ row }">{{ projectName(projects, row.projectCode) }}</template>
            </ElTableColumn>
            <ElTableColumn label="状态" width="90" align="center">
              <template #default="{ row }">
                <GameOpsStatusTag v-bind="gameStatusMeta(row.gameStatus)" />
              </template>
            </ElTableColumn>
            <template #empty>
              <ElEmpty description="暂无待开服区服" :image-size="80" />
            </template>
          </ElTable>
          <div
            v-else
            class="border border-[var(--el-border-color)] rounded-6px border-dashed px-16px py-24px text-center text-13px text-[var(--el-text-color-secondary)]"
          >
            暂无待开服区服，可在区服列表同步最新快照。
          </div>
        </ElCard>
      </ElCol>
    </ElRow>
  </div>
</template>
