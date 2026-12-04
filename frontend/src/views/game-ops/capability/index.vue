<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue';
import type { FormInstance, FormRules } from 'element-plus';
import { fetchGetApiEndpointList } from '@/service/api';
import { useAuth } from '@/hooks/business/auth';
import GameOpsDemoNotice from '../components/demo-notice.vue';
import { authTypeText, capabilityKeys, capabilityText, environmentOptions, nowText } from '../shared/shared';
import { saveProject, useGameOpsStore } from '../shared/store';

defineOptions({ name: 'GameOpsCapability' });

const { hasAuth } = useAuth();

const { projects, activeProject, activeProjectCode, dataSource, testProjectConnection } = useGameOpsStore();

const canManageProject = computed(() => hasAuth('game_ops.project:manage'));
const canTestConnection = computed(() => hasAuth('game_ops.project:test'));

/** 集成资源 API 列表：区服同步接口可选引用（配合命令风格预设使用） */
const endpointOptions = ref<Array<{ value: number; label: string }>>([]);

async function loadEndpointOptions() {
  const { error, data } = await fetchGetApiEndpointList({
    current: 1,
    size: 100
  });
  if (error || !data) return;
  const records = Array.isArray(data) ? data : data.records;
  endpointOptions.value = records.map(item => ({
    value: item.id,
    label: `${item.name} · ${item.method}`
  }));
}
loadEndpointOptions();

function cloneProject(project: Api.GameOps.Project): Api.GameOps.Project {
  return {
    ...project,
    backend: {
      ...project.backend,
      appId: project.backend.appId ?? '',
      zoneListEndpointId: project.backend.zoneListEndpointId ?? null
    },
    capabilities: project.capabilities.map(capability => ({ ...capability })),
    portPolicy: project.portPolicy ? { ...project.portPolicy, offsets: { ...project.portPolicy.offsets } } : null
  };
}

function fallbackProject(): Api.GameOps.Project {
  return {
    code: '',
    name: '',
    owner: '',
    environment: 'prod',
    updatedAt: '-',
    backend: {
      baseUrl: '',
      authType: 'bearer',
      credentialRef: '',
      timeoutSeconds: 10,
      retryCount: 1,
      tlsVerify: true,
      connected: false,
      lastCheckedAt: '-',
      appId: '',
      zoneListEndpointId: null
    },
    capabilities: defaultCapabilities()
  };
}

const draft = ref<Api.GameOps.Project>(activeProject.value ? cloneProject(activeProject.value) : fallbackProject());
const basicFormRef = ref<FormInstance>();
const testing = ref(false);
const connectionState = ref<'unknown' | 'success' | 'failed'>('unknown');

const createVisible = ref(false);
const createFormRef = ref<FormInstance>();
const createForm = reactive({
  name: '',
  code: '',
  owner: '',
  environment: 'prod' as Api.GameOps.Environment
});

const basicRules: FormRules = {
  name: [{ required: true, message: '请输入项目名称', trigger: 'blur' }],
  code: [{ required: true, message: '请输入项目编码', trigger: 'blur' }],
  owner: [{ required: true, message: '请输入负责人', trigger: 'blur' }]
};

const createRules: FormRules = {
  name: [{ required: true, message: '请输入项目名称', trigger: 'blur' }],
  code: [
    { required: true, message: '请输入项目编码', trigger: 'blur' },
    {
      pattern: /^[a-z][a-z0-9-]*$/,
      message: '小写字母开头，仅允许小写字母、数字和连字符',
      trigger: 'blur'
    }
  ],
  owner: [{ required: true, message: '请输入负责人', trigger: 'blur' }]
};

const authTypeOptions = (Object.keys(authTypeText) as Api.GameOps.AuthType[]).map(value => ({
  value,
  label: authTypeText[value]
}));

const connectionTag = computed<{ type: UI.ThemeColor; text: string }>(() => {
  if (connectionState.value === 'failed') return { type: 'danger', text: '连接失败' };
  if (connectionState.value === 'success') return { type: 'success', text: '连接正常' };
  if (draft.value.backend.connected) return { type: 'success', text: '连接正常（上次检测）' };
  return { type: 'info', text: '未测试' };
});

let testTimer: ReturnType<typeof setTimeout> | undefined;

function defaultCapabilities(): Api.GameOps.Capability[] {
  return capabilityKeys.map(key => ({
    key,
    label: capabilityText[key],
    supported: key === 'zone_query',
    mode: key === 'zone_query' ? 'api' : 'none',
    resource: key === 'zone_query' ? '/zones' : '-',
    version: '-'
  }));
}

function selectProject(code: string) {
  activeProjectCode.value = code;
}

function runDemoTest() {
  if (!draft.value.backend.zoneListEndpointId && !draft.value.backend.baseUrl.trim()) {
    window.$message?.warning('请先配置同步接口或 Base URL');
    return;
  }

  if (testTimer) clearTimeout(testTimer);
  testing.value = true;
  connectionState.value = 'unknown';

  testTimer = setTimeout(() => {
    testing.value = false;
    const connected = Boolean(draft.value.backend.zoneListEndpointId) || Boolean(draft.value.backend.baseUrl.trim());
    draft.value.backend.connected = connected;
    draft.value.backend.lastCheckedAt = nowText();
    connectionState.value = connected ? 'success' : 'failed';
    if (connected) {
      window.$message?.success('连接正常');
    } else {
      window.$message?.error('连接失败，请检查同步接口或 Base URL');
    }
  }, 450);
}

async function handleTest() {
  if (!canTestConnection.value) {
    window.$message?.warning('当前账号没有测试游戏后台连接的权限');
    return;
  }

  if (testing.value) return;

  if (dataSource.value !== 'api') {
    runDemoTest();
    return;
  }

  if (!draft.value.code) {
    window.$message?.warning('请先保存项目，再测试游戏后台连接');
    return;
  }

  testing.value = true;
  connectionState.value = 'unknown';
  const result = await testProjectConnection(draft.value.code);
  testing.value = false;
  if (!result) {
    connectionState.value = 'failed';
    window.$message?.error('连接失败，请检查游戏后台地址、凭据和网络');
    return;
  }

  draft.value.backend.connected = result.connected;
  draft.value.backend.lastCheckedAt = result.lastCheckedAt;
  draft.value.backend.lastError = result.connected ? '' : result.message;
  connectionState.value = result.connected ? 'success' : 'failed';
  if (result.connected) {
    window.$message?.success(result.message || '连接正常');
  } else {
    window.$message?.error(result.message || '连接失败');
  }
}

async function handleSave() {
  if (!canManageProject.value) {
    window.$message?.warning('当前账号没有项目配置权限');
    return;
  }

  const valid = await basicFormRef.value?.validate().catch(() => false);
  if (!valid) return;

  const saved = await saveProject(draft.value).catch(() => null);
  if (!saved) return;
  draft.value = cloneProject(saved);
  connectionState.value = 'unknown';
  window.$message?.success('项目配置已保存');
}

function openCreate() {
  if (!canManageProject.value) {
    window.$message?.warning('当前账号没有新增项目的权限');
    return;
  }

  createForm.name = '';
  createForm.code = '';
  createForm.owner = '';
  createForm.environment = 'prod';
  createVisible.value = true;
  nextTick(() => createFormRef.value?.clearValidate());
}

async function handleCreate() {
  if (!canManageProject.value) {
    window.$message?.warning('当前账号没有新增项目的权限');
    return;
  }

  const valid = await createFormRef.value?.validate().catch(() => false);
  if (!valid) return;

  if (projects.value.some(project => project.code === createForm.code)) {
    window.$message?.error('项目编码已存在');
    return;
  }

  const project: Api.GameOps.Project = {
    code: createForm.code,
    name: createForm.name,
    owner: createForm.owner,
    environment: createForm.environment,
    updatedAt: nowText(),
    backend: {
      baseUrl: '',
      authType: 'bearer',
      credentialRef: '',
      timeoutSeconds: 10,
      retryCount: 1,
      tlsVerify: true,
      connected: false,
      lastCheckedAt: '-',
      appId: '',
      zoneListEndpointId: null
    },
    capabilities: defaultCapabilities()
  };

  const saved = await saveProject(project).catch(() => null);
  if (!saved) return;
  activeProjectCode.value = saved.code;
  createVisible.value = false;
  window.$message?.success('项目已创建，请继续配置接口与能力');
}

function resetDraft() {
  if (!activeProject.value) return;
  if (testTimer) {
    clearTimeout(testTimer);
    testTimer = undefined;
  }
  testing.value = false;
  draft.value = cloneProject(activeProject.value);
  connectionState.value = 'unknown';
  nextTick(() => basicFormRef.value?.clearValidate());
}

watch(activeProject, resetDraft);

onBeforeUnmount(() => {
  if (testTimer) clearTimeout(testTimer);
});
</script>

<template>
  <div class="min-h-500px flex-col-stretch gap-16px overflow-y-auto">
    <GameOpsDemoNotice />
    <ElRow :gutter="16" class="gap-y-16px">
      <ElCol :lg="7" :xs="24">
        <ElCard class="h-full card-wrapper">
          <template #header>
            <div class="flex items-center justify-between gap-8px">
              <p>游戏项目</p>
              <ElButton v-if="canManageProject" text type="primary" @click="openCreate">新增</ElButton>
            </div>
          </template>
          <div class="flex-col gap-8px">
            <div
              v-for="project in projects"
              :key="project.code"
              class="cursor-pointer border rounded-6px px-12px py-10px transition"
              :class="
                project.code === activeProjectCode
                  ? 'border-[var(--el-color-primary)] bg-[var(--el-color-primary-light-9)]'
                  : 'border-[var(--el-border-color-lighter)] hover:border-[var(--el-color-primary-light-5)]'
              "
              @click="selectProject(project.code)"
            >
              <div class="flex items-center justify-between gap-8px">
                <strong class="text-13px">{{ project.name }}</strong>
                <ElTag v-if="project.code === activeProjectCode" size="small" effect="plain">当前</ElTag>
              </div>
              <p class="mt-2px text-11px text-[var(--el-text-color-secondary)]">
                {{ project.code }} · {{ project.owner }} ·
                {{ project.environment === 'prod' ? '生产' : '测试' }}
              </p>
            </div>
          </div>
        </ElCard>
      </ElCol>

      <ElCol :lg="17" :xs="24">
        <ElForm
          ref="basicFormRef"
          :model="draft"
          :rules="basicRules"
          label-width="100px"
          label-suffix="："
          require-asterisk-position="left"
          class="responsive-form flex-col gap-16px"
          :disabled="!canManageProject"
        >
          <ElCard class="card-wrapper">
            <template #header>
              <div class="flex flex-wrap items-center justify-between gap-8px">
                <div class="flex items-baseline gap-8px">
                  <p>基础信息</p>
                  <span class="text-13px text-gray-500">最后更新：{{ draft.updatedAt }}</span>
                </div>
                <div class="flex items-center gap-8px">
                  <span v-if="dataSource === 'api'" class="text-12px text-gray-500">测试使用已保存配置</span>
                  <ElButton v-if="canTestConnection" :loading="testing" @click="handleTest">测试连接</ElButton>
                  <ElButton v-if="canManageProject" type="primary" @click="handleSave">保存配置</ElButton>
                </div>
              </div>
            </template>
            <ElRow :gutter="16">
              <ElCol :md="12" :xs="24">
                <ElFormItem label="项目名称" prop="name">
                  <ElInput v-model="draft.name" placeholder="项目名称" />
                </ElFormItem>
              </ElCol>
              <ElCol :md="12" :xs="24">
                <ElFormItem label="项目编码" prop="code">
                  <ElInput v-model="draft.code" disabled />
                </ElFormItem>
              </ElCol>
              <ElCol :md="12" :xs="24">
                <ElFormItem label="负责人" prop="owner">
                  <ElInput v-model="draft.owner" placeholder="负责人" />
                </ElFormItem>
              </ElCol>
              <ElCol :md="12" :xs="24">
                <ElFormItem label="环境">
                  <ElSelect v-model="draft.environment" class="w-full">
                    <ElOption
                      v-for="option in environmentOptions"
                      :key="option.value"
                      :label="option.label"
                      :value="option.value"
                    />
                  </ElSelect>
                </ElFormItem>
              </ElCol>
            </ElRow>
          </ElCard>

          <ElCard class="card-wrapper">
            <template #header>
              <div class="flex flex-wrap items-center justify-between gap-8px">
                <p>游戏后台接口</p>
                <ElTag :type="connectionTag.type" effect="plain">{{ connectionTag.text }}</ElTag>
              </div>
            </template>
            <ElRow :gutter="16">
              <ElCol :md="12" :xs="24">
                <ElFormItem label="Base URL" prop="backend.baseUrl">
                  <ElInput v-model="draft.backend.baseUrl" placeholder="https://game-api.example.com（选填）" />
                </ElFormItem>
              </ElCol>
              <ElCol :md="12" :xs="24">
                <ElFormItem label="同步接口">
                  <ElSelect
                    v-model="draft.backend.zoneListEndpointId"
                    class="w-full"
                    clearable
                    placeholder="请选择集成资源 API"
                  >
                    <ElOption
                      v-for="option in endpointOptions"
                      :key="option.value"
                      :label="option.label"
                      :value="option.value"
                    />
                  </ElSelect>
                </ElFormItem>
              </ElCol>
              <ElCol :md="8" :xs="24">
                <ElFormItem label="应用 ID">
                  <ElInput v-model="draft.backend.appId" placeholder="例如：nba" />
                </ElFormItem>
              </ElCol>
              <ElCol :md="8" :xs="24">
                <ElFormItem label="认证方式">
                  <ElSelect v-model="draft.backend.authType" class="w-full">
                    <ElOption
                      v-for="option in authTypeOptions"
                      :key="option.value"
                      :label="option.label"
                      :value="option.value"
                    />
                  </ElSelect>
                </ElFormItem>
              </ElCol>
              <ElCol :md="8" :xs="24">
                <ElFormItem label="凭据引用">
                  <ElInput v-model="draft.backend.credentialRef" placeholder="凭据名称" />
                </ElFormItem>
              </ElCol>
              <ElCol :md="8" :xs="24">
                <ElFormItem label="超时时间">
                  <ElInputNumber v-model="draft.backend.timeoutSeconds" :min="1" :max="120" />
                  <span class="ml-8px text-13px text-[var(--el-text-color-secondary)]">秒</span>
                </ElFormItem>
              </ElCol>
              <ElCol :md="8" :xs="24">
                <ElFormItem label="重试次数">
                  <ElInputNumber v-model="draft.backend.retryCount" :min="0" :max="5" />
                </ElFormItem>
              </ElCol>
              <ElCol :md="8" :xs="24">
                <ElFormItem label="TLS 校验">
                  <ElSwitch v-model="draft.backend.tlsVerify" />
                </ElFormItem>
              </ElCol>
            </ElRow>
            <ElAlert type="info" :closable="false" show-icon>
              <template #title>
                <span>凭据只保存引用，不在此页面展示明文；上次检测：{{ draft.backend.lastCheckedAt }}</span>
              </template>
            </ElAlert>
            <ElAlert
              v-if="draft.backend.lastError"
              type="error"
              :closable="false"
              show-icon
              class="mt-8px"
              :title="draft.backend.lastError"
            />
          </ElCard>
        </ElForm>
      </ElCol>
    </ElRow>

    <ElDrawer v-model="createVisible" title="新增游戏项目" size="min(460px, 100%)">
      <ElForm
        ref="createFormRef"
        :model="createForm"
        :rules="createRules"
        label-width="100px"
        label-suffix="："
        require-asterisk-position="left"
        class="responsive-form"
      >
        <ElFormItem label="项目名称" prop="name">
          <ElInput v-model="createForm.name" placeholder="例如：王者传奇" />
        </ElFormItem>
        <ElFormItem label="项目编码" prop="code">
          <ElInput v-model="createForm.code" placeholder="例如：aola" />
        </ElFormItem>
        <ElFormItem label="负责人" prop="owner">
          <ElInput v-model="createForm.owner" placeholder="负责人" />
        </ElFormItem>
        <ElFormItem label="环境">
          <ElSelect v-model="createForm.environment" class="w-full">
            <ElOption
              v-for="option in environmentOptions"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </ElSelect>
        </ElFormItem>
      </ElForm>
      <template #footer>
        <div class="flex justify-end gap-8px">
          <ElButton @click="createVisible = false">取消</ElButton>
          <ElButton type="primary" @click="handleCreate">创建</ElButton>
        </div>
      </template>
    </ElDrawer>
  </div>
</template>
