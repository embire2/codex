"""Small, credential-free experiment. Never builds the main client or advertises a release."""
from pathlib import Path
from datetime import datetime,timezone
import base64,gzip,hashlib,io,json,os,platform,shutil,subprocess,sys,tarfile,time,urllib.request
c=Path(__file__).resolve().parent;p=json.loads((c/'plan.json').read_text());t=p['transport'];root=Path.cwd().resolve()
phase=os.environ['MAGNET_BUILD_PHASE'];assert phase in {'warm','complete'} and os.environ['CIRCLE_BRANCH']==p['branch']
assert os.environ['MAGNET_REVIEWED_REVISION']==os.environ['CIRCLE_SHA1'] and os.environ['CIRCLE_WORKFLOW_ID']
assert os.name=='nt' and platform.machine().lower() in ['amd64','x86_64']
store=root/'.managed-checkpoint';project=root/'small-cargo';project.mkdir();(project/'src').mkdir();cargo=Path(root.anchor)/'mt';cargo.mkdir()
env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMDATA','COMSPEC','LOCALAPPDATA','APPDATA','PROCESSOR_ARCHITECTURE','ALLUSERSPROFILE'}}
for name in ['home','temp','rustup']:(root/('probe-'+name)).mkdir()
env.update(HOME=str(root/'probe-home'),USERPROFILE=str(root/'probe-home'),CARGO_HOME=str(cargo),RUSTUP_HOME=str(root/'probe-rustup'),TEMP=str(root/'probe-temp'),TMP=str(root/'probe-temp'),CARGO_NET_GIT_FETCH_WITH_CLI='true',GIT_TERMINAL_PROMPT='0')
def digest(file):
 with file.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def fetch(url,output,limit):
 with urllib.request.urlopen(url,timeout=30) as resp,output.open('xb') as out:
  assert resp.geturl()==url
  while block:=resp.read(1024*1024):
   assert out.tell()+len(block)<=limit;out.write(block)
def invoke(argv,timeout=120):
 res=subprocess.run(argv,cwd=project,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
 if res.returncode:raise RuntimeError(f'{Path(argv[0]).name} returned {res.returncode}: {res.stdout[-1200:]}')
 return res.stdout
def touch_sources():
 # Cached Git dependencies are checked out anew on the next VM. Keep timestamps deterministic.
 for item in (cargo/'git'/'checkouts').rglob('*'):
  if '.git' not in item.parts and item.is_file():os.utime(item,(946684800,946684800))
 for item in [project/'Cargo.toml',project/'Cargo.lock',project/'src/lib.rs']:os.utime(item,(946684800,946684800))
def progress(s):print(s,flush=True)
progress('Starting '+phase+' with no build credentials')
setup=root/'rustup-init.exe';fetch(t['rustup']['url'],setup,35_000_000);assert digest(setup)==t['rustup']['sha256']
invoke([setup,'-y','--no-modify-path','--profile','minimal','--default-toolchain','none'])
env['PATH']=str(cargo/'bin')+os.pathsep+next(v for k,v in env.items() if k.upper()=='PATH')
# cargo/rustc are absolute to avoid any machine-wide compiler substitution.
rustbin=cargo/'bin'/'rustup.exe';cargoexe=cargo/'bin'/'cargo.exe';rustc=cargo/'bin'/'rustc.exe'
invoke([rustbin,'toolchain','install','1.99.1','--profile','minimal'],timeout=220);env['RUSTUP_TOOLCHAIN']='1.99.1'
assert '1.99.1' in invoke([rustc,'--version'])
(project/'Cargo.toml').write_text('[package]\nname="transport-proof"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nitoa="=1.0.17"\nnucleo-matcher={git="https://github.com/helix-editor/nucleo.git",rev="4253de9faabb4e5c6d81d946a5e35a90f87347ee"}\n')
(project/'src/lib.rs').write_text('pub fn sample(n: u8) -> String { itoa::Buffer::new().format(n).to_string() }\n')
if phase=='warm':
 store.mkdir();invoke([cargoexe,'generate-lockfile']);shutil.copy2(project/'Cargo.lock',store/'Cargo.lock')
else:shutil.copy2(store/'Cargo.lock',project/'Cargo.lock')
invoke([cargoexe,'fetch','--locked'],timeout=160);touch_sources()
record={'branch':p['branch'],'revision':os.environ['CIRCLE_SHA1'],'workflow':os.environ['CIRCLE_WORKFLOW_ID'],'compiler':invoke([rustc,'--version']).strip(),'git':p['source']['commit'],'checkout':str(root),'run':os.environ['MAGNET_CI_PIPELINE_ID']}
if phase=='warm':
 # Ordinary vendor binary test: all three checks use only the temporary synthetic native home.
 stock=root/'stock.tgz';fetch(t['stockUrl'],stock,500_000_000)
 assert t['stockIntegrity']=='sha512-'+base64.b64encode(hashlib.file_digest(stock.open('rb'),'sha512').digest()).decode()
 with tarfile.open(stock) as tf:
  name='package/vendor/x86_64-pc-windows-msvc/bin/codex.exe';member=tf.getmember(name);assert member.isfile()
  exe=root/'vendor-codex.exe'
  with exe.open('xb') as out:shutil.copyfileobj(tf.extractfile(member),out,1024*1024)
 assert '0.175.0' in invoke([exe,'--version'])
 env['CODEXCLAUDE_MANAGED']='1';env['CODEX_HOME']=env['HOME'];env['CODEX_DISABLE_UPDATE_CHECK']='1'
 helpout=invoke([exe,'--help'])
 status=subprocess.run([exe,'login','status'],cwd=project,env=env,text=True,capture_output=True,timeout=20)
 signed='codexclaude login' in (status.stdout+status.stderr).casefold()
 upstream='openai' in helpout.casefold() or 'codex' in helpout.casefold() and 'coderx' not in helpout.casefold()
 del env['CODEXCLAUDE_MANAGED']
 progress(json.dumps({'vendorNative':'0.175.0','realManagedSignInRedirect':signed,'nativeUpstreamBranding':upstream,'signedInByTest':False}))
 build=invoke([cargoexe,'build','--lib','--release','--locked','-vv'],timeout=120)
 assert 'Compiling nucleo-matcher ' in build and 'Compiling itoa ' in build and 'Compiling transport-proof ' in build
 target=store/'mini-target.tgz'
 with target.open('xb') as fp,gzip.GzipFile(fileobj=fp,mode='wb',compresslevel=1,mtime=0) as compressed,tarfile.open(fileobj=compressed,mode='w|',format=tarfile.PAX_FORMAT) as tf:
  tf.add(project/'target',arcname='target')
 progress('Preparing bounded incompressible chunks for the inter-worker transport test')
 marks={}
 for n in range(t['chunkCount']):
  file=store/f'compiler-chunk-{n:02d}.bin'
  with file.open('xb') as fp:
   for _ in range(t['chunkBytes']//(4*1024*1024)):fp.write(os.urandom(4*1024*1024))
  assert file.stat().st_size==t['chunkBytes']
  marks[file.name]=digest(file)
 marks[target.name]=digest(target);marks['Cargo.lock']=digest(store/'Cargo.lock')
 (store/'receipt.json').write_text(json.dumps({'record':record,'files':marks,'vendor':{'redirect':signed,'upstreamBranding':upstream}}))
 progress(json.dumps({'transportPayloadReady':True,'bytes':t['chunkCount']*t['chunkBytes'],'chunks':t['chunkCount']}))
else:
 receipt=json.loads((store/'receipt.json').read_text());assert receipt['record']==record
 for name,sha in receipt['files'].items():assert digest(store/name)==sha
 with tarfile.open(store/'mini-target.tgz') as tf:tf.extractall(project,filter='data')
 build=invoke([cargoexe,'build','--lib','--release','--locked','-vv'],timeout=120)
 cargo_names=['itoa','nucleo-matcher','transport-proof'];fresh={n:('Fresh '+n+' ' in build and 'Compiling '+n+' ' not in build) for n in cargo_names}
 progress(json.dumps({'transportRestored':True,'verifiedBytes':t['chunkCount']*t['chunkBytes'],'verifiedChunks':t['chunkCount'],'verifiedWholeCargoTargetDigest':True,'freshCrates':fresh,'vendor':receipt['vendor']}))
 assert all(fresh.values()),build[-3500:]
