from pathlib import Path
import os,platform,subprocess
assert platform.machine().lower() in ('amd64','x86_64')
base=Path(os.environ['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe'
r=subprocess.run([str(base),'-products','*','-requires','Microsoft.VisualStudio.Component.VC.Tools.ARM64','-property','installationPath'],check=True,text=True,capture_output=True)
dirs=[Path(s.strip()) for s in r.stdout.splitlines() if s.strip()]
found=[b for d in dirs for b in d.glob('VC/Tools/MSVC/*/bin/Hostx64/arm64/cl.exe') if b.is_file() and b.with_name('link.exe').is_file()]
print('Approved x64 Windows image has ARM64 MSVC compiler+linker:',bool(found))
assert found
