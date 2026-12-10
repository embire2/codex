import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const TARGET_TRIPLES = {
  "linux-x64": "x86_64-unknown-linux-musl",
  "linux-arm64": "aarch64-unknown-linux-musl",
  "darwin-x64": "x86_64-apple-darwin",
  "darwin-arm64": "aarch64-apple-darwin",
  "win32-x64": "x86_64-pc-windows-msvc",
  "win32-arm64": "aarch64-pc-windows-msvc",
};

export function nativePlatform(platform = process.platform, arch = process.arch) {
  const id = `${platform}-${arch}`;
  return Object.hasOwn(TARGET_TRIPLES, id) ? id : null;
}

export function nativeTarget(manifest, platform = process.platform, arch = process.arch) {
  const id = nativePlatform(platform === "android" ? "linux" : platform, arch);
  if (!id) return null;
  const retained = manifest.managedRuntime.retained;
  const usesRetainedRuntime = retained.platforms.includes(id);
  const release = usesRetainedRuntime ? retained : manifest.managedRuntime;
  return {
    id,
    alias: `@codexapi/coderx-${id}`,
    triple: TARGET_TRIPLES[id],
    version: `${release.packageVersion}-${id}`,
    upstreamVersion: release.upstreamVersion,
    sourceTag: release.sourceTag,
    sourceSha256: release.sourceSha256,
    brandingPatchSha256: release.brandingPatchSha256,
    usesRetainedRuntime,
  };
}

export function resolveNativeInstallation(root, manifest, target) {
  if (!target || manifest.optionalDependencies?.[target.alias] !== `npm:${manifest.name}@${target.version}`) {
    throw new Error("Unsupported native package");
  }
  const require = createRequire(path.join(root, "package.json"));
  const filename = require.resolve(`${target.alias}/package.json`);
  return validateNativeDirectory(path.dirname(filename), manifest, target);
}

export function validateNativeDirectory(nativeRoot, manifest, target) {
  const native = JSON.parse(readFileSync(path.join(nativeRoot, "package.json"), "utf8"));
  const provenance = JSON.parse(readFileSync(path.join(nativeRoot, "provenance.json"), "utf8"));
  if (native.name !== manifest.name || native.version !== target.version ||
      provenance.source?.tag !== target.sourceTag || provenance.source?.sha256 !== target.sourceSha256 ||
      provenance.patchSha256 !== target.brandingPatchSha256) {
    throw new Error("Native release mismatch");
  }
  const name = target.id.startsWith("win32-") ? "codex.exe" : "codex";
  const executable = path.join(nativeRoot, "vendor", target.triple, "bin", name);
  if (!existsSync(executable)) throw new Error("Native executable missing");
  return { platform: target.id, executable };
}
