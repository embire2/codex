from pathlib import Path
import os,shutil,subprocess,sys,tempfile
source=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='magnet-native-qa-') as temp:
 root=Path(temp)
 for sub in ('scripts','test'): (root/sub).mkdir()
 for name in ('hosted-native.js','native-runtime.js'):shutil.copy2(source/name,root/'scripts'/name)
 shutil.copy2(source/'hosted-native.test.js',root/'test/hosted-native.test.js')
 shutil.copy2(source/'fixture-package.json',root/'package.json')
 env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','HOME','SYSTEMROOT','TEMP','TMP','PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMDATA','USERPROFILE','COMSPEC','LOCALAPPDATA','APPDATA','LANG','TMPDIR','PROCESSOR_ARCHITECTURE'}}
 env.update(NPM_CONFIG_USERCONFIG=str(root/'empty-npmrc'),NPM_CONFIG_GLOBALCONFIG=str(root/'empty-global'),NPM_CONFIG_REGISTRY='https://registry.npmjs.org/',NPM_CONFIG_CACHE=str(root/'npm-cache'),NPM_CONFIG_FUND='false',NPM_CONFIG_AUDIT='false')
 (root/'empty-npmrc').touch();(root/'empty-global').touch()
 npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
 assert npm and shutil.which('node')
 subprocess.run(['node','--version'],env=env,check=True)
 cmd=[npm,'test']
 if os.name=='nt': cmd=[os.environ['COMSPEC'],'/d','/c',subprocess.list2cmdline(cmd)]
 subprocess.run(cmd,cwd=root,env=env,check=True,timeout=100)
