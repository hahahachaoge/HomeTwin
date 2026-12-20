"""Exercise only disposable sessions on the local V3 server."""
from http.cookiejar import CookieJar
import json,time,urllib.request as http,urllib.error
base='http://127.0.0.1:8785'
def client():
    c=http.build_opener(http.HTTPCookieProcessor(CookieJar()))
    def query(**event):
        req=http.Request(base+('/event' if event else '/state'),data=json.dumps(event).encode() if event else None,headers={'Content-Type':'application/json'})
        return json.load(c.open(req,timeout=60))
    return query
a,b=client(),client()
for path in ['/','/web/app.js','/web/style.css','/web/icons.js','/web/A171.png','/web/dim.webp','/web/light.webp']:
    assert http.urlopen(base+path).status==200
assert a()['status']=='needs_confirmation'
assert a(text='确认客厅无人')['status']=='ok'
assert b()['status']=='needs_confirmation'
x=a(text='书房学习两小时，30分钟后客厅有人休息，60分钟后书房无人')
assert x['plan']['stages']==3 and x['state']['workflow_status']=='ok'
assert len(x['integration']['nodes'])==9 and not x['integration']['cloud']
assert x['integration']['mcp']=='Streamable HTTP'
args=dict(apply=True,revision=x['state']['revision'],plan_id=x['plan']['id'],event_id='test')
q=a(**args)
assert q['status']=='applied' and len(q['state']['receipts'])==4
assert q['state']['full_commit']=='committed' and x['can_confirm'] and a()['status'] in ('applied','ok')
assert a(**args)['duplicate']
assert a(play=True)['state']['playing']
for _ in range(25):
    time.sleep(.4)
    q=a()
    if q['state']['minute']>=5:break
assert q['state']['minute']==5 and not q['state']['playing'] and q['status']=='needs_confirmation'
assert q['state']['rooms']['living']['sample_id']=='D186'
assert {t['tool'] for t in q['state']['log']}=={'get_home_state','get_radar_observation','control_light','control_ac','get_execution_feedback','advance_environment'}
assert all(r['real_device_calls']==0 for r in q['state']['receipts'])
print('HTTP: 7 assets, session isolation, 3 stages, 4 receipts, retry, auto-stop',q['state']['minute'],q['state']['spent'])
assert a(text='确认客厅有人')['status']=='ok'
a(text='人工接管')
for text in ['不要恢复自动控制','可以恢复自动控制吗？','继续学习']:
    assert a(text=text)['state']['manual']
assert not a(text='恢复自动控制')['state']['manual']
assert b()['state']['minute']==0
print('HTTP: takeover and isolation PASS')
if __name__=='__main__' and '--llm' in __import__('sys').argv:
    x=b(text='客厅想打个盹',llm=True)
    print(x['state']['parser'],x['state']['mind']['needs']['living']['mode'],x['status'])
    assert x['state']['mind']['needs']['living']['mode']=='rest' and x['status']=='needs_confirmation'

