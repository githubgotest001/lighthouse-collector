import puppeteer, { Browser } from "puppeteer";
import lighthouse from "lighthouse";
import { config } from "../config";
import { logger } from "../utils";
import { Task, generateLighthouseConfig, buildChromeArgs, buildLighthouseCommand } from "./api";

let browser: Browser | null = null;

async function getBrowser(task?: Task): Promise<Browser> {
  if (!browser || !browser.connected) {
    logger.info("Launching Chrome browser...");
    const chromeArgs = task ? buildChromeArgs(task) : config.collector.chromeFlags;
    browser = await puppeteer.launch({
      headless: true,
      args: chromeArgs,
    });
    logger.info("Chrome browser launched");
  }
  return browser;
}

// runLighthouseSimple executes Lighthouse with a fully-structured config object passed
// as the 3rd argument (config parameter), NOT spread into flags. This ensures
// Lighthouse's internal validation sees consistent formFactor/screenEmulation settings.

export async function runLighthouseSimple(url: string, task?: Task): Promise<Record<string, unknown>> {
  const browserInstance = await getBrowser(task);

  try {
    // Generate config BEFORE logging so the logged command matches what actually runs
    const lighthouseConfig = task
      ? generateLighthouseConfig(task)
      : {
          extends: "lighthouse:default",
          settings: {
            onlyCategories: ["performance", "accessibility", "best-practices", "seo"],
            disableFullPageScreenshot: true,
            formFactor: "desktop" as const,
            screenEmulation: {
              width: 1920,
              height: 1080,
              deviceScaleFactor: 1,
              mobile: false,
              disabled: false,
            },
          },
        };

    // Log the effective Lighthouse configuration
    const commandStr = buildLighthouseCommand(url, task, lighthouseConfig);
    logger.info(`Lighthouse config:\n${commandStr}`);

    const result = await lighthouse(
      url,
      {
        port: parseInt(new URL(browserInstance.wsEndpoint()!).port, 10),
        output: "json",
        logLevel: "info",
      },
      lighthouseConfig,
    );

    if (!result) {
      throw new Error("Lighthouse returned null result");
    }

    // 只返回 lhr，不返回 artifacts 和 report
    const lhr = result.lhr as unknown as Record<string, unknown>;
    const lhrSize = Buffer.byteLength(JSON.stringify(lhr), 'utf8');
    const perfScore = (lhr.categories as Record<string, { score?: number }> | undefined)?.performance?.score;
    logger.info("Lighthouse completed", {
      url,
      performanceScore: perfScore ? Math.round(perfScore * 100) : 0,
      lhrSize: `${(lhrSize / 1024).toFixed(1)} KB`,
    });

    return lhr;
  } catch (error) {
    logger.error("Lighthouse error", { url, error });
    throw error;
  }
}

export async function closeBrowser(): Promise<void> {
  if (browser) {
    await browser.close();
    browser = null;
    logger.info("Chrome browser closed");
  }
}

export default { runLighthouseSimple, closeBrowser };