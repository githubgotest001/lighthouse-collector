import { apiClient } from "./api";
import { config } from "../config";
import { logger } from "../utils";

let heartbeatInterval: NodeJS.Timeout | null = null;

export async function startHeartbeat(): Promise<void> {
  logger.info("Starting heartbeat service", {
    interval: config.collector.heartbeatInterval,
  });

  const sendHeartbeat = async () => {
    try {
      await apiClient.heartbeat();
    } catch (error) {
      logger.error("Heartbeat error", { error });
    }
  };

  await sendHeartbeat();

  heartbeatInterval = setInterval(sendHeartbeat, config.collector.heartbeatInterval);
}

export function stopHeartbeat(): void {
  if (heartbeatInterval) {
    clearInterval(heartbeatInterval);
    heartbeatInterval = null;
    logger.info("Heartbeat service stopped");
  }
}

export default { startHeartbeat, stopHeartbeat };