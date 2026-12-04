import { storeToRefs } from 'pinia';
import { useGameOpsStore as useGameOpsPiniaStore } from '@/store/modules/game-ops';

export function useGameOpsStore() {
  const store = useGameOpsPiniaStore();
  const refs = storeToRefs(store);

  return {
    ...refs,
    saveProject: store.saveProject,
    saveConfigTemplate: store.saveConfigTemplate,
    removeConfigTemplate: store.removeConfigTemplate,
    syncZoneSnapshot: store.syncZoneSnapshot,
    testProjectConnection: store.testProjectConnection,
    loadFromApi: store.loadFromApi,
    ensureLoaded: store.ensureLoaded
  };
}

/** 组件事件回调中直接保存项目（无需注入 hook） */
export function saveProject(project: Api.GameOps.Project): Promise<Api.GameOps.Project> {
  return useGameOpsPiniaStore().saveProject(project);
}

/** 组件事件回调中直接同步区服快照 */
export function syncZoneSnapshot(): Promise<Api.GameOps.ZoneSyncResult | null> {
  return useGameOpsPiniaStore().syncZoneSnapshot();
}
