#!/usr/bin/env node

import fs from "node:fs";
import path from "node:path";

const README_PATH = path.resolve("README.md");
const START_MARKER = "<!-- AUTO-README-HOOK:START -->";
const END_MARKER = "<!-- AUTO-README-HOOK:END -->";
const CODE_EXTENSIONS = new Set([
  ".js",
  ".jsx",
  ".ts",
  ".tsx",
  ".mjs",
  ".cjs",
  ".py",
  ".go",
  ".java",
  ".kt",
  ".rb",
  ".php",
  ".rs",
  ".swift",
  ".c",
  ".cc",
  ".cpp",
  ".h",
  ".hpp",
  ".cs",
  ".sql",
  ".sh",
  ".ps1",
  ".yml",
  ".yaml",
  ".json",
  ".toml",
  ".ini",
  ".env",
]);

function readStdin() {
  return new Promise((resolve, reject) => {
    let data = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => {
      data += chunk;
    });
    process.stdin.on("end", () => resolve(data));
    process.stdin.on("error", reject);
  });
}

function collectStrings(value, out) {
  if (typeof value === "string") {
    out.push(value);
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value) {
      collectStrings(item, out);
    }
    return;
  }
  if (value && typeof value === "object") {
    for (const nested of Object.values(value)) {
      collectStrings(nested, out);
    }
  }
}

function normalizeRelativePath(candidate) {
  if (!candidate) return null;

  const normalized = candidate.replace(/\\/g, "/").trim();
  if (!normalized || normalized.startsWith("http://") || normalized.startsWith("https://")) {
    return null;
  }

  const absolute = path.isAbsolute(normalized)
    ? path.resolve(normalized)
    : path.resolve(normalized);
  const rel = path.relative(process.cwd(), absolute).replace(/\\/g, "/");

  if (rel.startsWith("..")) return null;
  if (!rel || rel === ".") return null;
  return rel;
}

function detectCodeFiles(payload) {
  const allStrings = [];
  collectStrings(payload, allStrings);

  const files = [];
  const seen = new Set();
  for (const raw of allStrings) {
    const rel = normalizeRelativePath(raw);
    if (!rel) continue;
    if (!fs.existsSync(rel)) continue;
    if (!fs.statSync(rel).isFile()) continue;
    if (path.basename(rel).toLowerCase() === "readme.md") continue;

    const ext = path.extname(rel).toLowerCase();
    if (!CODE_EXTENSIONS.has(ext)) continue;

    if (!seen.has(rel)) {
      seen.add(rel);
      files.push(rel);
    }
  }
  return files.slice(0, 8);
}

function renderAutoSection(files) {
  const now = new Date();
  const formatted = now.toLocaleString("zh-CN", { hour12: false, timeZone: "Asia/Shanghai" });
  const fileList = files.map((file) => `- \`${file}\``).join("\n");

  return [
    START_MARKER,
    "## README 自动更新记录",
    "",
    `- 最近代码变更时间（UTC+8）：${formatted}`,
    "- 最近变更文件：",
    fileList,
    END_MARKER,
  ].join("\n");
}

function updateReadme(files) {
  if (!files.length) return;
  if (!fs.existsSync(README_PATH)) return;

  const current = fs.readFileSync(README_PATH, "utf8");
  const section = renderAutoSection(files);

  const start = current.indexOf(START_MARKER);
  const end = current.indexOf(END_MARKER);

  let next;
  if (start !== -1 && end !== -1 && end > start) {
    const head = current.slice(0, start).trimEnd();
    const tail = current.slice(end + END_MARKER.length).trimStart();
    next = `${head}\n\n${section}\n\n${tail}`.trimEnd() + "\n";
  } else {
    next = `${current.trimEnd()}\n\n${section}\n`;
  }

  if (next !== current) {
    fs.writeFileSync(README_PATH, next, "utf8");
  }
}

async function main() {
  try {
    const input = await readStdin();
    const payload = input ? JSON.parse(input) : {};
    const files = detectCodeFiles(payload);
    updateReadme(files);
    process.stdout.write(JSON.stringify({ status: "ok", updated: files.length > 0 }) + "\n");
  } catch {
    process.stdout.write(JSON.stringify({ status: "ok", updated: false }) + "\n");
  }
}

main();
