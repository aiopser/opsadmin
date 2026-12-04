declare namespace Api {
  namespace GameOps {
    type Environment = 'prod' | 'staging' | 'test';

    type GameStatus = 'running' | 'pending_open' | 'maintaining' | 'merged' | 'unknown';

    type ZoneSource = 'api' | 'unavailable';

    type ZoneBindingStatus = 'bound' | 'unbound' | 'disabled';

    type AuthType = 'bearer' | 'aksk' | 'none';

    type ConfigFileType = 'yaml' | 'json' | 'properties' | 'shell' | 'plaintext';

    type ExecuteMode = 'api' | 'script' | 'workflow';

    type CapabilityKey = 'zone_query' | 'status_query' | 'open' | 'close' | 'restart' | 'merge' | 'release';

    interface Capability {
      key: CapabilityKey;
      label: string;
      supported: boolean;
      mode: ExecuteMode | 'none';
      resource: string;
      version: string;
    }

    interface PortPolicy {
      start: number;
      end: number;
      blockSize: number;
      offsets: Record<string, number>;
    }

    interface BackendConfig {
      baseUrl: string;
      authType: AuthType;
      credentialRef: string;
      timeoutSeconds: number;
      retryCount: number;
      tlsVerify: boolean;
      appId?: string;
      zoneListEndpointId?: number | string | null;
      connected?: boolean;
      lastCheckedAt?: string;
      lastError?: string;
    }

    interface Project {
      code: string;
      name: string;
      owner: string;
      environment: Environment;
      backend: BackendConfig;
      capabilities: Capability[];
      portPolicy?: PortPolicy | null;
      updatedAt: string;
    }

    interface ProjectPayload {
      code: string;
      name: string;
      owner: string;
      environment: Environment;
      backend: BackendConfig;
      capabilities: Capability[];
    }

    interface Zone {
      id: string;
      name: string;
      projectCode: string;
      host: string;
      deployPath: string;
      port: number | null;
      environment: Environment;
      gameStatus: GameStatus;
      source: ZoneSource;
      syncedAt: string | null;
      healthStatus: 'healthy' | 'unhealthy' | 'unknown';
      onlinePlayers: number;
      gameVersion: string;
      bindingStatus: ZoneBindingStatus;
      bindingCount: number;
      primaryHost: string;
      primaryHostIp: string;
      primaryHostId: number | null;
    }

    interface ZoneBinding {
      id: string;
      projectCode: string;
      zoneId: string;
      zoneName: string;
      hostId: number;
      hostName: string;
      hostIp: string;
      port: number | null;
      deployPath: string;
      isPrimary: boolean;
      enabled: boolean;
      credentialRef: string;
      remark: string;
      allocatedPorts: Record<string, number>;
      updatedAt: string;
    }

    interface ZoneSyncRecord {
      id: number;
      projectCode: string;
      status: 'running' | 'succeeded' | 'failed';
      startedAt: string;
      finishedAt: string | null;
      total: number;
      created: number;
      updated: number;
      failed: number;
      message: string;
    }

    interface ZoneSyncResult {
      record: Omit<ZoneSyncRecord, 'projectCode' | 'startedAt' | 'finishedAt'>;
      zones: Zone[];
    }

    interface TemplateVariable {
      key: string;
      defaultValue: string;
      description: string;
      required?: boolean;
      valueType?: 'string' | 'integer' | 'boolean' | 'enum';
      options?: string[];
    }

    interface TemplateFile {
      filePath: string;
      fileType: ConfigFileType;
      content: string;
    }

    interface RenderedTemplateFile extends TemplateFile {
      checksum: string;
      validationError: string;
    }

    interface ConfigTemplate {
      id: string;
      projectCode: string;
      name: string;
      code: string;
      filePath: string;
      fileType: ConfigFileType;
      description: string;
      content: string;
      variables: TemplateVariable[];
      files?: TemplateFile[];
      portPolicy?: Pick<PortPolicy, 'blockSize' | 'offsets'> | null;
      updatedAt: string;
      updatedBy: string;
    }

    interface ConfigTemplatePayload {
      projectCode: string;
      filePath: string;
      name: string;
      code: string;
      fileType: ConfigFileType;
      description: string;
      content: string;
      variables: TemplateVariable[];
      files: TemplateFile[];
      portPolicy?: Pick<PortPolicy, 'blockSize' | 'offsets'> | null;
    }

    interface PortPreview {
      projectCode: string;
      zoneId: string;
      templateId: string;
      hostId: number;
      start: number;
      end: number;
      blockSize: number;
      ports: Record<string, number>;
      existing: boolean;
      confirmation: string;
    }

    interface TemplateRenderParams {
      projectCode: string;
      zoneId: string;
      overrides: Record<string, string>;
    }

    interface ConfigTemplateRender {
      zoneId: string;
      content: string;
      checksum: string;
      files: RenderedTemplateFile[];
      portBlock: PortPreview | null;
    }

    interface ConnectionTestResult {
      connected: boolean;
      lastCheckedAt: string;
      message: string;
    }

    interface Bootstrap {
      projects: Project[];
      zones: Zone[];
      configTemplates: ConfigTemplate[];
      syncedAt: string;
      stats: OverviewStats;
    }

    interface OverviewStats {
      projectCount: number;
      zoneCount: number;
      pendingOpenCount: number;
      templateCount: number;
    }

    interface ListSearchParams extends Common.PaginationParams {
      projectCode?: string;
      zoneId?: string;
      keyword?: string;
      fileType?: ConfigFileType;
    }

    type ConfigTemplateVariable = TemplateVariable;

    type ConfigTemplateFile = TemplateFile;

    interface ZoneBindingPayload {
      projectCode: string;
      zoneId: string;
      hostId: number;
      port: number | null;
      deployPath: string;
      isPrimary: boolean;
      enabled: boolean;
      credentialRef: string;
      remark: string;
    }

    interface ZonePreviewItem {
      id: string;
      name: string;
      host: string;
      deployPath: string;
      port: number | null;
      environment: string;
      gameStatus: string;
      onlinePlayers: number;
      gameVersion: string;
    }

    interface PreviewZonesResult {
      zones: ZonePreviewItem[];
      total: number;
    }
  }
}
