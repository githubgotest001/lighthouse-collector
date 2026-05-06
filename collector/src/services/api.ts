import axios, { AxiosInstance } from "axios";
import { config } from "../config";
import { logger } from "../utils";

export interface ClientInfo {
  id: number;
  name: string;
  region: string;
  mac_address?: string;
  status: string;
  last_heartbeat: string;
  created_at: string;
}

export type DeviceType = "desktop" | "mobile";

export interface PageInfo {
  id: number;
  task_no: string;
  url: string;
  page_name: string | null;
  page_path: string | null;
  status: string;
  client_id: number | null;
  device_type: DeviceType | null;
  lighthouse_config: LighthouseConfig | null;
  report_id: number | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface Task {
  id: number;
  task_no: string;
  task_name: string | null;
  status: string;
  client_id: number | null;
  priority: number;
  device_type: DeviceType;
  throttling_profile: string;
  screen_emulation: ScreenEmulation | null;
  retry_count: number;
  max_retries: number;
  error_message: string | null;
  created_at: string;
  locked_at: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface ScreenEmulation {
  width: number;
  height: number;
  deviceScaleFactor: number;
  mobile?: boolean;
  disabled?: boolean;
}

export interface LighthouseConfig {
  extends?: string;
  settings?: {
    onlyCategories?: string[];
    formFactor?: "desktop" | "mobile";
    throttlingMethod?: "simulate" | "devtools" | "provided";
    throttling?: ThrottlingConfig;
    screenEmulation?: ScreenEmulation;
    disableFullPageScreenshot?: boolean;
    [key: string]: unknown;
  };
}

export interface ThrottlingConfig {
  rttMs?: number;
  throughputKbps?: number;
  cpuSlowdownMultiplier?: number;
  requestLatencyMs?: number;
  downloadThroughputKbps?: number;
  uploadThroughputKbps?: number;
}

export interface ReportUploadData {
  task_id: number;
  task_no: string;
  client_id: number;
  report: Record<string, unknown>;
  page_id?: number;
}

class ApiClient {
  private client: AxiosInstance;

  constructor() {
    this.client = axios.create({
      baseURL: config.api.baseUrl,
      timeout: 30000,
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": config.api.apiKey,
      },
    });
  }

  async registerClient(): Promise<ClientInfo> {
    const data = {
      name: config.client.name,
      mac_address: config.client.mac_address,
      region: config.client.region,
    };

    logger.info("Registering client...", data);
    const response = await this.client.post("/api/clients/register", data);
    const clientInfo: ClientInfo = response.data;

    // 保存服务端返回的 ID
    config.client.id = clientInfo.id;
    logger.info("Client registered successfully", clientInfo);
    return clientInfo;
  }

  async heartbeat(): Promise<void> {
    try {
      const response = await this.client.post("/api/clients/heartbeat", {
        mac_address: config.client.mac_address,
      });
      logger.debug("Heartbeat sent", response.data);
    } catch (error) {
      logger.error("Heartbeat failed", { error });
    }
  }

  async claimTasks(count: number = 1): Promise<Task[]> {
    if (!config.client.id) {
      logger.warn("Client not registered yet, skipping task claim");
      return [];
    }

    logger.info("Claiming tasks", { count });
    const response = await this.client.post("/api/tasks/claim", {
      client_id: config.client.id,
      count,
    });
    const tasks: Task[] = response.data;
    logger.info(`Claimed ${tasks.length} tasks`);
    return tasks;
  }

  async getPagesByTaskNo(taskNo: string): Promise<PageInfo[]> {
    const response = await this.client.get(`/api/tasks/${taskNo}/pages`);
    return response.data as PageInfo[];
  }

  async updatePageStatus(
    pageId: number,
    status: string,
    errorMessage?: string,
    reportId?: number
  ): Promise<void> {
    const data: Record<string, unknown> = { status };
    if (errorMessage) data.error_message = errorMessage;
    if (reportId) data.report_id = reportId;
    await this.client.post(`/api/pages/${pageId}/status`, data);
    logger.info(`Page ${pageId} status updated to ${status}`);
  }

  async updateTaskStatus(
    taskNo: string,
    status: string,
    errorMessage?: string
  ): Promise<void> {
    const data: Record<string, unknown> = { status };
    if (errorMessage) {
      data.error_message = errorMessage;
    }
    await this.client.post(`/api/tasks/${taskNo}/status`, data);
    logger.info(`Task ${taskNo} status updated to ${status}`);
  }

  async uploadReport(data: ReportUploadData): Promise<void> {
    logger.info("Uploading report", { task_id: data.task_id, task_no: data.task_no });
    const response = await this.client.post("/api/reports/upload", data);
    logger.info("Report uploaded successfully", response.data);
  }

  async getClientInfo(): Promise<ClientInfo> {
    if (!config.client.id) {
      throw new Error("Client not registered yet");
    }
    const response = await this.client.get(`/api/clients/${config.client.id}`);
    return response.data;
  }

  async healthCheck(): Promise<boolean> {
    try {
      const response = await this.client.get("/health");
      return response.data.status === "healthy";
    } catch {
      return false;
    }
  }
}

/**
 * 根据设备类型生成 Lighthouse 配置
 */
export function generateLighthouseConfig(task: Task): LighthouseConfig {
  const baseConfig: LighthouseConfig = {
    extends: "lighthouse:default",
    settings: {
      onlyCategories: ["performance", "accessibility", "best-practices", "seo"],
      formFactor: task.device_type || "desktop",
      throttlingMethod: "simulate",
      disableFullPageScreenshot: true,
    },
  };

  const throttlingProfile = task.throttling_profile || "SimulatedSlow4G";
  baseConfig.settings!.throttling = getThrottlingConfig(throttlingProfile, task.device_type);

  if (task.screen_emulation) {
    // Always ensure screenEmulation.mobile matches formFactor to satisfy Lighthouse v11+ validation
    baseConfig.settings!.screenEmulation = {
      width: task.screen_emulation.width,
      height: task.screen_emulation.height,
      deviceScaleFactor: task.screen_emulation.deviceScaleFactor,
      mobile: task.device_type === "mobile",
      disabled: false,
    };
  } else {
    baseConfig.settings!.screenEmulation = getDefaultScreenEmulation(task.device_type);
  }

  logger.debug(`Generated Lighthouse config for task ${task.task_no}`, baseConfig);
  return baseConfig;
}

/**
 * 获取节流配置
 */
function getThrottlingConfig(profile: string, deviceType?: DeviceType): ThrottlingConfig {
  const isMobile = deviceType === "mobile";

  switch (profile) {
    case "SimulatedSlow4G":
      return {
        rttMs: isMobile ? 150 : 40,
        throughputKbps: isMobile ? 1.6 * 1024 : 1.6 * 1024,
        cpuSlowdownMultiplier: isMobile ? 4 : 1,
        requestLatencyMs: 0,
        downloadThroughputKbps: 0,
        uploadThroughputKbps: 0,
      };
    case "Fast4G":
      return {
        rttMs: isMobile ? 40 : 20,
        throughputKbps: isMobile ? 10 * 1024 : 10 * 1024,
        cpuSlowdownMultiplier: isMobile ? 2 : 1,
        requestLatencyMs: 0,
        downloadThroughputKbps: 0,
        uploadThroughputKbps: 0,
      };
    case "Desktop":
      return {
        rttMs: 20,
        throughputKbps: 10 * 1024,
        cpuSlowdownMultiplier: 1,
        requestLatencyMs: 0,
        downloadThroughputKbps: 0,
        uploadThroughputKbps: 0,
      };
    default:
      return getThrottlingConfig("SimulatedSlow4G", deviceType);
  }
}

/**
 * 获取默认屏幕模拟配置
 */
function getDefaultScreenEmulation(deviceType?: DeviceType): ScreenEmulation {
  if (deviceType === "mobile") {
    return {
      width: 375,
      height: 667,
      deviceScaleFactor: 2,
      mobile: true,
      disabled: false,
    };
  }
  return {
    width: 1920,
    height: 1080,
    deviceScaleFactor: 1,
    mobile: false,
    disabled: false,
  };
}

/**
 * 构建 Chrome launch options
 * 注意：不添加任何 mobile 相关的 Chrome 参数，让 Lighthouse 通过配置控制设备模拟
 */
export function buildChromeArgs(task: Task): string[] {
  const args: string[] = [
    "--headless",
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    // 不添加 --mobile-user-agent, --device-scale-factor, --viewport-width 等参数
    // 这些会与 Lighthouse 的 screenEmulation 配置冲突
  ];

  return args;
}

/**
 * 构建可读的 API 格式 Lighthouse 配置字符串
 */
export function buildLighthouseCommand(
  url: string,
  task: Task | undefined,
  lighthouseConfig: LighthouseConfig | undefined
): string {
  const parts: string[] = [];

  parts.push(`url: ${url}`);
  parts.push(`output: json`);
  parts.push(`onlyCategories: ["performance", "accessibility", "best-practices", "seo"]`);

  if (task) {
    parts.push(`formFactor: ${task.device_type || "desktop"}`);

    const throttlingProfile = task.throttling_profile || "SimulatedSlow4G";
    parts.push(`throttlingProfile: ${throttlingProfile}`);
  }

  // Log effective screenEmulation from resolved config, not raw task data
  if (lighthouseConfig?.settings?.screenEmulation) {
    parts.push(
      `screenEmulation: ${JSON.stringify(lighthouseConfig.settings.screenEmulation)}`
    );
  }

  parts.push(`disableFullPageScreenshot: true`);

  if (lighthouseConfig?.settings?.throttling) {
    const t = lighthouseConfig.settings.throttling;
    parts.push(`throttling: {`);
    if (t.rttMs !== undefined) parts.push(`  rttMs: ${t.rttMs}`);
    if (t.throughputKbps !== undefined) parts.push(`  throughputKbps: ${t.throughputKbps}`);
    if (t.cpuSlowdownMultiplier !== undefined) parts.push(`  cpuSlowdownMultiplier: ${t.cpuSlowdownMultiplier}`);
    parts.push(`}`);
  }

  return parts.join("\n");
}

export const apiClient = new ApiClient();
export default apiClient;
