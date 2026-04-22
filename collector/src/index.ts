import { config } from "./config";
import {
  apiClient,
  startHeartbeat,
  stopHeartbeat,
  startTaskPolling,
  stopTaskPolling,
  runLighthouseSimple,
  closeBrowser,
  uploadReportUncompressed,
} from "./services";
import { logger } from "./utils";
import { Task, PageInfo } from "./services/api";
import * as fs from "fs";
import * as path from "path";

if (!fs.existsSync("logs")) {
  fs.mkdirSync("logs", { recursive: true });
}

async function processTask(task: Task): Promise<void> {
  logger.info(`Processing task`, { taskId: task.id, taskNo: task.task_no, url: task.url });

  try {
    await apiClient.updateTaskStatus(task.task_no, "running");

    const pages: PageInfo[] = await apiClient.getPagesByTaskNo(task.task_no);
    logger.info(`Found ${pages.length} pages for task ${task.task_no}`);

    for (const page of pages) {
      logger.info(`Processing page`, {
        pageId: page.id,
        pageName: page.page_name,
        pagePath: page.page_path,
        url: page.url,
        deviceType: page.device_type,
      });

      try {
        await apiClient.updatePageStatus(page.id, "running");

        const report = await runLighthouseSimple(page.url, task);

        const uploadResult = await uploadReportUncompressed(
          task.id,
          task.task_no,
          report as Record<string, unknown>,
          page.id
        );

        if (uploadResult.success) {
          await apiClient.updatePageStatus(page.id, "completed");
          logger.info(`Page completed successfully`, { pageId: page.id, url: page.url });
        } else {
          await apiClient.updatePageStatus(page.id, "failed", uploadResult.error);
          logger.error(`Page report upload failed`, { pageId: page.id, error: uploadResult.error });
        }
      } catch (error) {
        const errorMessage = error instanceof Error ? error.message : "Unknown error";
        logger.error(`Page failed`, { pageId: page.id, url: page.url, error: errorMessage });
        await apiClient.updatePageStatus(page.id, "failed", errorMessage);
      }
    }

    const allPages = await apiClient.getPagesByTaskNo(task.task_no);
    const failedCount = allPages.filter((p) => p.status === "failed").length;
    const taskStatus = failedCount === allPages.length ? "failed" : "completed";
    await apiClient.updateTaskStatus(task.task_no, taskStatus);

    logger.info(`Task ${task.task_no} finished: ${taskStatus}, ${failedCount} pages failed`);
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : "Unknown error";
    logger.error(`Task failed`, { taskId: task.id, taskNo: task.task_no, error: errorMessage });
    await apiClient.updateTaskStatus(task.task_no, "failed", errorMessage);
  }
}

async function handleTasks(tasks: Task[]): Promise<void> {
  logger.info(`Received ${tasks.length} tasks to process`);

  for (const task of tasks) {
    await processTask(task);
  }
}

async function registerClient(): Promise<void> {
  try {
    await apiClient.registerClient();
    logger.info("Client registered with server");
  } catch (error) {
    logger.error("Failed to register client", { error });
    throw error; // 抛出异常，由 main() 的 catch 统一处理，不继续启动
  }
}

async function healthCheckLoop(): Promise<void> {
  setInterval(async () => {
    const healthy = await apiClient.healthCheck();
    if (!healthy) {
      logger.warn("Server health check failed");
    }
  }, 60000);
}

async function main(): Promise<void> {
  logger.info("=" .repeat(50));
  logger.info("Lighthouse Collector starting...");
  logger.info(`Client ID: ${config.client.id}`);
  logger.info(`Client Name: ${config.client.name}`);
  logger.info(`Server: ${config.api.baseUrl}`);
  logger.info("=".repeat(50));

  try {
    await registerClient();

    startHeartbeat();

    startTaskPolling(handleTasks);

    healthCheckLoop();

    logger.info("Collector is running. Press Ctrl+C to stop.");
  } catch (error) {
    logger.error("Failed to start collector", { error });
    process.exit(1);
  }
}

async function shutdown(): Promise<void> {
  logger.info("Shutting down...");

  stopHeartbeat();
  stopTaskPolling();
  await closeBrowser();

  logger.info("Shutdown complete");
  process.exit(0);
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);

main().catch((error) => {
  logger.error("Unhandled error in main", { error });
  process.exit(1);
});

export { main, processTask, handleTasks };