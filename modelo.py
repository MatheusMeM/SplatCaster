"""The user's own AI model inside SplatCaster.

Any server with the OpenAI chat-completions API works: Ollama, LM Studio, llama.cpp, vLLM, or a cloud provider's
OpenAI-compatible endpoint. The model gets the same tools as MCP agents (mcp_server.FERRAMENTAS), limited by the
permissions set in the app: reading is always allowed, changing the queue or lists and cancelling jobs are opt-in.
Every tool call goes to the agents log. The settings, API key included, stay in <root>/modelo.json on this PC.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import mcp_server
import splat_runner as R

ARQ = R.ROOT / "modelo.json"
PROVEDORES = [  # atalhos da tela; "outro" é qualquer URL compatível com OpenAI. Os da nuvem pedem chave.
    dict(id="openai", nome="OpenAI (GPT)", url="https://api.openai.com/v1"),
    dict(id="gemini", nome="Google (Gemini)", url="https://generativelanguage.googleapis.com/v1beta/openai"),
    dict(id="anthropic", nome="Anthropic (Claude)", url="https://api.anthropic.com/v1"),
    dict(id="ollama", nome="Ollama", url="http://127.0.0.1:11434/v1"),
    dict(id="lmstudio", nome="LM Studio", url="http://127.0.0.1:1234/v1"),
    dict(id="llamacpp", nome="llama.cpp server", url="http://127.0.0.1:8080/v1"),
    dict(id="vllm", nome="vLLM", url="http://127.0.0.1:8000/v1"),
    dict(id="outro", nome="Other (OpenAI-compatible URL)", url=""),
]
NUVEM = {urllib.parse.urlsplit(p["url"]).hostname for p in PROVEDORES[:3]}
PASSOS = 8  # chamadas de tool por pergunta, no máximo
SISTEMA = ("You control SplatCaster, an app that turns photos and videos into Gaussian splats on this PC with COLMAP (poses, CPU) "
           "and LichtFeld Studio (training, GPU) through a queue. Use the tools to read the real state before you answer or act. "
           "Read the queue before you add a job. The queue runs one GPU job at a time; adding a job never starts it out of turn. "
           "Say what you did and what the tool returned. Answer in the user's language.")


def ler():
    try:
        c = json.loads(ARQ.read_text(encoding="utf8"))
    except (OSError, ValueError):
        c = {}
    if not c.get("url") and R.CFG.get("ask_llm"):  # config antiga do Ask
        c = dict(R.CFG["ask_llm"], **c)
    return c


def publico(c=None):
    c = ler() if c is None else c
    return dict({k: c.get(k) for k in ("url", "model", "pode_mudar", "pode_cancelar")}, tem_chave=bool(c.get("key")))


def salvar(d):
    c = ler()
    url = (d.get("url") or "").strip()
    if url and not url.startswith(("http://", "https://")):
        raise ValueError("the URL must start with http:// or https://")
    if c.get("key") and urllib.parse.urlsplit(url).netloc != urllib.parse.urlsplit(c.get("url") or "").netloc:
        c.pop("key")  # a saved key never follows the settings to another host
    c.update(url=url, model=(d.get("model") or "").strip(), pode_mudar=bool(d.get("pode_mudar")), pode_cancelar=bool(d.get("pode_cancelar")))
    if d.get("key"):
        c["key"] = d["key"].strip()
    if d.get("apagar_chave"):
        c.pop("key", None)
    ARQ.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf8")
    return publico(c)


def _base(url):
    u = url.rstrip("/")
    return u[: -len("/chat/completions")] if u.endswith("/chat/completions") else u


def _http(c, caminho, body=None, timeout=120):
    if not c.get("url"):
        raise RuntimeError("no model set up: open Agents and fill in Your AI model")
    if not c.get("key") and urllib.parse.urlsplit(c["url"]).hostname in NUVEM:
        raise RuntimeError("this provider needs an API key: paste it in Your AI model")
    h = {"Content-Type": "application/json"} | ({"Authorization": "Bearer " + c["key"]} if c.get("key") else {})
    if c.get("key") and urllib.parse.urlsplit(c["url"]).hostname == "api.anthropic.com":  # /models there is the native API
        h |= {"x-api-key": c["key"], "anthropic-version": "2023-06-01"}
    req = urllib.request.Request(_base(c["url"]) + caminho, None if body is None else json.dumps(body).encode(), h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"the model server answered {e.code}: {e.read()[:300].decode('utf8', 'replace')}") from e
    except (OSError, ValueError) as e:
        raise RuntimeError(f"no answer from the model server at {_base(c['url'])}: {e}") from e


def modelos(c=None):
    """Nomes que o servidor oferece (GET /models)."""
    return sorted(m["id"] for m in _http(ler() if c is None else c, "/models", timeout=15).get("data", []))


def completar(c, msgs, tools=None):
    body = dict(model=c.get("model") or "local", messages=msgs, temperature=.2) | (dict(tools=tools) if tools else {})
    return _http(c, "/chat/completions", body)["choices"][0]["message"]


def testar(c=None):
    c = ler() if c is None else c
    t = time.time()
    m = completar(c, [dict(role="user", content="Reply with the single word OK.")])
    return dict(ok=True, resposta=(m.get("content") or "").strip()[:200], ms=round((time.time() - t) * 1000))


def permitidas(c):
    tipos = {"read"} | ({"run"} if c.get("pode_mudar") else set()) | ({"stop"} if c.get("pode_cancelar") else set())
    return [f for f in mcp_server.FERRAMENTAS if f[5] in tipos]


def conversar(D, historico, c=None):
    """historico: [{role: user|assistant, content}]. Devolve {resposta, acoes: [{tool, args, ok, erro}]}."""
    c = ler() if c is None else c
    ok = {f[0] for f in permitidas(c)}
    tools = [dict(type="function", function=dict(name=f[0], description=f[2], parameters=f[3])) for f in permitidas(c)]
    msgs = [dict(role="system", content=SISTEMA)] + [dict(role=m["role"], content=str(m["content"])[:8000])
                                                      for m in historico[-20:] if m.get("role") in ("user", "assistant")]
    acoes, cliente = [], "model:" + (c.get("model") or "local")
    for _ in range(PASSOS):
        m = completar(c, msgs, tools)
        chamadas = m.get("tool_calls") or []
        for i, tc in enumerate(chamadas):  # some servers leave the id out; the tool answer must name the same id
            tc.setdefault("id", f"call_{len(msgs)}_{i}")
        if not chamadas:
            return dict(resposta=(m.get("content") or "").strip(), acoes=acoes)
        msgs.append(dict(role="assistant", content=m.get("content") or "", tool_calls=chamadas))
        for tc in chamadas:
            nome = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            if nome in ok:
                r, erro = mcp_server.chamar(D, nome, args, cliente)
            else:  # tool fora das permissões ou inventada: o modelo recebe o motivo e o log registra
                r, erro = None, f"not allowed: {nome} is off in this app's settings" if nome in mcp_server.POR_NOME else f"unknown tool: {nome}"
                mcp_server.registrar(cliente, nome, args, erro)
            acoes.append(dict(tool=nome, args=args, ok=not erro, erro=erro))
            msgs.append(dict(role="tool", tool_call_id=tc["id"], content=(erro or json.dumps(r, ensure_ascii=False, default=str))[:6000]))
    return dict(resposta=f"Stopped after {PASSOS} tool steps.", acoes=acoes)


if __name__ == "__main__":  # autoteste com um servidor falso compatível com OpenAI; nada de rede externa nem arquivo real
    import tempfile
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from pathlib import Path
    from types import SimpleNamespace

    ARQ = Path(tempfile.mkdtemp()) / "modelo.json"
    mcp_server.LOG = ARQ.with_name("agentes.jsonl")
    pedidos = []

    class Falso(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def responde(self, d):
            b = json.dumps(d).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            self.responde(dict(data=[dict(id="b-model"), dict(id="a-model")]))

        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            pedidos.append((self.headers.get("Authorization"), d))
            nomes = {t["function"]["name"] for t in d.get("tools") or []}
            ultimo = d["messages"][-1]
            if ultimo["role"] == "tool":  # strict like real servers: the answer must match a call of the previous message
                ids = {tc["id"] for tc in d["messages"][-2].get("tool_calls") or []}
                if ultimo.get("tool_call_id") not in ids:
                    self.send_response(400); self.end_headers(); return
                msg = dict(role="assistant", content="done: " + ultimo["content"][:40])
            elif "pause" in ultimo["content"]:
                msg = dict(role="assistant", content=None, tool_calls=[dict(id="c1", type="function", function=dict(name="pause_queue", arguments='{"paused": true}'))])
            elif "queue" in ultimo["content"]:
                msg = dict(role="assistant", content=None, tool_calls=[dict(id="c2", type="function", function=dict(name="get_queue", arguments="{}"))])
            else:
                msg = dict(role="assistant", content=f"OK {len(nomes)}")
            self.responde(dict(choices=[dict(message=msg)]))

    srv = HTTPServer(("127.0.0.1", 0), Falso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/v1"
    pausas = []
    D = SimpleNamespace(controle=lambda: dict(faixas={}, pausada=False, historico=[]), aviso_vram_fila=lambda g: None,
                        plano=SimpleNamespace(agora=lambda: {}), fila_pausar=lambda on: pausas.append(on) or dict(pausada=on))

    assert publico() == dict(url=None, model=None, pode_mudar=None, pode_cancelar=None, tem_chave=False) or publico()["url"]
    try:
        salvar(dict(url="ftp://x")); raise AssertionError
    except ValueError:
        pass
    p = salvar(dict(url=url + "/chat/completions", model="a-model", key="sk-test"))
    assert p["tem_chave"] and "key" not in p and not p["pode_mudar"], p
    assert modelos() == ["a-model", "b-model"]
    assert testar()["resposta"].startswith("OK") and pedidos[-1][0] == "Bearer sk-test"
    # só leitura: 7 tools de ler; pedir para pausar é recusado e nada muda
    r = conversar(D, [dict(role="user", content="please pause")])
    assert r["acoes"] == [dict(tool="pause_queue", args={"paused": True}, ok=False, erro="not allowed: pause_queue is off in this app's settings")] and not pausas, r
    assert {t["function"]["name"] for t in pedidos[-2][1]["tools"]} == {f[0] for f in mcp_server.FERRAMENTAS if f[5] == "read"}
    r = conversar(D, [dict(role="user", content="what is in the queue?")])
    assert r["acoes"][0]["ok"] and r["resposta"].startswith("done: {") and pedidos[-1][1]["messages"][0]["role"] == "system", r
    # com permissão de mudar: pausa de verdade, sem a de cancelar
    salvar(dict(url=url, model="a-model", pode_mudar=True))
    assert ler()["key"] == "sk-test"  # salvar sem chave mantém a antiga
    r = conversar(D, [dict(role="user", content="pause it")])
    assert pausas == [True] and r["acoes"][0]["ok"], r
    nomes = {t["function"]["name"] for t in pedidos[-2][1]["tools"]}
    assert "pause_queue" in nomes and "cancel_job" not in nomes
    log = [json.loads(l) for l in mcp_server.LOG.read_text(encoding="utf8").splitlines()]
    assert [(l["cliente"], l["tool"], l["ok"]) for l in log] == [("model:a-model", "pause_queue", False), ("model:a-model", "get_queue", True), ("model:a-model", "pause_queue", True)], log
    assert salvar(dict(url=url, model="a-model", key="k2"))["tem_chave"]
    assert not salvar(dict(url="http://127.0.0.2:1/v1", model="a-model"))["tem_chave"]  # another host: the key does not follow
    salvar(dict(url=url, model="a-model", key="k2"))
    assert not salvar(dict(url=url, model="a-model", apagar_chave=True))["tem_chave"]
    try:
        _http(dict(url="http://127.0.0.1:9"), "/models", timeout=3); raise AssertionError
    except RuntimeError as e:
        assert "no answer" in str(e)
    try:
        _http(dict(url="https://api.openai.com/v1"), "/models", timeout=3); raise AssertionError
    except RuntimeError as e:
        assert "needs an API key" in str(e)  # cloud without a key: no request leaves the PC
    print("modelo: ok")
