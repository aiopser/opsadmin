/* eslint-disable no-template-curly-in-string */
import { capabilityText, offsetDateTimeText } from '@/views/game-ops/shared/shared';

/** Mock 数据基准时间：所有页面共用同一份快照口径 */
export const mockSyncedAt = offsetDateTimeText(-8);

const capabilityLabels = capabilityText;

interface CapabilityInput {
  key: Api.GameOps.CapabilityKey;
  supported: boolean;
  mode: Api.GameOps.ExecuteMode | 'none';
  resource: string;
  version?: string;
}

function capability({ key, supported, mode, resource, version = '-' }: CapabilityInput): Api.GameOps.Capability {
  return { key, label: capabilityLabels[key], supported, mode, resource, version };
}

export function createMockProjects(): Api.GameOps.Project[] {
  return [
    {
      code: 'aola',
      name: '王者传奇',
      owner: 'ops',
      environment: 'prod',
      updatedAt: offsetDateTimeText(-20 * 60),
      backend: {
        baseUrl: 'https://game-api.example.com',
        authType: 'bearer',
        credentialRef: 'game-api-prod',
        timeoutSeconds: 10,
        retryCount: 1,
        tlsVerify: true,
        connected: true,
        lastCheckedAt: offsetDateTimeText(-5)
      },
      capabilities: [
        capability({ key: 'zone_query', supported: true, mode: 'api', resource: '/zones' }),
        capability({ key: 'status_query', supported: true, mode: 'api', resource: '/zones/{id}/status' }),
        capability({ key: 'open', supported: true, mode: 'workflow', resource: 'game_open', version: 'v1.8' }),
        capability({ key: 'close', supported: true, mode: 'workflow', resource: 'game_close', version: 'v1.6' }),
        capability({ key: 'restart', supported: true, mode: 'script', resource: 'restart_game.sh' }),
        capability({ key: 'merge', supported: false, mode: 'none', resource: '-' }),
        capability({ key: 'release', supported: true, mode: 'workflow', resource: 'game_deploy', version: 'v2.0' })
      ]
    },
    {
      code: 'aoqi',
      name: '梦幻西游',
      owner: 'ops',
      environment: 'prod',
      updatedAt: offsetDateTimeText(-2 * 24 * 60),
      backend: {
        baseUrl: 'https://aoqi-api.example.com',
        authType: 'bearer',
        credentialRef: 'aoqi-game-prod',
        timeoutSeconds: 10,
        retryCount: 1,
        tlsVerify: true,
        connected: true,
        lastCheckedAt: offsetDateTimeText(-10)
      },
      capabilities: [
        capability({ key: 'zone_query', supported: true, mode: 'api', resource: '/zones' }),
        capability({ key: 'status_query', supported: true, mode: 'api', resource: '/zones/{id}/status' }),
        capability({ key: 'open', supported: true, mode: 'workflow', resource: 'game_open', version: 'v1.2' }),
        capability({ key: 'close', supported: true, mode: 'workflow', resource: 'game_close', version: 'v1.1' }),
        capability({ key: 'restart', supported: false, mode: 'none', resource: '-' }),
        capability({ key: 'merge', supported: false, mode: 'none', resource: '-' }),
        capability({ key: 'release', supported: false, mode: 'none', resource: '-' })
      ]
    },
    {
      code: 'rexue',
      name: '热血合击',
      owner: 'dev',
      environment: 'test',
      updatedAt: offsetDateTimeText(-3 * 24 * 60),
      backend: {
        baseUrl: 'https://rexue-api.example.com',
        authType: 'aksk',
        credentialRef: 'game-api-test',
        timeoutSeconds: 15,
        retryCount: 0,
        tlsVerify: false,
        connected: false,
        lastCheckedAt: offsetDateTimeText(-80)
      },
      capabilities: [
        capability({ key: 'zone_query', supported: true, mode: 'api', resource: '/zones' }),
        capability({ key: 'status_query', supported: false, mode: 'none', resource: '-' }),
        capability({ key: 'open', supported: false, mode: 'none', resource: '-' }),
        capability({ key: 'close', supported: false, mode: 'none', resource: '-' }),
        capability({ key: 'restart', supported: false, mode: 'none', resource: '-' }),
        capability({ key: 'merge', supported: true, mode: 'script', resource: 'merge_zones.sh' }),
        capability({ key: 'release', supported: false, mode: 'none', resource: '-' })
      ]
    }
  ];
}

interface MockZoneInput {
  id: string;
  name: string;
  projectCode: string;
  gameStatus: Api.GameOps.GameStatus;
  host?: string;
  deployPath?: string;
  port?: number;
  environment?: Api.GameOps.Environment;
  source?: 'api' | 'unavailable';
  bindingStatus?: Api.GameOps.ZoneBindingStatus;
  bindingCount?: number;
  primaryHost?: string;
}

function zone(input: MockZoneInput): Api.GameOps.Zone {
  const host = input.host ?? '—';
  const bindingStatus = input.bindingStatus ?? (host === '—' ? 'unbound' : 'bound');

  return {
    id: input.id,
    name: input.name,
    projectCode: input.projectCode,
    host,
    primaryHostId: null,
    deployPath: input.deployPath ?? '—',
    port: input.port ?? null,
    environment: input.environment ?? 'prod',
    gameStatus: input.gameStatus,
    source: input.source ?? 'api',
    syncedAt: mockSyncedAt,
    healthStatus: input.gameStatus === 'running' ? 'healthy' : 'unknown',
    onlinePlayers: input.gameStatus === 'running' ? 120 : 0,
    gameVersion: 'v1.8.3',
    bindingStatus,
    bindingCount: input.bindingCount ?? (bindingStatus === 'unbound' ? 0 : 1),
    primaryHost: input.primaryHost ?? (bindingStatus === 'unbound' ? '' : host),
    primaryHostIp: input.primaryHost ?? (bindingStatus === 'unbound' ? '' : host)
  };
}

export function createMockZones(): Api.GameOps.Zone[] {
  return [
    zone({
      id: 's1',
      name: '1服-开天辟地',
      projectCode: 'aola',
      host: 'game-logic-01',
      deployPath: '/data/game/zone_1',
      port: 9001,
      gameStatus: 'running'
    }),
    zone({
      id: 's2',
      name: '2服-龙腾四海',
      projectCode: 'aola',
      host: 'game-logic-02',
      deployPath: '/data/game/zone_2',
      port: 9002,
      gameStatus: 'running'
    }),
    zone({
      id: 's3',
      name: '3服-凤舞九天',
      projectCode: 'aola',
      host: 'game-logic-03',
      deployPath: '/data/game/zone_3',
      port: 9003,
      gameStatus: 'maintaining'
    }),
    zone({
      id: 's4',
      name: '4服-剑指苍穹',
      projectCode: 'aola',
      host: 'game-logic-04',
      deployPath: '/data/game/zone_4',
      port: 9004,
      gameStatus: 'running'
    }),
    zone({
      id: 's5',
      name: '5服-九州风雷',
      projectCode: 'aola',
      host: 'game-logic-05',
      deployPath: '/data/game/zone_5',
      port: 9005,
      gameStatus: 'pending_open'
    }),
    zone({
      id: 's6',
      name: '6服-风起云涌',
      projectCode: 'aola',
      host: 'game-logic-06',
      deployPath: '/data/game/zone_6',
      port: 9006,
      gameStatus: 'pending_open'
    }),
    zone({
      id: 's7',
      name: '7服-龙战于野',
      projectCode: 'aola',
      host: 'game-logic-07',
      deployPath: '/data/game/zone_7',
      port: 9007,
      gameStatus: 'running'
    }),
    zone({
      id: 's8',
      name: '8服-烽火连城',
      projectCode: 'aola',
      host: 'game-logic-08',
      deployPath: '/data/game/zone_8',
      port: 9008,
      gameStatus: 'running'
    }),
    zone({
      id: 's9',
      name: '9服-问鼎天下',
      projectCode: 'aola',
      gameStatus: 'unknown',
      source: 'unavailable'
    }),
    zone({
      id: 's10',
      name: '10服-傲视群雄',
      projectCode: 'aola',
      host: 'game-logic-10',
      deployPath: '/data/game/zone_10',
      port: 9010,
      gameStatus: 'running'
    }),
    zone({
      id: 'm1',
      name: '1服-长安城',
      projectCode: 'aoqi',
      host: 'game-web-01',
      deployPath: '/data/aoqi/zone_1',
      port: 9101,
      gameStatus: 'running'
    }),
    zone({
      id: 'm2',
      name: '2服-建邺城',
      projectCode: 'aoqi',
      host: 'game-logic-11',
      deployPath: '/data/aoqi/zone_2',
      port: 9102,
      gameStatus: 'pending_open'
    }),
    zone({
      id: 'm3',
      name: '3服-傲来国',
      projectCode: 'aoqi',
      host: 'game-logic-12',
      deployPath: '/data/aoqi/zone_3',
      port: 9103,
      gameStatus: 'maintaining'
    }),
    zone({
      id: 'm4',
      name: '4服-长寿村',
      projectCode: 'aoqi',
      host: 'game-logic-13',
      deployPath: '/data/aoqi/zone_4',
      port: 9104,
      gameStatus: 'running'
    }),
    zone({
      id: 'm5',
      name: '5服-朱紫国',
      projectCode: 'aoqi',
      host: 'game-web-02',
      deployPath: '/data/aoqi/zone_5',
      port: 9105,
      gameStatus: 'running'
    }),
    zone({
      id: 'm6',
      name: '6服-女儿国',
      projectCode: 'aoqi',
      host: 'game-logic-14',
      deployPath: '/data/aoqi/zone_6',
      port: 9106,
      gameStatus: 'running'
    }),
    zone({
      id: 'r1',
      name: '1服-沙巴克',
      projectCode: 'rexue',
      host: 'game-logic-15',
      deployPath: '/data/rexue/zone_1',
      port: 9201,
      environment: 'test',
      gameStatus: 'running'
    }),
    zone({
      id: 'r2',
      name: '2服-比奇城',
      projectCode: 'rexue',
      host: 'game-logic-16',
      deployPath: '/data/rexue/zone_2',
      port: 9202,
      environment: 'test',
      gameStatus: 'merged'
    }),
    zone({
      id: 'r3',
      name: '3服-盟重城',
      projectCode: 'rexue',
      host: 'game-logic-17',
      deployPath: '/data/rexue/zone_3',
      port: 9203,
      environment: 'test',
      gameStatus: 'pending_open'
    }),
    zone({
      id: 'r4',
      name: '4服-苍月岛',
      projectCode: 'rexue',
      environment: 'test',
      gameStatus: 'unknown',
      source: 'unavailable'
    })
  ];
}

export function createMockConfigTemplates(): Api.GameOps.ConfigTemplate[] {
  return [
    {
      id: 'CFG-001',
      projectCode: 'nba',
      name: '游戏主配置',
      code: 'game-server',
      filePath: '/data/game/conf/server.yaml',
      fileType: 'yaml',
      description: '游戏逻辑服主配置，包含端口、区服 ID、数据库连接等变量。',
      content: [
        '# 游戏逻辑服主配置（发布前由平台按区服变量渲染）',
        'server:',
        '  zoneId: ${zone.id}',
        '  zoneName: ${zone.name}',
        '  port: ${game.port}',
        '  mode: ${server.mode}',
        'database:',
        '  host: ${db.host}',
        '  name: ${db.name}',
        'logging:',
        '  level: ${log.level}'
      ].join('\n'),
      variables: [
        { key: 'game.port', defaultValue: '9001', description: '游戏进程监听端口', required: true },
        { key: 'server.mode', defaultValue: 'prod', description: '运行模式：prod / test', required: true },
        { key: 'db.host', defaultValue: 'db-game-01', description: '游戏数据库主机', required: true },
        { key: 'db.name', defaultValue: 'game_zone', description: '游戏数据库名称', required: true },
        { key: 'log.level', defaultValue: 'info', description: '日志级别', required: false }
      ],
      updatedAt: offsetDateTimeText(-30),
      updatedBy: 'ops'
    },
    {
      id: 'CFG-002',
      projectCode: 'nba',
      name: '缓存服务配置',
      code: 'redis',
      filePath: '/data/game/conf/redis.conf',
      fileType: 'properties',
      description: '区服缓存服务配置，按区服分配独立 DB 编号。',
      content: [
        '# Redis 缓存配置',
        'bind 0.0.0.0',
        'port ${redis.port}',
        'requirepass ${redis.password}',
        'database ${redis.database}',
        'maxmemory ${redis.maxmemory}'
      ].join('\n'),
      variables: [
        { key: 'redis.port', defaultValue: '6379', description: 'Redis 监听端口', required: true },
        { key: 'redis.password', defaultValue: '', description: '访问密码，来自凭据', required: true },
        { key: 'redis.database', defaultValue: '0', description: '区服独立 DB 编号', required: true },
        { key: 'redis.maxmemory', defaultValue: '1gb', description: '最大内存', required: false }
      ],
      updatedAt: offsetDateTimeText(-2 * 60),
      updatedBy: 'dev'
    },
    {
      id: 'CFG-003',
      projectCode: 'nba',
      name: '区服网关配置',
      code: 'zone-gateway',
      filePath: '/data/game/conf/gateway.yaml',
      fileType: 'yaml',
      description: '区服网关转发配置，验证后接入开服任务模板。',
      content: [
        '# 区服网关配置',
        'gateway:',
        '  listen: ${gateway.port}',
        '  upstream: ${zone.host}:${game.port}',
        '  timeout: ${gateway.timeout}'
      ].join('\n'),
      variables: [
        { key: 'gateway.port', defaultValue: '8080', description: '网关监听端口', required: true },
        { key: 'zone.host', defaultValue: '', description: '区服主机地址，由平台自动注入', required: true },
        { key: 'game.port', defaultValue: '9001', description: '游戏进程端口', required: true },
        { key: 'gateway.timeout', defaultValue: '30s', description: '转发超时时间', required: false }
      ],
      updatedAt: offsetDateTimeText(-45),
      updatedBy: 'ops'
    },
    {
      id: 'CFG-004',
      projectCode: 'nba',
      name: '日志采集配置',
      code: 'log-collector',
      filePath: '/data/game/conf/log-collector.conf',
      fileType: 'plaintext',
      description: '旧版日志采集配置，已由统一日志平台替代。',
      content: [
        '# 日志采集配置（已归档）',
        'path=/data/game/${zone.id}/logs',
        'pattern=*.log',
        'target=log-center'
      ].join('\n'),
      variables: [],
      updatedAt: offsetDateTimeText(-12 * 24 * 60),
      updatedBy: 'ops'
    }
  ];
}
