import json
from contextlib import asynccontextmanager
import httpx2
from mcp.client import ClientSession
from mcp.client.streamable_http import streamable_http_client

def unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("输入含重复字段")
    return data


def require(valid, msg):
    if not valid:
        raise ValueError(msg)


@asynccontextmanager
async def session_for(port, token):
    headers = {"Authorization": "Bearer " + token} if token else {}
    async with httpx2.AsyncClient(headers=headers, timeout=25, trust_env=False) as http:
        async with streamable_http_client(
            f"http://127.0.0.1:{port}/mcp", http_client=http
        ) as streams:
            async with ClientSession(streams[0], streams[1]) as client:
                await client.initialize()
                yield client


