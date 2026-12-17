"""Motores do SplatCaster: COLMAP, ffmpeg e um treinador (LichtFeld Studio ou Brush).

Diz o que está em uso, procura o que a máquina já tem e aponta o SplatCaster para o programa que a pessoa escolheu.
Só lê o disco e roda o "--help" do que achou: nada aqui baixa, instala ou muda configuração sem usar(), que a tela chama no clique.
  python motores.py   mostra o que está em uso e o que existe nesta máquina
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

import splat_runner as R

EXE = R.SO.EXE
# id -> programa, argumentos da prova, texto que a ajuda precisa ter (as opções que o SplatCaster usa; versão antiga não tem)
PROGRAMAS = dict(
    colmap=("colmap", ["feature_extractor", "-h"], "FeatureExtraction.use_gpu"),
    ffmpeg=("ffmpeg", ["-version"], "ffmpeg version"),
    lichtfeld=("LichtFeld-Studio", ["--help"], "--headless"),
    brush=("brush_app", ["--help"], "--total-steps"))
PORQUE = dict(colmap="COLMAP (acha de onde cada foto foi tirada)", ffmpeg="ffmpeg e ffprobe (extraem os quadros dos vídeos)",
              treino="um motor de treino, Brush ou LichtFeld Studio (treina o splat)")
PULA = {"node_modules", "$recycle.bin", "windows", "system volume information", "__pycache__", "appdata"} | (set() if R.SO.WIN else {"library"})
FUNDO, LIMITE_S = 7, 40  # ponytail: busca limitada à pasta da pessoa e às pastas de programas; fora delas a pessoa aponta o arquivo
_busca = dict(estado="parada", achados=[])
_trava = threading.Lock()


def _origem(p):
    return "splatcaster" if R.ROOT / "plugins" in Path(p).parents else "maquina"


def em_uso():
    """id -> {caminho, origem} do que o SplatCaster vai usar; motor que falta não aparece."""
    out = {}
    for pid, p in (("colmap", shutil.which(R.COLMAP)), ("ffmpeg", shutil.which("ffprobe") and shutil.which("ffmpeg")),
                   ("lichtfeld", R.LFS.is_file() and R.LFS), ("brush", R.brush().is_file() and R.brush())):
        if p:
            out[pid] = dict(caminho=str(p), origem=_origem(p))
    return out


def faltando():
    tem = em_uso()
    return [k for k in ("colmap", "ffmpeg") if k not in tem] + ([] if "lichtfeld" in tem or "brush" in tem else ["treino"])


def exige():
    """Fila e treino só andam com os motores no lugar. O erro diz o que falta e para que serve."""
    if f := faltando():
        raise RuntimeError("falta instalar ou apontar: " + "; ".join(PORQUE[k] for k in f) + ". Abra a página Motores (#setup).")


def prova(pid, p):
    """None = o programa abre e tem as opções que o SplatCaster usa. Senão, o motivo."""
    nome, args, texto = PROGRAMAS[pid]
    if R.SO.WIN:  # DLL que falta vira código de saída, não uma caixa de erro na tela (os filhos herdam)
        import ctypes
        ctypes.windll.kernel32.SetErrorMode(0x8003)
    try:
        r = subprocess.run([str(p), *args], capture_output=True, text=True, encoding="utf8", errors="replace", timeout=30,
                           stdin=subprocess.DEVNULL, creationflags=R.NW)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"não abriu: {type(e).__name__}"
    if texto not in r.stdout + r.stderr:
        if r.returncode:
            return f"não abriu (código {r.returncode & 0xFFFFFFFF:#x})" + (": falta uma DLL" if r.returncode & 0xFFFFFFFF == 0xC0000135 else "")
        return "versão sem as opções que o SplatCaster usa"
    if pid == "ffmpeg" and not (Path(p).parent / f"ffprobe{EXE}").is_file():
        return "o ffprobe não está na mesma pasta"
    return None


def _raizes():
    casa = Path.home()
    if R.SO.WIN:
        loc = Path(os.environ.get("LOCALAPPDATA") or casa / "AppData" / "Local")
        disco = Path(os.environ.get("SystemDrive", "C:") + "\\")
        avulsas = [d for d in disco.iterdir() if re.search("colmap|ffmpeg|brush|lichtfeld|tools", d.name, re.I)]
        return [R.ROOT / "plugins", *(Path(os.environ[k]) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramData") if os.environ.get(k)),
                loc / "Programs", loc / "Microsoft" / "WinGet", *avulsas, casa]
    return [R.ROOT / "plugins", Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/Applications"), casa]


def varre(raizes, fim):
    """(id, caminho) de cada programa achado, do mais raso para o mais fundo em cada raiz. Não segue atalho de pasta."""
    nomes = {(v[0] + EXE).lower(): k for k, v in PROGRAMAS.items()}
    vistos = set()
    for raiz in raizes:
        camada = [str(raiz)]
        for _ in range(FUNDO + 1):
            prox = []
            for d in camada:
                if time.time() > fim:
                    return
                if os.path.normcase(d) in vistos:
                    continue
                vistos.add(os.path.normcase(d))
                try:
                    with os.scandir(d) as it:
                        for e in it:
                            if pid := nomes.get(e.name.lower()):
                                if e.is_file():
                                    yield pid, e.path
                                    continue
                            if e.name[0] != "." and e.name.lower() not in PULA and e.is_dir(follow_symlinks=False) and not os.path.isjunction(e.path):
                                prox.append(e.path)
                except OSError:
                    continue
            camada = prox


def _procura(raizes):
    achados, n = [], {}
    try:
        no_path = [(k, p) for k, v in PROGRAMAS.items() if (p := shutil.which(v[0]))]
        vistos = set()
        for pid, p in [*no_path, *varre(raizes or _raizes(), time.time() + LIMITE_S)]:
            chave = os.path.normcase(os.path.realpath(p))
            if chave in vistos or n.get(pid, 0) >= 4:
                continue
            vistos.add(chave)
            n[pid] = n.get(pid, 0) + 1
            achados.append(dict(id=pid, caminho=str(p), erro=prova(pid, p)))
            _busca["achados"] = sorted(achados, key=lambda a: bool(a["erro"]))
    finally:
        _busca["estado"] = "pronta"


def procurar(raizes=None):
    """Começa a busca em segundo plano (uma por vez) e devolve o que já apareceu."""
    with _trava:
        if _busca["estado"] != "procurando":
            _busca.update(estado="procurando", achados=[])
            threading.Thread(target=_procura, args=(raizes,), daemon=True).start()
    return estado()


def estado():
    return dict(em_uso=em_uso(), faltando=faltando(), busca=dict(_busca), pasta=str(R.ROOT / "plugins"))


def usar(pid, caminho):
    """Aponta o SplatCaster para um programa que já existe: prova, grava no splatcaster.json e vale já. Aceita o arquivo ou a pasta dele."""
    if pid == "treino":  # a pessoa apontou "o treinador": o nome do arquivo diz qual é
        pid = "lichtfeld" if "lichtfeld" in Path(caminho).name.lower() or (Path(caminho) / f"LichtFeld-Studio{EXE}").is_file() else "brush"
    if pid not in PROGRAMAS:
        raise KeyError(pid)
    arq = PROGRAMAS[pid][0] + EXE
    p = Path(str(caminho).strip().strip('"'))
    if p.is_dir():
        p = next((q for q in (p / arq, p / "bin" / arq, p / "Library" / "bin" / arq) if q.is_file()), p / arq)
    if not p.is_absolute() or not p.is_file():
        raise ValueError(f"não achei {arq} em {caminho}")
    if p.name.lower() != arq.lower():
        raise ValueError(f"escolha o arquivo {arq}; este é {p.name}")
    if erro := prova(pid, p):
        raise ValueError(f"{p}: {erro}")
    c = R.ler_json(R.CONFIG, {})
    if pid == "ffmpeg":
        c["path_extra"] = [str(p.parent), *(x for x in c.get("path_extra") or [] if x != str(p.parent))]
        os.environ["PATH"] = str(p.parent) + os.pathsep + os.environ["PATH"]
    else:
        c[{"lichtfeld": "lfs"}.get(pid, pid)] = str(p)
    R.CONFIG.parent.mkdir(parents=True, exist_ok=True)
    R.gravar_json(R.CONFIG, c)
    R.CFG.update(c)
    if pid == "colmap":
        R.COLMAP = str(p)
    elif pid == "lichtfeld":
        R.LFS = p
    return estado()


if __name__ == "__main__":
    _procura(None)
    print(json.dumps(estado(), ensure_ascii=False, indent=1))
    sys.exit(bool(faltando()))
