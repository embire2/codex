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
 env.update(HOME=t,WINEPREFIX=str(root/'wine'),WINEDEBUG='-all')
 for command in (['wineboot','--init'],['wine','cmd','/c','echo ARM64_CMD'],['wine',str(win),'--version']):
  r=subprocess.run(command,cwd=root,env=env,capture_output=True,text=True,errors='replace',timeout=145)
  output=(r.stdout+r.stderr).strip()
  print(' '.join(command[:1]),'exit',r.returncode,output[-500:],flush=True)
  assert r.returncode==0
  if command[0]=='wine' and '--version' in command:assert '0.175.0' in output
