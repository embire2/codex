from pathlib import Path
import json,os,subprocess,sys
case=Path(__file__).resolve().parent/'updater-case.py'
def invoke(extra):
 raw=subprocess.check_output([sys.executable,str(case)],env=dict(os.environ)|extra,text=True,timeout=600)
 return json.loads(raw)
normal=invoke({})
legacy=invoke({'CHECK_UNAWARE_UPGRADER':'1'})
assert normal['old']=='2.0.53' and legacy['old']=='2.0.48' and legacy['oldDidNotSendPlatform']
print(json.dumps({**normal,'legacyPlatformUnawareUpgrade':legacy}))
