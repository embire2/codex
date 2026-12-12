"""Build one real Windows x64 runtime on a dedicated bounded Free CircleCI VM."""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import zipfile
import compiler_cache
from concurrent.futures import ThreadPoolExecutor

CONTROL = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
PLATFORM = "win32-x64"
TARGET = "x86_64-pc-windows-msvc"
DEADLINE = time.monotonic() + 54 * 60
assert sys.version_info >= (3,12) and sys.platform == "win32" and platform.machine().lower() in {"amd64","x86_64"}
assert os.environ["CIRCLE_BRANCH"] == "magnetapi/coderx-0175-win-pack-recovery-20261212"
assert os.environ["CIRCLE_SHA1"] == os.environ["MAGNET_REVIEWED_REVISION"]
assert int(os.environ["MAGNET_FREE_CREDIT_RESERVE"]) >= 5000
assert int(os.environ["MAGNET_ARTIFACT_RETENTION_DAYS"]) == 30

PUBLIC = {"PATH", "Path", "SystemRoot", "WINDIR", "COMSPEC", "PATHEXT", "ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA", "APPDATA", "PROCESSOR_ARCHITECTURE", "ProgramData", "SystemDrive", "ALLUSERSPROFILE", "CommonProgramFiles", "CommonProgramFiles(x86)", "ProgramW6432", "CIRCLE_SHA1",
          "CIRCLE_BRANCH","CIRCLE_WORKFLOW_ID","CIRCLE_WORKFLOW_JOB_ID","CIRCLE_BUILD_NUM","MAGNET_CI_PIPELINE_ID"}
PUBLIC = {key.upper() for key in PUBLIC}
ENV = {k:v for k,v in os.environ.items() if k.upper() in PUBLIC}
assert platform.version().split(".")[2].isdigit() and int(platform.version().split(".")[2]) >= 17763
HOME = ROOT / ".build-home"
TMP = ROOT / ".build-temp"
for path in (HOME, TMP):
    path.mkdir(exist_ok=False,mode=0o700)
ENV_FILE = ROOT / ".build-env"
PATH_FILE = ROOT / ".build-path"
for path in (ENV_FILE, PATH_FILE, HOME / ".npmrc", HOME / "global.npmrc"):
    path.touch(exist_ok=False,mode=0o600)
ENV.update(HOME=str(HOME),USERPROFILE=str(HOME),RUNNER_TEMP=str(TMP),TMPDIR=str(TMP),
    GITHUB_WORKSPACE=str(ROOT),GITHUB_ENV=str(ENV_FILE),GITHUB_PATH=str(PATH_FILE),TEMP=str(TMP),TMP=str(TMP),
    CARGO_HOME=str(Path(ROOT.anchor) / "mc"),RUSTUP_HOME=str(HOME/".rustup"),RUSTUP_TOOLCHAIN="1.99.1",
    CARGO_BUILD_JOBS="3",CARGO_NET_GIT_FETCH_WITH_CLI="true",TARGET=TARGET,RUSTUP_INIT_SKIP_PATH_CHECK="yes",CI="true",
    CARGO_PROFILE_RELEASE_LTO="false",CARGO_PROFILE_RELEASE_CODEGEN_UNITS="16",
    CARGO_PROFILE_RELEASE_OPT_LEVEL="1",CARGO_PROFILE_RELEASE_DEBUG="0",CARGO_PROFILE_RELEASE_STRIP="symbols",
    AWS_LC_SYS_NO_JITTER_ENTROPY="1",GIT_TERMINAL_PROMPT="0",GIT_CONFIG_NOSYSTEM="1",
    GIT_CONFIG_COUNT="1",GIT_CONFIG_KEY_0="core.longpaths",GIT_CONFIG_VALUE_0="true",
    NPM_CONFIG_USERCONFIG=str(HOME/".npmrc"),NPM_CONFIG_GLOBALCONFIG=str(HOME/"global.npmrc"))
assert len(ENV["CARGO_HOME"])<=5
Path(ENV["CARGO_HOME"]).mkdir(exist_ok=False)

def run(args, cwd=ROOT, capture=False):
    wait = DEADLINE - time.monotonic()
    assert wait > 0
    executable = shutil.which(args[0], path=ENV["PATH"])
    assert executable, args[0]
    return subprocess.run([executable, *args[1:]], cwd=cwd, env=ENV, stdin=subprocess.DEVNULL, check=True,
                          timeout=wait, text=True, stdout=subprocess.PIPE if capture else None).stdout

def apply_env():
    allowed = {"CODEX_BWRAP_SHA256","STABLE_GIT_COMMIT","INCLUDE","LIB","LIBPATH","PATH",
               "UCRTVersion","UniversalCRTSdkDir","VCINSTALLDIR","VCToolsInstallDir","WindowsLibPath",
               "WindowsSdkBinPath","WindowsSdkDir","WindowsSDKLibVersion","WindowsSDKVersion",
               "CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER","CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_RUSTFLAGS"}
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        name,value=line.split("=",1)
        assert name in allowed, name
        ENV[name]=value

build_spec = importlib.util.spec_from_file_location("managed_prepare", CONTROL / "prepare_native.py")
build = importlib.util.module_from_spec(build_spec)
build_spec.loader.exec_module(build)

# The earlier Windows compiler succeeded; npm rejected a double-loaded configuration.
# Exercise npm on this worker before consuming the checked-out compiler objects.
fixture=TMP/"pack-preflight";fixture.mkdir();(fixture/"package.json").write_text('{"name":"magnetapi-pack-probe","version":"1.0.0"}')
out=TMP/"pack-output";out.mkdir();npmcmd=Path(shutil.which("npm.cmd",path=ENV["PATH"]));node=shutil.which("node",path=ENV["PATH"]);npm_js=npmcmd.parent/"node_modules/npm/bin/npm-cli.js"
assert node and npm_js.is_file()
test=subprocess.run([node,str(npm_js),"pack","--ignore-scripts","--json","--pack-destination",str(out)],cwd=fixture,env=ENV,capture_output=True,text=True,timeout=60)
if test.returncode:
    print("Windows npm preflight",test.returncode,(test.stdout+" "+test.stderr)[-1000:],flush=True);test.check_returncode()
assert (out/"magnetapi-pack-probe-1.0.0.tgz").is_file()
print("Windows npm packaging preflight passed.",flush=True)
layer_data=json.loads((CONTROL/"recovered-layers.json").read_text())
workspace=ROOT/".managed-checkpoint";workspace.mkdir()
def fetch_checked(item):
    p,x=item
    assert x["name"].startswith(("band-0/chunk-","metadata/receipt.json"))
    dest=p/x["name"];assert dest.resolve().is_relative_to(p.resolve())
    got=build.download(x["url"],dest,expected_sha=x["sha256"],limit=x["bytes"])
    assert got==x["bytes"]
pool=ThreadPoolExecutor(max_workers=4)
downloads=[pool.submit(fetch_checked,(workspace/f"part-{n}",chunk)) for n,layer in enumerate(layer_data["layers"],1) for chunk in layer]

run([sys.executable,str(CONTROL/"prepare_native.py"),"prepare",PLATFORM])
installer = ROOT / "rustup-init.exe"
bootstrap = json.loads((CONTROL/"rustup-bootstrap-compute.json").read_text())[PLATFORM]
build.download(bootstrap["url"], installer, expected_sha=bootstrap["sha256"], limit=35_000_000)
installer.chmod(0o700)
run([str(installer),"-y","--no-modify-path","--profile","minimal","--default-toolchain","none"])
ENV["PATH"]=str(Path(ENV["CARGO_HOME"])/"bin")+os.pathsep+(ENV.get("PATH") or ENV.pop("Path"))
run(["rustup","set","auto-self-update","disable"])
run(["rustup","toolchain","install","1.99.1","--profile","minimal"])
run(["rustup","target","add","--toolchain","1.99.1",TARGET])
compiler=run(["rustc","--version"],capture=True).strip()
assert compiler.startswith("rustc 1.99.1 ")
run(["pwsh.exe","-NoProfile","-File",str(ROOT/".github/actions/setup-msvc-env/setup-msvc-env.ps1"),"-Target",TARGET,"-HostArch","x64"])
apply_env()
version=run([sys.executable,".github/scripts/rusty_v8_bazel.py","resolved-v8-crate-version"],capture=True).strip()
assert version=="152.2.0"
profile="ptrcomp_sandbox_release"
archive="rusty_v8_"+profile+"_"+TARGET+".lib.gz"
binding="src_binding_"+profile+"_"+TARGET+".rs"
sums="rusty_v8_"+profile+"_"+TARGET+".sha256"
home=ROOT/".rusty-v8"
home.mkdir()
repo="https://github.com/openai/codex/releases/download/rusty-v8-v"+version+"/"
checks={parts[1]:parts[0] for line in
        (ROOT/"third_party/v8/rusty_v8_152_2_0_release_manifests.sha256").read_text().splitlines()
        if len(parts:=line.split())==2}
build.download(repo+sums,home/sums,expected_sha=checks[sums],limit=10_000)
checks={p[1]:p[0] for line in (home/sums).read_text().splitlines() if len(p:=line.split())==2}
assert set(checks)=={archive,binding}
for name in (archive,binding):
    build.download(repo+name,home/name,expected_sha=checks[name])
ENV.update(RUSTY_V8_ARCHIVE=str(home/archive),RUSTY_V8_SRC_BINDING_PATH=str(home/binding))
# Recover only source-authenticated compiler output from earlier stages of this workflow.
phase=int(os.environ["MAGNET_STAGE"]);assert phase==4
workspace=ROOT/".managed-checkpoint";workspace.mkdir(exist_ok=True)
source_date=946684800;cargo=Path(ENV["CARGO_HOME"]);target=ROOT/"codex-rs/target"
identity={"revision":ENV["CIRCLE_SHA1"],"workflow":ENV["CIRCLE_WORKFLOW_ID"],"pipeline":ENV["MAGNET_CI_PIPELINE_ID"],"target":TARGET,"compiler":compiler,"cwd":str(ROOT),"lock":build.PLAN["normalizedLockSha256"],"patch":build.PLAN["patchSha256"],"msvc":ENV["VCToolsInstallDir"],"os":platform.version()}
args=["cargo","build","--locked","--release","--target",TARGET,"--bin","codex","--package","codex-cli"]
ordered=json.loads((CONTROL/"native-branding-changes.json").read_text())["changes"]
for file in [ROOT/e["path"] for e in ordered]+[ROOT/"codex-rs/Cargo.lock",home/binding,home/archive]:
    os.utime(file,(source_date,source_date))
# Public registry and Git data are fetched again on each clean VM. Touch only actual
# Git worktree files. Skip .git directories before traversal, including nested V8 repositories.
run(["cargo","fetch","--quiet","--locked","--target",TARGET],cwd=ROOT/"codex-rs")
for start,dirs,files in os.walk(cargo/"git"/"checkouts"):
    dirs[:]=[s for s in dirs if s!=".git"]
    for name in files:
        f=Path(start)/name
        if name!=".git" and not f.is_symlink():os.utime(f,(source_date,source_date))
for pending in downloads:pending.result()
pool.shutdown()
old_identity=layer_data["identity"]
assert old_identity["revision"]=="bd8927cd4469a2c86b60a1a12d6e5612f04b007d" and old_identity["pipeline"]=="e162c523-ebc8-4465-b8e7-b00c36dd2875"
for k in ("target","compiler","lock","cwd","patch","msvc","os"):assert identity[k]==old_identity[k],k
for n in range(1,phase):
    compiler_cache.restore(target,workspace/f"part-{n}",old_identity)
baseline=compiler_cache.names(target)
print(json.dumps({"restoredStages":phase-1,"restoredCompilerObjects":len(baseline)}),flush=True)
binary=ROOT/"codex-rs"/"target"/TARGET/"release"/"codex.exe"
# A completed prior stage includes the linked binary with its compiler objects.
# Cargo still verifies the complete dependency graph before the final tests.
run(args,cwd=ROOT/"codex-rs")
diag=ROOT/"managed-diagnostics";diag.mkdir(exist_ok=True)
with zipfile.ZipFile(diag/"recoverable-native.zip","x",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
    z.write(binary,"codex.exe")
(diag/"raw-native-receipt.json").write_text(json.dumps({"sha256":build.sha(binary),"bytes":binary.stat().st_size,"commit":ENV["CIRCLE_SHA1"],"pipeline":ENV["MAGNET_CI_PIPELINE_ID"]}))
run([sys.executable,str(CONTROL/"native_smoke.py"),PLATFORM])
shutil.copy2(ROOT/"native-smoke.json",diag/"native-smoke.json")
run([sys.executable,str(CONTROL/"prepare_native.py"),"pack",PLATFORM])
artifacts=ROOT/"managed-artifacts"
members=sorted(artifacts.iterdir())
assert len(members)==3
with zipfile.ZipFile(artifacts/f"coderx-0175-{PLATFORM}.zip","x",compression=zipfile.ZIP_STORED) as bundle:
    for part in members:
        bundle.write(part,part.name)
print(json.dumps({"platform":PLATFORM,"job":ENV["CIRCLE_WORKFLOW_JOB_ID"],"allPassed":True}))
