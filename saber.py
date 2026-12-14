"""Knowledge: lessons with evidence, papers to watch (arXiv) and Ask (local search over projects, failed jobs, lessons, papers, docs).
Ask has no language model by default: it returns the passages that match, each with its link. An OpenAI-compatible local
endpoint in the config ("ask_llm": {"url": ".../v1/chat/completions", "model": "..."}) turns the passages into a written answer.
"""
import json
import math
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import splat_runner as R

LICOES = Path(R.CFG.get("licoes") or R.ROOT / "licoes.json")  # config "licoes"
PAPERS = Path(R.CFG.get("papers") or R.ROOT / "papers.json")  # config "papers"
BUSCA = R.CFG.get("papers_busca") or 'abs:"gaussian splatting"'  # config "papers_busca": consulta do arXiv para "procurar novos"
ASK_LLM = R.CFG.get("ask_llm")  # config "ask_llm": {"url", "model"} de um servidor local compatível com OpenAI; sem ele, só busca
STATUS = ("watching", "testing", "tested", "dropped")
_lock = threading.Lock()


def _ler(f):
    try:
        return json.loads(f.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return []


def _gravar(f, d):
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf8")


# ---------------------------------------------------------------- lessons
def licoes():
    return sorted(_ler(LICOES), key=lambda x: -x.get("criado", 0))


def licao_salvar(d):
    """Cria (sem id) ou edita (com id). texto é obrigatório; g/n ligam a um projeto; prova é URL, caminho de doc ou nota."""
    texto = (d.get("texto") or "").strip()
    if not texto:
        raise ValueError("a lição precisa de texto")
    campos = dict(texto=texto[:2000], g=d.get("g") or None, n=d.get("n") or None, prova=(d.get("prova") or "").strip()[:500] or None)
    with _lock:
        L = _ler(LICOES)
        if d.get("id"):
            x = next((x for x in L if x["id"] == d["id"]), None)
            if not x:
                raise KeyError(d["id"])
            x.update(campos, atualizado=time.time())
        else:
            x = dict(id=str(time.time_ns()), criado=time.time(), autor=d.get("autor") or "app", **campos)
            L.append(x)
        _gravar(LICOES, L)
    return x


def licao_apagar(i):
    with _lock:
        L = _ler(LICOES)
        if not any(x["id"] == i for x in L):
            raise KeyError(i)
        _gravar(LICOES, [x for x in L if x["id"] != i])
    return dict(ok=True)


# ---------------------------------------------------------------- papers
ATOM = {"a": "http://www.w3.org/2005/Atom"}
ARXIV_ID = re.compile(r"(?:arxiv\.org/(?:abs|pdf|html)/)?(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?", re.I)


def arxiv_id(ref):
    m = ARXIV_ID.search(ref.strip())
    return m and m.group(1)


def atom_papers(xml):
    """Entradas da API do arXiv (Atom) -> [{id, titulo, url, autores, resumo, data}]."""
    out = []
    for e in ET.fromstring(xml).findall("a:entry", ATOM):
        i = arxiv_id(e.findtext("a:id", "", ATOM))
        if not i:
            continue
        lim = lambda s: re.sub(r"\s+", " ", s or "").strip()  # noqa: E731
        out.append(dict(id=i, titulo=lim(e.findtext("a:title", "", ATOM)), url=f"https://arxiv.org/abs/{i}",
                        autores=[lim(a.findtext("a:name", "", ATOM)) for a in e.findall("a:author", ATOM)][:6],
                        resumo=lim(e.findtext("a:summary", "", ATOM))[:600], data=(e.findtext("a:published", "", ATOM) or "")[:10]))
    return out


_ultimo = [0.0]


def _arxiv(params):
    """A API do arXiv pede 3 s entre chamadas e responde 429/503 ou demora quando apertada: espera e tenta de novo, até 3 vezes."""
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    for k in range(3):
        time.sleep(max(0, _ultimo[0] + 3 - time.time()) + 5 * k)
        _ultimo[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SplatCaster/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return atom_papers(r.read())
        except ET.ParseError as e:
            raise RuntimeError(f"arXiv respondeu algo que não é Atom: {e}") from e
        except OSError as e:  # 429/503 e tempo esgotado: tenta de novo; outro erro HTTP: desiste
            if isinstance(e, urllib.error.HTTPError) and e.code not in (429, 503) or k == 2:
                raise RuntimeError(f"arXiv não respondeu: {e}") from e


def papers():
    return sorted(_ler(PAPERS), key=lambda x: -x.get("criado", 0))


def paper_add(ref, titulo=None, buscar=_arxiv):
    """ref = id do arXiv ou URL. Com id do arXiv, título, autores e resumo vêm da API; outra URL entra com o título dado."""
    ref = (ref or "").strip()
    if not ref:
        raise ValueError("informe o id do arXiv ou a URL")
    if i := arxiv_id(ref):
        meta = (buscar({"id_list": i}) or [None])[0]
        if not meta:
            raise RuntimeError(f"o arXiv não achou {i}")
    elif ref.startswith(("http://", "https://")):
        meta = dict(id="u" + str(time.time_ns()), titulo=(titulo or ref)[:300], url=ref, autores=[], resumo="", data="")
    else:
        raise ValueError("não é id do arXiv nem URL")
    with _lock:
        L = _ler(PAPERS)
        if any(x["id"] == meta["id"] for x in L):
            raise RuntimeError(f"{meta['id']} já está na lista")
        x = meta | dict(status="watching", nota="", criado=time.time())
        L.append(x)
        _gravar(PAPERS, L)
    return x


def paper_editar(i, status=None, nota=None):
    if status is not None and status not in STATUS:
        raise ValueError(f"status: {', '.join(STATUS)}")
    with _lock:
        L = _ler(PAPERS)
        x = next((x for x in L if x["id"] == i), None)
        if not x:
            raise KeyError(i)
        if status is not None:
            x["status"] = status
        if nota is not None:
            x["nota"] = nota.strip()[:1000]
        _gravar(PAPERS, L)
    return x


def paper_apagar(i):
    with _lock:
        L = _ler(PAPERS)
        if not any(x["id"] == i for x in L):
            raise KeyError(i)
        _gravar(PAPERS, [x for x in L if x["id"] != i])
    return dict(ok=True)


_novos = [0.0, []]


def papers_novos(buscar=_arxiv):
    """Os 20 mais recentes do arXiv para BUSCA, sem os que já estão na lista. Cache de 1 h (a API pede 3 s entre chamadas)."""
    if time.time() - _novos[0] > 3600:
        _novos[:] = [time.time(), buscar({"search_query": BUSCA, "sortBy": "submittedDate", "sortOrder": "descending", "max_results": 20})]
    tem = {x["id"] for x in _ler(PAPERS)}
    return [p for p in _novos[1] if p["id"] not in tem]


# ---------------------------------------------------------------- Ask
PARADAS = set("the a an of to in on for and or is are was why what how did does do with from this that it at by be as "
              "o a os as de da do das dos em no na nos nas um uma e ou por para com que qual quais como porque por que se foi "
              "é ser deu ficou".split())


def _norm(s):
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


def termos(q):
    return [t for t in dict.fromkeys(re.findall(r"[a-z0-9_]{2,}", _norm(q))) if t not in PARADAS]


def _cauda(f, n=4000):
    try:
        with open(f, "rb") as h:
            h.seek(0, 2)
            h.seek(max(0, h.tell() - n))
            return h.read().decode("utf8", "replace")
    except OSError:
        return ""


def fontes(D):
    """Tudo que o Ask pesquisa: (tipo, título, texto, link). D é o módulo dashboard (cenas, fila, docs do plano)."""
    q = lambda g, n: f"g={urllib.parse.quote(g)}&n={urllib.parse.quote(n)}"  # noqa: E731
    for s in D.scenes_json():
        if s.get("deleted"):
            continue
        txt = " · ".join(str(x) for x in (s["name"], s.get("titulo"), s.get("kind"), s.get("verdict"), s.get("nota"), s.get("error"),
                                           s.get("sfm") and f"poses {s['sfm']}", s.get("train") and f"training {s['train']}",
                                           s.get("psnr") and f"PSNR {s['psnr']:.2f} dB") if x)
        href = f"midias.html?n={urllib.parse.quote(s['name'])}" if s.get("externo") or s.get("midias") else f"projeto.html?{q(s['group'], s['name'])}"
        yield "project", s.get("titulo") or s["name"], txt, href
    for j in D.fila_ler():
        if j["status"] != "falhou":
            continue
        log = "train.log" if j["etapa"] == "lichtfeld" else "sfm.log"
        try:
            cauda = _cauda(D.scene_dir(j["g"], j["n"]) / log)
        except (KeyError, OSError):
            cauda = ""
        linhas = [l for l in cauda.splitlines() if l.strip()][-12:]
        yield ("failed job", f"{j['n']} · {j['etapa']}{' · ' + j['preset'] if j.get('preset') else ''}",
               f"failed: {j.get('erro') or ''}\n" + "\n".join(linhas), f"/log?{q(j['g'], j['n'])}{'&e=train' if log == 'train.log' else ''}")
    for x in licoes():
        yield "lesson", x["texto"][:80], f"{x['texto']} {x.get('n') or ''} {x.get('prova') or ''}", x.get("prova") or (
            f"projeto.html?{q(x['g'], x['n'])}" if x.get("g") and x.get("n") else "#knowledge")
    for x in papers():
        yield "paper", x["titulo"], f"{x['titulo']} · {x['status']} · {x.get('nota') or ''} · {x.get('resumo') or ''}", x["url"]
    for d in D.plano.documentos():
        f = D.plano.PROJ / d["p"]
        if d["bytes"] > 400_000 or f.suffix.lower() != ".md":
            continue
        try:
            txt = f.read_text(encoding="utf8", errors="replace")
        except OSError:
            continue
        for par in re.split(r"\n\s*\n", txt):
            if par.strip():
                yield "doc", d["nome"], par.strip(), f"plano.html#doc={urllib.parse.quote(d['p'])}"


def _trecho(txt, ts, n=260):
    """O pedaço do texto em volta do primeiro termo achado."""
    k = min((i for i in (_norm(txt).find(t) for t in ts) if i >= 0), default=0)
    a = max(0, k - n // 3)
    return ("…" if a else "") + re.sub(r"\s+", " ", txt[a:a + n]).strip() + ("…" if a + n < len(txt) else "")


def buscar(q, itens, n=8):
    """Pontua cada fonte pelos termos da pergunta, pesados pela raridade (termo raro, como o nome de uma cena, vale mais
    que "fail", que aparece em toda parte). ponytail: varredura linear, índice só se o acervo passar de milhares de docs."""
    ts = termos(q)
    if not ts:
        return []
    itens = [(tipo, titulo, txt, href, _norm(f"{titulo} {txt}")) for tipo, titulo, txt, href in itens]
    df = {t: sum(t in i[4] for i in itens) for t in ts}
    w = {t: math.log((len(itens) + 1) / (df[t] + .5)) for t in ts}
    total = sum(w.values()) or 1
    achados = []
    for tipo, titulo, txt, href, nt in itens:
        nota = sum(w[t] for t in ts if t in nt) / total
        if nota < .4:
            continue
        nota += .2 * sum(w[t] for t in ts if t in _norm(titulo)) / total + (.1 if tipo in ("lesson", "failed job") else 0)
        achados.append((nota, dict(tipo=tipo, titulo=titulo, trecho=_trecho(txt, ts), href=href)))
    achados.sort(key=lambda a: -a[0])
    return [a[1] for a in achados[:n]]


def _llm(q, hits, cfg):
    ctx = "\n\n".join(f"[{i + 1}] ({h['tipo']}) {h['titulo']}: {h['trecho']}" for i, h in enumerate(hits))
    body = json.dumps(dict(model=cfg.get("model") or "local", temperature=.2, messages=[
        dict(role="system", content="Answer only from the numbered evidence. Cite it as [1], [2]. If the evidence does not answer, say so."),
        dict(role="user", content=f"Question: {q}\n\nEvidence:\n{ctx}")])).encode()
    req = urllib.request.Request(cfg["url"], body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=int(cfg.get("timeout") or 90)) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"].strip()


def ask(q, D, llm=None):
    """{q, hits, resposta?, modelo}. Sem modelo configurado, resposta fica ausente e modelo = None."""
    llm = ASK_LLM if llm is None else llm
    hits = buscar(q, fontes(D))
    out = dict(q=q, hits=hits, modelo=llm.get("model") if llm else None)
    if llm and hits:
        try:
            out["resposta"] = _llm(q, hits, llm)
        except (OSError, ValueError, KeyError, IndexError) as e:
            out["erro_modelo"] = str(e)
    return out


if __name__ == "__main__":  # autoteste sem rede nem arquivos reais
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    LICOES, PAPERS = tmp / "l.json", tmp / "p.json"
    x = licao_salvar(dict(texto="Moeda falhou: superfície refletiva, SIFT não acha pontos", g="g", n="moeda", prova="https://x/y"))
    assert licoes()[0]["texto"].startswith("Moeda") and licao_salvar(dict(id=x["id"], texto="novo"))["texto"] == "novo"
    assert arxiv_id("https://arxiv.org/abs/2401.01234v3") == "2401.01234" and arxiv_id("2512.00001") == "2512.00001" and not arxiv_id("oi")
    XML = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2501.00002v1</id><title>Splat\n  X</title>'
           '<summary>About gaussians.</summary><published>2025-01-02T00:00:00Z</published><author><name>A B</name></author></entry></feed>')
    fake = lambda p: atom_papers(XML)  # noqa: E731
    p = paper_add("arxiv.org/abs/2501.00002", buscar=fake)
    assert p["titulo"] == "Splat X" and p["autores"] == ["A B"] and p["status"] == "watching"
    assert paper_editar(p["id"], status="testing")["status"] == "testing"
    assert papers_novos(buscar=fake) == []
    its = [("project", f"p{i}", "poses fail", "#") for i in range(9)] + [("lesson", "coin", "coin failed: reflective, poses fail", "#l")]
    h = buscar("why did the coin fail", its)
    assert h[0]["href"] == "#l" and len(h) == 1, h  # "fail" sozinho não basta
    # modelo local opcional: servidor falso compatível com OpenAI recebe a pergunta e as evidências numeradas
    from http.server import BaseHTTPRequestHandler, HTTPServer
    pedido = []

    class F(BaseHTTPRequestHandler):
        def do_POST(self):
            pedido.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            b = json.dumps(dict(choices=[dict(message=dict(content="Reflective surface [1]."))])).encode()
            self.send_response(200), self.send_header("Content-Type", "application/json"), self.end_headers(), self.wfile.write(b)

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), F)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    r = _llm("why did the coin fail", h, dict(url=f"http://127.0.0.1:{srv.server_port}/v1/chat/completions", model="m"))
    assert r == "Reflective surface [1]." and "[1] (lesson) coin" in pedido[0]["messages"][1]["content"] and pedido[0]["model"] == "m"
    print("saber: ok")
