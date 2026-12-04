import { request } from '../request';

/** 游戏运维初始化数据 */
export function fetchGameOpsBootstrap() {
  return request<Api.GameOps.Bootstrap>({
    url: '/game-ops/bootstrap',
    method: 'get'
  });
}

/** 游戏运维概览统计 */
export function fetchGameOpsOverview() {
  return request<Api.GameOps.OverviewStats>({
    url: '/game-ops/overview',
    method: 'get'
  });
}

/** 创建游戏项目 */
export function fetchCreateGameOpsProject(data: Api.GameOps.ProjectPayload) {
  return request<Api.GameOps.Project>({
    url: '/game-ops/projects',
    method: 'post',
    data
  });
}

/** 更新游戏项目 */
export function fetchUpdateGameOpsProject(code: string, data: Api.GameOps.ProjectPayload) {
  return request<Api.GameOps.Project>({
    url: `/game-ops/projects/${code}`,
    method: 'put',
    data
  });
}

/** 测试游戏项目连接 */
export function fetchTestGameOpsProjectConnection(code: string) {
  return request<Api.GameOps.ConnectionTestResult>({
    url: `/game-ops/projects/${code}/test-connection`,
    method: 'post'
  });
}

/** 分页查询游戏区服 */
export function fetchGetGameOpsZones(params?: Api.GameOps.ListSearchParams) {
  return request<Api.GameOps.Zone[]>({
    url: '/game-ops/zones',
    method: 'get',
    params
  });
}

/** 同步游戏区服快照 */
export function fetchSyncGameOpsZones(projectCode: string) {
  return request<Api.GameOps.ZoneSyncResult>({
    url: '/game-ops/zones/sync',
    method: 'post',
    data: { projectCode }
  });
}

/** 检查游戏区服健康状态 */
export function fetchCheckGameOpsZoneHealth(zoneId: string) {
  return request<Api.GameOps.Zone>({
    url: `/game-ops/zones/${zoneId}/health`,
    method: 'post'
  });
}

/** 预览游戏后台区服数据（不写入平台） */
export function fetchPreviewGameOpsZones(projectCode: string) {
  return request<Api.GameOps.PreviewZonesResult>({
    url: '/game-ops/zones/preview',
    method: 'post',
    data: { projectCode }
  });
}

/** 分页查询区服主机绑定 */
export function fetchGetGameOpsZoneBindings(params?: Api.GameOps.ListSearchParams) {
  return request<{ records: Api.GameOps.ZoneBinding[]; total: number }>({
    url: '/game-ops/zone-bindings',
    method: 'get',
    params
  });
}

/** 创建区服主机绑定 */
export function fetchCreateGameOpsZoneBinding(data: Api.GameOps.ZoneBindingPayload) {
  return request<Api.GameOps.ZoneBinding>({
    url: '/game-ops/zone-bindings',
    method: 'post',
    data
  });
}

/** 更新区服主机绑定 */
export function fetchUpdateGameOpsZoneBinding(id: string, data: Partial<Api.GameOps.ZoneBindingPayload>) {
  return request<Api.GameOps.ZoneBinding>({
    url: `/game-ops/zone-bindings/${id}`,
    method: 'put',
    data
  });
}

/** 删除区服主机绑定 */
export function fetchDeleteGameOpsZoneBinding(id: string) {
  return request<null>({
    url: `/game-ops/zone-bindings/${id}`,
    method: 'delete'
  });
}

/** 分页查询配置模板 */
export function fetchGetGameOpsConfigTemplates(params?: Api.GameOps.ListSearchParams) {
  return request<Api.GameOps.ConfigTemplate[]>({
    url: '/game-ops/config-templates',
    method: 'get',
    params
  });
}

/** 创建配置模板 */
export function fetchCreateGameOpsConfigTemplate(data: Api.GameOps.ConfigTemplatePayload) {
  return request<Api.GameOps.ConfigTemplate>({
    url: '/game-ops/config-templates',
    method: 'post',
    data
  });
}

/** 更新配置模板 */
export function fetchUpdateGameOpsConfigTemplate(id: string, data: Api.GameOps.ConfigTemplatePayload) {
  return request<Api.GameOps.ConfigTemplate>({
    url: `/game-ops/config-templates/${id}`,
    method: 'put',
    data
  });
}

/** 删除配置模板 */
export function fetchDeleteGameOpsConfigTemplate(id: string) {
  return request<null>({
    url: `/game-ops/config-templates/${id}`,
    method: 'delete'
  });
}

/** 按区服渲染配置模板 */
export function fetchRenderGameOpsConfigTemplate(id: string, data: Api.GameOps.TemplateRenderParams) {
  return request<Api.GameOps.ConfigTemplateRender>({
    url: `/game-ops/config-templates/${id}/render`,
    method: 'post',
    data
  });
}

/** 确认配置模板端口预留并渲染 */
export function fetchReserveGameOpsTemplatePorts(
  id: string,
  data: Api.GameOps.TemplateRenderParams & { confirmation: string }
) {
  return request<Api.GameOps.ConfigTemplateRender>({
    url: `/game-ops/config-templates/${id}/port-reserve`,
    method: 'post',
    data
  });
}

/** 预览区服端口分配 */
export function fetchPreviewGameOpsPortBlock(data: {
  projectCode: string;
  zoneId: string;
  hostId: number;
  bindingId?: number;
}) {
  return request<Api.GameOps.PortPreview>({
    url: '/game-ops/zone-bindings/port-preview',
    method: 'post',
    data
  });
}
