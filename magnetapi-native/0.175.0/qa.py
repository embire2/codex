"""Use publicly downloadable, pinned Node and launcher bytes in a fresh per-platform user prefix."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,platform,shutil,subprocess,sys,tarfile,tempfile,urllib.request
control=Path(__file__).resolve().parent
plan=json.loads((control/'plan.json').read_text())
def digest(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def download(url,p,sha,limit):
 n=0
 with urllib.request.urlopen(url,timeout=45) as r,p.open('wb') as f:
  assert r.url==url
  while b:=r.read(1024*1024):
   n+=len(b);assert n<=limit;f.write(b)
 assert digest(p)==sha
if os.environ.get('CIRCLE_SHA1'):
 assert os.environ['CIRCLE_BRANCH']==plan['branch'] and os.environ['CIRCLE_SHA1']==os.environ['MAGNET_REVIEWED_REVISION']
system='darwin' if sys.platform=='darwin' else 'linux'
arch='arm64' if platform.machine().lower() in {'arm64','aarch64'} else 'x64'
targets=['arm64','x64'] if system=='darwin' and arch=='arm64' else [arch]
checks=[]
for cpu in targets:
 k=system+'-'+cpu;spec=plan['installAcceptance'][k]
 if system=='darwin' and cpu=='x64' and arch=='arm64':
  if subprocess.run(['/usr/bin/arch','-x86_64','/usr/bin/true']).returncode:subprocess.run(['/usr/sbin/softwareupdate','--install-rosetta','--agree-to-license'],check=True,timeout=200)
 with tempfile.TemporaryDirectory(prefix='magnet-cli-release-') as raw:
  root=Path(raw);home=root/'profile';home.mkdir();prefix=root/'npm-global';prefix.mkdir()
  (home/'user-npmrc').touch();(home/'global-npmrc').touch()
  archive=root/'node-archive';download(spec['nodeUrl'],archive,spec['nodeSha256'],80_000_000)
  with tarfile.open(archive) as tf:tf.extractall(root,filter='data')
  node=root/('node-v22.22.1-'+k)/'bin/node';npm=node.parent.parent/'lib/node_modules/npm/bin/npm-cli.js'
  wrapper=root/'codexapi-codexclaude-2.0.53.tgz';download(plan['url'],wrapper,plan['wrapperSha256'],1_000_000)
  child={'HOME':str(home),'PATH':str(node.parent)+os.pathsep+'/usr/bin:/bin:/usr/sbin:/sbin','TMPDIR':str(root),'NPM_CONFIG_PREFIX':str(prefix),'NPM_CONFIG_CACHE':str(home/'cache'),'NPM_CONFIG_USERCONFIG':str(home/'user-npmrc'),'NPM_CONFIG_GLOBALCONFIG':str(home/'global-npmrc'),'NPM_CONFIG_REGISTRY':'https://registry.npmjs.org/','NPM_CONFIG_FETCH_RETRIES':'0','NPM_CONFIG_FUND':'false','NPM_CONFIG_AUDIT':'false','CODEXCLAUDE_SKIP_COMMAND_ALIASES':'1','TERM':'dumb'}
  def run(args):return subprocess.check_output(list(map(str,args)),cwd=home,env=child,text=True,stderr=subprocess.STDOUT,timeout=250)
  assert run([node,'-p','process.platform+"-"+process.arch']).strip()==k
  run([node,npm,'install','--global','--include=optional',wrapper])
  pkg=prefix/'lib/node_modules/@codexapi/codexclaude';cli=pkg/'bin/codexclaude.js';alias=pkg/('node_modules/@codexapi/coderx-'+k)
  assert json.loads((pkg/'package.json').read_text())['version']=='2.0.53'
  assert json.loads((alias/'package.json').read_text())['version']=='2.0.53-'+k
  exe=alias/'vendor'/spec['triple']/'bin/codex';assert digest(exe)==spec['binarySha256']
  assert '2.0.53' in run([node,cli,'--version']) and '0.175.0' in run([exe,'--version'])
  help_text=subprocess.check_output([str(exe),'--help'],env=child|{'CODEXCLAUDE_MANAGED':'1'},text=True,timeout=20)
  assert 'CoderX' in help_text
  checks.append({'platform':k,'launcher':'2.0.53','native':'0.175.0','binarySha256':spec['binarySha256'],'actualBinaryLaunched':True,'rossetta':system=='darwin' and cpu=='x64' and arch=='arm64'})
print(json.dumps({'verifiedFreshHostedInstall':True,'utc':datetime.now(timezone.utc).isoformat(),'tests':checks}))
