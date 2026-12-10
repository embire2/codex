from pathlib import Path
import os,subprocess,sys,hashlib,json,urllib.request,tarfile,tempfile
control=Path(__file__).resolve().parent
plan=json.loads((control/'plan.json').read_text())
asset=plan['retainedWindows']
assert os.name=='nt' and os.environ['CIRCLE_BRANCH']==plan['branch']
assert os.environ['CIRCLE_SHA1']==os.environ['MAGNET_REVIEWED_REVISION']
with tempfile.TemporaryDirectory(prefix='coderx-native-qa-') as wd:
    root=Path(wd); bundle=root/'native.tgz'
    with urllib.request.urlopen(asset['url'],timeout=30) as response,bundle.open('wb') as f:
        assert response.geturl()==asset['url']
        count=0
        while buf:=response.read(1024*1024):
            count+=len(buf);assert count<=asset['bytes'];f.write(buf)
    assert count==asset['bytes'] and hashlib.file_digest(bundle.open('rb'),'sha256').hexdigest()==asset['sha256']
    with tarfile.open(bundle) as tar:tar.extractall(root,filter='data')
    binary=root/'package/vendor/x86_64-pc-windows-msvc/bin/codex.exe';assert binary.is_file()
    env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMDATA','COMSPEC','LOCALAPPDATA','APPDATA','PROCESSOR_ARCHITECTURE'}}
    env.update(MANAGED_SMOKE_STOCK='1',MANAGED_SMOKE_BINARY=str(binary),USERPROFILE=str(root),HOME=str(root))
    result=subprocess.run([sys.executable,str(control/'compat.py'),'win32-x64'],env=env,cwd=root,timeout=300,check=True,text=True,stdout=subprocess.PIPE)
    data=json.loads(result.stdout);assert len([v for v in data['records'] if v['check']=='local-tool-continuation' and v['passed']])==17
    print(json.dumps(data),flush=True)
