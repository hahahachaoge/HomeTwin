import hmac,json,secrets,threading,time
import anyio,uvicorn
from mcp.server import MCPServer
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from channel import session_for

import os,logging
logging.getLogger('httpx2').setLevel(logging.WARNING)
logging.getLogger('mcp').setLevel(logging.WARNING)
PORT=int(os.environ.get('HT32_MCP_PORT',8786))
TOKEN=secrets.token_urlsafe(32)
active={}
lock=threading.Lock()
server=None
mcp=MCPServer('HomeTwin ENV-6',version='3.2.0')

def invoke(name,params):
    args={k:v for k,v in params.items() if v is not None}
    return active[args['home_id']].call(name,args)

@mcp.tool()
def get_home_state(home_id:str,init:bool=False)->dict:
    return invoke('get_home_state',locals())

@mcp.tool()
def get_radar_observation(home_id:str,room:str,expected_revision:int)->dict:
    return invoke('get_radar_observation',locals())

@mcp.tool()
def control_ac(home_id:str,room:str,expected_revision:int,command_id:str,plan_id:str,power:bool,setpoint:int|None=None)->dict:
    return invoke('control_ac',locals())

@mcp.tool()
def control_light(home_id:str,room:str,expected_revision:int,command_id:str,plan_id:str,brightness:int)->dict:
    return invoke('control_light',locals())

@mcp.tool()
def advance_environment(home_id:str,expected_revision:int,command_id:str,minutes:int)->dict:
    return invoke('advance_environment',locals())

@mcp.tool()
def get_execution_feedback(home_id:str,command_id:str)->dict:
    return invoke('get_execution_feedback',locals())

class Guard(BaseHTTPMiddleware):
    async def dispatch(self,request,call_next):
        if request.headers.get('origin') or not hmac.compare_digest(request.headers.get('authorization',''),'Bearer '+TOKEN):
            return Response(status_code=403)
        return await call_next(request)

def start():
    global server
    with lock:
        if server and server.started:return
        app=mcp.streamable_http_app(stateless_http=True,json_response=True,host='127.0.0.1')
        app.add_middleware(Guard)
        logging.getLogger().setLevel(logging.WARNING)
        server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=PORT,access_log=False,log_level='warning'))
        thread=threading.Thread(target=server.run,daemon=True)
        thread.start()
        for _ in range(150):
            if server.started:return
            if not thread.is_alive():break
            time.sleep(.02)
        raise RuntimeError('MCP 服务启动失败，请检查 8786 端口')

async def transact(home,oracle,work):
    active[home]=oracle
    try:
        async with session_for(PORT,TOKEN) as client:
            async def remote(name,params):
                result=await client.call_tool(name,params)
                if result.is_error:raise ValueError('MCP 工具失败 '+name)
                value=result.structured_content
                if value is None:value=json.loads(result.content[0].text)
                return value.get('result',value)
            def send(name,params):
                return anyio.from_thread.run(remote,name,params)
            try:
                return await anyio.to_thread.run_sync(work,send),None
            except Exception as error:
                return None,error
    finally:
        active.pop(home,None)

def execute(home,oracle,work):
    start()
    try:
        out,error=anyio.run(transact,home,oracle,work)
    except Exception as exc:
        raise RuntimeError('MCP 会话异常，本轮已回滚') from exc
    if error:raise error
    return out
