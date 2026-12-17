"""Métodos como plugins e pipelines como cadeia de etapas.

Plugin = plugins/<id>/plugin.json (catálogo no repositório). Pipeline = preset com "etapas": [{plugin, preset, params}].
Comandos ficam só no plugin.json em disco; o preset (que o painel grava pela rede) só nomeia plugin e parâmetros.
  python metodos.py   lista o catálogo e valida os manifestos
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import motores
import splat_runner as R

HERE = Path(__file__).resolve().parent
CATALOGO = HERE / "plugins"
ETAPAS = ("poses", "treino", "acabamento")
TIPOS = ("fotos", "poses", "splat", "splat4d")
RX_ID = re.compile(r"^[a-z0-9_]{1,40}$")
PARAM = {"int": int, "float": (int, float), "bool": bool, "enum": str, "texto": str, "lista": list, "dict": dict}
_instalando = {}  # id -> "instalando" | "erro: ..."
_trava = threading.Lock()
_proc = {}  # id -> processo do passo de instalação que roda agora


def valida_manifesto(m):
    """Erro claro por campo; devolve o manifesto."""
    if not RX_ID.match(str(m.get("id", ""))):
        raise ValueError(f"id inválido: {m.get('id')!r} (use a-z, 0-9, _)")
    i = m["id"]
    if m.get("etapa") not in ETAPAS:
        raise ValueError(f"{i}: etapa deve ser {', '.join(ETAPAS)}")
    if m.get("entrada") not in TIPOS or m.get("saida") not in TIPOS:
        raise ValueError(f"{i}: entrada e saida devem ser {', '.join(TIPOS)}")
    if not m.get("licenca"):
        raise ValueError(f"{i}: licença obrigatória")
    if sum(bool(m.get(k)) for k in ("nativo", "maquina", "passos")) != 1:
        raise ValueError(f"{i}: precisa de exatamente um entre nativo, maquina (script do splatcaster.json) e passos")
    for p in m.get("params") or []:
        if p.get("tipo") not in PARAM or not RX_ID.match(str(p.get("id", ""))):
            raise ValueError(f"{i}: parâmetro {p.get('id')!r} com tipo {p.get('tipo')!r}")
        params(m, {p["id"]: p.get("padrao")})  # o padrão passa na própria validação
    for nome, v in (m.get("presets") or {}).items():
        params(m, v, onde=f"{i}.{nome}")
    return m


def plugins():
    """id -> manifesto, com "dir" e "instalado"."""
    out = {}
    for f in sorted(CATALOGO.glob("*/plugin.json")):
        m = valida_manifesto(json.loads(f.read_text(encoding="utf8")))
        out[m["id"]] = dict(m, dir=str(f.parent), instalado=instalado(m))
    return out


def plugin(pid):
    m = plugins().get(pid)
    if not m:
        raise KeyError(f"plugin {pid}")
    return m


def pasta(pid):
    """Onde o plugin instala o que baixa (clone, env): sob a raiz de dados, fora do repositório."""
    return R.ROOT / "plugins" / pid


def instalado(m):
    if m.get("nativo") == "lichtfeld":
        return R.LFS.exists()
    if m.get("nativo") == "colmap":
        return not {"colmap", "ffmpeg"} & set(motores.faltando())  # da máquina ou o que o painel instalou (R.COLMAP_ENV está no PATH)
    if m.get("nativo"):
        return True
    if m.get("maquina"):
        return not R.script_faltando({"script": m["maquina"]})
    return not m.get("instalar") or (pasta(m["id"]) / "instalado.json").exists()


def params(m, dados, onde=None):
    """Padrões do plugin ← dados, conferindo tipo, faixa e opções. Chave desconhecida é erro."""
    onde = onde or m["id"]
    decl = {p["id"]: p for p in m.get("params") or []}
    if not isinstance(dados, dict):
        raise ValueError(f"{onde}: parâmetros são um objeto")
    if fora := sorted(set(dados) - set(decl)):
        raise ValueError(f"{onde}: parâmetro desconhecido {', '.join(fora)}")
    out = {k: p.get("padrao") for k, p in decl.items()}
    for k, v in dados.items():
        p, tp = decl[k], PARAM[decl[k]["tipo"]]
        if not isinstance(v, tp) or (p["tipo"] in ("int", "float") and isinstance(v, bool)) or (p["tipo"] == "int" and isinstance(v, float)):
            raise ValueError(f"{onde}.{k}: esperado {p['tipo']}")
        if p["tipo"] in ("int", "float") and not (p.get("min", v) <= v <= p.get("max", v)):
            raise ValueError(f"{onde}.{k}: {v} fora de {p.get('min')}..{p.get('max')}")
        if p["tipo"] == "enum" and v not in p.get("opcoes", []):
            raise ValueError(f"{onde}.{k}: {v!r} não é uma das opções {p.get('opcoes')}")
        if p["tipo"] == "texto" and (len(v) > 200 or "{" in v):
            raise ValueError(f"{onde}.{k}: texto até 200 caracteres, sem chaves")
        if p["tipo"] == "lista" and not all(isinstance(x, str) and len(x) <= 200 for x in v):
            raise ValueError(f"{onde}.{k}: lista de textos")
        if p["tipo"] == "dict" and not all(isinstance(x, (str, int, float, bool)) for x in v.values()):
            raise ValueError(f"{onde}.{k}: valores simples (texto ou número)")
        out[k] = v
    return out


def resolve(passo, P=None):
    """{plugin, preset, params} -> (manifesto, parâmetros finais): padrão ← preset do plugin ← params do passo."""
    P = P or plugins()
    m = P.get(passo.get("plugin"))
    if not m:
        raise ValueError(f"plugin {passo.get('plugin')!r} não existe")
    base = {}
    if passo.get("preset"):
        if passo["preset"] not in (m.get("presets") or {}):
            raise ValueError(f"{m['id']}: preset {passo['preset']!r} não existe")
        base = m["presets"][passo["preset"]]
    return m, params(m, {**base, **(passo.get("params") or {})})


def valida_pipeline(etapas, P=None):
    """A saída de cada passo é a entrada do próximo; começa em fotos ou nas poses da cena; termina num splat."""
    P = P or plugins()
    if not isinstance(etapas, list) or not etapas:
        raise ValueError("pipeline vazio")
    tipo = None
    for k, passo in enumerate(etapas, 1):
        m, _ = resolve(passo, P)
        ok = m["entrada"] in ("fotos", "poses") if tipo is None else m["entrada"] == tipo
        if not ok:
            raise ValueError(f"passo {k} ({m['id']}) recebe {m['entrada']}, mas chega {tipo or 'fotos ou poses da cena'}")
        tipo = m["saida"]
    if tipo not in ("splat", "splat4d"):
        raise ValueError(f"o pipeline termina em {tipo}; precisa terminar num splat")
    return etapas


def faltando(p, P=None):
    """Plugins do pipeline que não estão instalados nesta máquina."""
    P = P or plugins()
    tem = {i for i, m in P.items() if m.get("instalado")} | ({"lichtfeld"} if R.brush().exists() else set())  # sem LichtFeld, R.train usa o Brush
    return [s["plugin"] for s in p.get("etapas") or [] if s["plugin"] not in tem]


def colmap_de(p):
    """Parte "colmap" de um preset, antigo ou pipeline (para ONNX e reusa_db). None = usa o COLMAP da cena."""
    if "etapas" not in p:
        return p.get("colmap")
    s = next((s for s in p["etapas"] if s.get("plugin") == "colmap"), None)
    return s and compila_colmap(resolve(s)[1])


def usa_colmap_da_cena(p):
    if "etapas" in p:
        return resolve(p["etapas"][0])[0]["entrada"] == "poses"
    return "colmap" not in p and (not p.get("script") or bool((R.script_de(p) or {}).get("precisa_colmap")))


def compila_colmap(v):
    return {k: v[k] for k in ("extractor", "matcher_flags", "mapper", "reusa_db", "pasta") if v.get(k)}


def compila_lfs(v):
    f = [] if not v.get("estrategia") else ["--strategy", v["estrategia"]]
    f += ["--max-cap", str(v["max_cap"])] if v.get("max_cap") else []
    f += [x for k, x in (("depth", "--use-depth-loss"), ("mip", "--enable-mip"), ("normal", "--use-normal-loss")) if v.get(k)]
    f += ["--ppisp", "--ppisp-holdout-appearance", "nearest", "--no-exposure-correction"] if v.get("ppisp") else []
    return dict(iters=v["iters"], flags=f + list(v.get("flags") or []))


def cadeia(p, P=None):
    """Preset antigo ou pipeline -> etapas para exibir no editor. O antigo vira passos com parâmetros equivalentes."""
    P = P or plugins()
    if "etapas" in p:
        return p["etapas"]
    if p.get("script"):
        m = next((m for m in P.values() if m.get("maquina") == p["script"]), None)
        pre = [] if not (m and m["entrada"] == "poses") or "colmap" not in p else [cadeia({"colmap": p["colmap"]}, P)[0]]
        return pre + [dict(plugin=m["id"] if m else p["script"])]
    out = []
    if "colmap" in p:
        out.append(_casa(P.get("colmap"), dict(compila_colmap(p["colmap"] or {}))))
    lfs = p.get("lfs") or {}
    out.append(_casa(P.get("lichtfeld"), dict(iters=int(lfs.get("iters") or R.ITERS), flags=list(lfs.get("flags") or []))))
    return out


def _casa(m, v):
    """Passo com o preset do plugin que dá os mesmos parâmetros, se houver; senão os parâmetros crus."""
    pid = m["id"] if m else "?"
    if m and m["id"] == "lichtfeld":
        alvo = compila_lfs(params(m, v))
        nome = next((n for n, pv in (m.get("presets") or {}).items() if compila_lfs(params(m, pv)) == alvo), None)
    else:
        nome = next((n for n, pv in ((m or {}).get("presets") or {}).items() if compila_colmap(params(m, pv)) == compila_colmap(v)), None)
    return dict(plugin=pid, preset=nome) if nome else dict(plugin=pid, params=v)


def publico(P=None):
    """Catálogo para a tela: sem comandos (passos, instalar), com estado da instalação."""
    P = P or plugins()
    tira = ("passos", "instalar", "dir")
    return [dict({k: v for k, v in m.items() if k not in tira}, instalavel=bool(m.get("instalar")), status=_instalando.get(m["id"]) or ("instalado" if m["instalado"] else "disponivel"))
            for m in P.values()]


# ---------------------------------------------------------------- substituição nos comandos e instalação
def argv(passo, sub):
    """Comando como lista (sem shell). "{x}" sozinho com lista vira vários argumentos; bool vira 1/0."""
    out = []
    for a in map(str, passo):
        v = sub.get(a[1:-1], None) if re.fullmatch(r"\{\w+\}", a) else None
        if isinstance(v, list):
            out += map(str, v)
            continue
        out.append(re.sub(r"\{(\w+)\}", lambda x: _txt(sub[x[1]]) if x[1] in sub else x[0], a))
    return out


def _txt(v):
    return ("1" if v else "0") if isinstance(v, bool) else str(v)


def base_sub(m):
    return dict(python=sys.executable, plugin=m["dir"], instalado=str(pasta(m["id"])), exe=R.SO.EXE,
                micromamba=os.environ.get("SPLATCASTER_MICROMAMBA") or "micromamba")  # o app instalado traz o dele


def instalar(pid, confirmado=False):
    """Roda os comandos de "instalar" do manifesto em segundo plano. O painel só chama com o ok do usuário na tela."""
    m = plugin(pid)
    if not confirmado:
        raise ValueError("confirme a licença e o tamanho antes de instalar")
    if m["instalado"]:
        return dict(ok=True, status="instalado")
    if not m.get("instalar"):
        raise ValueError(f"{pid} não se instala pelo painel")
    if _instalando.get(pid) == "instalando":
        return dict(ok=True, status="instalando")
    _instalando[pid] = "instalando"
    t = threading.Thread(target=_instala, args=(m,), daemon=True)
    t.start()
    return dict(ok=True, status="instalando", thread=t)


def _instala(m):
    d = pasta(m["id"])
    d.mkdir(parents=True, exist_ok=True)
    log = d / "install.log"
    try:
        for k, passo in enumerate(m["instalar"], 1):
            rc = _passo(m["id"], argv(passo, base_sub(m)), log, d)
            if _instalando.get(m["id"]) == "cancelando":
                return
            if rc:
                raise RuntimeError(f"passo {k} saiu com código {rc}; veja {log}")
        with _trava:  # um cancelar que chega agora não apaga a pasta no meio do fechamento
            if _instalando.get(m["id"]) == "cancelando":
                return
            if m.get("nativo") == "colmap" and "colmap" in motores.faltando():  # o caminho antigo do splatcaster.json não existe mais
                motores.usar("colmap", d / "env")
            if m.get("nativo") and not instalado(m):
                raise RuntimeError(f"instalou, mas o programa não apareceu; veja {log}")
            (d / "instalado.json").write_text(json.dumps(dict(id=m["id"], quando=time.strftime("%Y-%m-%d %H:%M"))), encoding="utf8")
            _instalando.pop(m["id"], None)
    except Exception as e:
        if _instalando.get(m["id"]) != "cancelando":
            _instalando[m["id"]] = f"erro: {e}"


def _passo(pid, cmd, log, d):
    """Como R.run, mas guarda o processo (grupo próprio) para cancelar() encerrar a árvore inteira: micromamba, downloads."""
    with open(log, "a", encoding="utf8", errors="replace") as f:
        f.write(f"\n$ {' '.join(cmd)}\n")
        f.flush()
        kw = dict(start_new_session=True) if not R.SO.WIN else dict(creationflags=R.NW | subprocess.CREATE_NEW_PROCESS_GROUP)
        with _trava:
            if _instalando.get(pid) == "cancelando":
                return -1
            p = _proc[pid] = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, cwd=d, **kw)
        try:
            return p.wait(timeout=3 * 3600)
        except subprocess.TimeoutExpired:
            R.SO.encerra(p.pid)
            return p.wait()
        finally:
            _proc.pop(pid, None)


def cancelar(pid, esperar=60):
    """Para a instalação em andamento e apaga a pasta do plugin: nada fica pela metade. Sem instalação rodando, não faz nada."""
    with _trava:
        if _instalando.get(pid) != "instalando":
            return dict(ok=True, status=_instalando.get(pid) or "parado")
        _instalando[pid] = "cancelando"
        p = _proc.get(pid)
    if p:
        R.SO.encerra(p.pid)
    fim = time.time() + esperar
    while _proc.get(pid) and time.time() < fim:  # o passo devolve o processo ao terminar
        time.sleep(.1)
    while True:  # no Windows o arquivo do processo morto fica preso por um instante
        shutil.rmtree(pasta(pid), ignore_errors=True)
        if not pasta(pid).exists() or time.time() > fim:
            break
        time.sleep(.5)
    _instalando.pop(pid, None)
    return dict(ok=not pasta(pid).exists(), status="cancelado")


# ---------------------------------------------------------------- execução de um pipeline (chamada pelo runner)
def roda(scene, r, p):
    """Cada passo em <cena>\\runs\\<preset>. poses: grava dataset; treino: grava ply/html; acabamento: troca o ply."""
    P, bd, d = plugins(), R.sdir(scene), R.sdir(r)
    base = R.state(scene)
    if falta := faltando(p, P):
        return R.save_state(r, train_status="fail", train_error="plugin não instalado: " + ", ".join(falta))
    ds = None
    if resolve(p["etapas"][0], P)[0]["entrada"] == "poses":
        if base.get("sfm_status") != "ok" or not (bd / "dataset").exists():
            return R.save_state(r, sfm_status="fail", sfm_error="a cena não tem COLMAP ok para continuar em cima")
        ds = bd / "dataset"
        R.save_state(r, dataset=str(ds), **{k: base.get(k) for k in ("sfm_status", "sfm_s", "models", "registered", "points", "reproj")})
    atual = None  # caminho do resultado do passo anterior (ply)
    for passo in p["etapas"]:
        m, v = resolve(passo, P)
        k = "sfm" if m["etapa"] == "poses" else "train"
        if m.get("nativo") == "colmap":
            col = compila_colmap(v)
            if not R.copia_db(bd, r, col):
                return
            R.sfm(r, retoma=bool(col.get("reusa_db")), pr=col)
            ds = d / "dataset"
        elif m.get("nativo") == "lichtfeld":
            r["dataset"] = ds
            R.espera_gpu(d)
            R.train(r, pr=compila_lfs(v))
            atual = R.state(r).get("ply")
        else:
            if m["etapa"] == "treino" and v.get("iters"):
                R.save_state(r, iters=v["iters"])  # o painel lê daqui a fração do progresso
            res = _passos(m, v, r, dict(input=bd / "input", dataset=ds or bd / "dataset", saida=d, entrada=atual or ""), k)
            if res is None:
                return
            if m["etapa"] == "poses":
                ds = Path(res["dataset"])
                R.save_state(r, sfm_status="ok", dataset=str(ds))
            elif m["etapa"] == "treino":
                if res.get("ply"):
                    log = d / "train.log"
                    res.update(ply_mb=round(Path(res["ply"]).stat().st_size / 2**20, 1), psnr=R.le_psnr(log.read_text(encoding="utf8", errors="replace")) if log.exists() else None)
                R.save_state(r, train_status="ok", **res)
                atual = res.get("ply")
            else:
                R.save_state(r, ply=res["ply"], ply_bruto=atual, ply_mb=round(Path(res["ply"]).stat().st_size / 2**20, 1))
                atual = res["ply"]
        st = R.state(r)
        if st.get(f"{k}_status") == "fail" or (m["etapa"] == "poses" and st.get("sfm_status") != "ok"):
            return


def _passos(m, v, r, sub, k):
    """Comandos de um plugin (do manifesto ou do script da máquina). None = falhou (state já gravado)."""
    d = R.sdir(r)
    sc = R.script_de({"script": m["maquina"]}) if m.get("maquina") else dict(passos=m["passos"], cwd=str(pasta(m["id"])), gpu=m.get("gpu_passos") or [], resultado=m.get("resultado") or {})
    sub = dict(v, **base_sub(m), **{a: str(b) for a, b in sub.items()})  # parâmetro não sobrescreve caminho
    if m.get("maquina"):  # o script da máquina usa só {input}, {dataset} e {saida}
        sub = {a: sub[a] for a in ("input", "dataset", "saida")}
    gpu, log = sc.get("gpu") or [], d / ("sfm.log" if k == "sfm" else "train.log")
    Path(sc.get("cwd") or d).mkdir(parents=True, exist_ok=True)
    if gpu:
        R.espera_gpu(d)
    wrap = argv(R.CFG.get("gpu_wrap") or [], sub)
    t0 = time.time()
    for n, passo in enumerate(sc["passos"], 1):
        rc = R.run((wrap if n in gpu else []) + argv(passo, sub), log, cwd=sc.get("cwd"))
        if rc:
            R.save_state(r, **{f"{k}_status": "fail", f"{k}_error": f"{m['id']}: passo {n} saiu com código {rc}; veja {log.name}"})
            return None
    res = {a: str(d / b) for a, b in (sc.get("resultado") or {}).items() if (d / b).exists()}
    if not res:
        R.save_state(r, **{f"{k}_status": "fail", f"{k}_error": f"{m['id']}: terminou sem o arquivo de resultado"})
        return None
    R.save_state(r, **{f"{k}_s": round(time.time() - t0)})
    return res


if __name__ == "__main__":
    for m in plugins().values():
        print(f"{m['id']:<14} {m['etapa']:<11} {m["entrada"]:>6} -> {m['saida']:<8} {m['licenca']:<28} {'instalado' if m['instalado'] else '-'}")
