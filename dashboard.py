"""Dashboard local: estado do COLMAP/treino de todas as cenas + visualizador 3D.
http://127.0.0.1:8765  (só localhost)
"""
import io, json, math, os, re, shutil, subprocess, sys, tempfile, threading, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, quote

from PIL import Image, ImageFilter, ImageOps, ImageStat

sys.path.insert(0, str(Path(__file__).parent))
import splat_runner as R  # GROUPS, state(), sdir(), COLMAP, LFS
import plano  # aba Plano: estado.md, documentos .md, processos e GPU
import saber  # lições, papers, Ask
import mcp_server  # /mcp para agentes
import metodos as M  # plugins de método e pipelines
import modelo  # o modelo de IA do próprio usuário
import motores  # COLMAP, ffmpeg e treinador: o que há, o que falta
import terminal  # o Claude Code do PC da pessoa, num terminal

HERE = Path(__file__).parent
PORT = int(os.environ.get("SPLATCASTER_PORT") or 8765)  # o app instalado usa outra: convive com o painel aberto do repositório
SPLAT_REPAIR = Path(R.CFG["splat_repair"])


def stage(st, d, key, log):
    if st.get(f"{key}_status"):
        return st[f"{key}_status"]
    return "rodando" if (d / log).exists() else "pendente"


def du(d):
    n = 0
    for f in d.rglob("*"):
        try:
            n += f.stat().st_size if f.is_file() else 0
        except OSError:
            pass  # arquivo sumiu no meio da varredura (treino rodando)
    return n


_sizes = [0.0, {}]


def sizes():  # ponytail: varre a raiz de dados no máximo a cada 60 s; o painel consulta a cada 10 s
    if time.time() - _sizes[0] > 60:
        _sizes[:] = [time.time(), {str(R.sdir(sc)): du(R.sdir(sc)) if R.sdir(sc).exists() else 0
                                   for g in R.GROUPS.values() for sc in g["scenes"]}]
    return _sizes[1]


RX_PSNR = re.compile(r"^PSNR:\s+([\d.]+)", re.M)


def splat_item(id, ply, psnr=None, gerador="", nota=None, transform=None):
    p = Path(ply)
    if not p.is_file():
        return None
    s = p.stat()
    return dict(id=id, gerador=gerador, psnr=psnr, nota=nota, transform=transform, t=s.st_mtime,
                ply=f"/file?p={quote(str(p))}", mb=round(s.st_size / 2**20), b=s.st_size)


def tempos(d, extras=()):
    """(criado, mexido) em segundos: criação da pasta e a última gravação em estado, logs ou splats."""
    fs = [d / n for n in ("state.json", "sfm.log", "train.log", "lfs_internal.log")] + list(d.glob("runs/*/state.json")) + list(extras)
    ts = [f.stat().st_mtime for f in fs if f.exists()]
    return (d.stat().st_ctime if d.exists() else None), (max(ts) if ts else None)


def rodadas(d):
    """{preset que já rodou na cena: motivo da falha, ou "" se deu certo}"""
    out = {}
    for f in sorted(d.glob("runs/*/state.json")):
        st = R.ler_json(f, {})
        ruim = "fail" in (st.get("sfm_status"), st.get("train_status"))
        out[f.parent.name] = (st.get("sfm_error") or st.get("train_error") or "falhou") if ruim else ""
    return out


def base_run(r, padrao):
    """Pasta cujo dataset\\ tem as câmeras em que o splat do run foi treinado (o visualizador enquadra por elas):
    dataset\\ do próprio run, o data_path do LichtFeld, ou a pasta padrão (estudo do Drive ou a cena)."""
    if (r / "dataset" / "sparse" / "0").is_dir():
        return r
    cfg = next(r.glob("lfs_out/training_config.json"), None)
    dp = json.loads(cfg.read_text(encoding="utf8")).get("data_path") if cfg else None
    return Path(dp).parent if dp and (Path(dp) / "sparse" / "0").is_dir() else padrao


def splats_cena(sc, st, padrao=None):
    """Todos os splats de uma cena, pelo nome: o principal (lfs_out) e os de cada pasta em runs\\ (presets do Testes, experimentos).
    Run com PLY em mais de uma subpasta (E06 g7k e g7k_rand, E07 q7k e q30k) vira um item por subpasta: "<run> · <subpasta>".
    Na mesma subpasta fica só o PLY mais novo (o LichtFeld grava os intermediários ao lado)."""
    out = [splat_item("principal", st["ply"], st.get("psnr"), f"LichtFeld · {st.get('iters') or R.ITERS} iter")] if st.get("ply") else []
    for r in sorted(p for p in (R.sdir(sc) / "runs").glob("*") if p.is_dir()):
        rs = R.ler_json(r / "state.json", {})
        por_pasta = {}
        for f in sorted(r.rglob("*.ply"), key=lambda f: f.stat().st_mtime):
            por_pasta[f.parent] = f
        plys = [Path(rs["ply"])] if rs.get("ply") else list(por_pasta.values())
        rep0 = next((f for pad in ("metrics_report.txt", "lfs_out/metrics_report.txt", "*/metrics_report.txt") for f in r.glob(pad)), None)
        for ply in plys:
            psnr, rep = rs.get("psnr"), ply.parent / "metrics_report.txt" if (ply.parent / "metrics_report.txt").exists() else rep0
            if psnr is None and rep and (m := RX_PSNR.findall(rep.read_text(encoding="utf8", errors="replace"))):
                psnr = float(m[-1])
            sub = next((p for p in ply.parent.relative_to(r).parts if p not in ("out", "lfs_out")), None) if ply.is_relative_to(r) else None
            v = splat_item(f"{r.name} · {sub}" if len(plys) > 1 and sub else r.name, ply, psnr,
                           f"preset {rs['preset']}" if rs.get("preset") else "pasta runs")
            if v:
                out.append(v | dict(base=str(base_run(r, padrao or R.sdir(sc)))))
        if rs.get("html") and (h := Path(rs["html"])).is_file():
            out.append(dict(id=r.name, gerador=f"preset {rs['preset']}" if rs.get("preset") else "pasta runs", psnr=None, nota=h.name,
                            html=f"/file?p={quote(str(h))}&t={int(h.stat().st_mtime)}", mb=max(1, round(h.stat().st_size / 2**20)), t=h.stat().st_mtime))
    return [v for v in out if v]


def scenes_json(only=None):
    out, mb, jobs = [], sizes(), job_por_cena()
    est, pm = estudos(), projetos_midia()
    ligadas = {}  # estudo do Drive -> card da cena ligada a ele (treinos pedidos na página do estudo)
    fundidos = set()  # cena do lote com estudo do Drive de mesmo nome: um card só, com os splats dos dois
    for gname, g in R.GROUPS.items():
        for sc in g["scenes"]:
            lig = sc.get("estudo")
            e = None if lig else est.get(sc["name"])
            if only and only != (gname, sc["name"]) and not (only == ("estudos", lig or (e and sc["name"]))):  # link antigo g=estudos ainda abre
                continue
            d, st = R.sdir(sc), R.state(sc)
            prep = "ok" if "frames" in st else ("rodando" if (d / "input").exists() else "pendente")
            if st.get("prep_status") == "fail":
                prep = "fail"
            ins = sorted((d / "input").rglob("*.jpg")) if (d / "input").exists() else []
            first = ins[0] if ins else None
            tin = lambda f, k: f"/api/{k}?g={quote(gname)}&n={quote(sc['name'])}&f={quote(f.name)}"  # noqa: E731
            reprova = st.get("sfm_status") == "ok" and not R.sfm_ok(st)  # COLMAP antigo abaixo do piso de registro
            out.append(dict(
                group=gname, name=sc["name"], kind=sc["kind"], verdict=sc["verdict"],
                frames=st.get("frames"), registered=st.get("registered"), points=st.get("points"),
                reproj=st.get("reproj"), models=st.get("models"), sfm_s=st.get("sfm_s"),
                prep=prep, sfm="fail" if reprova else stage(st, d, "sfm", "sfm.log") if prep == "ok" else "pendente",
                train=stage(st, d, "train", "train.log") if st.get("sfm_status") == "ok" else "pendente",
                psnr=st.get("psnr"), train_s=st.get("train_s"),
                error=f"registrou {st.get('registered') or 0} de {st.get('frames')}" if reprova else
                st.get("sfm_error") or st.get("train_error") or st.get("prep_error"),
                thumb=tin(first, "thumb_in") if first else None,
                fotos=[dict(url=tin(f, "foto_in"), mini=tin(f, "thumb_in"), caminho=str(f), nome=f.name) for f in (lambda L: L[::max(1, len(L) // 4)][:4])([f for f in ins if sc["kind"] == "photos" and f.parent.name == "input"])],  # vídeo e 360: quadro de vídeo não entra
                ply=f"/file?p={quote(st['ply'])}" if st.get("ply") else None,
                mb=round(mb.get(str(d), 0) / 2**20), deleted=st.get("deleted"), freed_mb=st.get("freed_mb"),
                job=(jobs.get((gname, sc["name"])) or [None])[0], jobs=jobs.get((gname, sc["name"]), []), fora=n_fora(sc), fotos_alteradas=st.get("fotos_alteradas"), titulo=sc.get("titulo"),
                poses=st.get("sfm_status") == "ok", db=(d / "distorted" / "db.db").exists(), rodadas=rodadas(d),
            ))
            vs = splats_cena(sc, st, e and e["dir"]) if not st.get("deleted") else []
            if e:  # splats do Drive primeiro; o mesmo arquivo copiado em runs\ (mesmo tamanho em bytes) aparece uma vez só, com o nome do Drive
                dv = [x | dict(base=str(v["ply"].parent if (v["ply"].parent / "dataset" / "sparse" / "0").is_dir() else e["dir"]))
                      for v in e["versoes"] if (x := splat_item(v["id"], v["ply"], v.get("psnr"), v.get("gerador", ""), v.get("nota"), v.get("transform")))]
                vs = dv + [v for v in vs if v["b"] not in {x["b"] for x in dv}]
                fundidos.add(sc["name"])
                pv = next((v for v in vs if v["id"] == e.get("padrao")), None)
                if pv:
                    out[-1].update(titulo=e.get("titulo") or sc["name"], psnr=pv["psnr"], ply=pv["ply"])
            cri, mex = tempos(d)
            rec = max((v["t"] for v in vs), default=None)
            pid = e.get("padrao") if e and any(v["id"] == e.get("padrao") for v in vs) else vs[0]["id"] if vs else None
            out[-1].update(versoes=vs, padrao=pid, recente=rec, criado=cri,
                           mexido=max(filter(None, (mex, rec)), default=None))
            if lig and only != (gname, sc["name"]):
                ligadas[lig] = out.pop()
    # projeto = pasta da raiz de estudos: splats do docs\painel.json + arquivos de estudo (Any4D) no mesmo card
    for nome in sorted((set(est) | set(pm)) - fundidos):
        if only and only != ("estudos", nome):
            continue
        e, a = est.get(nome, {}), pm.get(nome, {})
        fl = lambda p: f"/file?p={quote(str(p))}"  # noqa: E731
        vs = [dict(id=v["id"], gerador=v.get("gerador", ""), psnr=v.get("psnr"), nota=v.get("nota"), ply=fl(v["ply"]), transform=v.get("transform"),
                   mb=round(v["ply"].stat().st_size / 2**20), t=v["ply"].stat().st_mtime) for v in e.get("versoes", []) if v["ply"].is_file()]
        sub = e.get("pasta") or ESTUDOS / nome
        gs = [dict(grupo=g.get("grupo", str(g["glob"])), nota=g.get("nota"), itens=[item_midia(p, r) for p in g["arquivos"]])
              for r, gg in ((sub, varre(sub, [RELATORIO] + e.get("midias", [])) if sub.is_dir() else []), (a.get("pasta"), a.get("grupos", []))) for g in gg]
        gs = [g for g in gs if g["itens"]]
        vist = set()  # cada HTML do estudo vira uma versão do seletor, ao lado dos splats
        htm = [(g["grupo"].split(" · ")[0], i) for g in gs for i in g["itens"] if i["tipo"] == "html" and not (i["url"] in vist or vist.add(i["url"]))]
        nsp = len(vs)  # rótulo da versão = prefixo do grupo ("Any4D · ...", "E15 · ...")
        vs += [dict(id=f"{f} · {Path(i['nome']).stem}", gerador=f, psnr=None, nota=i["nome"], html=i["url"],
                    mb=max(1, round(i["mb"])), t=i["t"]) for f, i in sorted(htm, key=lambda x: -x[1]["t"])]
        if not vs:  # com treinos do painel, a cena ligada vira o card (fim da função)
            continue
        lg = ligadas.pop(nome, None)
        p = next((v for v in vs if v["id"] == (e.get("padrao") or a.get("padrao"))), vs[0])
        imgs = [i for g in gs for i in g["itens"] if i["tipo"] in ("jpg", "jpeg", "png")]
        th = e.get("thumb") or (a["pasta"] / a["thumb"] if a.get("thumb") else None)
        ts = [v["t"] for v in vs] + [i["t"] for i in imgs] + [f.stat().st_mtime for f in sub.glob("docs/*.md")]
        out.append(dict(
            group="estudos", name=nome, kind="photos", verdict=p["id"], titulo=e.get("titulo") or a.get("titulo") or nome,
            nota=p["nota"] if nsp else a.get("nota"), gerador=p["gerador"], versoes=vs, externo=True, prep="ok",
            sfm="ok" if e.get("sparse") else "pendente", train="ok" if nsp else "pendente", psnr=p["psnr"], frames=e.get("quadros"),
            registered=e.get("quadros"), thumb=fl(th) if th and th.is_file() else imgs[0]["url"] if imgs else None, ply=p.get("ply"),
            mb=sum(v["mb"] for v in vs), jobs=[], job=None, fora=0, padrao=p["id"], recente=max((v["t"] for v in vs[:nsp]), default=None),
            criado=(sub if sub.is_dir() else a["pasta"]).stat().st_ctime, mexido=max(ts),
            midias=gs, fotos=[dict(url=i["url"], caminho=i["caminho"], nome=i["nome"]) for i in imgs[:5]], n_splats=nsp, n_estudo=len(vs) - nsp,
            poses=bool(e.get("sparse")), rodadas={}, treina=bool(lg or fonte_estudo(nome)),
        ))
        if lg:  # os treinos do painel entram ao lado dos do estudo; a versão padrão e os números do card continuam os do estudo
            c = out[-1]
            ids = {v["id"] for v in vs}
            novos = [v | dict(id=v["id"] if v["id"] not in ids else f"painel · {v['id']}", base=v.get("base") or str(R.sdir(scene(lg["group"], lg["name"])))) for v in lg["versoes"]]
            c.update({k: lg[k] for k in ("kind", "jobs", "job", "poses", "db", "rodadas", "fora", "sfm", "error")}, frames=lg["frames"], registered=lg["registered"],
                     train="rodando" if lg["train"] == "rodando" else c["train"], versoes=vs + novos, mb=c["mb"] + lg["mb"], n_splats=nsp + len(novos),
                     cena=dict(g=lg["group"], n=lg["name"], train=lg["train"]), mexido=max(c["mexido"], lg["mexido"] or 0))
    for nome, e in midias().items():
        if only and only != ("estudos", nome):
            continue
        fl = lambda p: f"/file?p={quote(str(p))}&t={int(p.stat().st_mtime)}"  # noqa: E731
        gs = [dict(grupo=g.get("grupo", str(g["glob"])), nota=g.get("nota"), itens=[item_midia(p, e["pasta"]) for p in g["arquivos"]]) for g in e["grupos"]]
        ts = [i["t"] for g in gs for i in g["itens"]]
        out.append(dict(
            group="estudos", name=nome, kind="midias", verdict="", titulo=e.get("titulo") or nome, nota=e.get("nota"), externo=True,
            prep=None, sfm=None, train=None, psnr=None, frames=None, registered=None, ply=None, gerador=None,
            midias=gs, versoes=[], thumb=fl(e["pasta"] / e["thumb"]) if e.get("thumb") and (e["pasta"] / e["thumb"]).is_file() else None,
            mb=round(sum(i["mb"] for g in gs for i in g["itens"])), jobs=[], job=None, fora=0, padrao=None, recente=None,
            criado=e["pasta"].stat().st_ctime, mexido=max(ts, default=None),
        ))
    return abre_aplica(out + list(ligadas.values()))  # estudo que sumiu do Drive: os treinos dele continuam visíveis, no card da cena


# ---------------------------------------------------------------- estudos do Drive
# Cada <subprojeto>\docs\painel.json lista as versões de splat ("versoes": id, gerador, psnr, nota, ply) e a "padrao" do card.
# Incluir, tirar ou trocar versão = editar esse arquivo; o painel relê a cada consulta.
ESTUDOS = Path(R.CFG.get("estudos") or R.ROOT / "_estudos")  # config "estudos"


def estudos():
    """{pasta do subprojeto: ponteiro com caminhos absolutos}; "dir" guarda o cache do visualizador (câmeras do sparse)."""
    out = {}
    for f in sorted(ESTUDOS.glob("*/docs/painel.json")):
        sub, e = f.parent.parent, json.loads(f.read_text(encoding="utf8"))
        e |= {k: sub / e[k] for k in ("ply", "sparse", "imagens", "thumb") if e.get(k)}
        vs = e.get("versoes") or [dict(id=e.get("tentativa", "splat"), psnr=e.get("psnr"), nota=e.get("nota"), ply=e["ply"])]
        e["versoes"] = [v | {"ply": sub / v["ply"]} for v in vs]
        p = next((v for v in e["versoes"] if v["id"] == e.get("padrao")), e["versoes"][0])
        out[sub.name] = e | {"dir": p["ply"].parent, "pasta": sub}
    return out


# ---------------------------------------------------------------- estudos de mídia: vídeo, HTML, imagem, tabela
# <estudo>\00_GESTAO\painel.json com "midias": [{"grupo", "glob", "nota"}], glob relativo à raiz do estudo.
# A varredura roda a cada consulta: arquivo novo que casa com um glob aparece sozinho.
MIDIA_PASTAS = [Path(d) for d in R.CFG.get("midias") or []]  # config "midias"
MIDIA_EXT = {".mp4": "video/mp4", ".webm": "video/webm", ".html": "text/html; charset=utf-8", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
             ".png": "image/png", ".csv": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8", ".json": "text/plain; charset=utf-8",
             ".pdf": "application/pdf", ".log": "text/plain; charset=utf-8"}


def midia_raizes():
    return [f.parent.parent for d in MIDIA_PASTAS for f in sorted(d.glob("*/00_GESTAO/painel.json"))]


def midia_jsons():
    for raiz in midia_raizes():
        try:
            yield raiz, json.loads((raiz / "00_GESTAO/painel.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue  # ponytail: JSON pela metade (sync do Drive) some numa consulta e volta na seguinte


def varre(raiz, grupos):
    """Cada grupo ganha "arquivos": o que casa com "glob" (um texto ou uma lista), mais novo primeiro."""
    r, out = raiz.resolve(), []
    for g in grupos:
        fs = {p for gl in ([g["glob"]] if isinstance(g["glob"], str) else g["glob"]) for p in raiz.glob(gl)
              if p.suffix.lower() in MIDIA_EXT and "_antigos" not in p.parts and p.is_file()
              and p.stat().st_size and p.resolve().is_relative_to(r)}  # tamanho 0 = arquivo pela metade ou cópia vazia; _antigos = versão superada
        out.append(g | {"arquivos": sorted(fs, key=lambda p: p.stat().st_mtime, reverse=True)})
    return out


def midias():
    """{pasta do estudo: painel.json + "grupos"}; só estudo com "midias" no topo vira card próprio."""
    return {raiz.name: e | {"pasta": raiz, "grupos": varre(raiz, e["midias"])} for raiz, e in midia_jsons() if e.get("midias")}


def projetos_midia():
    """{projeto: "projetos"[projeto] do painel.json do estudo + "grupos"}. O projeto tem o nome da pasta na raiz de estudos
    o card junta os splats dele com os arquivos do estudo (ex.: Any4D)."""
    return {nome: pj | {"pasta": raiz, "fonte": raiz.name, "grupos": varre(raiz, pj.get("midias", []))}
            for raiz, e in midia_jsons() for nome, pj in (e.get("projetos") or {}).items()}


def item_midia(p, raiz):
    fl = f"/file?p={quote(str(p))}&t={int(p.stat().st_mtime)}"  # t muda quando o arquivo é regravado (cache de 1 h)
    q0 = p.with_name(p.stem + "_q0000.jpg")  # pôster do vídeo = quadro de amostra que o any4d_fx grava ao lado do MP4
    return dict(nome=p.relative_to(raiz).as_posix(), tipo=p.suffix.lower()[1:], url=fl, caminho=str(p),
                poster=item_midia(q0, raiz)["url"] if p.suffix.lower() == ".mp4" and q0.is_file() else None,
                mb=round(p.stat().st_size / 2**20, 1), t=p.stat().st_mtime)


# imagens que entram em relatório; quadro de vídeo e conjunto de treino ficam fora
RELATORIO = dict(grupo="Splat · imagens do relatório", glob=["docs/*.jpg", "docs/*.png", "docs/img/*.jpg", "docs/img/*.png", "docs/historico/**/*.jpg", "docs/historico/**/*.png"])


def dataset(d):
    """(sparse/0, images/) da cena; num estudo do Drive vêm do painel.json."""
    e = next((e for e in estudos().values() if e["dir"] == d), None)
    return (e["sparse"], e.get("imagens")) if e else (d / "dataset" / "sparse" / "0", d / "dataset" / "images")


def build_json():
    log = max(R.REPOS.glob("build*.log"), key=lambda p: p.stat().st_mtime, default=R.REPOS / "build.log")
    tail = log.read_text(encoding="utf8", errors="replace").strip().splitlines()[-1:] if log.exists() else []
    return dict(exe=R.LFS.exists(), faltam=motores.faltando(), tail=tail[0][-200:] if tail else "")


def scene(group, name):
    for sc in R.GROUPS[group]["scenes"]:
        if sc["name"] == name:
            return sc
    raise KeyError(name)


def scene_dir(group, name):
    return estudos()[name]["dir"] if group == "estudos" else R.sdir(scene(group, name))


_bases = {}


def base_dir(q):
    """Pasta do modelo COLMAP do splat aberto (?v=): cada versão traz "base" quando foi treinada em outras câmeras que as da cena."""
    k = (q["g"], q["n"], q.get("v"))
    if k not in _bases:  # ponytail: cache sem prazo; versão nova com outra pasta de câmeras só após reiniciar o servidor
        v = next((x for x in next(iter(scenes_json(k[:2])))["versoes"] if x["id"] == k[2]), {}) if k[2] else {}
        _bases[k] = Path(v["base"]) if v.get("base") else scene_dir(*k[:2])
    return _bases[k]


def delete_scene(group, name):
    """Apaga tudo o que a cena gerou na raiz de dados (frames, COLMAP, dataset, treino). Originais no Drive não são tocados.
    Fica só o state.json marcado como apagada, para o splat_runner não refazer a cena."""
    sc = scene(group, name)
    d, root = R.sdir(sc).resolve(), R.ROOT.resolve()
    if not d.is_relative_to(root) or d == root:
        raise RuntimeError(f"pasta fora de {root}: {d}")
    if ocupada(group, name, fila_tambem=True):
        raise RuntimeError("cena em processamento ou na fila; apague depois que terminar")
    before, errs = du(d), []
    if group == "projetos":  # criado no painel: some da lista inteiro (as fotos originais ficam onde você arrastou)
        shutil.rmtree(d, ignore_errors=True)
        R.GROUPS["projetos"]["scenes"].remove(sc)
        _sizes[0] = 0
        return dict(ok=not d.exists(), freed_mb=round((before - (du(d) if d.exists() else 0)) / 2**20),
                    errors=["parte da pasta ficou presa; tente de novo"] if d.exists() else [])
    for p in d.iterdir():
        if p.name == "state.json":
            continue
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        except OSError as e:
            errs.append(f"{p.name}: {e.strerror or e}")
    freed = before - du(d)
    st = R.state(sc)
    st.pop("ply", None)
    st.update(deleted=time.strftime("%Y-%m-%d %H:%M"), freed_mb=round(freed / 2**20) + (st.get("freed_mb") or 0),
              sfm_status="apagada", train_status="apagada")
    R.gravar_json(d / "state.json", st)
    _sizes[0] = 0  # força nova medição
    return dict(ok=not errs, freed_mb=round(freed / 2**20), errors=errs)


def ocupada(group, name, fila_tambem=False):
    """Motivo pelo qual a cena não pode ser mexida agora; None = livre."""
    sc = scene(group, name)
    d, st = R.sdir(sc), R.state(sc)
    if "frames" not in st and (d / "input").exists() and not st.get("prep_status"):
        return "preparando as fotos"
    if not st.get("sfm_status") and (d / "sfm.log").exists():
        return "COLMAP rodando"
    if st.get("sfm_status") == "ok" and not st.get("train_status") and (d / "train.log").exists():
        return "LichtFeld treinando"
    for j in job_por_cena().get((group, name), []):
        if j["status"] == "rodando" or fila_tambem:
            return f"{j['etapa']} {'rodando' if j['status'] == 'rodando' else 'na fila'}"
    return None


# ---------------------------------------------------------------- fotos da cena (curadoria antes do COLMAP)
FOTO_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".tif", ".tiff", ".webp"}
_lock_fotos = threading.Lock()


def pasta(d, fora):
    return d / ("input_fora" if fora else "input")  # fora = tirada pelo painel; o COLMAP só lê input/


def nome_ok(name):
    return bool(name) and Path(name).name == name and name.lower().endswith(".jpg")


def fotos_lista(sc):
    """[{name, fora}] em ordem de nome. 360: um item por frame (as 8 vistas entram e saem juntas)."""
    d, out = R.sdir(sc), []
    for fora in (False, True):
        b = pasta(d, fora)
        if b.exists():
            names = {p.name for p in b.glob("cam*/*.jpg")} if sc["kind"] == "pano" else {p.name for p in b.glob("*.jpg")}
            out += [dict(name=n, fora=fora) for n in names]
    return sorted(out, key=lambda i: i["name"])


def foto_arquivo(sc, name, fora):
    d = R.sdir(sc)
    if sc["kind"] == "pano":
        p = d / "pano" / name
        return p if p.exists() else pasta(d, fora) / "cam0" / name
    p = pasta(d, fora) / name
    return p if p.exists() else pasta(d, not fora) / name  # acabou de mudar de pasta


def marcar_mudanca(sc, mudou=True):
    d, st = R.sdir(sc), R.state(sc)
    frames = sum(1 for _ in pasta(d, False).rglob("*.jpg")) if pasta(d, False).exists() else 0
    R.save_state(sc, frames=frames, **({"fotos_alteradas": True} if mudou and st.get("sfm_status") in ("ok", "fail") else {}))


def mover_fotos(group, name, nomes, fora):
    sc = scene(group, name)
    if m := ocupada(group, name):
        raise RuntimeError(f"não dá para mexer nas fotos agora: {m}")
    d, n = R.sdir(sc), 0
    src, dst = pasta(d, not fora), pasta(d, fora)
    with _lock_fotos:
        for nome in filter(nome_ok, nomes):
            if sc["kind"] == "pano":
                rels = [Path(c.name) / nome for c in src.iterdir() if c.is_dir()] if src.exists() else []
            else:
                rels = [Path(nome)]
            for rel in rels:
                if (src / rel).exists():
                    (dst / rel).parent.mkdir(parents=True, exist_ok=True)
                    (src / rel).replace(dst / rel)
                    n += 1
        if n:
            marcar_mudanca(sc)
    return dict(movidas=n, frames=R.state(sc).get("frames"))


def apagar_fotos(group, name, nomes):
    """Apaga do disco (sem lixeira) as fotos da cena, estejam dentro ou fora. 360: o quadro inteiro (8 vistas + panorama)."""
    sc = scene(group, name)
    if m := ocupada(group, name):
        raise RuntimeError(f"não dá para apagar agora: {m}")
    d, n, liberado = R.sdir(sc), 0, 0
    with _lock_fotos:
        for nome in set(filter(nome_ok, nomes)):
            alvos = [d / "_thumbs" / nome]
            for fora in (False, True):
                b = pasta(d, fora)
                alvos += [c / nome for c in b.iterdir() if c.is_dir()] if sc["kind"] == "pano" and b.exists() else [b / nome]
            if sc["kind"] == "pano":
                alvos.append(d / "pano" / nome)
            achou = False
            for a in alvos:
                if a.is_file():
                    liberado += a.stat().st_size
                    a.unlink()
                    achou |= a.parent.name != "_thumbs"
            n += achou
        f = d / "nitidez.json"
        if n and f.exists():
            R.gravar_json(f, {k: v for k, v in R.ler_json(f, {}).items() if k not in set(nomes)})
        if n:
            marcar_mudanca(sc)
    _sizes[0] = 0
    return dict(apagadas=n, liberado_mb=round(liberado / 2**20, 1), frames=R.state(sc).get("frames"))


def n_fora(sc):
    b = pasta(R.sdir(sc), True)
    if not b.exists():
        return 0
    return sum(1 for _ in (b / "cam0").glob("*.jpg")) if sc["kind"] == "pano" else sum(1 for _ in b.glob("*.jpg"))


def nitidez(p):
    """Variância do Laplaciano (FIND_EDGES) com a foto reduzida a 800 px: quanto menor, mais borrada."""
    try:
        with Image.open(p) as im:
            im.draft("L", (800, 800))  # JPEG decodifica já reduzido: 360 equirretangular fica 10x mais rápido
            g = ImageOps.grayscale(im)
            g.thumbnail((800, 800))
            return round(ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).var[0], 1)
    except OSError:
        return None


def nitidez_cena(sc, itens):
    f = R.sdir(sc) / "nitidez.json"  # cache; sobrevive a rodar o COLMAP de novo
    cache = R.ler_json(f, {})
    falta = [i for i in itens if i["name"] not in cache]
    if falta:
        with ThreadPoolExecutor(4) as ex:
            for i, v in zip(falta, ex.map(lambda i: nitidez(foto_arquivo(sc, i["name"], i["fora"])), falta)):
                cache[i["name"]] = v
        with _lock_fotos:
            R.gravar_json(f, cache)
    return cache


def registradas(d):
    """Nomes (sem a pasta camK/) das fotos que o COLMAP encaixou no modelo que vai para o treino; None sem modelo."""
    if not (d / "dataset" / "sparse" / "0").exists():
        return None
    lines = [l for l in (sparse_txt(d) / "images.txt").read_text(encoding="utf8").splitlines() if l and not l.startswith("#")]
    return {Path(" ".join(l.split()[9:])).name for l in lines[::2]}


def fotos_json(group, name):
    sc = scene(group, name)
    d, st = R.sdir(sc), R.state(sc)
    itens = fotos_lista(sc)
    nit = nitidez_cena(sc, itens)
    reg = registradas(d) if st.get("sfm_status") == "ok" else None
    for i in itens:
        i["nitidez"] = nit.get(i["name"])
        i["encaixou"] = None if reg is None or i["fora"] else i["name"] in reg
    evs = sorted((d / "lfs_out").rglob("eval_step_*/*.png")) if (d / "lfs_out").exists() else []
    row = scenes_json((group, name))[0]
    return dict(cena=row, itens=itens, ocupada=ocupada(group, name), aceita_fotos=sc["kind"] in ("photos", "video"),
                avaliacao=f"/file?p={quote(str(evs[len(evs) // 2]))}" if evs else None)


def thumb_in(sc, name, fora):
    if not nome_ok(name):
        raise KeyError(name)
    dst = R.sdir(sc) / "_thumbs" / name
    if not dst.exists():
        dst.parent.mkdir(exist_ok=True)
        with Image.open(foto_arquivo(sc, name, fora)) as im:
            im.draft("RGB", (360, 360))
            im = im.convert("RGB")
            im.thumbnail((360, 360))
            im.save(dst, quality=80)
    return dst


def slug(txt):
    s = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:60]  # ASCII: COLMAP no Windows tropeça em acento no caminho


def receber_foto(group, name, arquivo, data):
    sc = scene(group, name)
    if sc["kind"] not in ("photos", "video"):
        raise RuntimeError("cena 360: as imagens vêm do vídeo, não dá para adicionar fotos")
    if Path(arquivo).suffix.lower() not in FOTO_EXT:
        raise ValueError(f"{arquivo}: formato não aceito (JPG, PNG, HEIC, TIFF ou WEBP)")
    if m := ocupada(group, name):
        raise RuntimeError(f"não dá para adicionar agora: {m}")
    d = R.sdir(sc)
    inp, stem = pasta(d, False), slug(Path(arquivo).stem) or "foto"
    inp.mkdir(parents=True, exist_ok=True)
    with _lock_fotos:  # reserva o nome; a conversão roda fora da trava
        dst, k = inp / f"{stem}.jpg", 1
        while dst.exists() or (pasta(d, True) / dst.name).exists():
            k += 1
            dst = inp / f"{stem}_{k}.jpg"
        dst.touch()
    try:
        with Image.open(io.BytesIO(data)) as im:
            R.save_input(im, dst)
    except Exception as e:
        with _lock_fotos:  # outra foto pode ter contado o nome reservado
            dst.unlink(missing_ok=True)
            marcar_mudanca(sc, mudou=False)
        raise ValueError(f"{arquivo}: não abriu como imagem ({e})")
    with _lock_fotos:
        marcar_mudanca(sc)
    return dict(nome=dst.name)


VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi"}
_preparando = set()


def fonte_estudo(nome):
    """De onde sai o material de um estudo do Drive: as imagens do painel.json (com as poses, se houver), os vídeos ou as fotos
    de fonte\\ ou dados_brutos\\. None = o estudo não tem arquivo que sirva para treinar."""
    e, sub = estudos().get(nome, {}), ESTUDOS / nome
    if (im := e.get("imagens")) and im.is_dir():
        sp = e.get("sparse")
        return dict(kind="photos", src=str(im), sparse=str(sp) if sp and (sp / "images.bin").is_file() else None)
    for d in (sub / "fonte", sub / "dados_brutos"):
        fs = sorted(f for f in d.glob("*") if f.is_file()) if d.is_dir() else []
        if v := [str(f) for f in fs if f.suffix.lower() in VIDEO_EXT]:
            return dict(kind="video", src=v)
        if sum(f.suffix.lower() in R.IMG_EXT for f in fs) >= 3:
            return dict(kind="photos", src=str(d))
    return None


def cena_do_estudo(nome):
    """Cena de trabalho de um estudo do Drive, criada no primeiro treino pedido na página dele. Copia o material para a raiz de
    dados (o Drive só é lido) e, se o estudo tem poses, começa com o COLMAP pronto. Demora: até ~1 min na primeira vez."""
    tem = lambda: next((s for s in R.GROUPS["projetos"]["scenes"] if s.get("estudo") == nome), None)  # noqa: E731
    if sc := tem():
        return sc
    f = fonte_estudo(nome)
    if not f:
        raise RuntimeError("este projeto não tem fotos nem vídeo em fonte\\ ou dados_brutos\\ para treinar")
    with _lock_fotos:
        if nome in _preparando:
            raise RuntimeError("os arquivos deste projeto já estão sendo preparados; espere terminar")
        _preparando.add(nome)
    try:
        if sc := tem():
            return sc
        base, k = slug(nome) or "estudo", 1
        usados = {s["name"] for g in R.GROUPS.values() for s in g["scenes"]}
        n = base
        while n in usados or (R.PROJ / n / "projeto.json").exists():
            k += 1
            n = f"{base}_{k}"
        sc = dict(name=n, estudo=nome, titulo=estudos().get(nome, {}).get("titulo") or nome, kind=f["kind"], src=f["src"], verdict="estudo",
                  max_photos=10**6, criado=time.strftime("%Y-%m-%d %H:%M"))  # sem subamostra: os mesmos arquivos do estudo
        d = R.PROJ / n
        shutil.rmtree(d, ignore_errors=True)  # sem projeto.json = preparo que morreu no meio
        sv = sc | {"root": R.PROJ}
        try:
            R.prep(sv)
            if (R.state(sv).get("frames") or 0) < 3:
                raise RuntimeError("menos de 3 fotos abriram; veja os arquivos do projeto")
            if sp := f.get("sparse"):  # as poses valem para as imagens originais: o dataset leva as originais, sem reduzir
                shutil.copytree(sp, d / "dataset" / "sparse" / "0")
                shutil.copytree(f["src"], d / "dataset" / "images")
                n_bin = lambda a: int.from_bytes(open(Path(sp) / a, "rb").read(8), "little") if (Path(sp) / a).is_file() else None  # noqa: E731,SIM115
                R.save_state(sv, sfm_status="ok", registered=n_bin("images.bin"), points=n_bin("points3D.bin"), models=1)
            (d / "projeto.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf8")  # por último: só cena completa existe
        except BaseException:
            shutil.rmtree(d, ignore_errors=True)
            raise
        R.GROUPS["projetos"]["scenes"].append(sv)
        _sizes[0] = 0
        return sv
    finally:
        _preparando.discard(nome)


def novo_projeto(titulo):
    nome = slug(titulo)
    if not nome:
        raise ValueError("dê um nome ao projeto")
    if any(sc["name"] == nome for g in R.GROUPS.values() for sc in g["scenes"]) or (R.PROJ / nome).exists():
        raise RuntimeError(f"já existe um projeto chamado {nome}")
    sc = dict(name=nome, titulo=titulo.strip()[:120], kind="photos", verdict="novo", criado=time.strftime("%Y-%m-%d %H:%M"))
    (R.PROJ / nome).mkdir(parents=True)
    R.gravar_json(R.PROJ / nome / "projeto.json", sc)
    sc["root"] = R.PROJ
    R.GROUPS["projetos"]["scenes"].append(sc)
    R.save_state(sc, frames=0)
    _sizes[0] = 0
    return dict(g="projetos", n=nome)


# ---------------------------------------------------------------- fila COLMAP / LichtFeld
FILA = R.ROOT / "fila.json"
ETAPAS = {"colmap": "sfm", "lichtfeld": "train", "teste": "train"}  # etapa da fila -> chave de status no state.json
_lock_fila = threading.RLock()


def fila_ler():
    try:
        return R.ler_json(FILA, [])
    except ValueError:  # arquivo preso (PermissionError) sobe: devolver vazio aqui faria a próxima gravação apagar tudo
        return []


def fila_gravar(jobs):
    ativos = [j for j in jobs if j["status"] in ("na_fila", "rodando")]
    fim = [j for j in jobs if j["status"] not in ("na_fila", "rodando")][-30:]  # histórico curto
    R.gravar_json(FILA, sorted(ativos + fim, key=ordem))


ordem = lambda j: j.get("ordem", j["criado"])  # noqa: E731  "ordem" só existe depois de o usuário reordenar
pausa_arq = lambda: R.ROOT / "fila.pausa"  # noqa: E731  arquivo existe = fila pausada (sobrevive a reinício do servidor)


def fila_ordem(ids):
    """Nova ordem dos itens na fila: ids vêm primeiro, na ordem dada; os outros seguem na ordem de antes.
    As chaves de ordem são as mesmas de antes, redistribuídas: quem já roda não muda de lugar."""
    with _lock_fila:
        jobs = fila_ler()
        esp = sorted((j for j in jobs if j["status"] == "na_fila"), key=ordem)
        por_id = {j["id"]: j for j in esp}
        if fora := [i for i in ids if i not in por_id]:
            raise RuntimeError(f"fora da fila: {', '.join(fora)}")
        nova = [por_id[i] for i in dict.fromkeys(ids)] + [j for j in esp if j["id"] not in ids]
        for j, k in zip(nova, sorted(ordem(j) for j in esp)):
            j["ordem"] = k
        fila_gravar(jobs)
    return dict(ok=True, ids=[j["id"] for j in nova])


def fila_pausar(on):
    """Pausada: o que já roda termina, nada novo começa."""
    if on:
        pausa_arq().touch()
    else:
        pausa_arq().unlink(missing_ok=True)
    return dict(pausada=pausa_arq().exists())


def ajustes_json():
    return dict(valores=R.ajustes(), mudados=R.ajustes_mudados(), fabrica=R.AJUSTES, faixas=R.AJUSTES_FAIXA, cpu=os.cpu_count() or 1)


def ajustes_gravar(d):
    """{chave: valor}; null volta ao valor de fábrica. O arquivo guarda só o que difere da fábrica."""
    if not isinstance(d, dict):
        raise ValueError("ajustes: esperava um objeto")
    for k, v in d.items():
        if k not in R.AJUSTES or (v is not None and not R.ajuste_ok(k, v)):
            raise ValueError(f"ajuste inválido: {str(k)[:40]} = {str(v)[:40]}")
    with _lock_fila:  # a fila não lê a regra no meio da troca
        novo = {k: v for k, v in (R.ajustes_mudados() | d).items() if v is not None and v != R.AJUSTES[k]}
        R.gravar_json(R.ajustes_arq(), novo)
    return ajustes_json()


def job_por_cena():
    """(grupo, cena) -> jobs ativos da cena, o que roda primeiro. Uma cena pode ter COLMAP e LichtFeld encadeados."""
    out, pos = {}, dict.fromkeys(ETAPAS, 0)
    for j in fila_ler():
        if j["status"] == "na_fila":
            pos[j["etapa"]] += 1
            out.setdefault((j["g"], j["n"]), []).append(dict(j, pos=pos[j["etapa"]]))
        elif j["status"] == "rodando":
            out.setdefault((j["g"], j["n"]), []).insert(0, dict(j, pos=0))
    return out


def colmap_vem(group, name):
    """O COLMAP desta cena ainda vai terminar: está na fila do painel ou rodando (painel ou lote)."""
    sc = scene(group, name)
    st = R.state(sc)
    return any(j["etapa"] == "colmap" for j in job_por_cena().get((group, name), [])) or \
        (not st.get("sfm_status") and (R.sdir(sc) / "sfm.log").exists())


usa_colmap_da_cena = M.usa_colmap_da_cena  # preset sem "colmap" (ou pipeline que começa nas poses) treina sobre o COLMAP da cena


def enfileirar_teste(group, name, nome, refaz=False):
    sc, st = scene(group, name), R.state(scene(group, name))
    p = R.preset(nome)
    if st.get("deleted"):
        raise RuntimeError("cena apagada")
    if (st.get("frames") or 0) < 3:
        raise RuntimeError("precisa de pelo menos 3 fotos dentro")
    existe = (R.sdir(R.rodada(sc, nome)) / "state.json").exists()
    if existe and not refaz:
        raise RuntimeError(f"a rodada {nome} desta cena já existe; repita pela página do projeto ou apague runs\\{nome}")
    if any(j["etapa"] == "teste" and j.get("preset") == nome for j in job_por_cena().get((group, name), [])):
        raise RuntimeError(f"{nome} desta cena já está na fila")
    if falta := R.script_faltando(p) + M.faltando(p):
        raise RuntimeError("este preset roda um script que falta nesta máquina: " + ", ".join(falta))
    col = M.colmap_de(p)
    if usa_colmap_da_cena(p) and st.get("sfm_status") != "ok" and not colmap_vem(group, name):
        raise RuntimeError("este preset treina sobre o COLMAP da cena, que não deu ok")
    if col and col.get("reusa_db"):
        if not (R.sdir(sc) / "distorted" / "db.db").exists():
            raise RuntimeError("este preset reaproveita o db.db da cena, que não existe; rode o COLMAP dela antes")
        if col.get("extractor"):  # SIFT e ALIKED não se misturam no mesmo banco
            raise RuntimeError("preset com reusa_db não pode trocar o extrator")
    with _lock_fila:
        jobs = fila_ler()
        jobs.append(dict(id=str(time.time_ns()), g=group, n=name, etapa="teste", preset=nome, status="na_fila", criado=time.time())
                    | (dict(refaz=True) if existe else {}))
        fila_gravar(jobs)
    return dict(ok=True)


def enfileirar(group, name, etapa, preset=None, refaz=False):
    motores.exige()
    if etapa == "teste":
        R.preset(preset)  # preset errado não pode custar o preparo de um estudo
    if group == "estudos":
        sc = cena_do_estudo(name)
        group, name = "projetos", sc["name"]
    sc = scene(group, name)
    if etapa == "teste":
        return enfileirar_teste(group, name, preset, refaz)
    if etapa not in ETAPAS:
        raise KeyError(etapa)
    st = R.state(sc)
    if st.get("deleted"):
        raise RuntimeError("cena apagada")
    if etapa == "colmap" and (st.get("frames") or 0) < 3:
        raise RuntimeError("precisa de pelo menos 3 fotos dentro")
    if any(j["etapa"] == etapa for j in job_por_cena().get((group, name), [])):
        raise RuntimeError(f"{etapa} desta cena já está na fila")
    if etapa == "lichtfeld" and colmap_vem(group, name):
        pass  # encadeado: o LichtFeld espera o COLMAP desta cena terminar
    elif etapa == "lichtfeld" and st.get("sfm_status") != "ok":
        raise RuntimeError("o COLMAP precisa dar ok antes do LichtFeld")
    elif m := ocupada(group, name, fila_tambem=etapa == "colmap"):
        raise RuntimeError(f"cena ocupada: {m}")
    with _lock_fila:
        jobs = fila_ler()
        jobs.append(dict(id=str(time.time_ns()), g=group, n=name, etapa=etapa, status="na_fila", criado=time.time()))
        fila_gravar(jobs)
    return dict(ok=True)


_proc_cache = [0.0, []]


def processos():  # ponytail: PowerShell leva ~1 s; fila e controle dividem uma leitura a cada 4 s
    if time.time() - _proc_cache[0] < 4:
        return _proc_cache[1]
    _proc_cache[:] = [time.time(), R.SO.processos()]
    return _proc_cache[1]


def gpu_ocupada(procs, nossos):
    """LichtFeld fora da fila (o lote antigo, a GUI aberta): a GPU de 8 GB aguenta um treino por vez.
    ponytail: COLMAP de fora da fila não conta; de fábrica ele é só CPU."""
    pai = {p["pid"]: p["ppid"] for p in procs}

    def nosso(pid):
        for _ in range(30):
            if pid in nossos:
                return True
            pid = pai.get(pid)
            if not pid:
                return False
        return False
    for p in procs:
        if nosso(p["pid"]):
            continue
        if p["nome"] == "lichtfeld-studio.exe":
            return f"o LichtFeld já está rodando fora da fila (PID {p['pid']})"
        if p["nome"] == "python.exe" and "splat_runner.py" in p["cmd"]:
            args = p["cmd"].split("splat_runner.py", 1)[1].split()
            if args and args[0] in ("train", "all", "lichtfeld"):
                return "o treino em lote iniciado antes do painel ainda está rodando"
    return None


# ---------------------------------------------------------------- aviso de VRAM antes do próximo treino
VRAM_SISTEMA = {"dwm", "csrss", "system", "idle", "explorer", "searchhost", "startmenuexperiencehost", "shellexperiencehost", "textinputhost"}
PS_VRAM = ("(Get-Counter '\\GPU Process Memory(*)\\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples | "
           "Where-Object CookedValue -gt 50MB | ForEach-Object { if ($_.InstanceName -match 'pid_(\\d+)_') { $i = [int]$matches[1]; "
           "\"$i`t$((Get-Process -Id $i -ErrorAction SilentlyContinue).ProcessName)`t$([int]($_.CookedValue / 1MB))\" } }")
_vram_cache = [0.0, []]


def vram_apps():
    """[{pid, nome, mb}] da VRAM dedicada por processo (contador do Windows; o nvidia-smi dá N/A no WDDM). Cache de 15 s."""
    if time.time() - _vram_cache[0] < 15:
        return _vram_cache[1]
    soma = {}
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", PS_VRAM], capture_output=True, text=True, errors="replace",
                           timeout=20, creationflags=R.NW)
        for l in r.stdout.splitlines():
            pid, nome, mb = (l.split("\t") + ["", ""])[:3]
            if pid.isdigit() and mb.isdigit():
                a = soma.setdefault(int(pid), dict(pid=int(pid), nome=nome or "?", mb=0))
                a["mb"] += int(mb)
    except (OSError, subprocess.SubprocessError):
        pass
    _vram_cache[:] = [time.time(), sorted(soma.values(), key=lambda a: -a["mb"])]
    return _vram_cache[1]


def aviso_vram(gpu, apps, precisa_mb, nossos=()):
    """None ou {livre_mb, precisa_mb, apps}: a VRAM livre não cabe o próximo treino. Aqui só avisa; a fila espera se "vram_espera" estiver ligado."""
    if not gpu or not gpu.get("mem_total_mb"):
        return None
    livre = gpu["mem_total_mb"] - gpu["mem_mb"]
    if livre >= precisa_mb:
        return None
    apps = apps() if callable(apps) else apps  # o contador do Windows custa ~2 s: só quando falta VRAM
    outros = [dict(nome=a["nome"], mb=a["mb"]) for a in apps
              if a["pid"] not in nossos and a["nome"].lower() not in VRAM_SISTEMA and a["mb"] >= 300]
    return dict(livre_mb=livre, precisa_mb=precisa_mb, apps=outros[:4])


def aviso_vram_fila(gpu):
    """Aviso para o próximo job de GPU da fila, se nenhum treino nosso roda agora (aí a VRAM ocupada é nossa)."""
    jobs = fila_ler()
    if any(j["status"] == "rodando" and j["etapa"] in ("lichtfeld", "teste") for j in jobs):
        return None
    prox = next((j for j in sorted(jobs, key=ordem) if j["status"] == "na_fila" and j["etapa"] in ("lichtfeld", "teste")), None)
    a = prox and aviso_vram(gpu, vram_apps, R.ajustes()["vram_mb"], {j.get("pid") for j in jobs})
    return a and a | dict(g=prox["g"], n=prox["n"], etapa=prox["etapa"], preset=prox.get("preset"))


def rodada_de(j):
    """Cena do job: a própria cena, ou a rodada <cena>\\runs\\<preset> num teste."""
    sc = scene(j["g"], j["n"])
    return R.rodada(sc, j["preset"]) if j["etapa"] == "teste" else sc


# python.exe (não pythonw): processos() só lista python.exe, e é por ele que a fila reencontra o job depois de reiniciar
PY = str(Path(sys.executable).with_name("python.exe")) if R.SO.WIN else sys.executable


def iniciar(j):
    """O runner nasce desacoplado do servidor: fechar ou reiniciar o painel não mata um COLMAP de 3 h."""
    d = R.sdir(rodada_de(j))
    if j.get("refaz") and j["etapa"] == "teste" and d.parent.name == "runs" and d.exists():  # o usuário confirmou; o treino antigo vale até este começar
        shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    # -EP e não -I: isola igual, mas enxerga o site-packages do usuário, onde o pip instala (Pillow) sem admin
    cmd = [PY, "-EP", str(HERE / "splat_runner.py"), j["etapa"], "--grupo", j["g"], j["n"]]
    if j["etapa"] == "teste":
        cmd[4:4] = ["--preset", j["preset"]]
    with open(d / "fila.log", "a", encoding="utf8") as log:  # o filho herda o handle; o servidor fecha a cópia dele já
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {j['etapa']} {j.get('preset') or ''}\n")
        log.flush()
        p = R.SO.solto(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, cwd=HERE, close_fds=True)
    j.update(status="rodando", pid=p.pid, inicio=time.time(), espera=None)


def caiu_antes(j):
    """Última linha do fila.log se o runner morreu sem gravar o state.json: o que está lá é de uma rodada anterior."""
    d = R.sdir(rodada_de(j))
    try:
        if (d / "state.json").stat().st_mtime >= j["inicio"]:
            return None
    except (OSError, KeyError):
        pass
    try:
        linhas = (d / "fila.log").read_text(encoding="utf8", errors="replace").split("\n=== ")[-1].strip().splitlines()[1:]
    except OSError:
        linhas = []
    return "o runner parou antes de começar: " + (linhas[-1][:250] if linhas else "sem mensagem; veja fila.log")


def concluir(j):
    if erro := caiu_antes(j):
        j.update(status="falhou", fim=time.time(), erro=erro, psnr=None)
        _sizes[0] = 0
        return
    k = ETAPAS[j["etapa"]]
    st = R.state(rodada_de(j))
    ok = st.get(f"{k}_status") == "ok"
    erro = st.get("sfm_error") if st.get("sfm_status") == "fail" else st.get(f"{k}_error") or st.get("sfm_error")
    j.update(status="ok" if ok else "falhou", fim=time.time(), erro=None if ok else (erro or "terminou sem resultado"),
             psnr=st.get("psnr"))
    _sizes[0] = 0


def vivo(j, procs):
    """O runner do job ainda roda: mesmo PID e linha de comando do splat_runner (PID reaproveitado não engana)."""
    return any(p["pid"] == j.get("pid") and "splat_runner.py" in p["cmd"] for p in procs)


def treino_de_teste(jobs):
    """Teste rodando que já chegou no treino (train.log criado e sem resultado): a GPU é dele."""
    for j in jobs:
        if j["etapa"] == "teste" and j["status"] == "rodando":
            r = rodada_de(j)
            if (R.sdir(r) / "train.log").exists() and not R.state(r).get("train_status"):
                return f"a GPU está com o teste {j['n']} · {j['preset']}"
    return None


ONNX = {  # tipo de feature/matcher do COLMAP -> modelos que ele baixa na primeira vez (cache em ~\.cache\colmap)
    "ALIKED_N16ROT": ["aliked-n16rot"], "ALIKED_N32": ["aliked-n32"], "LOMA": ["loma_detector", "loma_descriptor_dedode_g"],
    "SIFT_LIGHTGLUE": ["sift-lightglue"], "ALIKED_BRUTEFORCE": ["bruteforce-matcher"], "ALIKED_LIGHTGLUE": ["aliked-lightglue"],
    "LOMA_BRUTEFORCE": ["bruteforce-matcher"], "LOMA_B": ["loma_matcher_B"],
}
ONNX_URL = {  # copiado do --help do COLMAP 4.2.1: url;sha256
    "aliked-n16rot": ("https://github.com/colmap/colmap/releases/download/3.13.0/aliked-n16rot.onnx", "39c423d0a6f03d39ec89d3d1d61853765c2fb6a8b8381376c703e5758778a547"),
    "aliked-n32": ("https://github.com/colmap/colmap/releases/download/3.13.0/aliked-n32.onnx", "a077728a02d2de1a775c66df6de8cfeb7c6b51ca57572c64c680131c988c8b3c"),
    "aliked-lightglue": ("https://github.com/colmap/colmap/releases/download/3.13.0/aliked-lightglue.onnx", "b9a5de7204648b18a8cf5dcac819f9d30de1a5961ef03756803c8b86c2dceb8d"),
    "sift-lightglue": ("https://github.com/colmap/colmap/releases/download/3.13.0/sift-lightglue.onnx", "e0500228472b43f92b3d36881a09b3310d3b058b56187b246cc7b9ab6429096e"),
    "bruteforce-matcher": ("https://github.com/colmap/colmap/releases/download/3.13.0/bruteforce-matcher.onnx", "3c1282f96d83f5ffc861a873298d08bbe5219f59af59223f5ceab5c41a182a47"),
    "loma_detector": ("https://github.com/davnords/storage/releases/download/loma/loma_detector.onnx", "b6af99c5e730034ac9b675d1ebe05d0679af4569a3c26f10a6a50f91e02dc512"),
    "loma_descriptor_dedode_g": ("https://github.com/davnords/storage/releases/download/loma/loma_descriptor_dedode_g.onnx", "5a7b9eaf7425d4513c5d7feae86080bae7ed3aceae7fb1b9f059d0752e2ad564"),
    "loma_matcher_B": ("https://github.com/davnords/storage/releases/download/loma/loma_matcher_B.onnx", "ba5a2773b29cace19f1240e14e5a080cca3eaf9f69a7adb829a1d470557001c7"),
}
CACHE_ONNX = Path.home() / ".cache" / "colmap"
_baixando = {}  # modelo -> "baixando" | "erro: ..."


def onnx_faltando(nome_preset):
    """Modelos ONNX que o preset usa e ainda não estão no cache do COLMAP."""
    col = M.colmap_de(R.preset(nome_preset)) or {}
    tipos = [str(v) for f in (col.get("extractor"), col.get("matcher_flags")) for k, v in (f or {}).items() if k.endswith(".type")]
    precisa = {m for t in tipos for m in ONNX.get(t.upper(), [])}
    return sorted(m for m in precisa if not any(p.stat().st_size > 0 for p in CACHE_ONNX.glob(f"*-{m}.onnx")))


def baixar_onnx(modelos):
    """Baixa para o cache do COLMAP com o nome que ele procura (<sha>-<nome>.onnx), conferindo o sha256."""
    import hashlib, urllib.request

    def um(m):
        url, sha = ONNX_URL[m]
        tmp = CACHE_ONNX / f"{sha}-{m}.onnx.part"
        try:
            CACHE_ONNX.mkdir(parents=True, exist_ok=True)
            h = hashlib.sha256()
            with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
                while b := r.read(1 << 20):
                    h.update(b)
                    f.write(b)
            if h.hexdigest() != sha:
                raise ValueError("sha256 não confere")
            tmp.replace(CACHE_ONNX / f"{sha}-{m}.onnx")
            _baixando.pop(m, None)
        except Exception as e:
            tmp.unlink(missing_ok=True)
            _baixando[m] = f"erro: {e}"
    for m in modelos:
        if m in ONNX_URL and _baixando.get(m) != "baixando":
            _baixando[m] = "baixando"
            threading.Thread(target=um, args=(m,), daemon=True).start()
    return dict(ok=True, baixando=sorted(_baixando))


def fila_passo():
    with _lock_fila:
        jobs, mudou, cache = fila_ler(), False, []
        procs = lambda: cache or cache.extend(processos()) or cache  # noqa: E731  só chama o PowerShell se precisar
        for j in [j for j in jobs if j["status"] == "rodando"]:
            if not vivo(j, procs()):  # o PID é a única fonte: vale igual depois de o servidor reiniciar
                concluir(j)
                mudou = True
        if mudou:
            fila_gravar(jobs)  # ocupada() lê o arquivo: o job concluído não pode segurar a cena neste mesmo passo
        if pausa_arq().exists():
            for j in jobs:
                if j["status"] == "na_fila" and j.get("espera") != "fila pausada":
                    j["espera"], mudou = "fila pausada", True
            if mudou:
                fila_gravar(jobs)
            return
        sem = motores.faltando() if any(j["status"] == "na_fila" for j in jobs) else []
        sem = sem and "falta instalar ou apontar: " + "; ".join(motores.PORQUE[k] for k in sem)
        nossos = {j["pid"] for j in jobs if j["status"] == "rodando"}
        aj, sift = R.ajustes(), R.sift_gpu()
        for etapa in ETAPAS:
            if any(j["status"] == "rodando" and j["etapa"] == etapa for j in jobs):
                continue
            usa_gpu = (etapa in ("lichtfeld", "teste") or sift) and any(j["status"] == "na_fila" and j["etapa"] == etapa for j in jobs)
            gpu = None
            if usa_gpu and aj["gpu_um"]:
                gpu = gpu_ocupada(procs(), nossos)
                if not gpu and R.gpu_lock().exists():  # trava comum com as threads de treino (mkdir no início, rmdir no fim)
                    gpu = "GPU travada por outro treino (.gpu_lock)"
                if not gpu and etapa == "lichtfeld":
                    gpu = treino_de_teste(jobs)
                # SIFT na GPU: o COLMAP também é trabalho de GPU. A marca no job vale se a pessoa voltar para a CPU com ele rodando
                if not gpu and any(j["status"] == "rodando" and (sift or j.get("sift_gpu")) for j in jobs):
                    gpu = "GPU ocupada por outro trabalho da fila"
            if usa_gpu and not gpu and aj["vram_espera"] and aviso_vram(plano.agora().get("gpu"), (), aj["vram_mb"]):
                gpu = "esperando VRAM livre"
            for prox in [j for j in jobs if j["status"] == "na_fila" and j["etapa"] == etapa]:
                st = R.state(scene(prox["g"], prox["n"]))
                motivo = sem or gpu
                if not motivo and etapa == "lichtfeld" and st.get("sfm_status") != "ok":
                    if colmap_vem(prox["g"], prox["n"]):
                        motivo = "esperando o COLMAP desta cena"
                    else:
                        prox.update(status="falhou", fim=time.time(), erro="o COLMAP desta cena não deu ok")
                        mudou = True
                        continue
                if etapa == "teste" and not any(p["nome"] == prox["preset"] for p in R.presets()):
                    prox.update(status="falhou", fim=time.time(), erro=f"preset {prox['preset']} não existe mais")
                    mudou = True
                    continue
                if not motivo and etapa == "teste":
                    if falta := onnx_faltando(prox["preset"]):
                        motivo = f"aguardando download dos modelos ONNX ({', '.join(falta)})"
                    elif usa_colmap_da_cena(R.preset(prox["preset"])) and st.get("sfm_status") != "ok" and colmap_vem(prox["g"], prox["n"]):
                        motivo = "esperando o COLMAP desta cena"
                if not motivo and (m := ocupada(prox["g"], prox["n"])):
                    motivo = f"esperando a cena liberar ({m})"
                if motivo:
                    mudou |= prox.get("espera") != motivo
                    prox["espera"] = motivo
                    continue
                prox["sift_gpu"] = sift
                iniciar(prox)
                nossos.add(prox["pid"])
                fila_gravar(jobs)  # ocupada() lê o arquivo: a próxima faixa deste passo já vê a cena ocupada
                mudou = True
                break
        if mudou:
            fila_gravar(jobs)


def fila_loop():
    while True:
        try:
            fila_passo()
        except Exception as e:  # a fila nunca para por erro de um passo
            print("fila:", repr(e), flush=True)
        time.sleep(4)


def cancelar(jid):
    with _lock_fila:
        jobs = fila_ler()
        j = next((j for j in jobs if j["id"] == jid), None)
        if not j or j["status"] not in ("na_fila", "rodando"):
            raise RuntimeError("esse item não está mais na fila")
        if j["status"] == "rodando":
            if vivo(j, processos()):  # só o runner que a fila abriu, com a árvore dele (COLMAP/LichtFeld)
                R.SO.encerra(j["pid"])
            r = rodada_de(j)
            k = "train" if R.state(r).get("sfm_status") == "ok" else "sfm"
            if j["etapa"] != "teste":
                k = ETAPAS[j["etapa"]]
            R.save_state(r, **{f"{k}_status": "fail", f"{k}_error": "cancelado no painel"})
        j.update(status="cancelado", fim=time.time())
        fila_gravar(jobs)
    return dict(ok=True)


def encerrar_proc(pid):
    """Encerra um processo de treino que a tela mostra (e os filhos dele). Só PID dessa lista, lida agora: nunca um processo qualquer do PC."""
    plano._ag[0] = 0
    if not any(p["pid"] == pid for p in plano.agora()["procs"]):
        raise RuntimeError("esse processo não está mais rodando")
    R.SO.encerra(pid)
    plano._ag[0] = _proc_cache[0] = 0  # a próxima leitura já não mostra o processo
    return dict(ok=True)


# ---------------------------------------------------------------- controle: o que roda agora, o que vem, quando acaba
RX_PROG = re.compile(r"(?:Processed file|Processing image) \[(\d+)/(\d+)\]")
RX_RUNNER = re.compile(r"splat_runner\.py\s+(\w+)(?:\s+--grupo\s+(\w+))?")
PESO_SFM = {"feature_extractor": .15, "rig_configurator": 0, "exhaustive_matcher": .6, "sequential_matcher": .6,
            "mapper": .2, "image_undistorter": .05}  # ponytail: fatia típica de cada passo no tempo do COLMAP


def nasc(p):
    st = p.stat()
    return getattr(st, "st_birthtime", st.st_ctime)  # Windows: criação do arquivo = início da etapa


def cauda(p, n=1 << 16):
    with open(p, "rb") as f:
        f.seek(max(0, p.stat().st_size - n))
        return f.read().decode("utf8", "replace")


def glog_ts(l):
    try:
        return time.mktime(time.strptime(l[1:18], "%Y%m%d %H:%M:%S"))
    except ValueError:
        return None


def tempos_tipicos():
    """Tempo típico a partir das cenas já feitas: treino = mediana; COLMAP = c·n² (exaustivo) ou c·n (sequencial)."""
    tr, c = [], {"photos": [], "video": [], "pano": []}
    for g in R.GROUPS.values():
        for sc in g["scenes"]:
            st = R.state(sc)
            if st.get("train_status") == "ok" and st.get("train_s"):
                tr.append(st["train_s"])
            if st.get("sfm_status") == "ok" and st.get("sfm_s") and st.get("frames"):
                c[sc["kind"]].append(st["sfm_s"] / st["frames"] ** (2 if sc["kind"] == "photos" else 1))
    med = lambda v, d: sorted(v)[len(v) // 2] if v else d  # noqa: E731
    return med(tr, 300), {"photos": med(c["photos"], .05), "video": med(c["video"], 1.0), "pano": med(c["pano"], 15.0)}


def estimativa(sc, etapa, tip):
    """sc numa etapa "teste" é a rodada (R.rodada): name = preset, base = a cena."""
    if etapa == "lichtfeld":
        return tip[0] * (R.state(sc).get("iters") or R.ITERS) / R.ITERS
    n = max(3, R.state(sc.get("base") or sc).get("frames") or 3)
    col = max(30, tip[1][sc["kind"]] * n ** (2 if sc["kind"] == "photos" else 1))
    if etapa != "teste":
        return col
    c = M.colmap_de(next((p for p in R.presets() if p["nome"] == sc["name"]), {"colmap": {}}))  # sem "colmap" = só treino
    col = 0 if c is None else col * (.25 if c.get("reusa_db") else 1)  # ponytail: mapper sozinho ~ 1/4 do COLMAP
    return col + tip[0] * iters_de(sc["name"]) / R.ITERS


def iters_de(nome):
    """Iterações de treino de um preset (sem "lfs" = o padrão do painel, como no runner)."""
    try:
        p = R.preset(nome)
        if "etapas" in p:
            s = next((s for s in p["etapas"] if s.get("plugin") in ("lichtfeld", "brush")), None)
            return int(M.resolve(s)[1]["iters"]) if s else R.ITERS
        lfs = p.get("lfs") or (R.padrao() or {}).get("lfs") or {}
    except KeyError:  # preset apagado do presets.json com rodada na fila
        lfs = {}
    return int(lfs.get("iters") or R.ITERS)


def progresso(sc, etapa):
    """(fração 0–1, descrição do passo, segundos que faltam) do que está rodando; None se não deu para ler."""
    d, agora = R.sdir(sc), time.time()
    try:
        if etapa == "lichtfeld":
            t0 = nasc(d / "train.log")
            li = d / "lfs_internal.log"
            it = re.findall(r"at iter (\d+)", cauda(li, 1 << 20)) if li.exists() else []
            if not it and li.exists() and li.stat().st_size > 1 << 20:
                return .97, "avaliando e salvando", 30  # a avaliação final enche o log de mensagens de carga de imagem
            it = it or re.findall(r"(?:Refine|Eval) iter (\d+)", cauda(d / "train.log"))  # Brush: só o train.log
            n = R.state(sc).get("iters") or R.ITERS
            f = int(it[-1]) / n if it else 0
            if f < .03:
                return f, "carregando o dataset", None
            return f, f"iteração {it[-1]}/{n}", (agora - t0) * (1 - f) / f + 20
        txt = (d / "sfm.log").read_text(encoding="utf8", errors="replace")
        secs = txt.split("\n$ ")
        # o caminho do exe tem espaço ("Gaussian Splatting"): split() dava o passo "Gaussian" em todas as etapas (bug 14/12)
        cab = secs[-1].split("\n", 1)[0]
        m = re.match(r".*?([\w-]+)\.exe\"?\s+(\w+)", cab) or re.search(r"(?:^|/)(colmap)\"?\s+(\w+)", cab)  # sem .exe no Mac e no PATH
        passo = (m[2] if m[1] == "colmap" else m[1]) if m else ""
        corpo, f = secs[-1], None
        if m := re.findall(r"Processed file \[(\d+)/(\d+)\]", corpo):
            f = int(m[-1][0]) / int(m[-1][1])
        if m := re.findall(r"Processing image \[(\d+)/(\d+)\]", corpo):
            f = int(m[-1][0]) / int(m[-1][1])
        if m := re.findall(r"Processing block \[(\d+)/(\d+), (\d+)/(\d+)\]", corpo):
            i, n, j, k = map(int, m[-1])
            f = ((i - 1) * k + j) / (n * k) if n * k > 1 else None  # até 50 fotos é um bloco só: marcava 100 % no começo do matching
        if m := re.findall(r"num_reg_frames=(\d+)", corpo):
            f = min(.95, int(m[-1]) / max(1, R.state(sc).get("frames") or 1))
        ordem = [k for k in PESO_SFM if k != ("exhaustive_matcher" if sc["kind"] == "video" or sc["kind"] == "pano" else "sequential_matcher")]
        if sc["kind"] != "pano":
            ordem.remove("rig_configurator")
        w = PESO_SFM.get(passo, .1)
        feito = sum(PESO_SFM[k] for k in ordem[:ordem.index(passo)]) if passo in ordem else 0
        nome = {"feature_extractor": "features", "rig_configurator": "rig", "exhaustive_matcher": "matching",
                "sequential_matcher": "matching", "mapper": "mapper", "image_undistorter": "undistort"}.get(passo, passo)
        if not f or f < .01:
            return feito, nome, None
        t_passo = next((t for l in corpo.splitlines() if l[:1] == "I" and (t := glog_ts(l))), None)
        if not t_passo:
            return feito + w * f, nome, None
        dur_passo = (agora - t_passo) / f
        pts = []  # (t, f) de cada linha de progresso; retomada: o matcher pula os pares feitos numa rajada no começo
        for l in corpo.splitlines():
            if (m := RX_PROG.search(l)) and (t := glog_ts(l)):
                pts.append((t, int(m[1]) / int(m[2])))
        if len(pts) > 5:  # ritmo das últimas 30 linhas; na retomada a rajada sai da janela em poucos minutos
            t0, f0 = pts[-min(30, len(pts) - 1) - 1]
            if f > f0 and agora > t0:
                dur_passo = (agora - t0) / (f - f0)
        depois = sum(PESO_SFM[k] for k in ordem[ordem.index(passo) + 1:]) if passo in ordem else 0
        resta = dur_passo * (1 - f) + (dur_passo / w * depois if w else 0)
        return feito + w * f, f"{nome} {f:.0%}", resta
    except (OSError, ValueError, IndexError):
        return None


def lotes_externos(procs, nossos):
    """Rodadas do splat_runner abertas fora do painel (terminal, agente): [(etapa, grupo, rodando)], na ordem em que rodam.
    Uma cadeia em bash (a; b; c) vira os itens seguintes ao que está rodando."""
    pai = {p["pid"]: p["ppid"] for p in procs}
    por_pid = {p["pid"]: p for p in procs}

    def nosso(pid):
        for _ in range(30):
            if pid in nossos:
                return True
            pid = pai.get(pid)
            if not pid:
                return False
        return False
    out = []
    for p in procs:
        if p["nome"] != "python.exe" or nosso(p["pid"]) or not (m := RX_RUNNER.search(p["cmd"])):
            continue
        atual = (m.group(1), m.group(2) or "lote")
        out.append(atual + (True,))
        q, cadeia = p["ppid"], []
        for _ in range(5):  # sobe até achar o bash que tem a cadeia de comandos
            pp = por_pid.get(q)
            if not pp:
                break
            cadeia = [(e, g or "lote") for e, g in RX_RUNNER.findall(pp["cmd"])]
            if len(cadeia) > 1:
                break
            q = pp["ppid"]
        if atual in cadeia:
            out += [c + (False,) for c in cadeia[cadeia.index(atual) + 1:]]
    return out


def cenas_do_lote(etapa, grupo, rodando):
    """Cenas que uma rodada em lote ainda vai processar, na ordem do splat_runner (treino: mais registradas primeiro)."""
    out = []
    for sc in R.GROUPS.get(grupo, {}).get("scenes", []):
        st, d = R.state(sc), R.sdir(sc)
        if st.get("deleted"):
            continue
        if etapa in ("train", "lichtfeld") and st.get("sfm_status") == "ok" and not st.get("train_status"):
            out.append((sc, "lichtfeld", (d / "train.log").exists() and rodando))
        if etapa in ("sfm", "colmap", "all", "retomar") and "frames" in st and not st.get("sfm_status"):
            out.append((sc, "colmap", (d / "sfm.log").exists() and rodando))
    if etapa in ("train", "lichtfeld"):
        out.sort(key=lambda x: (not x[2], -(R.state(x[0]).get("registered") or 0)))
    else:
        out.sort(key=lambda x: not x[2])
    return out


ABRE = Path(R.CFG.get("abre") or R.ROOT / "abre.json")  # {"grupo/cena": id da versão fixada}


def abre_aplica(cards):
    """Versão que o card do projeto abre: a fixada pela pessoa ou, sem escolha, a editada por último.
    O "padrao" do painel.json deixa de decidir o que abre; ele ainda dá o título e os números do card."""
    try:
        fx = R.ler_json(ABRE, {})
    except ValueError:
        fx = {}
    for c in cards:
        vs = c.get("versoes") or []
        if vs:
            f = fx.get(f"{c['group']}/{c['name']}")
            c["fixo"] = f if any(v["id"] == f for v in vs) else None
            c["padrao"] = c["fixo"] or max(vs, key=lambda v: v.get("t") or 0)["id"]
    return cards


def abre_gravar(g, n, v):
    """v vazio = volta a abrir o último editado."""
    try:
        fx = R.ler_json(ABRE, {})
    except ValueError:
        fx = {}
    if v:
        fx[f"{g}/{n}"] = str(v)[:300]
    else:
        fx.pop(f"{g}/{n}", None)
    ABRE.parent.mkdir(parents=True, exist_ok=True)
    R.gravar_json(ABRE, fx)
    return dict(fixo=v or None)


TAGS = Path(R.CFG.get("tags") or R.ROOT / "tags.json")


def tags_ler():
    """{"tags": {nome: cor}, "of": {"grupo/cena": [nomes]}}: etiquetas livres, só para filtrar a lista."""
    try:
        return R.ler_json(TAGS, {"tags": {}, "of": {}})
    except ValueError:
        return {"tags": {}, "of": {}}


def tags_gravar(d):
    """A página manda o conjunto inteiro; nomes de tag que não existem saem das cenas."""
    t = {str(k)[:40]: str(v)[:9] for k, v in (d.get("tags") or {}).items() if str(k).strip()}
    of = {str(k): [x for x in dict.fromkeys(v) if x in t] for k, v in (d.get("of") or {}).items() if isinstance(v, list)}
    d = {"tags": t, "of": {k: v for k, v in of.items() if v}}
    TAGS.parent.mkdir(parents=True, exist_ok=True)
    R.gravar_json(TAGS, d)
    return d


def controle():
    agora, tip = time.time(), tempos_tipicos()
    jobs = fila_ler()
    nossos = {j.get("pid") for j in jobs if j["status"] == "rodando"}
    ext = lotes_externos(processos(), nossos)

    def item(sc, etapa, rodando, origem, j=None):
        """sc de um teste é a rodada (R.rodada): aparece como "cena · preset"."""
        g = j["g"] if j else next(k for k, v in R.GROUPS.items() if sc in v["scenes"])
        base, teste = sc.get("base") or sc, etapa == "teste"
        est = estimativa(sc, etapa, tip)
        it = dict(g=g, n=base["name"], titulo=(base.get("titulo") or base["name"]) + (f" · {sc['name']}" if teste else ""),
                  preset=sc["name"] if teste else None, etapa=etapa, origem=origem,
                  status="rodando" if rodando else "na_fila", est=round(est), id=j and j["id"], espera=j and j.get("espera"),
                  ordem=j and ordem(j))
        if rodando:
            fase = etapa if not teste else "lichtfeld" if (R.sdir(sc) / "train.log").exists() else "colmap"
            pr = progresso(sc, fase)
            t0 = j["inicio"] if j else None
            if t0 is None:
                log = R.sdir(sc) / ("train.log" if etapa == "lichtfeld" else "sfm.log")
                t0 = nasc(log) if log.exists() else agora
            if pr and pr[2] is not None:
                resta = pr[2] + (tip[0] * iters_de(sc["name"]) / R.ITERS if teste and fase == "colmap" else 0)
            elif pr and pr[1] == "carregando o dataset":
                resta = .9 * (tip[0] * iters_de(sc["name"]) / R.ITERS if teste else est)  # ponytail: o treino ainda vem inteiro
            else:
                resta = max(30, est - (agora - t0))
            it.update(inicio=t0, resta=round(resta), frac=pr and round(pr[0], 3),
                      passo=pr and (f"{'COLMAP' if fase == 'colmap' else 'LichtFeld'} · {pr[1]}" if teste else pr[1]))
        return it

    faixas = {"lichtfeld": [], "colmap": [], "colmap_lote": [], "teste": []}
    for j in [j for j in jobs if j["status"] == "rodando"]:
        faixas[j["etapa"]].append(item(rodada_de(j), j["etapa"], True, "painel", j))
    vistos = set()
    for etapa, grupo, rodando in ext:
        for sc, e, rod in cenas_do_lote(etapa, grupo, rodando):
            if (grupo, sc["name"], e) in vistos:
                continue
            vistos.add((grupo, sc["name"], e))
            faixas["lichtfeld" if e == "lichtfeld" else "colmap_lote"].append(item(sc, e, rod, "lote"))
    for j in [j for j in jobs if j["status"] == "na_fila"]:
        faixas[j["etapa"]].append(item(rodada_de(j), j["etapa"], False, "painel", j))

    fim_colmap = {}
    for nome in ("colmap", "colmap_lote", "lichtfeld", "teste"):
        t, pend, feitos = agora, [], []
        for it in faixas[nome]:
            if it["status"] == "rodando":
                it["fim"] = agora + it["resta"]
                t = max(t, it["fim"])
                feitos.append(it)
            else:
                pend.append(it)
        pronto = lambda it: fim_colmap.get((it["g"], it["n"]), 0) if nome == "lichtfeld" else 0
        while pend:  # como o fila_passo: entra o primeiro da fila que já pode rodar; quem espera o COLMAP é ultrapassado
            it = next((i for i in pend if pronto(i) <= t), None) or min(pend, key=pronto)
            ini = max(t, pronto(it))
            it.update(inicio_prev=ini, fim=ini + it["est"])
            t = it["fim"]
            pend.remove(it)
            feitos.append(it)
        faixas[nome] = feitos
        if nome != "lichtfeld":
            fim_colmap.update({(i["g"], i["n"]): i["fim"] for i in feitos})
    todos = [i for f in faixas.values() for i in f]
    hist = [j for j in jobs if j["status"] not in ("na_fila", "rodando")][-12:][::-1]
    return dict(agora=agora, faixas=faixas, fim=max((i["fim"] for i in todos), default=None),
                ultimo=max(todos, key=lambda i: i["fim"], default=None), historico=hist,
                tipico=dict(treino=round(tip[0])), cenas=scenes_json(), pausada=pausa_arq().exists(), ajustes=R.ajustes())


def sparse_txt(d):
    """Converte dataset/sparse/0 para TXT + PLY (cache em <cena>/viewer)."""
    src, out = dataset(d)[0], d / "viewer"
    if not (out / "images.txt").exists():
        out.mkdir(exist_ok=True)
        # converte no temporário do sistema e grava enxuto no cache: renomear arquivo recém-gravado no Drive dá acesso negado (sync)
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            if (src / "images.txt").exists():  # modelo já em TXT (neon E02): o model_converter do COLMAP cai ao ler esse TXT (0xC0000409)
                t = src
            else:
                subprocess.run([R.COLMAP, "model_converter", "--input_path", str(src), "--output_path", str(t), "--output_type", "TXT"],
                               capture_output=True, creationflags=R.NW)
            enxugar(t / "cameras.txt", out / "cameras.txt", lambda i, l: l)
            enxugar(t / "points3D.txt", out / "points3D.txt", lambda i, l: " ".join(l.split()[:8]))  # sem a trilha de observações
            enxugar(t / "images.txt", out / "images.txt", lambda i, l: "-" if i % 2 else l)  # por último: marca o cache pronto
    return out


def enxugar(a, b, f):
    """Copia o TXT do COLMAP linha a linha passando as linhas de dados por f(i, linha). i conta as vazias também:
    foto sem ponto 2D tem a linha POINTS2D vazia, e em images.txt ela vira "-" (a linha POINTS2D não é lida; 300 MB a menos no Drive)."""
    i = 0
    with open(a, encoding="utf8") as x, open(b, "w", encoding="utf8") as y:
        for l in x:
            l = l.rstrip("\n")
            if not l.startswith("#"):
                l, i = f(i, l), i + 1
            y.write(l + "\n")


def intrinsics(d):
    """cameras.txt -> {id: (w, h, fx, fy)} (modelo PINHOLE/SIMPLE_PINHOLE após undistort)."""
    out = {}
    for l in (sparse_txt(d) / "cameras.txt").read_text(encoding="utf8").splitlines():
        if l and not l.startswith("#"):
            p = l.split()
            w, h, fx = int(p[2]), int(p[3]), float(p[4])
            fy = float(p[5]) if p[1] == "PINHOLE" else fx
            out[p[0]] = (w, h, fx, fy)
    return out


def cameras(d):
    """Por foto: centro C = -R^T t e eixos da câmera no mundo (linhas de R: direita, baixo, frente)."""
    cams, K = [], intrinsics(d)
    lines = [l for l in (sparse_txt(d) / "images.txt").read_text(encoding="utf8").splitlines() if l and not l.startswith("#")]
    for l in lines[::2]:
        p = l.split()
        qw, qx, qy, qz, tx, ty, tz = map(float, p[1:8])
        r = [[1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
             [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
             [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)]]
        t = (tx, ty, tz)
        c = [-sum(r[j][i] * t[j] for j in range(3)) for i in range(3)]
        w, h, fx, fy = K[p[8]]
        cams.append(dict(c=c, r=r[0], d=r[1], f=r[2], name=" ".join(p[9:]), w=w, h=h, fx=fx, fy=fy))
    return sorted(cams, key=lambda c: c["name"])


def thumb_file(d, name):
    """Miniatura 320 px da foto (undistorted) em cache em <cena>/viewer/thumbs."""
    src, dst = dataset(d)[1] / name,d / "viewer" / "thumbs" / (Path(name).with_suffix("").as_posix().replace("/", "_") + ".jpg")
    if not dst.exists():
        from PIL import Image
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            im = im.convert("RGB")
            im.thumbnail((320, 320))
            im.save(dst, quality=82)
    return dst


def points(d):
    """points3D.txt -> lista plana [x,y,z,r,g,b,...] (até 200k pontos)."""
    flat = []
    for l in (sparse_txt(d) / "points3D.txt").read_text(encoding="utf8").splitlines():
        if l and not l.startswith("#"):
            p = l.split()
            flat += [float(p[1]), float(p[2]), float(p[3]), int(p[4]), int(p[5]), int(p[6])]
            if len(flat) >= 1_200_000:
                break
    return flat


# ---------------------------------------------------------------- módulo de testes: presets e rodadas
RX_PRESET = re.compile(r"^[a-z0-9_]{1,40}$")  # vira nome de pasta em runs\


def salvar_presets(lista):
    if not isinstance(lista, list) or not lista:
        raise ValueError("lista de presets vazia")
    nomes = set()
    for p in lista:
        if not isinstance(p, dict) or not RX_PRESET.match(str(p.get("nome", ""))) or p["nome"] in nomes:
            raise ValueError(f"nome inválido ou repetido: {p.get('nome') if isinstance(p, dict) else p} (use a-z, 0-9, _)")
        nomes.add(p["nome"])
        col, lfs = p.get("colmap"), p.get("lfs")
        if col is not None and not isinstance(col, dict) or lfs is not None and not isinstance(lfs, dict):
            raise ValueError(f"{p['nome']}: colmap e lfs são objetos")
        if lfs and not all(isinstance(f, str) for f in lfs.get("flags") or []):
            raise ValueError(f"{p['nome']}: lfs.flags é lista de textos")
        if "etapas" in p:
            M.valida_pipeline(p["etapas"])
    if any(p.get("padrao") and (p.get("script") or "etapas" in p) for p in lista):
        raise ValueError("preset de script não pode ser o padrão: o padrão vale para o COLMAP e o LichtFeld das cenas")
    if sum(bool(p.get("padrao")) for p in lista) > 1:
        raise ValueError("só um preset pode ser o padrão")
    if R.PRESETS.exists():
        shutil.copy2(R.PRESETS, R.PRESETS.with_name(f"presets_BACKUP_{time.strftime('%Y%m%d_painel%H%M%S')}.json"))
    R.gravar_json(R.PRESETS, lista)
    return dict(ok=True, presets=lista)


def salvar_pipeline(p):
    """Grava (ou troca) um preset com "etapas"; os outros presets ficam como estão."""
    if not isinstance(p, dict):
        raise ValueError("pipeline é um objeto")
    novo = dict(nome=str(p.get("nome", "")), descricao=str(p.get("descricao") or "")[:400], etapas=p.get("etapas"))
    if any(x["nome"] == novo["nome"] and "etapas" not in x for x in R.presets()):
        raise ValueError(f"{novo['nome']} é um preset do formato antigo; salve o pipeline com outro nome")
    return salvar_presets([x for x in R.presets() if x["nome"] != novo["nome"]] + [novo])


def pipeline_fila(d):
    """Um pipeline em várias cenas: um job de teste por cena, como a fila de render do Resolve. Erro de uma cena não para as outras."""
    R.preset(d.get("nome") or "")
    out = []
    for g, n in d.get("cenas") or []:
        try:
            enfileirar(g, n, "teste", d["nome"])
            out.append(dict(g=g, n=n, ok=True))
        except (RuntimeError, KeyError, ValueError) as e:
            out.append(dict(g=g, n=n, ok=False, erro="cena não encontrada" if isinstance(e, KeyError) else str(e)))
    return dict(ok=any(x["ok"] for x in out), cenas=out)


def runs_json(group, name):
    """Tabela comparativa: a cena (o resultado atual) e cada rodada em <cena>\\runs\\<preset>."""
    sc = scene(group, name)
    jobs = [j for j in job_por_cena().get((group, name), []) if j["etapa"] == "teste"]

    def linha(nome, d, st, base=False):
        reprova = st.get("sfm_status") == "ok" and not R.sfm_ok(st)
        return dict(preset=nome, base=base, pasta=str(d), frames=st.get("frames"), registered=st.get("registered"),
                    points=st.get("points"), reproj=st.get("reproj"), psnr=st.get("psnr"), ply_mb=st.get("ply_mb"),
                    sfm_s=st.get("sfm_s"), train_s=st.get("train_s"), iters=st.get("iters"), ply=st.get("ply"),
                    sfm="fail" if reprova else st.get("sfm_status"), train=st.get("train_status"),
                    erro=f"registrou {st.get('registered') or 0} de {st.get('frames')}" if reprova else
                    st.get("sfm_error") or st.get("train_error"),
                    job=next((j for j in jobs if j.get("preset") == nome), None) if not base else None)
    out = [linha("cena atual", R.sdir(sc), R.state(sc), True)]
    for p in sorted((R.sdir(sc) / "runs").glob("*/state.json")):
        out.append(linha(p.parent.name, p.parent, R.ler_json(p, {})))
    for j in jobs:  # na fila, ainda sem pasta
        if not any(r["preset"] == j["preset"] for r in out[1:]):
            out.append(dict(preset=j["preset"], base=False, job=j))
    return dict(runs=out, padrao=(R.padrao() or {}).get("nome"))


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(HERE / "web"), **k)

    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def mcp(self):
        """Agentes não mandam X-Painel. A proteção aqui: Host local (rebinding de DNS), Origin ausente ou local (página de outro
        site) e Content-Type JSON (um POST de outro site com JSON exige preflight, que este servidor não responde)."""
        h, local = self.headers, (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
        org = h.get("Origin")
        if h.get("Host") not in local or (org and org.split("://", 1)[-1] not in local):
            return self.send_json(dict(jsonrpc="2.0", id=None, error=dict(code=-32600, message="forbidden origin or host")), 403)
        if not (h.get("Content-Type") or "").startswith("application/json"):
            return self.send_json(dict(error="Content-Type must be application/json"), 415)
        n = int(h.get("Content-Length") or 0)
        if n > 2**20:
            return self.send_json(dict(error="too large"), 413)
        code, obj = mcp_server.handle(h, self.rfile.read(n) if n else b"", sys.modules[__name__])
        if obj is None:
            self.send_response(code)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        return self.send_json(obj, code)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/mcp":  # sem fluxo SSE: só POST
            self.send_response(405)
            self.send_header("Allow", "POST")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        try:
            if u.path == "/api/state":
                return self.send_json(dict(scenes=scenes_json(), build=build_json()))
            if u.path in ("/api/estudo", "/api/splats"):  # splats da cena, pelo nome, para o seletor do visualizador
                return self.send_json(next(iter(scenes_json((q.get("g", "estudos"), q["n"])))))
            if u.path == "/api/sparse":
                d = base_dir(q)
                frames = st.get("frames") if (st := R.ler_json(d / "state.json")) is not None else estudos().get(q["n"], {}).get("quadros")
                if d != scene_dir(q["g"], q["n"]) and (im := dataset(d)[1]) and im.is_dir():  # run com câmeras próprias: as fotos do dataset dele (E03: 19 de 7/11)
                    frames = sum(1 for _ in im.glob("*.jpg")) or frames  # pano (cam*/) ou PNG: fica o número da cena
                return self.send_json(dict(cams=cameras(d), pts=points(d), frames=frames))
            if u.path == "/thumb":
                return self.send_file(thumb_file(base_dir(q), q["img"]))
            if u.path == "/photo":
                return self.send_file(dataset(base_dir(q))[1] / q["img"])
            if u.path == "/log":  # log do COLMAP ou do treino da cena, como texto
                return self.send_file(scene_dir(q["g"], q["n"]) / ("train.log" if q.get("e") == "train" else "sfm.log"))
            if u.path == "/file":
                return self.send_file(Path(q["p"]), ponte=q.get("ponte") == "1")
            if u.path == "/api/fotos":
                return self.send_json(fotos_json(q["g"], q["n"]))
            if u.path in ("/api/thumb_in", "/api/foto_in"):
                sc, fora = scene(q["g"], q["n"]), q.get("fora") == "1"
                if not nome_ok(q["f"]):
                    raise KeyError(q["f"])
                return self.send_file(thumb_in(sc, q["f"], fora) if u.path == "/api/thumb_in" else foto_arquivo(sc, q["f"], fora))
            if u.path == "/api/fila":
                return self.send_json(dict(jobs=fila_ler()))
            if u.path == "/api/controle":
                return self.send_json(controle())
            if u.path == "/api/ajustes":
                return self.send_json(ajustes_json())
            if u.path == "/api/tags":
                return self.send_json(tags_ler())
            if u.path == "/api/presets":
                return self.send_json(dict(presets=R.presets(), faltando={p["nome"]: onnx_faltando(p["nome"]) for p in R.presets()},
                                           sem_script={p["nome"]: f for p in R.presets() if (f := R.script_faltando(p) + M.faltando(p))},
                                           poses=[p["nome"] for p in R.presets() if usa_colmap_da_cena(p)],
                                           db=[p["nome"] for p in R.presets() if (M.colmap_de(p) or {}).get("reusa_db")], baixando=_baixando))
            if u.path == "/api/agora":  # barra de status do app: GPU, processos e fila (cache de 8 s em plano.agora)
                jobs = fila_ler()
                return self.send_json(plano.agora() | dict(trava=R.gpu_lock().exists(), fila_rodando=sum(j["status"] == "rodando" for j in jobs),
                                                           fila_espera=sum(j["status"] == "na_fila" for j in jobs),
                                                           pausada=pausa_arq().exists(), vram=aviso_vram_fila(plano.agora().get("gpu"))))
            if u.path == "/api/metodos":  # catálogo de plugins e cada preset como cadeia de etapas
                P = M.plugins()
                return self.send_json(dict(plugins=M.publico(P), cadeias={p["nome"]: M.cadeia(p, P) for p in R.presets()}))
            if u.path == "/api/licoes":
                return self.send_json(dict(licoes=saber.licoes()))
            if u.path == "/api/agentes":
                return self.send_json(dict(url=f"http://127.0.0.1:{PORT}/mcp", versoes=mcp_server.VERSOES, log=mcp_server.log_recente(),
                                           tools=[dict(name=f[0], title=f[1], tipo=f[5]) for f in mcp_server.FERRAMENTAS],
                                           terminal=terminal.estado()))
            if u.path == "/api/modelo":
                return self.send_json(dict(modelo.publico(), provedores=modelo.PROVEDORES, tools=[f[0] for f in modelo.permitidas(modelo.ler())]))
            if u.path == "/api/modelo/lista":
                return self.send_json(dict(modelos=modelo.modelos()))
            if u.path == "/api/papers":
                return self.send_json(dict(papers=saber.papers(), status=saber.STATUS))
            if u.path == "/api/papers/novos":
                return self.send_json(dict(papers=saber.papers_novos(), busca=saber.BUSCA))
            if u.path == "/api/ask":
                return self.send_json(saber.ask(q.get("q", ""), sys.modules[__name__]))
            if u.path == "/api/plano":
                return self.send_json(plano.plano_json())
            if u.path == "/api/doc":
                return self.send_json(plano.doc_html(q["p"]))
            if u.path == "/api/runs":
                return self.send_json(runs_json(q["g"], q["n"]))
        except (KeyError, FileNotFoundError, StopIteration) as e:
            return self.send_json(dict(error=str(e)), 404)
        except PermissionError as e:
            return self.send_json(dict(error=f"arquivo em uso por outro programa, tente de novo: {e.filename}"), 503)
        except RuntimeError as e:  # arXiv fora do ar, por exemplo
            return self.send_json(dict(error=str(e)), 502)
        self._static = True
        return super().do_GET()

    def end_headers(self):
        if getattr(self, "_static", False):
            self.send_header("Cache-Control", "no-cache")  # html/js do painel mudam; o navegador sempre revalida
        super().end_headers()

    def do_POST(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/mcp":
            return self.mcp()
        # outro site aberto no navegador não consegue mandar este cabeçalho nem acertar o Host (rebinding de DNS)
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") or self.headers.get("X-Painel") != "1":
            return self.send_error(403)
        n = int(self.headers.get("Content-Length") or 0)
        if n > 200 * 2**20:
            return self.send_json(dict(error="arquivo maior que 200 MB"), 413)
        body = self.rfile.read(n) if n else b""
        try:
            if u.path == "/api/delete":
                return self.send_json(delete_scene(q["g"], q["n"]))
            if u.path == "/api/fotos":
                j = json.loads(body or b"{}")
                r = [mover_fotos(q["g"], q["n"], j.get(k) or [], k == "fora") for k in ("fora", "dentro")]
                return self.send_json(dict(movidas=sum(x["movidas"] for x in r), frames=r[-1]["frames"]))
            if u.path == "/api/fotos/apagar":
                return self.send_json(apagar_fotos(q["g"], q["n"], json.loads(body or b"{}").get("nomes") or []))
            if u.path == "/api/novo":
                return self.send_json(novo_projeto(json.loads(body or b"{}").get("titulo") or ""))
            if u.path == "/api/upload":
                return self.send_json(receber_foto(q["g"], q["n"], q["arquivo"], body))
            if u.path == "/api/fila":
                return self.send_json(enfileirar(q["g"], q["n"], q["etapa"], q.get("preset"), q.get("refaz") == "1"))
            if u.path == "/api/abre":
                return self.send_json(abre_gravar(q["g"], q["n"], q.get("v", "")))
            if u.path == "/api/tags":
                return self.send_json(tags_gravar(json.loads(body or b"{}")))
            if u.path == "/api/presets":
                return self.send_json(salvar_presets(json.loads(body or b"[]")))
            if u.path == "/api/motores":  # só lê: o que está em uso, o que falta e o que a busca achou
                return self.send_json(motores.procurar() if q.get("procurar") == "1" else motores.estado())
            if u.path == "/api/motores/usar":  # a pessoa escolheu na tela um programa que já existe
                d = json.loads(body or b"{}")
                return self.send_json(motores.usar(str(d.get("id")), str(d.get("caminho") or "")))
            if u.path == "/api/plugins/cancelar":  # para o download e apaga o que ficou pela metade
                return self.send_json(M.cancelar(q["id"]))
            if u.path == "/api/plugins/instalar":  # o usuário viu licença e tamanho e confirmou na tela
                return self.send_json({k: v for k, v in M.instalar(q["id"], q.get("ok") == "1").items() if k != "thread"})
            if u.path == "/api/pipeline":
                return self.send_json(salvar_pipeline(json.loads(body or b"{}")))
            if u.path == "/api/pipeline/fila":
                return self.send_json(pipeline_fila(json.loads(body or b"{}")))
            if u.path == "/api/modelos/baixar":  # o usuário confirmou na página (~50 MB do GitHub)
                return self.send_json(baixar_onnx(onnx_faltando(q["preset"])))
            if u.path == "/api/licoes":
                return self.send_json(saber.licao_salvar(json.loads(body or b"{}")))
            if u.path == "/api/modelo":
                return self.send_json(modelo.salvar(json.loads(body or b"{}")))
            if u.path == "/api/modelo/teste":
                return self.send_json(modelo.testar())
            if u.path == "/api/chat":
                return self.send_json(modelo.conversar(sys.modules[__name__], json.loads(body or b"{}").get("historico") or []))
            if u.path == "/api/terminal/saida":  # fluxo contínuo; por POST, para passar pela checagem de Host e X-Painel acima
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    return terminal.saida(self.wfile.write)
                except OSError:  # a página fechou; a sessão continua
                    return
            if u.path.startswith("/api/terminal/"):
                return self.send_json(terminal.post(u.path.rsplit("/", 1)[-1], json.loads(body or b"{}"), PORT, sys.modules[__name__]))
            if u.path == "/api/licoes/apagar":
                return self.send_json(saber.licao_apagar(q["id"]))
            if u.path == "/api/papers":
                d = json.loads(body or b"{}")
                return self.send_json(saber.paper_editar(d["id"], d.get("status"), d.get("nota")) if d.get("id") else saber.paper_add(d.get("ref"), d.get("titulo")))
            if u.path == "/api/papers/apagar":
                return self.send_json(saber.paper_apagar(q["id"]))
            if u.path == "/api/fila/ordem":
                return self.send_json(fila_ordem(json.loads(body or b"{}").get("ids") or []))
            if u.path == "/api/ajustes":
                return self.send_json(ajustes_gravar(json.loads(body or b"{}")))
            if u.path == "/api/fila/pausa":
                return self.send_json(fila_pausar(q.get("on") == "1"))
            if u.path == "/api/proc/encerrar":
                return self.send_json(encerrar_proc(int(q["pid"])))
            if u.path == "/api/fila/cancelar":
                return self.send_json(cancelar(q["id"]))
            if u.path == "/api/splat_repair":  # abre o splat do visualizador no Splat Repair
                p = Path(q["p"]).resolve()
                if p.suffix.lower() not in (".ply", ".splat", ".spz") or not p.is_file() \
                        or not (p.is_relative_to(R.ROOT.resolve()) or p.is_relative_to(ESTUDOS.resolve())):
                    raise ValueError(f"não é um splat do painel: {p}")
                exe = SPLAT_REPAIR / "node_modules/electron/dist" / ("electron.exe" if R.SO.WIN else "Electron.app/Contents/MacOS/Electron")
                if not exe.exists():
                    raise RuntimeError(f"Splat Repair não encontrado em {SPLAT_REPAIR}")
                # ponytail: abre a build pronta; start.cmd (atalho do app) é quem recompila depois de mudar o código
                R.SO.solto([str(exe), str(SPLAT_REPAIR), str(p)], cwd=SPLAT_REPAIR,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return self.send_json(dict(ok=True, arquivo=str(p)))
            if u.path == "/api/explorer":  # mostra o arquivo selecionado no Explorer; só arquivo que o painel já serve
                p = Path(q["p"]).resolve()
                if not p.is_file() or not any(p.is_relative_to(r.resolve()) for r in (R.ROOT, ESTUDOS, *midia_raizes())):
                    raise ValueError(f"arquivo fora do painel: {p}")
                R.SO.mostra(p)
                return self.send_json(dict(ok=True, arquivo=str(p)))
            return self.send_error(404)
        except (KeyError, StopIteration) as e:
            return self.send_json(dict(error=f"não encontrado: {e}"), 404)
        except (RuntimeError, ValueError) as e:
            return self.send_json(dict(error=str(e)), 409)
        except PermissionError as e:
            return self.send_json(dict(error=f"arquivo em uso por outro programa, tente de novo: {e.filename}"), 503)

    # Any4D no visualizador: o player continua intacto em Any4D\; o painel anexa ao fim do HTML o script que liga a coluna dele aos controles do player
    # vai embutido: o documento em sandbox (origem opaca) tem pedido de script bloqueado em navegadores embutidos
    @staticmethod
    def ponte():
        return b"\n<script>\n" + (HERE / "web" / "a4d_ponte.js").read_bytes() + b"\n</script>\n"

    def send_file(self, p, ponte=False):
        p = p.resolve()
        ext = p.suffix.lower()
        estudo = p.is_relative_to(ESTUDOS.resolve()) and (ext == ".ply" or ext in MIDIA_EXT)  # Drive: splat e mídia (servidor só em 127.0.0.1)
        midia = ext in MIDIA_EXT and any(p.is_relative_to(r.resolve()) for r in midia_raizes())  # estudo de mídia (00_GESTAO\painel.json)
        if not (p.is_relative_to(R.ROOT.resolve()) or estudo or midia) or not p.is_file() or p.name == "modelo.json":  # resto só sob a raiz de dados; modelo.json tem a chave da API
            return self.send_error(403)
        tam = p.stat().st_size
        ini, fim = 0, tam - 1
        # Range: o <video> pede pedaços para avançar e voltar. ponytail: só "a-" e "a-b"; sufixo "-n" recebe o arquivo inteiro
        extra = self.ponte() if ponte and ext == ".html" else b""
        m = not extra and re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")  # com a ponte vai o arquivo inteiro
        if m:
            ini, fim = int(m[1]), min(int(m[2] or tam - 1), tam - 1)
            if ini > fim:
                return self.send_error(416)
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", MIDIA_EXT.get(ext, "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        if m:
            self.send_header("Content-Range", f"bytes {ini}-{fim}/{tam}")
        self.send_header("Content-Length", str(fim - ini + 1 + len(extra)))
        self.send_header("Cache-Control", "no-cache" if extra or ext == ".log" else "max-age=3600")  # a ponte muda com o painel; local, 100 MB leva ~0,5 s
        if ext == ".html":  # HTML de estudo roda isolado: não chama a API do painel (apagar, fila) com a origem do painel
            self.send_header("Content-Security-Policy", "sandbox allow-scripts allow-downloads allow-popups allow-modals")
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(ini)
            resta = fim - ini + 1
            while resta > 0 and (chunk := f.read(min(1 << 20, resta))):
                self.wfile.write(chunk)
                resta -= len(chunk)
        self.wfile.write(extra)


if __name__ == "__main__":
    # no Windows SO_REUSEADDR deixa um segundo servidor ocupar a mesma porta; sem ele o segundo falha e sai
    ThreadingHTTPServer.allow_reuse_address = False
    ThreadingHTTPServer.request_queue_size = 128  # o padrão (5) recusa conexões quando a página abre muitos arquivos juntos
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    R.ROOT.mkdir(parents=True, exist_ok=True)  # primeira execução
    if not (trava := R.SO.trava(R.ROOT / "dashboard.lock")):  # dois servidores na mesma pasta rodariam a mesma fila em dobro
        sys.exit("outro SplatCaster já usa " + str(R.ROOT))
    if os.environ.get("SPLATCASTER_PAI"):  # aberto pelo app: a entrada fecha quando ele sai ou cai, e o servidor sai junto (os jobs seguem)
        R.SO.sai_com_o_pai()
    (R.ROOT / "dashboard.pid").write_text(str(os.getpid()))  # a bandeja encerra o servidor por este PID
    print(f"dashboard em http://127.0.0.1:{PORT}", flush=True)
    threading.Thread(target=fila_loop, daemon=True).start()
    srv.serve_forever()
