import { apiClient, Task } from "./api";
import { config } from "../config";
import { logger } from "../utils";

let pollInterval: NodeJS.Timeout | null = null;
let isPolling = false;

export type TaskCallback = (tasks: Task[]) => Promise<void>;

let taskCallback: TaskCallback | null = null;

export async function pollTasks(): Promise<Task[]> {
  if (isPolling) {
    logger.debug("Already polling, skipping...");
    return [];
  }

  isPolling = true;
  try {
    const tasks = await apiClient.claimTasks(config.collector.maxConcurrentTasks);
    if (tasks.length > 0 && taskCallback) {
      await taskCallback(tasks);
    }
    return tasks;
  } catch (error) {
    logger.error("Error polling tasks", { error });
    return [];
  } finally {
    isPolling = false;
  }
}

export function startTaskPolling(callback: TaskCallback): void {
  taskCallback = callback;
  logger.info("Starting task polling service", {
    interval: config.collector.taskPollInterval,
    maxTasks: config.collector.maxConcurrentTasks,
  });

  pollTasks().catch((err) => logger.error("Initial poll failed", { err }));

  pollInterval = setInterval(async () => {
    await pollTasks();
  }, config.collector.taskPollInterval);
}

export function stopTaskPolling(): void {
  if (pollInterval) {
    clearInterval(pollInterval);
    pollInterval = null;
    logger.info("Task polling service stopped");
  }
}

export default { startTaskPolling, stopTaskPolling, pollTasks };