"""Local V3 workflow runner. Each session has an independent ENV-6 fixture."""
import json,sys,sqlite3,secrets,hashlib,mimetypes,threading,time,uuid,re
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from http.cookies import SimpleCookie
from core import initial, handle, render
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'Environment_MCP_6'))
from reference import Oracle
import transport32,workflow32
from llm.adapter import available
DB=ROOT/'full.sqlite'
def run(sid,event=None,db=DB):
    e=dict(event or {})
    con=sqlite3.connect(db,timeout=45)
    try:
        with con:
            con.execute('begin immediate')
            con.execute('create table if not exists sessions(sid text primary key,body text,playing int)')
            row=con.execute('select body from sessions where sid=?',(sid,)).fetchone()
            s,fixture=json.loads(row[0]) if row else (initial(),{})
            if e.pop('tick',False):
                if not s['playing']:return render(s)
                e={'advance':5}
            if e.get('reset') is True:
                if len(e)!=1:raise ValueError('重置需单独提交')
                s,fixture=initial(),{}
                e={}
            if 'home_id' not in s:s.update(home_id=uuid.uuid4().hex,updated=time.time())
            o=Oracle()
            o.homes=fixture
            eid=e.pop('event_id',None)
            digest=hashlib.sha256(json.dumps(e,sort_keys=True).encode()).hexdigest()
            if eid:
                if not isinstance(eid,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,64}',eid):raise ValueError('事件编号错误')
                for ident,old in s['seen']:
                    if ident==eid:
                        if digest!=old:raise ValueError('事件编号冲突')
                        out=render(s);out['duplicate']=True;return out
            def call(name,**args):
                reply=transport[0](name,dict(home_id=s['home_id'],**args))
                if reply.get('simulated') is not True or reply.get('home_id')!=s['home_id'] or not reply['ok']:raise ValueError(reply['error']['code'])
                s['log']=(s['log']+[dict(tool=name,revision=reply['revision'],minute=reply['minute'])])[-36:]
                return reply
            transport=[]
            def process(send):
                transport.append(send)
                return handle(s,e,call)
            if e or not s['rooms']:
                out=transport32.execute(s['home_id'],o,process)
            else:
                out=render(s)
            out['integration']=dict(version='3.2',qwen=available,workflow='V31_Full',nodes=workflow32.steps,cloud=False,mcp='Streamable HTTP')

            if eid:s['seen']=(s['seen']+[[eid,digest]])[-256:]
            con.execute('insert or replace into sessions values(?,?,?)',(sid,json.dumps([s,o.homes],ensure_ascii=False,allow_nan=False),int(s['playing'])))
            return out
    finally:con.close()
def playback():
    while True:
        time.sleep(5)
        if not DB.exists():continue
        with sqlite3.connect(DB) as c: rows=c.execute('select sid from sessions where playing=1').fetchall()
        for sid, in rows:
            try:run(sid,{'tick':True})
            except Exception as exc:
                print('播放已中止',type(exc).__name__)
                run(sid,{'play':False})
class Handler(BaseHTTPRequestHandler):
    def reply(self,obj,status=200,ctype='application/json; charset=utf-8'):
        data=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',ctype)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(data)))
        if hasattr(self,'new'):self.send_header('Set-Cookie','ht32full='+self.new+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000')
        self.end_headers()
        self.wfile.write(data)
    def dispatch(self,post):
        host='127.0.0.1:'+str(self.server.server_port)
        if self.headers.get('Host')!=host or self.headers.get('Origin','http://'+host)!='http://'+host:return self.send_error(403)
        path=self.path.split('?')[0]
        if not post and path!='/state':
            f=ROOT/('web/index.html' if path=='/' else path.lstrip('/'))
            if not f.resolve().is_relative_to(ROOT/'web') or not f.is_file():return self.send_error(404)
            return self.reply(f.read_bytes(),ctype=mimetypes.guess_type(str(f))[0] or 'application/octet-stream')
        try:
            ck=SimpleCookie(self.headers.get('Cookie','')).get('ht32full')
            if ck and re.fullmatch('[a-f0-9]{64}',ck.value):cookie=ck.value
            else:cookie=self.new=secrets.token_hex(32)
            event={}
            if post:
                if path!='/event' or self.headers.get_content_type()!='application/json':return self.send_error(400)
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=8192:raise ValueError('请求大小错误')
                event=json.loads(self.rfile.read(size))
                if not isinstance(event,dict) or not event or 'tick' in event:raise ValueError('无效事件')
            self.reply(run(hashlib.sha256(cookie.encode()).hexdigest(),event))
        except (ValueError,RuntimeError,TypeError,KeyError) as exc:self.reply({'error':str(exc)},400)
    def do_POST(self):self.dispatch(True)
    def do_GET(self):self.dispatch(False)
if __name__=='__main__':
    transport32.start()
    server=ThreadingHTTPServer(('127.0.0.1',8785),Handler)
    threading.Thread(target=playback,daemon=True).start()
    print('http://127.0.0.1:8785/',flush=True)
    server.serve_forever()
