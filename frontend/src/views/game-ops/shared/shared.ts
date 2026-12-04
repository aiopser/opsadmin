import { formatLocalDateTime } from '@/utils/common';

/** ============ 状态文案与颜色 ============ */

export const gameStatusText: Record<Api.GameOps.GameStatus, string> = {
  running: '运行中',
  pending_open: '待开服',
  maintaining: '维护中',
  merged: '已合服',
  unknown: '未知'
};

export const gameStatusTag: Record<Api.GameOps.GameStatus, UI.ThemeColor> = {
  running: 'success',
  pending_open: 'primary',
  maintaining: 'warning',
  merged: 'info',
  unknown: 'info'
};

export const bindingStatusText: Record<Api.GameOps.ZoneBindingStatus, string> = {
  bound: '已绑定',
  unbound: '未绑定',
  disabled: '已禁用'
};

export const bindingStatusTag: Record<Api.GameOps.ZoneBindingStatus, UI.ThemeColor> = {
  bound: 'success',
  unbound: 'warning',
  disabled: 'info'
};

export const modeText: Record<Api.GameOps.ExecuteMode, string> = {
  api: '游戏后台 API',
  script: '运维脚本',
  workflow: '流程'
};

export const configFileTypeText: Record<Api.GameOps.ConfigFileType, string> = {
  yaml: 'YAML',
  json: 'JSON',
  properties: 'Properties',
  shell: 'Shell',
  plaintext: '纯文本'
};

export const configFileTypeOptions = (Object.keys(configFileTypeText) as Api.GameOps.ConfigFileType[]).map(value => ({
  value,
  label: configFileTypeText[value]
}));

export const environmentText: Record<Api.GameOps.Environment, string> = {
  prod: 'prod',
  staging: 'staging',
  test: 'test'
};

export const environmentOptions = (Object.keys(environmentText) as Api.GameOps.Environment[]).map(value => ({
  value,
  label: environmentText[value]
}));

export const authTypeText: Record<Api.GameOps.AuthType, string> = {
  bearer: 'Bearer Token',
  aksk: 'AK/SK',
  none: '无认证'
};

export const notifyTemplateText: Record<string, string> = {
  'game-open': '游戏开服通知',
  'merge-done': '合服完成通知',
  'release-done': '版本发布通知',
  none: '不通知'
};

export function notifyTemplateLabel(value: string): string {
  return notifyTemplateText[value] ?? value;
}

/** 统一状态标签的文本与颜色 */
export interface StatusMeta {
  text: string;
  type: UI.ThemeColor;
}

export function gameStatusMeta(status: Api.GameOps.GameStatus): StatusMeta {
  return { text: gameStatusText[status] ?? '-', type: gameStatusTag[status] ?? 'info' };
}

export function bindingStatusMeta(status: Api.GameOps.ZoneBindingStatus): StatusMeta {
  return { text: bindingStatusText[status] ?? '-', type: bindingStatusTag[status] ?? 'info' };
}

/** ============ 能力与项目 ============ */

export const capabilityText: Record<Api.GameOps.CapabilityKey, string> = {
  zone_query: '查询区服',
  status_query: '状态查询',
  open: '开服',
  close: '关服',
  restart: '重启',
  merge: '合服',
  release: '版本发布'
};

export const capabilityKeys = Object.keys(capabilityText) as Api.GameOps.CapabilityKey[];

/** 可映射为执行动作的能力键 */
export const actionCapabilityKeys: Api.GameOps.CapabilityKey[] = ['open', 'close', 'restart', 'merge', 'release'];

export function findProject(projects: Api.GameOps.Project[], code: string): Api.GameOps.Project | undefined {
  return projects.find(project => project.code === code);
}

export function projectName(projects: Api.GameOps.Project[], code: string): string {
  return findProject(projects, code)?.name ?? code;
}

export function findCapability(
  project: Api.GameOps.Project | undefined,
  key: Api.GameOps.CapabilityKey
): Api.GameOps.Capability | undefined {
  return project?.capabilities.find(capability => capability.key === key);
}

export function isCapabilityEnabled(project: Api.GameOps.Project | undefined, key: Api.GameOps.CapabilityKey): boolean {
  return Boolean(findCapability(project, key)?.supported);
}

export function capabilitySummary(project: Api.GameOps.Project): string {
  const labels = project.capabilities
    .filter(capability => capability.supported && actionCapabilityKeys.includes(capability.key))
    .map(capability => capability.label);

  return labels.length ? labels.join(' / ') : '暂无动作能力';
}

/** ============ 其他纯函数 ============ */

export function nowText(): string {
  return formatLocalDateTime(new Date().toISOString());
}

/** 基于当前时间偏移分钟数，输出统一的时间文案 */
export function offsetDateTimeText(offsetMinutes: number): string {
  return formatLocalDateTime(new Date(Date.now() + offsetMinutes * 60_000).toISOString());
}

/** 生成未来某天指定小时的执行窗口文案 */
export function futureWindowText(days: number, hour: number): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  date.setHours(hour, 0, 0, 0);

  return formatLocalDateTime(date.toISOString());
}
