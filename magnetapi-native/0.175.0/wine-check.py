from pathlib import Path
import base64,hashlib,json,os,platform,shutil,subprocess,tarfile,tempfile,urllib.request
assert platform.machine()=='aarch64'
plan=json.loads((Path(__file__).parent/'plan.json').read_text())
spec=next(i for i in plan['platforms'] if i['id']=='win32-arm64')
with tempfile.TemporaryDirectory() as t:
 root=Path(t);bundle=root/'upstream.tgz'
 with urllib.request.urlopen(spec['tarball'],timeout=45) as src,bundle.open('wb') as out:shutil.copyfileobj(src,out,1024*1024)
 with bundle.open('rb') as f:assert 'sha512-'+base64.b64encode(hashlib.file_digest(f,'sha512').digest()).decode()==spec['integrity']
 with tarfile.open(bundle) as f:
  f.extractall(root,filter='data')
 win=root/'package/vendor'/spec['target']/'bin/codex.exe';assert win.exists()
 env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','DISPLAY','XAUTHORITY','TMPDIR')}
 env.update(HOME=t,WINEPREFIX=str(root/'wine'),WINEDEBUG='-all',WINEARCH='win64',WINEDLLOVERRIDES='mscoree,mshtml=',DISPLAY=os.environ['DISPLAY'])
 # Wine forks desktop/background processes that inherit pipe descriptors. Capture via a regular file.
 for ix,command in enumerate((['wine','cmd','/c','echo ARM64_CMD'],['wine',str(win),'--version'])):
  log=root/f'command-{ix}.log'
  with log.open('w+b') as file:
   r=subprocess.run(command,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=file,stderr=file,timeout=160)
  output=log.read_bytes().decode('utf-8',errors='replace').replace('\0','').strip()
  print('Wine command',ix,'exit',r.returncode,output[-600:],flush=True)
  assert r.returncode==0
  if '--version' in command:assert '0.175.0' in output
  else:assert 'ARM64_CMD' in output
 subprocess.run(['wineserver','-k'],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=8)
