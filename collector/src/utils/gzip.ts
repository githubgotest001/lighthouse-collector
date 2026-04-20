import { gzipSync } from "zlib";

export function compressGzip(data: string | object): Buffer {
  const jsonString = typeof data === "string" ? data : JSON.stringify(data);
  return gzipSync(Buffer.from(jsonString));
}

export function isGzipBuffer(buffer: Buffer): boolean {
  return buffer.length >= 2 && buffer[0] === 0x1f && buffer[1] === 0x8b;
}