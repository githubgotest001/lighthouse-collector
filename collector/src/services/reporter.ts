import { apiClient } from "./api";
import { config } from "../config";
import { logger } from "../utils";

interface UploadResult {
  success: boolean;
  taskId: number;
  error?: string;
}

export async function uploadReportUncompressed(
  taskId: number,
  taskNo: string,
  report: Record<string, unknown>,
  pageId?: number
): Promise<UploadResult> {
  const reportSize = Buffer.byteLength(JSON.stringify(report), "utf8");
  logger.info("Preparing to upload report", { taskId, taskNo, size: `${(reportSize / 1024).toFixed(1)} KB` });

  try {
    await apiClient.uploadReport({
      task_id: taskId,
      task_no: taskNo,
      client_id: config.client.id!,
      report,
      page_id: pageId,
    });

    logger.info("Report uploaded successfully", { taskId, taskNo });
    return { success: true, taskId };
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : "Unknown error";
    logger.error("Failed to upload report", { taskId, error: errorMessage });
    return { success: false, taskId, error: errorMessage };
  }
}

export default { uploadReportUncompressed };
