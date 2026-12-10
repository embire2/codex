import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { createWriteStream, existsSync } from "node:fs";
import { mkdir, mkdtemp, rename, rm } from "node:fs/promises";
import path from "node:path";
import { Readable, Transform } from "node:stream";
import { pipeline } from "node:stream/promises";
import { validateNativeDirectory, resolveNativeInstallation } from "./native-runtime.js";

const HOST = "https://codexapi.pro/downloads/";
const MAX_BYTES = 400 * 1024 * 1024;

function archiveLocation(target, asset) {
  if (!target || !/^\d+\.\d+\.\d+-(linux|darwin|win32)-(x64|arm64)$/.test(target.version) ||
      !asset || !Number.isSafeInteger(asset.bytes) || asset.bytes <= 0 || asset.bytes > MAX_BYTES ||
      !/^[0-9a-f]{64}$/.test(asset.sha256)) throw new Error("No approved hosted runtime for this platform.");
  return HOST + "codexapi-codexclaude-" + target.version + ".tgz";
}

export async function fetchNativeArchive(file, target, asset, request = fetch) {
  const url = archiveLocation(target, asset);
  const response = await request(url, { redirect: "error", signal: AbortSignal.timeout(600_000) });
  if (!response.ok || !response.body || (response.url && response.url !== url)) {
    throw new Error("Could not download the approved native runtime.");
  }
  const advertised = response.headers.get("content-length");
  if (advertised !== null && Number(advertised) !== asset.bytes) throw new Error("Native archive has an incorrect length.");
  let size = 0;
  const hash = createHash("sha256");
  const check = new Transform({
    transform(chunk, encoding, next) {
      size += chunk.length;
      if (size > asset.bytes) return next(new Error("Native archive exceeds the approved size."));
      hash.update(chunk);
      next(null, chunk);
    },
  });
  await pipeline(Readable.fromWeb(response.body), check, createWriteStream(file, { flags: "wx", mode: 0o600 }));
  if (size !== asset.bytes || hash.digest("hex") !== asset.sha256) {
    throw new Error("Native archive verification failed. Please retry the installation.");
  }
}

function unpackOffline(archive, stage) {
  const npm = process.env.npm_execpath;
  if (!npm || !path.isAbsolute(npm) || !existsSync(npm)) throw new Error("Run setup through npm to install the native runtime.");
  const metadata = path.join(stage, "package");
  const result = spawnSync(process.execPath, [npm, "install", "--prefix", metadata, "--offline", "--ignore-scripts",
    "--omit=optional", "--omit=dev", "--no-audit", "--no-fund", "--no-package-lock", "--global=false", archive], {
    cwd: stage, env: { ...process.env, npm_config_global: "false", npm_config_update_notifier: "false" },
    encoding: "utf8", timeout: 300000, windowsHide: true,
  });
  if (result.error || result.status !== 0) throw new Error("npm could not unpack the verified native runtime.");
  return path.join(metadata, "node_modules", "@codexapi", "codexclaude");
}

export async function installHostedNative(root, manifest, target, { request = fetch, unpack = unpackOffline } = {}) {
  try { return resolveNativeInstallation(root, manifest, target); }
  catch (error) { if (error.code !== "MODULE_NOT_FOUND") throw error; }
  const asset = manifest.managedRuntime.hostedNative?.[target.id];
  archiveLocation(target, asset);
  const scope = path.join(root, "node_modules", "@codexapi");
  await mkdir(scope, { recursive: true });
  const stage = await mkdtemp(path.join(scope, ".native-install-"));
  try {
    const archive = path.join(stage, "native.tgz");
    await fetchNativeArchive(archive, target, asset, request);
    const unpacked = await unpack(archive, stage);
    validateNativeDirectory(unpacked, manifest, target);
    const destination = path.join(scope, "coderx-" + target.id);
    try { await rename(unpacked, destination); }
    catch (error) {
      if (!["EEXIST", "ENOTEMPTY", "EPERM"].includes(error.code) || !existsSync(destination)) throw error;
    }
    return resolveNativeInstallation(root, manifest, target);
  } finally { await rm(stage, { recursive: true, force: true }); }
}
