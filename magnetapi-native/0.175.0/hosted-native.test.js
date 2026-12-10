import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import os from "node:os";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { fetchNativeArchive, installHostedNative } from "../scripts/hosted-native.js";
import { nativeTarget } from "../scripts/native-runtime.js";

const npmCli = process.env.npm_execpath || [
  path.resolve(path.dirname(process.execPath), "../lib/node_modules/npm/bin/npm-cli.js"),
  path.join(path.dirname(process.execPath), "node_modules/npm/bin/npm-cli.js"),
  "/usr/share/nodejs/npm/bin/npm-cli.js",
].find(existsSync);
assert.ok(npmCli, "The npm CLI is required for real native installation tests.");
process.env.npm_execpath = npmCli;
const source = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
function fixture() {
  const dir = mkdtempSync(path.join(os.tmpdir(), "managed-native-qa-"));
  const wrapper = path.join(dir, "wrapper"), pkg = path.join(dir, "pkg");
  mkdirSync(wrapper); mkdirSync(pkg);
  const manifest = JSON.parse(readFileSync(path.join(source, "package.json"), "utf8"));
  const target = nativeTarget(manifest);
  const provenance = { source: { tag: target.sourceTag, sha256: target.sourceSha256 }, patchSha256: target.brandingPatchSha256 };
  writeFileSync(path.join(pkg, "package.json"), JSON.stringify({ name: manifest.name, version: target.version }));
  writeFileSync(path.join(pkg, "provenance.json"), JSON.stringify(provenance));
  const bin = path.join(pkg, "vendor", target.triple, "bin");
  mkdirSync(bin, { recursive: true });
  writeFileSync(path.join(bin, target.id.startsWith("win32") ? "codex.exe" : "codex"), "test", { mode: 0o755 });
  const file = execFileSync(process.execPath, [process.env.npm_execpath, "pack", "--ignore-scripts", "--pack-destination", dir, "--silent"], { cwd: pkg, encoding: "utf8" }).trim();
  const data = readFileSync(path.join(dir, file));
  const asset = { bytes: data.length, sha256: createHash("sha256").update(data).digest("hex") };
  manifest.managedRuntime.hostedNative = { [target.id]: asset };
  writeFileSync(path.join(wrapper, "package.json"), JSON.stringify(manifest));
  const request = async (url, options) => {
    assert.equal(url, "https://codexapi.pro/downloads/codexapi-codexclaude-" + target.version + ".tgz");
    assert.equal(options.redirect, "error");
    return new Response(data, { headers: { "content-length": String(data.length) } });
  };
  return { dir, wrapper, manifest, target, asset, request, data };
}

test("two simultaneous installs use the approved archive and leave a working runtime for subsequent starts", async () => {
  const f = fixture();
  try {
    const options = { request: f.request };
    const [one, two] = await Promise.all([
      installHostedNative(f.wrapper, f.manifest, f.target, options),
      installHostedNative(f.wrapper, f.manifest, f.target, options),
    ]);
    assert.deepEqual(one, two);
    assert.equal(readFileSync(one.executable, "utf8"), "test");
    await installHostedNative(f.wrapper, f.manifest, f.target, { request: () => assert.fail("already installed") });
    assert.deepEqual(readdirSync(path.join(f.wrapper, "node_modules", "@codexapi")), ["coderx-" + f.target.id]);
  } finally { rmSync(f.dir, { recursive: true, force: true }); }
});

test("an interrupted or changed download leaves no runtime and is safe to retry", async () => {
  const f = fixture();
  try {
    const corrupted = Buffer.from(f.data); corrupted[4] ^= 1;
    for (const data of [corrupted, f.data.subarray(0, 5), Buffer.concat([f.data, Buffer.from("x")])]) {
      await assert.rejects(installHostedNative(f.wrapper, f.manifest, f.target, {
        request: async () => new Response(data), unpack: () => assert.fail("Unverified data must never be unpacked"),
      }), /verification|approved size/);
      assert.deepEqual(readdirSync(path.join(f.wrapper, "node_modules", "@codexapi")), []);
    }
    const ok = await installHostedNative(f.wrapper, f.manifest, f.target, { request: f.request });
    assert.equal(readFileSync(ok.executable, "utf8"), "test");
  } finally { rmSync(f.dir, { recursive: true, force: true }); }
});
