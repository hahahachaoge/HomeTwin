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
frames=[]
c=client()
start=c(text="确认客厅无人")
assert start["status"]=="ok"
for i,t in enumerate(["书房学习","书房休息，灯光不超过30%","人工接管","不要恢复自动控制","恢复自动控制"]):
    x=c(text=t)
    assert x["state"]["manual"]==(i in (2,3))
    if i<2:
        assert x["status"]=="ok"
        x=c(apply=True,revision=x["state"]["revision"],plan_id=x["plan"]["id"])
        assert x["status"]=="applied" and len(x["state"]["receipts"])==4*(i+1)
    if i==4: assert x["status"]=="ok"
    frames.append(dict(msg=t,result=x))
from pathlib import Path
Path("web/replay.json").write_text(json.dumps(frames,ensure_ascii=False,separators=(",",":")),encoding="utf8")
