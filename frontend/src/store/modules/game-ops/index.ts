import { computed, ref } from 'vue';
import { defineStore } from 'pinia';
import {
  fetchCreateGameOpsConfigTemplate,
  fetchCreateGameOpsProject,
  fetchDeleteGameOpsConfigTemplate,
  fetchGameOpsBootstrap,
  fetchSyncGameOpsZones,
  fetchTestGameOpsProjectConnection,
  fetchUpdateGameOpsConfigTemplate,
  fetchUpdateGameOpsProject
} from '@/service/api';
import { SetupStoreId } from '@/enum';
import { nowText } from '@/views/game-ops/shared/shared';
import { createMockConfigTemplates, createMockProjects, createMockZones, mockSyncedAt } from './mock';

export const useGameOpsStore = defineStore(SetupStoreId.GameOps, () => {
  const projects = ref<Api.GameOps.Project[]>(createMockProjects());
  const zones = ref<Api.GameOps.Zone[]>(createMockZones());
  const configTemplates = ref<Api.GameOps.ConfigTemplate[]>(createMockConfigTemplates());

  const activeProjectCode = ref(projects.value[0]?.code ?? '');
  const syncedAt = ref(mockSyncedAt);
  const dataSource = ref<'mock' | 'api'>('mock');
  const loading = ref(false);
  const loadError = ref(false);
  let ensureStarted = false;

  const activeProject = computed(
    () => projects.value.find(project => project.code === activeProjectCode.value) ?? projects.value[0]
  );

  let configTemplateSequence = 4;

  function saveProjectLocal(project: Api.GameOps.Project): Api.GameOps.Project {
    const nextProject = { ...project, updatedAt: nowText() };
    const index = projects.value.findIndex(item => item.code === project.code);

    if (index >= 0) {
      projects.value[index] = nextProject;
    } else {
      projects.value = [...projects.value, nextProject];
    }

    return nextProject;
  }

  async function saveProject(project: Api.GameOps.Project): Promise<Api.GameOps.Project> {
    if (dataSource.value !== 'api') return saveProjectLocal(project);

    const exists = projects.value.some(item => item.code === project.code);
    const { data, error } = exists
      ? await fetchUpdateGameOpsProject(project.code, project)
      : await fetchCreateGameOpsProject(project);

    if (error || !data) {
      throw new Error('项目配置保存失败');
    }

    const index = projects.value.findIndex(item => item.code === data.code);
    if (index >= 0) projects.value[index] = data;
    else projects.value = [...projects.value, data];

    return data;
  }

  function nextConfigTemplateId(): string {
    configTemplateSequence += 1;
    return `CFG-${String(configTemplateSequence).padStart(3, '0')}`;
  }

  function saveConfigTemplateLocal(template: Api.GameOps.ConfigTemplate): Api.GameOps.ConfigTemplate {
    const index = configTemplates.value.findIndex(item => item.id === template.id);
    const nextTemplate: Api.GameOps.ConfigTemplate = {
      ...template,
      id: template.id || nextConfigTemplateId(),
      updatedAt: nowText()
    };

    if (index >= 0) {
      configTemplates.value[index] = nextTemplate;
    } else {
      configTemplates.value = [nextTemplate, ...configTemplates.value];
    }

    return nextTemplate;
  }

  async function saveConfigTemplate(template: Api.GameOps.ConfigTemplate): Promise<Api.GameOps.ConfigTemplate> {
    if (dataSource.value !== 'api') return saveConfigTemplateLocal(template);

    const payload: Api.GameOps.ConfigTemplatePayload = {
      projectCode: template.projectCode,
      filePath: template.filePath,
      name: template.name,
      code: template.code,
      fileType: template.fileType,
      description: template.description,
      content: template.content,
      variables: template.variables,
      files: template.files ?? [],
      portPolicy: template.portPolicy ?? null
    };
    const { data, error } = template.id
      ? await fetchUpdateGameOpsConfigTemplate(template.id, payload)
      : await fetchCreateGameOpsConfigTemplate(payload);

    if (error || !data) {
      throw new Error('配置模板保存失败');
    }

    const index = configTemplates.value.findIndex(item => item.id === data.id);
    if (index >= 0) configTemplates.value[index] = data;
    else configTemplates.value = [data, ...configTemplates.value];

    return data;
  }

  async function removeConfigTemplate(id: string): Promise<void> {
    if (dataSource.value === 'api') {
      const { error } = await fetchDeleteGameOpsConfigTemplate(id);
      if (error) {
        window.$message?.warning('配置模板删除失败，仅更新本地演示数据');
      }
    }

    configTemplates.value = configTemplates.value.filter(item => item.id !== id);
  }

  function syncZoneSnapshotLocal(): void {
    const at = nowText();
    syncedAt.value = at;
    zones.value = zones.value.map(zone => ({ ...zone, syncedAt: at }));
  }

  async function syncZoneSnapshot(): Promise<Api.GameOps.ZoneSyncResult | null> {
    if (dataSource.value === 'api' && activeProjectCode.value) {
      const { data, error } = await fetchSyncGameOpsZones(activeProjectCode.value);
      if (!error && data) {
        const others = zones.value.filter(zone => zone.projectCode !== activeProjectCode.value);
        zones.value = [...others, ...data.zones];
        syncedAt.value = nowText();
        return data;
      }
      window.$message?.warning('区服同步接口调用失败，仅更新本地时间');
    }

    syncZoneSnapshotLocal();
    return null;
  }

  async function testProjectConnection(code: string): Promise<Api.GameOps.ConnectionTestResult | null> {
    if (dataSource.value !== 'api') return null;

    const { data, error } = await fetchTestGameOpsProjectConnection(code);
    if (error || !data) return null;

    const project = projects.value.find(item => item.code === code);
    if (project) {
      project.backend.connected = data.connected;
      project.backend.lastCheckedAt = data.lastCheckedAt;
      project.backend.lastError = data.connected ? '' : data.message;
    }

    return data;
  }

  async function loadFromApi(): Promise<boolean> {
    loading.value = true;
    loadError.value = false;

    try {
      const { data, error } = await fetchGameOpsBootstrap();
      if (error || !data) {
        loadError.value = true;
        return false;
      }

      projects.value = data.projects;
      zones.value = data.zones;
      configTemplates.value = data.configTemplates;
      syncedAt.value = data.syncedAt || nowText();
      if (!projects.value.some(project => project.code === activeProjectCode.value)) {
        activeProjectCode.value = projects.value[0]?.code ?? '';
      }
      dataSource.value = 'api';
      return true;
    } catch {
      loadError.value = true;
      return false;
    } finally {
      loading.value = false;
    }
  }

  async function ensureLoaded(): Promise<void> {
    if (ensureStarted || dataSource.value === 'api') return;
    ensureStarted = true;
    await loadFromApi();
  }

  return {
    projects,
    zones,
    configTemplates,
    activeProjectCode,
    activeProject,
    syncedAt,
    dataSource,
    loading,
    loadError,
    loadFromApi,
    ensureLoaded,
    saveProject,
    saveConfigTemplate,
    removeConfigTemplate,
    syncZoneSnapshot,
    testProjectConnection
  };
});
