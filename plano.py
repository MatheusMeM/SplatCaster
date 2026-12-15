"""Área "Plano" do painel: lê docs\\estado.md de cada subprojeto, lista e mostra os .md do projeto,
mede disco das pastas citadas e vê o que roda agora (processos + GPU). Só leitura.
Formato do estado.md: ver test_plano.py.
"""
import re, subprocess, threading, time
from datetime import datetime
from pathlib import Path

import markdown

import plataforma as SO
from splat_runner import CFG, ROOT
PROJ = Path(CFG.get("estudos") or ROOT / "_estudos")  # config "estudos"
NW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DOCS = ["*.md", "*/docs/*.md", "*/_trabalho/E*/README.md", "newsletter/*.md", "pesquisa/*.md", "*/docs/historico/*.md"]
MARCAS = {"x": "feito", "~": "rodando", " ": "pendente", "!": "falhou", "-": "descartado", "?": "em teste"}


def parse_estado(txt):
    """estado.md -> dict(titulo, atualizado, secoes=[dict(titulo, itens, tabela)])."""
    out = dict(titulo="", atualizado="", secoes=[])
    sec = grupo = item = None
    txt = re.sub(r"<!--.*?-->", "", txt, flags=re.S)
    for l in txt.splitlines():
        s = l.strip()
        if l.startswith("# "):
            out["titulo"] = s[2:]
        elif m := re.match(r"atualizado:\s*(.+)", s, re.I):
            out["atualizado"] = m[1]
        elif l.startswith("## "):
            sec = dict(titulo=s[3:], itens=[], tabela=None, texto=[])
            out["secoes"].append(sec)
            grupo = item = None
        elif sec is None or not s:
            continue
        elif l.startswith("### "):
            grupo, item = s[4:], None
        elif s.startswith("|"):
            cel = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cel):
                continue
            if sec["tabela"] is None:
                sec["tabela"] = dict(cab=cel, linhas=[])
            else:
                sec["tabela"]["linhas"].append(cel)
        elif item and l[:1] in " \t" and (m := re.match(r"[-*]\s+([^:]{1,30}):\s*(.*)", s)):
            item["campos"][m[1].strip().lower()] = m[2]
        elif m := re.match(r"(?:[-*]|\d+\.)\s+(?:\[(.)\]\s+)?(.*)", s):
            item = dict(estado=MARCAS.get(m[1], "nota") if m[1] is not None else "nota", texto=m[2], grupo=grupo, campos={})
            sec["itens"].append(item)
        else:
            sec["texto"].append(s)
    return out


def caminhos(txt):  # `C:\...` ou `pasta\sub\` entre crases
    return re.findall(r"`([^`]*[\\/][^`]*)`", txt or "")


def resolve(base, c):
    p = Path(c.rstrip("\\/"))
    return p if p.is_absolute() else base / p


_du = {}  # caminho -> (bytes, quando)
_du_lock = threading.Lock()


def du_bg(p):  # ponytail: mede em thread e devolve o último valor; pasta grande (vcpkg, imagens) leva segundos
    with _du_lock:
        v = _du.get(p)
        if v and (v[1] == "medindo" or time.time() - v[1] < 600):
            return v[0]
        _du[p] = (v[0] if v else None, "medindo")

    def medir():
        n = 0
        try:
            if p.is_file():
                n = p.stat().st_size
            else:
                for f in p.rglob("*"):
                    try:
                        n += f.stat().st_size if f.is_file() else 0
                    except OSError:
                        pass
        except OSError:
            n = None
        with _du_lock:
            _du[p] = (n, time.time())
    threading.Thread(target=medir, daemon=True).start()
    return v[0] if v else None


def estados():
    out = []
    for f in sorted(PROJ.glob("*/docs/estado.md")):
        e = parse_estado(f.read_text(encoding="utf8"))
        base = f.parent.parent
        e["arquivo"] = str(f.relative_to(PROJ))
        e["subprojeto"] = base.name
        try:
            e["idade_h"] = round((datetime.now() - datetime.strptime(e["atualizado"][:16], "%Y-%m-%d %H:%M")).total_seconds() / 3600, 1)
        except ValueError:
            e["idade_h"] = None
        tam = {}
        for sec in e["secoes"]:
            textos = [v for it in sec["itens"] for v in it["campos"].values()] + [it["texto"] for it in sec["itens"]]
            tb = sec["tabela"] or dict(cab=[], linhas=[])
            textos += [c for ln in tb["linhas"] for c in ln]
            achados = {c for t in textos for c in caminhos(t)}
            # no campo "onde" e na coluna "Onde" qualquer `x` é caminho, mesmo sem barra (`scripts`)
            achados |= {c for it in sec["itens"] for c in re.findall(r"`([^`]+)`", it["campos"].get("onde", ""))}
            io = next((i for i, c in enumerate(tb["cab"]) if "onde" in c.lower()), None)
            if io is not None:
                achados |= {c for ln in tb["linhas"] if len(ln) > io for c in re.findall(r"`([^`]+)`", ln[io])}
            for c in achados:
                p = resolve(base, c)
                tam[c] = dict(bytes=du_bg(p) if p.exists() else None, existe=p.exists(), abs=str(p))
        e["tamanhos"] = tam
        out.append(e)
    return out


def documentos():
    vistos, out = set(), []
    for pad in DOCS:
        for f in sorted(PROJ.glob(pad)):
            if f in vistos or "BACKUP" in f.name or any(x.startswith(".") for x in f.parts):
                continue
            vistos.add(f)
            st = f.stat()
            out.append(dict(p=str(f.relative_to(PROJ)).replace("\\", "/"), grupo=pad, nome=f.name, bytes=st.st_size))
    return out


def doc_html(rel):
    f = (PROJ / rel).resolve()
    if f.suffix.lower() != ".md" or not f.is_relative_to(PROJ) or not f.is_file():
        raise FileNotFoundError(rel)
    return dict(p=rel, html=markdown.markdown(f.read_text(encoding="utf8"), extensions=["tables", "fenced_code", "sane_lists"]))


PS = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(colmap|brush_app|lichtfeld-studio|wsl|wslhost|ffmpeg|python)\\.exe$' } | "
      "ForEach-Object { \"$($_.ProcessId)`t$($_.Name)`t$($_.CreationDate.ToString('s'))`t$($_.CommandLine)\" }")
_ag = [0.0, None]


def agora():  # ponytail: cache de 8 s; PowerShell + nvidia-smi custam ~1,5 s
    if time.time() - _ag[0] < 8:
        return _ag[1]
    procs = []
    if SO.WIN:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", PS], capture_output=True, text=True, errors="replace", creationflags=NW).stdout
    else:
        r = "\n".join(f"{p['pid']}\t{p['nome']}\t{p['desde']}\t{p['cmd']}" for p in SO.processos())
    for l in r.splitlines():
        p = l.split("\t", 3)
        if len(p) < 4 or not p[0].isdigit():
            continue
        cmd = p[3]
        if p[1].lower() == "python.exe" and not re.search(r"colmap|gsplat|lichtfeld|splat_runner|promptda|depth|treino|train", cmd, re.I):
            continue  # o próprio painel, outros scripts
        if "dashboard.py" in cmd or "painel.pyw" in cmd:
            continue
        procs.append(dict(pid=int(p[0]), nome=p[1], desde=p[2], cmd=cmd[:400]))
    gpu = None
    try:
        g = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5, creationflags=NW)
        n, u, mu, mt, t = [x.strip() for x in g.stdout.splitlines()[0].split(",")]
        gpu = dict(nome=n, uso=int(u), mem_mb=int(mu), mem_total_mb=int(mt), temp=int(t))
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    _ag[:] = [time.time(), dict(procs=procs, gpu=gpu)]
    return _ag[1]


def plano_json():
    return dict(estados=estados(), docs=documentos(), agora=agora(), raiz=str(PROJ))
