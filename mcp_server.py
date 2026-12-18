"""MCP server of SplatCaster: POST /mcp on the app's own port, JSON-RPC over Streamable HTTP, JSON responses, no SSE.
Speaks the stateless 2026-07-28 revision (server/discover, MCP-Protocol-Version/Mcp-Method/Mcp-Name headers) and the
initialize-based 2025 revisions. Tools only. Every job goes through the app's queue, so its rules hold (by default one GPU
job at a time, COLMAP on the CPU). There is no tool to delete or install anything.
"""
import base64
import json
import threading
import time

import saber
import splat_runner as R

ATUAL = "2026-07-28"
VERSOES = [ATUAL, "2025-11-25", "2025-06-18", "2025-03-26"]
INFO = dict(name="splatcaster", title="SplatCaster", version="1.0")
INSTRUCOES = ("SplatCaster runs COLMAP and LichtFeld Studio jobs on this PC through a queue. Read the queue before adding jobs. "
              "By default the server starts one GPU job at a time; adding a job never starts it out of turn.")
LOG = R.ROOT / "agentes.jsonl"
_cliente = ["?"]  # 2025: clientInfo vem só no initialize. ponytail: um valor global, basta para um PC com poucos agentes
_lock = threading.Lock()

S = lambda **p: dict(type="object", properties=p, required=[k for k, v in p.items() if not v.pop("opcional", False)])  # noqa: E731
STR = lambda d, **k: dict(type="string", description=d, **k)  # noqa: E731
GN = dict(group=STR("Project group, from list_projects"), name=STR("Project name, from list_projects"))


def _projetos(D, a):
    f = (a.get("filter") or "").lower()
    return [dict(group=s["group"], name=s["name"], title=s.get("titulo") or s["name"], kind=s["kind"], frames=s.get("frames"),
                 poses=s.get("sfm"), training=s.get("train"), psnr=s.get("psnr"), error=s.get("error"))
            for s in D.scenes_json() if not s.get("deleted") and (not f or f in (s["name"] + " " + (s.get("titulo") or "")).lower())]


def _fila(D, a):
    c = D.controle()
    it = lambda i: {k: i.get(k) for k in ("id", "g", "n", "etapa", "preset", "status", "frac", "passo", "espera", "ordem")}  # noqa: E731
    T = [i for f in c["faixas"].values() for i in f]
    return dict(paused=c["pausada"], running=[it(i) for i in T if i["status"] == "rodando"],
                waiting=[it(i) for i in sorted((i for i in T if i["status"] != "rodando"), key=lambda i: i.get("ordem") or 9e18)],
                vram_warning=D.aviso_vram_fila(D.plano.agora().get("gpu")),
                recent=[{k: j.get(k) for k in ("n", "etapa", "preset", "status", "erro", "psnr")} for j in c["historico"][:8]])


def _gpu(D, a):
    ag = D.plano.agora()
    return dict(gpu=ag.get("gpu"), processes=[dict(pid=p["pid"], name=p["nome"]) for p in ag.get("procs") or []],
                gpu_lock=R.gpu_lock().exists(), vram_warning=D.aviso_vram_fila(ag.get("gpu")))


def _log(D, a):
    f = D.scene_dir(a["group"], a["name"]) / ("train.log" if a.get("stage") == "train" else "sfm.log")
    n = max(1, min(int(a.get("lines") or 80), 400))
    return dict(file=f.name, tail=[l for l in saber._cauda(f, 200 * n).splitlines() if l.strip()][-n:])


def _parar(D, a):
    if not isinstance(a.get("paused"), bool):
        raise ValueError("paused must be true or false")
    return dict(paused=D.fila_pausar(a["paused"])["pausada"])


FERRAMENTAS = [  # (nome, título, descrição, schema, função, tipo) tipo: read (só lê) | run (muda fila ou dados) | stop
    ("list_projects", "List projects", "Projects (scenes) with their pose and training status and PSNR.",
     S(filter=STR("Text to match in the name or title", opcional=True)), _projetos, "read"),
    ("get_queue", "Read the queue", "Running and waiting jobs in queue order, pause state, VRAM warning and recent results.", S(), _fila, "read"),
    ("gpu_status", "GPU status", "GPU use, VRAM, temperature, COLMAP/LichtFeld/ffmpeg processes and the shared GPU lock.", S(), _gpu, "read"),
    ("read_log", "Read a log", "Last lines of a project's COLMAP log (stage sfm) or training log (stage train).",
     S(**GN, stage=STR("sfm or train", enum=["sfm", "train"]), lines=dict(type="integer", description="1 to 400, default 80", opcional=True)),
     _log, "read"),
    ("list_presets", "List methods", "Presets (methods) a test job can use.", S(),
     lambda D, a: [dict(name=p["nome"], description=p.get("descricao")) for p in R.presets()], "read"),
    ("list_plugins", "List method plugins",
     "Installed and installable methods (papers) by stage (poses, treino, acabamento), with input/output types, parameters, "
     "presets and license. A pipeline chains them: the first takes fotos or poses, each next one takes the previous output.",
     S(), lambda D, a: D.M.publico(), "read"),
    ("save_pipeline", "Save a pipeline",
     "Save (or replace) a preset made of steps. Each step is {plugin, preset?, params?}. It is checked before saving. "
     "Run it with enqueue stage teste.",
     S(nome=STR("Preset name: a-z, 0-9, _"), descricao=STR("One line", opcional=True),
       etapas=dict(type="array", items=dict(type="object"), description="Steps, from list_plugins")),
     lambda D, a: D.salvar_pipeline(a), "run"),
    ("list_tags", "List tags", "Tags and which projects carry them.", S(), lambda D, a: D.tags_ler(), "read"),
    ("enqueue", "Add a job to the queue",
     "Queue COLMAP (poses, CPU by default), LichtFeld (training, GPU) or a preset test. The queue starts it when its turn and the GPU come. "
     "When it runs, COLMAP replaces the scene's poses and LichtFeld replaces its splat; a preset test writes to its own folder.",
     S(**GN, stage=STR("colmap, lichtfeld or teste", enum=["colmap", "lichtfeld", "teste"]), preset=STR("Preset name, for stage teste", opcional=True)),
     lambda D, a: D.enfileirar(a["group"], a["name"], a["stage"], a.get("preset")), "run"),
    ("reorder_queue", "Reorder the queue", "Put these waiting job ids first, in this order. The others keep their order.",
     S(ids=dict(type="array", items=dict(type="string"), description="Waiting job ids, from get_queue")),
     lambda D, a: D.fila_ordem(a["ids"]), "run"),
    ("pause_queue", "Pause or resume the queue", "Paused: running jobs finish, nothing new starts.",
     S(paused=dict(type="boolean", description="true pauses, false resumes")), _parar, "run"),
    ("cancel_job", "Cancel a job", "Remove a waiting job, or stop a running one.", S(id=STR("Job id, from get_queue")),
     lambda D, a: D.cancelar(a["id"]), "stop"),
    ("list_lessons", "List lessons", "What was learned, each with its evidence.", S(), lambda D, a: saber.licoes(), "read"),
    ("add_lesson", "Add a lesson", "Record a lesson with its evidence (URL, log or document path).",
     S(text=STR("The lesson"), evidence=STR("URL or path that proves it", opcional=True), group=STR("Project group", opcional=True),
       name=STR("Project name", opcional=True)),
     lambda D, a: saber.licao_salvar(dict(texto=a.get("text"), prova=a.get("evidence"), g=a.get("group"), n=a.get("name"), autor=_cliente[0])), "run"),
    ("list_papers", "List papers", "Papers on the watch list and their status.", S(), lambda D, a: saber.papers(), "read"),
    ("add_paper", "Add a paper", "Add a paper by arXiv id or URL. arXiv metadata is fetched.", S(ref=STR("arXiv id or URL")),
     lambda D, a: saber.paper_add(a["ref"]), "run"),
    ("set_paper_status", "Set a paper's status", "watching, testing, tested or dropped, with an optional note.",
     S(id=STR("Paper id"), status=STR("New status", enum=list(saber.STATUS)), note=STR("Note", opcional=True)),
     lambda D, a: saber.paper_editar(a["id"], a["status"], a.get("note")), "run"),
    ("find_new_papers", "Find new papers", "Latest arXiv papers for the configured query that are not on the list yet.", S(),
     lambda D, a: saber.papers_novos(), "read"),
    ("ask", "Ask", "Search projects, failed jobs and their logs, lessons, papers and documents. Returns matching passages with links.",
     S(question=STR("The question")), lambda D, a: saber.ask(a["question"], D), "read"),
]
POR_NOME = {f[0]: f for f in FERRAMENTAS}


def lista():
    return [dict(name=n, title=t, description=d, inputSchema=s,
                 annotations=dict(readOnlyHint=k == "read", destructiveHint=k == "stop", idempotentHint=k == "read", openWorldHint=False))
            for n, t, d, s, _, k in FERRAMENTAS]


def registrar(cliente, nome, args, erro):
    with _lock, open(LOG, "a", encoding="utf8") as f:
        f.write(json.dumps(dict(t=time.time(), cliente=cliente, tool=nome, args=args, ok=not erro, erro=erro), ensure_ascii=False) + "\n")


def log_recente(n=50):
    try:
        L = LOG.read_text(encoding="utf8").splitlines()[-n:]
    except OSError:
        return []
    return [json.loads(l) for l in reversed(L) if l.strip()]


def chamar(D, nome, args, cliente):
    """Roda uma tool e registra no log de agentes. Devolve (resultado, erro). Usada pelo /mcp e pelo modelo do usuário."""
    falta = [k for k in POR_NOME[nome][3].get("required", []) if k not in args]
    try:
        if falta:
            raise ValueError(f"missing argument: {', '.join(falta)}")
        r, erro = POR_NOME[nome][4](D, args), None
    except KeyError as e:  # cena, grupo ou id que não existe
        r, erro = None, f"not found: {e}"
    except (ValueError, RuntimeError, TypeError, StopIteration, OSError) as e:
        r, erro = None, f"{type(e).__name__}: {e}"
    registrar(cliente, nome, args, erro)
    return r, erro


def _cab(v):  # Mcp-Name pode vir como =?base64?...?=
    if v and v.startswith("=?base64?") and v.endswith("?="):
        return base64.b64decode(v[9:-2]).decode("utf8", "replace")
    return v


def _erro(i, code, msg, http=200, data=None):
    e = dict(code=code, message=msg) | (dict(data=data) if data is not None else {})
    return http, dict(jsonrpc="2.0", id=i, error=e)


def handle(headers, body, D):
    """(status HTTP, objeto JSON ou None). headers: mapeamento case-insensitive (http.server)."""
    try:
        m = json.loads(body or b"null")
    except ValueError:
        return _erro(None, -32700, "parse error", 400)
    if not isinstance(m, dict) or m.get("jsonrpc") != "2.0" or not isinstance(m.get("method"), str):
        return _erro(m.get("id") if isinstance(m, dict) else None, -32600, "invalid request (one JSON-RPC message per POST)", 400)
    i, metodo, p = m.get("id"), m["method"], m.get("params") or {}
    meta = p.get("_meta") or {}
    hv = headers.get("MCP-Protocol-Version")
    novo = hv == ATUAL or meta.get("io.modelcontextprotocol/protocolVersion") == ATUAL
    if hv and hv not in VERSOES:
        return _erro(i, -32022, "unsupported protocol version", 400, dict(supported=VERSOES, requested=hv))
    if novo:
        if hv != ATUAL or meta.get("io.modelcontextprotocol/protocolVersion") != hv or headers.get("Mcp-Method") != metodo or (
                metodo == "tools/call" and _cab(headers.get("Mcp-Name")) != p.get("name")):
            return _erro(i, -32020, "header mismatch: MCP-Protocol-Version, Mcp-Method and Mcp-Name must match the body", 400)
        if "io.modelcontextprotocol/clientInfo" in meta:
            _cliente[0] = (meta["io.modelcontextprotocol/clientInfo"] or {}).get("name") or "?"
    if "id" not in m:  # notificação: nada a responder
        return 202, None
    ok = lambda r: (200, dict(jsonrpc="2.0", id=i, result=(dict(resultType="complete") if novo else {}) | r))  # noqa: E731

    if metodo == "initialize":
        pv = p.get("protocolVersion")
        _cliente[0] = (p.get("clientInfo") or {}).get("name") or "?"
        return 200, dict(jsonrpc="2.0", id=i, result=dict(protocolVersion=pv if pv in VERSOES[1:] else VERSOES[1],
                                                          capabilities=dict(tools=dict(listChanged=False)), serverInfo=INFO, instructions=INSTRUCOES))
    if metodo == "server/discover":
        return ok(dict(supportedVersions=VERSOES, capabilities=dict(tools=dict(listChanged=False)), instructions=INSTRUCOES,
                       _meta={"io.modelcontextprotocol/serverInfo": INFO}))
    if metodo == "ping":
        return ok({})
    if metodo == "tools/list":
        return ok(dict(tools=lista()) | (dict(ttlMs=60000, cacheScope="private") if novo else {}))
    if metodo == "tools/call":
        nome, args = p.get("name"), p.get("arguments") or {}
        if nome not in POR_NOME:
            return _erro(i, -32602, f"unknown tool: {nome}", 400 if novo else 200)
        r, erro = chamar(D, nome, args, _cliente[0])
        if erro:
            return ok(dict(content=[dict(type="text", text=erro)], isError=True))
        return ok(dict(content=[dict(type="text", text=json.dumps(r, ensure_ascii=False, default=str))],
                       structuredContent=r if isinstance(r, dict) else dict(items=r), isError=False))
    return _erro(i, -32601, f"method not found: {metodo}", 404 if novo else 200)
