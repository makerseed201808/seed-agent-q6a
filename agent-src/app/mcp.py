"""极简 MCP 客户端（Streamable HTTP），给云端大脑接外部工具用。

config.json 里的 "mcp_servers"，例如：
  {"name": "联网搜索", "url": "https://dashscope.aliyuncs.com/api/v1/mcps/WebSearch/mcp", "auth": "cloud_key"}
auth = "cloud_key" 表示用云端大模型的 API Key 鉴权（阿里云百炼的 MCP 服务都这样）；
也可以写 "headers": {"Authorization": "Bearer xxx"} 自定义。
"""
import json
import urllib.request

TIMEOUT = 15
MAX_RESULT = 3000  # 工具结果最多交给大模型的字数


class MCPServer:
    def __init__(self, conf, cloud_key=""):
        self.name = conf.get("name") or conf["url"]
        self.url = conf["url"]
        self.headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if conf.get("auth") == "cloud_key" and cloud_key:
            self.headers["Authorization"] = "Bearer " + cloud_key
        self.headers.update(conf.get("headers") or {})
        self.session = None
        self.tools = []
        self._id = 0

    def _rpc(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            self._id += 1
            msg["id"] = self._id
        h = dict(self.headers)
        if self.session:
            h["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(self.url, data=json.dumps(msg, ensure_ascii=False).encode(), headers=h)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            self.session = r.headers.get("Mcp-Session-Id") or self.session
            raw = r.read().decode("utf-8", "replace")
        if notify or not raw.strip():
            return None
        if "text/event-stream" in (r.headers.get("Content-Type") or ""):  # SSE：取最后一条带 result/error 的 data
            datas = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
            raw = next((d for d in reversed(datas) if '"result"' in d or '"error"' in d), datas[-1] if datas else "{}")
        resp = json.loads(raw)
        if "error" in resp:
            raise RuntimeError(f"MCP {self.name}: {resp['error']}")
        return resp.get("result")

    def connect(self):
        self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                 "clientInfo": {"name": "seed-agent", "version": "1.0"}})
        try:
            self._rpc("notifications/initialized", notify=True)
        except Exception:
            pass
        self.tools = (self._rpc("tools/list") or {}).get("tools", [])
        return self.tools

    def call(self, tool, args):
        res = self._rpc("tools/call", {"name": tool, "arguments": args}) or {}
        parts = [c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"]
        text = "\n".join(parts) or json.dumps(res, ensure_ascii=False)
        return text[:MAX_RESULT]


class MCPHub:
    """把多个 MCP 服务的工具合并成 OpenAI function 格式。连不上的服务跳过。"""

    def __init__(self, confs, cloud_key=""):
        self.servers, self.route, self.labels, self.schemas, self.errors = [], {}, {}, [], []
        for conf in confs or []:
            if not conf.get("enabled", True):
                continue
            s = MCPServer(conf, cloud_key)
            try:
                for t in s.connect():
                    self.route[t["name"]] = s
                    self.labels[t["name"]] = s.name
                    self.schemas.append({"type": "function", "function": {
                        "name": t["name"], "description": t.get("description", "")[:500],
                        "parameters": t.get("inputSchema") or {"type": "object", "properties": {}}}})
                self.servers.append(s)
            except Exception as e:
                self.errors.append(f"{s.name}: {e}")
                print(f"[mcp] {s.name} 连接失败：{e!r}", flush=True)

    def has(self, name):
        return name in self.route

    def call(self, name, args):
        try:
            return self.route[name].call(name, args)
        except Exception as e:
            return f"工具 {name} 调用失败：{e}"
