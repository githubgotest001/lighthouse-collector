import dotenv from "dotenv";
import os from "os";

dotenv.config();

export interface Config {
  api: {
    baseUrl: string;
    apiKey: string;
  };
  client: {
    id: number | null;      // 服务端返回的自增 ID
    name: string | null;    // 客户端名称 (可选)
    mac_address: string;     // MAC 地址 (唯一标识)
    region: string;
  };
  collector: {
    heartbeatInterval: number;
    taskPollInterval: number;
    maxConcurrentTasks: number;
    lighthouseTimeout: number;
    chromeFlags: string[];
  };
  retry: {
    maxRetries: number;
    retryDelay: number;
  };
}

function getMacAddress(): string {
  try {
    const networkInterfaces = os.networkInterfaces();
    for (const name of Object.keys(networkInterfaces)) {
      const iface = networkInterfaces[name];
      if (!iface) continue;
      for (const info of iface) {
        // 跳过内部接口和虚拟接口
        if (info.internal || info.mac === "00:00:00:00:00:00") continue;
        // Windows 格式 MAC: 大写冒号分隔
        const mac = info.mac.toUpperCase().replace(/-/g, ":");
        console.log(`[Config] Found MAC address: ${mac} on interface ${name}`);
        return mac;
      }
    }
  } catch (e) {
    console.warn("[Config] Failed to get MAC address:", e);
  }
  // 回退：使用随机标识
  const fallback = `AUTO-${Math.random().toString(36).substr(2, 9).toUpperCase()}`;
  console.warn(`[Config] Using fallback identifier: ${fallback}`);
  return fallback;
}

function getHostname(): string {
  try {
    return os.hostname();
  } catch (e) {
    return "Unknown";
  }
}

// 初始化 MAC 地址
const macAddress = getMacAddress();
const hostname = getHostname();

export const config: Config = {
  api: {
    baseUrl: process.env.API_BASE_URL || "http://localhost:8000",
    apiKey: process.env.API_KEY || "your-secret-api-key-change-in-production",
  },
  client: {
    id: null,  // 动态分配
    name: process.env.CLIENT_NAME || hostname,  // 名称使用 hostname
    mac_address: process.env.CLIENT_MAC || macAddress,  // MAC 地址优先使用环境变量
    region: process.env.CLIENT_REGION || "Singapore",
  },
  collector: {
    heartbeatInterval: parseInt(process.env.HEARTBEAT_INTERVAL || "30000", 10),
    taskPollInterval: parseInt(process.env.TASK_POLL_INTERVAL || "60000", 10),
    maxConcurrentTasks: parseInt(process.env.MAX_CONCURRENT_TASKS || "3", 10),
    lighthouseTimeout: parseInt(process.env.LIGHTHOUSE_TIMEOUT || "120000", 10),
    chromeFlags: (process.env.CHROME_FLAGS || "--no-sandbox,--disable-dev-shm-usage,--disable-gpu").split(","),
  },
  retry: {
    maxRetries: parseInt(process.env.MAX_RETRIES || "3", 10),
    retryDelay: parseInt(process.env.RETRY_DELAY || "5000", 10),
  },
};

console.log(`[Config] Client name: ${config.client.name}`);
console.log(`[Config] Client MAC: ${config.client.mac_address}`);
console.log(`[Config] Client region: ${config.client.region}`);

export default config;
