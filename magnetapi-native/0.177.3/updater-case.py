"""Exercise the supported Windows auto-updater with a real npm/Node, real release bytes and synthetic account."""
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import hashlib,json,os,shutil,subprocess,sys,tempfile,threading,urllib.request
here=Path(__file__).resolve().parent
plan=json.loads((here/'plan.json').read_text())
assert os.name=='nt' and os.environ['CIRCLE_BRANCH']==plan['branch'] and os.environ['CIRCLE_SHA1']==os.environ['MAGNET_REVIEWED_REVISION']
old,new,old_sha,new_sha,native=[plan[k] for k in ['oldLauncher','newLauncher','oldSha256','newSha256','newWindowsNative']]
legacy=os.environ.get('CHECK_UNAWARE_UPGRADER')=='1'
if legacy:
    assert new=='2.0.55';old='2.0.48';old_sha=plan['legacyOldSha256']
url=lambda v:'https://codexapi.pro/downloads/codexapi-codexclaude-'+v+'.tgz'
sig=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
assert old!='' and new!='' and old!=new and old_sha!=new_sha and len(old_sha)==len(new_sha)==64
node=Path(shutil.which('node')).resolve()
npm=next((p for p in [node.parent/'node_modules/npm/bin/npm-cli.js',*(Path(b)/'node_modules/npm/bin/npm-cli.js' for b in os.environ['PATH'].split(os.pathsep))] if p.is_file()),None)
assert npm and node.is_file()
with tempfile.TemporaryDirectory(prefix='coderx-upgrade-') as tmp:
    t=Path(tmp); home=t/'user';prefix=t/'prefix';cache=t/'cache';proj=t/'project'
    for folder in [home/'.codexclaude',home/'.codex/sessions',prefix,cache,proj]:folder.mkdir(parents=True)
    for fname in ['npmrc-user','npmrc-global']:(t/fname).touch()
    archive=t/(old+'.tgz')
    with urllib.request.urlopen(url(old),timeout=25) as response:
        assert response.geturl()==url(old);data=response.read(1000000);assert len(data)<1000000
    archive.write_bytes(data);assert sig(archive)==old_sha
    config=home/'.codexclaude/config.json';history=home/'.codex/sessions/chat.jsonl';toml=home/'.codex/config.toml';fixture=proj/'customer.file'
    record={'version':old,'username':'synthetic-owned-fixture','serviceId':'magnetapi','serviceLabel':'MagnetAPI.org','apiOrigin':'https://api.magnetapi.org','model':'claude-opus-5-5','customOwnedByUser':{'keep':True},'loggedInAt':'2026-11-10T10:00:00Z'}
    config.write_text(json.dumps(record)+'\n');history.write_text('{"fixture":"saved turn"}\n')
    toml.write_text('custom_user_setting = "preserve-me"\n[mcp_servers.fixture]\ncommand = "qa-local-mcp"\n[model_providers.other]\nname="Unrelated provider"\nbase_url="https://example.invalid/v1"\n[tui]\ntheme = "light"\n')
    fixture.write_text('Existing project data must survive.\n')
    before={p:sig(p) for p in [config,history,toml,fixture]}
    phase={'digest':new_sha};calls=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            parsed=urlsplit(self.path)
            if parsed.path!='/api/v1/codexclaude/version':self.send_error(404);return
            query=parse_qs(parsed.query);current=query['current'][0];calls.append({'current':current,'platform':query.get('platform',[None])[0]})
            assert self.headers.get('Authorization') is None
            content=json.dumps({'latestVersion':new,'minimumVersion':new,'updateRequired':current!=new,'hostedTarballSha256':phase['digest']}).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
    origin='http://127.0.0.1:'+str(server.server_port)
    shim=t/'controlled-fetch.mjs'
    shim.write_text("""const original=globalThis.fetch;
globalThis.fetch=(input,...options)=>{
 const url=new URL(input);
 if(url.origin===process.env.QA_VERSION_ORIGIN) return original(input,...options);
 if(url.href==='https://registry.npmjs.org/@codexapi%2Fcodexclaude/latest') return Promise.resolve(Response.json({version:process.env.QA_OLD_VERSION}));
 if(url.href==='https://api.magnetapi.org/api/v1/wallet/status') return Promise.resolve(Response.json({walletBalancePreciseUsd:'5.00'}));
 const permitted=new Set([process.env.QA_NEW_URL,process.env.QA_NEW_URL+'.sha256','https://codexapi.pro/downloads/codexapi-codexclaude-2.0.53-win32-x64.tgz','https://codexapi.pro/downloads/codexapi-codexclaude-2.0.55-win32-x64.tgz']);
 if(permitted.has(url.href))return original(input,...options);
 throw new Error('Outside the isolated update test: '+url.origin+url.pathname);
};""")
    env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','PROGRAMDATA','PROCESSOR_ARCHITECTURE','COMMONPROGRAMFILES','COMMONPROGRAMFILES(X86)','TEMP','TMP','APPDATA','LOCALAPPDATA'}}
    env.update(HOME=str(home),USERPROFILE=str(home),NPM_CONFIG_PREFIX=str(prefix),NPM_CONFIG_CACHE=str(cache),NPM_CONFIG_USERCONFIG=str(t/'npmrc-user'),NPM_CONFIG_GLOBALCONFIG=str(t/'npmrc-global'),NPM_CONFIG_REGISTRY='https://registry.npmjs.org/',NPM_CONFIG_FETCH_RETRIES='0',NPM_CONFIG_AUDIT='false',NPM_CONFIG_FUND='false',NPM_CONFIG_UPDATE_NOTIFIER='false',CODEXCLAUDE_SKIP_COMMAND_ALIASES='1',CODEXCLAUDE_API_ORIGIN=origin,QA_VERSION_ORIGIN=origin,QA_OLD_VERSION=old,QA_NEW_URL=url(new),NODE_OPTIONS='--import='+shim.as_uri(),npm_execpath=str(npm),TERM='dumb')
    npm_probe = t / 'npm-pack-probe'
    npm_probe.mkdir()
    (npm_probe / 'package.json').write_text('{"name":"magnetapi-pack-check","version":"1.0.0"}')
    def pack_check(global_config):
        probe_env = dict(env, NPM_CONFIG_GLOBALCONFIG=str(global_config))
        probe_env.pop('NODE_OPTIONS', None)
        return subprocess.run([str(node), str(npm), 'pack', '--ignore-scripts', '--json'], cwd=npm_probe, env=probe_env, capture_output=True, text=True, timeout=45)
    shared_config = pack_check(t/'npmrc-user')
    separate_config = pack_check(t/'npmrc-global')
    assert separate_config.returncode == 0 and (npm_probe/'magnetapi-pack-check-1.0.0.tgz').is_file()
    first_error = shared_config.stdout + '\n' + shared_config.stderr
    pack_diagnosis = {'sameConfigExit':shared_config.returncode,'doubleLoading': 'double-loading config' in first_error.lower(), 'separateConfigExit':separate_config.returncode}
    def run(name,args,extra=None,expected=0):
        result=subprocess.run(list(map(str,args)),cwd=proj,env=env|dict(extra or {}),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=360)
        if result.returncode!=expected:
            raise RuntimeError(name+' returned '+str(result.returncode)+': '+result.stdout[-1700:])
        return result.stdout
    installed=prefix/'node_modules/@codexapi/codexclaude';cli=installed/'bin/codexclaude.js';version=lambda:json.loads((installed/'package.json').read_text())['version']
    try:
        run('install old release',[node,npm,'install','--global','--include=optional',archive])
        assert version()==old
        args=[node,cli,'start','--help']
        stopped=run('mandatory gate',args,expected=1)
        assert old in stopped and new in stopped and 'required' in stopped.lower() and all(sig(p)==v for p,v in before.items())
        phase['digest']='0'*64
        rejected=run('false digest',args,{'CODEXCLAUDE_AUTO_UPDATE':'1'},expected=1)
        assert 'checksum mismatch' in rejected.lower() and version()==old and all(sig(p)==v for p,v in before.items())
        phase['digest']=new_sha
        completed=run('approved upgrade',args,{'CODEXCLAUDE_AUTO_UPDATE':'1'})
        assert version()==new and 'Restarting' in completed and 'CoderX' in completed,completed[-1500:]
        assert json.loads(config.read_text())==(record|{'version':new})
        assert sig(history)==before[history] and sig(fixture)==before[fixture] and all(v in toml.read_text() for v in ['qa-local-mcp','Unrelated provider','preserve-me','light'])
        exe=installed/'node_modules/@codexapi/coderx-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe';assert exe.is_file()
        models=json.loads((config.parent/'model_catalog.json').read_text())['models']
        public=[m for m in models if m['visibility']=='list']
        assert len(public)==18 and public[2]['slug']=='astra6-3'
        assert [x['effort'] for x in public[2]['supported_reasoning_levels']]==['low','medium','high','xhigh']
        actual=run('native version' ,[exe,'--version']).strip()
        assert native in actual,actual
        assert {r['current'] for r in calls}=={old,new} and all(r['platform']==(None if legacy and r['current']==old else 'win32-x64') for r in calls)
        print(json.dumps({'windowsMandatoryUpgrade':True,'old':old,'new':new,'native':actual,'archiveSha256':new_sha,'reopened':True,'oldBlocked':True,'invalidShaRejected':True,'historyAndMcpPreserved':True,'publicDownloadUrl':url(new),'modelCount':len(public),'npmPackDiagnosis':pack_diagnosis,'noProductionCredentials':True,'oldDidNotSendPlatform':legacy}))
    finally:server.shutdown();server.server_close()
