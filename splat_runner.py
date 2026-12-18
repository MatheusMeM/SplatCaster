"""Pipeline de teste: fotos/vídeos -> COLMAP -> LichtFeld Studio -> página HTML de resultados.

Uso:
  python splat_runner.py prep|sfm|train|report|all [nome_cena ...]
Cada etapa é idempotente (pula o que já terminou). Estado por cena em <root>/<cena>/state.json.
"""
import json, os, re, shutil, subprocess, sys, threading, time, html
from pathlib import Path

# Caminhos por máquina: splatcaster.json ao lado deste arquivo (fora do git), ou a env SPLATCASTER_CONFIG, sobrescreve as chaves que tiver.
# Sem o arquivo, tudo fica em ~/SplatCaster (ou na env SPLATCASTER_BASE) e os programas são procurados no PATH.
_BASE = Path(os.environ.get("SPLATCASTER_BASE") or Path.home() / "SplatCaster")
CFG = dict(root=str(_BASE / "data"), colmap="colmap", lfs="LichtFeld-Studio", brush=None,
           repos=str(_BASE / "repos"), splat_repair=str(_BASE / "repos" / "splat-repair" / "app"),
           relatorio=str(_BASE / "relatorios"),
           catalog=None,   # JSON com os grupos de cenas da varredura (ver catalog.example.json)
           estudos=None,   # pasta com <subprojeto>/docs/painel.json (splats prontos de outros estudos)
           midias=[],      # pastas com <estudo>/00_GESTAO/painel.json (vídeos, HTML, imagens de estudo)
           path_extra=[])  # pastas somadas ao PATH dos filhos (DLLs de CUDA, por exemplo)
CONFIG = Path(os.environ.get("SPLATCASTER_CONFIG") or Path(__file__).resolve().parent / "splatcaster.json")
if CONFIG.exists():
    CFG.update(json.loads(CONFIG.read_text(encoding="utf8")))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # a fila abre o runner com -P, que tira esta pasta do caminho de import
import plataforma as SO

ROOT = Path(CFG["root"])
# COLMAP e ffmpeg que o próprio SplatCaster instala (plugins/colmap) entram no fim do PATH: o que a máquina já tem vale primeiro
COLMAP_ENV = ROOT / "plugins" / "colmap" / "env" / ("Library/bin" if SO.WIN else "bin")
os.environ["PATH"] = os.pathsep.join(CFG["path_extra"] + [os.environ["PATH"], str(COLMAP_ENV)])
from PIL import Image, ImageOps
import pillow_heif

pillow_heif.register_heif_opener()

COLMAP = CFG["colmap"]
LFS = Path(CFG["lfs"])
REPOS = Path(CFG["repos"])
REPORT_DIR = Path(CFG["relatorio"])
MAX_PHOTOS = 200       # subamostra uniforme acima disso
VIDEO_FRAMES = 150     # alvo de frames por vídeo
ITERS = 7000           # treino de teste
PANO_FRAMES = 120      # alvo de panoramas por vídeo 360
PANO_W = 3840          # largura do equirretangular extraído (10,7 px/grau)
VIEW_PX = 960          # vista virtual 90° x 90° -> f = 480
VIEW_YAWS = range(0, 360, 45)  # 8 vistas no horizonte; sem vistas para baixo (operador)

# Catálogo da varredura: {"groups": {nome: {root, page, title, scenes: [...]}}}. Fica fora do repo (caminhos e nomes de cada máquina).
_cat = json.loads(Path(CFG["catalog"]).read_text(encoding="utf8")) if CFG.get("catalog") and Path(CFG["catalog"]).exists() else {"groups": {}}
GROUPS = {g: dict(v, root=Path(v.get("root") or ROOT)) for g, v in _cat["groups"].items()}
for _g in GROUPS.values():
    for _s in _g["scenes"]:
        for _k in ("range", "widths"):
            if isinstance(_s.get(_k), list): _s[_k] = tuple(_s[_k])
# Projetos criados no painel (arrastar fotos): <root>/_projetos/<nome>/projeto.json; as fotos chegam direto em input/
PROJ = ROOT / "_projetos"
GROUPS["projetos"] = dict(scenes=[json.loads(p.read_text(encoding="utf8")) for p in sorted(PROJ.glob("*/projeto.json"))],
                          root=PROJ, page="relatorio_projetos.html", title="Projetos do painel — Gaussian Splatting")
for g in GROUPS.values():
    for s in g["scenes"]:
        s["root"] = g["root"]

IMG_EXT = {".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff"}

# ---------------------------------------------------------------- JSON de estado
# O painel (várias threads) e o runner (outro processo) leem e gravam os mesmos arquivos. A gravação troca o arquivo inteiro
# de uma vez: quem lê vê a versão antiga ou a nova, nunca a vazia.
# ponytail: a trava vale dentro de um processo; dois processos no mesmo instante, a última gravação vence
_lock_json = threading.RLock()


def _insiste(f, s=2):
    """No Windows a troca e a leitura se negam por instantes (PermissionError): tenta de novo por até s segundos."""
    fim = time.monotonic() + s
    while True:
        try:
            return f()
        except PermissionError:
            if time.monotonic() > fim:
                raise
            time.sleep(.005)


def ler_json(p, vazio=None):
    """vazio = o que devolver se o arquivo não existe. Não usa exists(): durante a troca ele pode mentir."""
    try:
        with _lock_json:
            txt = _insiste(lambda: Path(p).read_text(encoding="utf8"))
    except FileNotFoundError:
        return vazio
    return json.loads(txt)


def gravar_json(p, d):
    p = Path(p)
    txt = json.dumps(d, ensure_ascii=False, indent=1)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with _lock_json:
        try:
            with open(tmp, "w", encoding="utf8") as f:
                f.write(txt)
                f.flush()
                os.fsync(f.fileno())  # sem isto, queda de energia logo após a troca deixa o arquivo zerado
            _insiste(lambda: os.replace(tmp, p))
        finally:
            tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------- presets (módulo de testes)
PRESETS = ROOT / "presets.json"


def presets():
    p = PRESETS if PRESETS.exists() else Path(__file__).resolve().parent / "presets.example.json"  # sem presets.json: os de exemplo
    return ler_json(p, [])


def preset(nome):
    p = next((p for p in presets() if p["nome"] == nome), None)
    if p is None:
        raise KeyError(f"preset {nome}")
    return p


def padrao():
    """Preset marcado como padrão no painel ("tornar padrão"): vale para o COLMAP/LichtFeld normal das cenas.
    Sem marca, vale o "baseline", que é o que a tela mostra como padrão: editar o baseline tem de mudar o treino."""
    L = presets()
    return next((p for p in L if p.get("padrao")), None) or next((p for p in L if p["nome"] == "baseline"), None)


def flags(d):
    out = []
    for k, v in (d or {}).items():
        out += [k if k.startswith("--") else "--" + k, v]
    return out


def piso(frames):
    """Mínimo de imagens registradas para o COLMAP valer: abaixo disso o splat treina lixo."""
    return max(20, 0.6 * (frames or 0))


def sfm_ok(st):
    return st.get("sfm_status") == "ok" and (st.get("registered") or 0) >= piso(st.get("frames"))


def rodada(scene, nome):
    """Cena × preset: mesmo layout de cena em <cena>\\runs\\<preset>, lendo as fotos de input\\ da cena."""
    return dict(scene, root=sdir(scene) / "runs", name=nome, input=sdir(scene) / "input", base=scene)


def sdir(scene):
    return scene["root"] / scene["name"]


def state(scene):
    return ler_json(sdir(scene) / "state.json", {})


def save_state(scene, **kv):
    d = sdir(scene)
    d.mkdir(parents=True, exist_ok=True)
    with _lock_json:  # ler, somar e gravar sem outra thread no meio
        st = state(scene) | kv
        gravar_json(d / "state.json", st)
    return st


NW = SO.NW


def run(cmd, log, timeout=None, cwd=None):
    with open(log, "a", encoding="utf8", errors="replace") as f:
        f.write(f"\n$ {' '.join(map(str, cmd))}\n")
        f.flush()
        return subprocess.run(list(map(str, cmd)), stdout=f, stderr=subprocess.STDOUT, timeout=timeout, creationflags=NW, cwd=cwd).returncode


SEM_LOG_S = 600  # o maior silêncio de um LichtFeld são, nos logs desta máquina, foi de 36 s


def run_vigiado(cmd, log, logs, timeout, sem_log=SEM_LOG_S, passo=5):
    """Como run(), mas encerra o programa se nenhum arquivo de `logs` mudar de tamanho por `sem_log` segundos.
    Quando o driver de vídeo reinicia (TDR), o LichtFeld fica preso sem sair, e só o timeout de horas o derrubava."""
    def tamanhos():
        out = []
        for p in logs:
            try:
                with open(p, "rb") as f:  # o tamanho do diretório atrasa no Windows enquanto o outro processo escreve
                    out.append(f.seek(0, 2))
            except OSError:
                out.append(None)
        return out
    with open(log, "a", encoding="utf8", errors="replace") as f:
        f.write(f"\n$ {' '.join(map(str, cmd))}\n")
        f.flush()
        p = subprocess.Popen(list(map(str, cmd)), stdout=f, stderr=subprocess.STDOUT, creationflags=NW)
    nome, ini, visto, antes = Path(cmd[0]).stem, time.monotonic(), time.monotonic(), tamanhos()
    try:
        while True:
            try:
                return p.wait(passo)
            except subprocess.TimeoutExpired:
                pass
            agora, t = tamanhos(), time.monotonic()
            if agora != antes:
                antes, visto = agora, t
            if t - visto > sem_log:
                raise RuntimeError(f"{nome} travou: {sem_log / 60:.0f} min sem escrever no log. "
                                   "Causa comum: o driver de vídeo reiniciou. Treine de novo.")
            if t - ini > timeout:
                raise RuntimeError(f"{nome} passou do limite de {timeout / 3600:.1f} h")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, creationflags=NW)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


# ---------------------------------------------------------------- ajustes da tela Settings
# Valor de fábrica = o comportamento sem o arquivo. O servidor e o runner (outro processo) leem o arquivo na hora de usar.
AJUSTES = dict(gpu_um=True, sift_gpu=False,  # regras da fila
               threads=0, vram_mb=int(CFG.get("vram_job_mb") or 6000), vram_espera=False, max_px=1600, cache_ram=True,  # threads 0 = todas
               vw_controle="solidworks", vw_fov=55, vw_res=100, vw_fundo="black",  # visualizador
               it_teste=5000, it_final=10000)  # atalhos de iterações do painel de treino
AJUSTES_FAIXA = dict(threads=(0, 256), vram_mb=(0, 200000), max_px=(640, 8192), vw_fov=(20, 100), vw_res=(25, 100),
                     it_teste=(100, 200000), it_final=(100, 200000))
AJUSTES_LISTA = dict(vw_fundo=("black", "gray", "white"))
ajustes_arq = lambda: ROOT / "ajustes.json"  # noqa: E731


def ajuste_ok(k, v):
    if k not in AJUSTES or type(v) is not type(AJUSTES[k]):  # type() e não isinstance(): True não é um número de threads
        return False
    if k in AJUSTES_FAIXA:
        return AJUSTES_FAIXA[k][0] <= v <= AJUSTES_FAIXA[k][1]
    if k in AJUSTES_LISTA:
        return v in AJUSTES_LISTA[k]
    return not isinstance(v, str) or bool(re.fullmatch(r"[a-z0-9_]{1,30}", v))


def ajustes_mudados():
    """Só o que a pessoa mudou. Arquivo estragado ou valor fora da faixa = valor de fábrica."""
    try:
        d = ler_json(ajustes_arq(), {})
    except ValueError:
        d = {}
    return {k: v for k, v in d.items() if ajuste_ok(k, v)} if isinstance(d, dict) else {}


def ajustes():
    return AJUSTES | ajustes_mudados()


def sift_gpu():
    """COLMAP da fila vai usar a GPU? Pelo ajuste ou pela receita padrão. ponytail: receita que volta para a CPU com o ajuste ligado ainda conta como GPU."""
    pr = (padrao() or {}).get("colmap") or {}
    return ajustes()["sift_gpu"] or any(str(v) == "1" for p in ("extractor", "matcher_flags") for k, v in (pr.get(p) or {}).items() if k.endswith(".use_gpu"))


def tem_flag(fl, nome):
    return any(str(f).split("=")[0] == nome for f in fl)


# ---------------------------------------------------------------- prep
def save_input(im, dst):
    """Foto -> JPEG de entrada: gira pelo EXIF, lado maior "max_px" dos ajustes, mantém o EXIF (o COLMAP tira a focal dele)."""
    exif = im.info.get("exif")
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((ajustes()["max_px"],) * 2, Image.LANCZOS)
    kw = {"exif": im.getexif().tobytes()} if exif else {}
    im.save(dst, quality=93, **kw)


def prep(scene):
    inp = sdir(scene) / "input"
    if inp.exists() and any(inp.iterdir()):
        return
    inp.mkdir(parents=True, exist_ok=True)
    log = sdir(scene) / "prep.log"
    if scene["kind"] == "photos":
        src = Path(scene["src"])
        files = sorted(f for f in src.glob(scene.get("pattern", "*")) if f.suffix.lower() in IMG_EXT)
        cap = scene.get("max_photos", MAX_PHOTOS)
        if "range" in scene:
            lo, hi = scene["range"]
            sel = [f for f in files if lo <= f.stem <= hi]
            files = sel if len(sel) >= 5 else files  # filtro vazio -> pasta inteira
        if len(files) > cap:  # ponytail: subamostra uniforme, sem escolher por nitidez
            step = len(files) / cap
            files = [files[int(i * step)] for i in range(cap)]
        n = 0
        for f in files:
            try:
                with Image.open(f) as im:
                    w = im.size[0]
                    if "widths" in scene and w not in scene["widths"]:
                        continue
                    if "max_w" in scene and w > scene["max_w"]:
                        continue
                    save_input(im, inp / (f.stem + ".jpg"))
                    n += 1
            except Exception as e:  # imagem corrompida/placeholder: registra e segue
                with open(log, "a", encoding="utf8") as lf:
                    lf.write(f"skip {f}: {e}\n")
        save_state(scene, frames=n, source_count=len(files))
    elif scene["kind"] == "pano":
        s = scene["src"][0]
        fps = min(3.0, max(0.5, PANO_FRAMES / (probe_duration(s) or 60)))
        pano = sdir(scene) / "pano"
        pano.mkdir(exist_ok=True)
        run(["ffmpeg", "-nostdin", "-y", "-i", s, "-map", "0:v:0", "-vf", f"fps={fps:.3f},scale={PANO_W}:{PANO_W // 2}",
             "-q:v", "2", str(pano / "%05d.jpg")], log)
        pano_views(pano, inp)
        save_state(scene, frames=len(list(inp.rglob("*.jpg"))), panos=len(list(pano.glob("*.jpg"))), video_src=[s])
    else:
        srcs = scene.get("src") or []
        if not srcs and "src_glob" in scene:  # pasta 360: menor .insv da pasta
            cands = sorted(Path(scene["src_glob"]).glob("*.insv"), key=lambda p: p.stat().st_size)
            srcs = [str(cands[0])] if cands else []
        for k, s in enumerate(srcs):
            dur = probe_duration(s) or 30
            fps = min(5.0, max(0.3, VIDEO_FRAMES / len(srcs) / dur))
            px = ajustes()["max_px"]
            vf = f"fps={fps:.3f},scale='if(gt(iw,ih),min({px},iw),-2)':'if(gt(iw,ih),-2,min({px},ih))'"
            run(["ffmpeg", "-nostdin", "-y", "-i", s, "-map", "0:v:0", "-vf", vf, "-q:v", "2",
                 str(inp / f"v{k}_%04d.jpg")], log)
        save_state(scene, frames=len(list(inp.glob("*.jpg"))), video_src=srcs)


def view_rays():
    """Por vista: (lon, lat) de cada pixel. Câmera x direita, y baixo, z frente; vista k = giro yaw_k no eixo y."""
    import numpy as np
    f = VIEW_PX / 2
    u, v = np.meshgrid(np.arange(VIEW_PX) + 0.5 - f, np.arange(VIEW_PX) + 0.5 - f)
    out = []
    for yaw in VIEW_YAWS:
        a = np.radians(yaw)
        xw, zw = u * np.cos(a) + f * np.sin(a), -u * np.sin(a) + f * np.cos(a)
        out.append((np.arctan2(xw, zw), np.arctan2(-v, np.hypot(xw, zw))))
    return out


def pano_views(pano_dir, inp):
    """Equirretangular -> vistas pinhole 90° em input/cam{k}/<frame>.jpg (amostragem bilinear, wrap em longitude)."""
    import numpy as np
    rays, idx = view_rays(), None
    for p in sorted(pano_dir.glob("*.jpg")):
        im = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
        H, W = im.shape[:2]
        if idx is None:
            idx = []
            for lon, lat in rays:
                x = (lon / (2 * np.pi) + 0.5) * W - 0.5
                y = np.clip((0.5 - lat / np.pi) * H - 0.5, 0, H - 1.001)
                x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
                idx.append((x0 % W, (x0 + 1) % W, y0, y0 + 1, (x - x0)[..., None], (y - y0)[..., None]))
        for k, (xa, xb, ya, yb, wx, wy) in enumerate(idx):
            out = (im[ya, xa] * (1 - wx) + im[ya, xb] * wx) * (1 - wy) + (im[yb, xa] * (1 - wx) + im[yb, xb] * wx) * wy
            dst = inp / f"cam{k}"
            dst.mkdir(exist_ok=True)
            Image.fromarray(out.clip(0, 255).astype(np.uint8)).save(dst / p.name, quality=93)


def rig_config():
    """cam0 = referência; cam_k = cam0 girada yaw_k no eixo y -> cam_from_rig = Ry(-yaw) (quaternião w,x,y,z)."""
    import math
    cams = []
    for k, yaw in enumerate(VIEW_YAWS):
        a = math.radians(yaw)
        cams.append(dict(image_prefix=f"cam{k}/", ref_sensor=True) if k == 0 else
                    dict(image_prefix=f"cam{k}/", cam_from_rig_rotation=[math.cos(a / 2), 0, -math.sin(a / 2), 0],
                         cam_from_rig_translation=[0, 0, 0]))
    return [dict(cameras=cams)]


# ---------------------------------------------------------------- sfm
def parse_analyzer(text):
    def g(pat, cast=float):
        m = re.search(pat, text)
        return cast(m.group(1)) if m else None
    return dict(registered=g(r"Registered images:\s*(\d+)", int), points=g(r"Points:\s*(\d+)", int),
                reproj=g(r"Mean reprojection error:\s*([\d.]+)"))


def camera_sem_focal(inp):
    """(largura, altura) se todas as fotos são da mesma câmera, no mesmo tamanho e sem distância focal no EXIF; senão None."""
    from PIL import Image
    vistos = set()
    for p in Path(inp).iterdir():
        if p.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        with Image.open(p) as im:  # lê só o cabeçalho
            e = im.getexif()
            if e.get_ifd(0x8769).get(37386):  # FocalLength: o COLMAP já usa
                return None
            vistos.add((e.get(271), e.get(272), im.size))
    return next(iter(vistos))[2] if len(vistos) == 1 else None


def mapper_reason(log, step):
    txt = Path(log).read_text(encoding="utf8", errors="replace")
    if "No good initial image pair" in txt:
        return "COLMAP: nenhum par inicial com paralaxe (câmera parada, só girando ou fotos sem sobreposição)"
    return f"COLMAP falhou em {step}"


def sfm(scene, retoma=False, pr=None):
    """pr = parte "colmap" de um preset; None = preset padrão do painel (ou o pipeline de sempre)."""
    d = sdir(scene)
    st = state(scene)
    if st.get("sfm_status") in ("ok", "fail"):
        return
    if pr is None:
        pr = (padrao() or {}).get("colmap") or {}
    log = d / "sfm.log"
    inp = scene.get("input") or d / "input"
    pasta = d / (pr.get("pasta") or "distorted") if "base" in scene else d / "distorted"
    db, sp = pasta / "db.db", pasta / "sparse"
    if not retoma:
        log.write_text("", encoding="utf8")
        if sp.parent.exists():
            shutil.rmtree(sp.parent)
    elif sp.exists():
        shutil.rmtree(sp)
    sp.mkdir(parents=True)
    t0 = time.time()
    if st.get("frames", 0) < 3:
        save_state(scene, sfm_status="fail", sfm_error="menos de 3 imagens de entrada")
        return
    video = scene["kind"] == "video"
    model = "OPENCV_FISHEYE" if scene.get("fisheye") else "OPENCV"
    ext = [COLMAP, "feature_extractor", "--database_path", db, "--image_path", inp,
           "--ImageReader.camera_model", model, "--ImageReader.single_camera", "1" if video else "0"]
    matcher = pr.get("matcher") or scene.get("matcher") or ("sequential_matcher" if video else "exhaustive_matcher")
    match = [COLMAP, matcher, "--database_path", db]
    mapper = [COLMAP, "mapper", "--database_path", db, "--image_path", inp, "--output_path", sp]
    steps = [("features", ext), ("matching", match), ("mapper", mapper)]
    if scene["kind"] == "pano":  # vistas virtuais: intrínsecos e rig conhecidos, ficam fixos
        f = VIEW_PX / 2
        ext[6:] = ["--ImageReader.camera_model", "PINHOLE", "--ImageReader.camera_params", f"{f},{f},{f},{f}",
                   "--ImageReader.single_camera_per_folder", "1"]
        (d / "rig.json").write_text(json.dumps(rig_config(), indent=1), encoding="utf8")
        steps.insert(1, ("rig", [COLMAP, "rig_configurator", "--database_path", db, "--rig_config_path", d / "rig.json"]))
        match[1:2] = ["sequential_matcher"]
        mapper += ["--Mapper.ba_refine_sensor_from_rig", "0", "--Mapper.ba_refine_focal_length", "0",
                   "--Mapper.ba_refine_extra_params", "0"]
    elif not video and (wh := camera_sem_focal(inp)):
        # export do Lightroom tira a focal do EXIF. 111222333 (moeda, 14/12): OPENCV por foto e OPENCV com uma câmera só
        # encaixaram 2 de 47; SIMPLE_RADIAL com uma câmera só e focal inicial 1,2 × o lado maior encaixou 47 de 47
        # (também com 50 e 90 mm: o bundle adjustment refina a focal)
        f = 1.2 * max(wh)
        ext[7], ext[9] = "SIMPLE_RADIAL", "1"
        ext += ["--ImageReader.camera_params", f"{f},{wh[0] / 2},{wh[1] / 2},0"]
    # ponytail: SIFT/matching do COLMAP na GPU derrubou o PC 3x (BSOD 0x116 VIDEO_TDR_FAILURE); de fábrica fica na CPU.
    # A pessoa liga a GPU em Settings; o preset decide por cima ("FeatureExtraction.use_gpu" / "FeatureMatching.use_gpu")
    aj = ajustes()
    th = lambda g: {f"{g}.num_threads": aj["threads"]} if aj["threads"] else {}  # noqa: E731
    ext += flags({"FeatureExtraction.use_gpu": int(aj["sift_gpu"])} | th("FeatureExtraction") | (pr.get("extractor") or {}))
    match += flags({"FeatureMatching.use_gpu": int(aj["sift_gpu"])} | th("FeatureMatching") | (pr.get("matcher_flags") or {}))
    mapper += flags(th("Mapper") | (pr.get("mapper") or {}))
    if retoma:  # features e rig já estão no db.db; o matcher pula os pares já casados
        steps = [s for s in steps if s[0] not in ("features", "rig")]
    for step, cmd in steps:
        if run(cmd, log, timeout=(8 if retoma else 3) * 3600) != 0:
            save_state(scene, sfm_status="fail", sfm_error=mapper_reason(log, step), sfm_s=int(time.time() - t0))
            return
    models = [m for m in sp.iterdir() if (m / "images.bin").exists()]
    if not models:
        save_state(scene, sfm_status="fail", sfm_error="mapper não registrou nenhum modelo", sfm_s=int(time.time() - t0))
        return
    stats = {}
    for m in models:  # maior modelo = mais imagens registradas
        r = subprocess.run([COLMAP, "model_analyzer", "--path", str(m)], capture_output=True, text=True, errors="replace", creationflags=NW)
        stats[m] = parse_analyzer(r.stdout + r.stderr)
    best = max(models, key=lambda m: stats[m]["registered"] or 0)
    reg, n = stats[best]["registered"] or 0, state(scene).get("frames") or 0
    if reg < piso(n):  # 2 de 150 registradas não é COLMAP ok: o treino sairia lixo
        save_state(scene, sfm_status="fail", sfm_error=f"registrou {reg} de {n}", models=len(models),
                   sfm_s=int(time.time() - t0), **stats[best])
        return
    ds = d / "dataset"
    if ds.exists():
        shutil.rmtree(ds)
    if run([COLMAP, "image_undistorter", "--image_path", inp, "--input_path", best,
            "--output_path", ds, "--output_type", "COLMAP"] + (["--num_threads", aj["threads"]] if aj["threads"] else []), log) != 0:
        save_state(scene, sfm_status="fail", sfm_error="undistorter falhou", sfm_s=int(time.time() - t0))
        return
    (ds / "sparse" / "0").mkdir(parents=True, exist_ok=True)
    for b in (ds / "sparse").glob("*.bin"):
        shutil.move(str(b), ds / "sparse" / "0" / b.name)
    save_state(scene, sfm_status="ok", models=len(models), sfm_s=int(time.time() - t0), **stats[best])


# ---------------------------------------------------------------- train
def gpu_lock():
    """Trava comum com as threads de treino: pasta criada por quem treina na GPU (mkdir), removida no fim."""
    return ROOT / ".gpu_lock"


def brush():
    """Brush que a pessoa apontou (splatcaster.json) ou o que o SplatCaster instalou (plugins/brush): Windows e macOS, sem CUDA."""
    return Path(CFG["brush"]) if CFG.get("brush") else ROOT / "plugins" / "brush" / f"brush_app{SO.EXE}"


def le_psnr(txt):
    """Último PSNR do log ou do relatório do treino."""
    m = re.findall(r"^PSNR:\s+([\d.]+)", txt, re.M) or re.findall(r"PSNR[^\d]{0,5}([\d.]+)", txt)
    return float(m[-1]) if m else None


def train(scene, pr=None):
    """pr = parte "lfs" de um preset ({"iters", "flags"}); None = preset padrão do painel (ou 7000 iterações)."""
    d = sdir(scene)
    st = state(scene)
    if st.get("sfm_status") != "ok" or st.get("train_status") in ("ok", "fail"):
        return
    if not (LFS.exists() or brush().exists()):
        print("  nenhum motor de treino instalado")
        save_state(scene, train_error="nenhum motor de treino instalado: instale o Brush em Métodos")
        return
    if pr is None:
        pr = (padrao() or {}).get("lfs") or {}
    iters = int(pr.get("iters") or ITERS)
    save_state(scene, iters=iters)  # o painel lê daqui a fração do progresso
    out = d / "lfs_out"
    if out.exists():
        shutil.rmtree(out)
    log = d / "train.log"
    t0, aj, trava = time.time(), ajustes(), True
    try:
        gpu_lock().mkdir()  # ponytail: trava sem dono; se o processo cair, apagar a pasta à mão
    except FileExistsError:
        if aj["gpu_um"]:
            print("  GPU travada por outro treino:", gpu_lock())
            return
        trava = False  # a pessoa deixou dois treinos juntos: a trava é do outro, este não a remove
    try:
        if not LFS.exists():  # máquina sem LichtFeld (Mac, GPU sem CUDA): mesma entrada e saída, sem as flags do LichtFeld
            if pr.get("flags"):
                print("  sem LichtFeld: o Brush treina sem estas opções da receita:", " ".join(map(str, pr["flags"])))
            lim = int(6 * 3600 * max(1, iters / ITERS))
            rc = run([brush(), scene.get("dataset") or d / "dataset", "--total-steps", iters, "--max-resolution", aj["max_px"], "--eval-split-every", 8,
                      "--export-path", out, "--export-name", "splat.ply", "--export-every", iters], log, timeout=lim)
        else:
            fl = list(pr.get("flags") or [])  # o que a receita diz vale por cima dos ajustes
            geral = ([] if tem_flag(fl, "--max-width") else ["--max-width", aj["max_px"]]) + ([] if aj["cache_ram"] or tem_flag(fl, "--no-cpu-cache") else ["--no-cpu-cache"])
            rc = run_vigiado([LFS, "--headless", "-d", scene.get("dataset") or d / "dataset", "-o", out, "-i", iters, "--eval",
                      "--export", "ply", *geral, "--log-file", d / "lfs_internal.log"] + fl,
                     log, [log, d / "lfs_internal.log"], timeout=int(2 * 3600 * max(1, iters / ITERS)))
    finally:
        if trava:
            gpu_lock().rmdir()
    plys = sorted(out.rglob("*.ply"), key=lambda p: p.stat().st_mtime)
    txt = log.read_text(encoding="utf8", errors="replace") + (d / "lfs_internal.log").read_text(encoding="utf8", errors="replace") \
        if (d / "lfs_internal.log").exists() else log.read_text(encoding="utf8", errors="replace")
    rep = next(out.rglob("metrics_report.txt"), None)  # LFS grava "PSNR:  x" (final) aqui
    txt = rep.read_text(encoding="utf8", errors="replace") if rep else txt
    psnr = le_psnr(txt)
    ok = rc == 0 and plys
    save_state(scene, train_status="ok" if ok else "fail", train_s=int(time.time() - t0), psnr=psnr,
               ply=str(plys[-1]) if plys else None, ply_mb=round(plys[-1].stat().st_size / 2**20, 1) if plys else None,
               train_error=None if ok else f"exit {rc}, ply={'sim' if plys else 'não'}")


# ---------------------------------------------------------------- fila do painel
SFM_KEYS = ("sfm_status", "sfm_error", "sfm_s", "models", "registered", "points", "reproj", "fotos_alteradas")
TRAIN_KEYS = ("train_status", "train_error", "train_s", "psnr", "ply", "ply_mb")


def refazer(scene, etapa):
    """Apaga o resultado da etapa (o COLMAP leva junto o treino) para rodar de novo com as fotos atuais de input/."""
    d = sdir(scene)
    if etapa == "sfm" and (d / "sfm.log").exists():  # rodar de novo apagava o log da falha anterior (14/12)
        (d / "sfm.log").replace(d / "sfm_anterior.log")
    for n in ["lfs_out", "train.log", "lfs_internal.log"] + (["distorted", "dataset", "viewer"] if etapa == "sfm" else []):
        p = d / n
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    drop = TRAIN_KEYS + (SFM_KEYS if etapa == "sfm" else ())
    st = {k: v for k, v in state(scene).items() if k not in drop}
    st["frames"] = sum(1 for _ in (d / "input").rglob("*.jpg"))
    gravar_json(d / "state.json", st)


def colmap(scene):
    refazer(scene, "sfm")
    sfm(scene)


def retomar(scene):
    """COLMAP que estourou o tempo: mantém o db.db (features, rig e pares já casados) e continua com limite de 8 h."""
    d = sdir(scene)
    if not (d / "distorted" / "db.db").exists():
        return colmap(scene)
    st = {k: v for k, v in state(scene).items() if k not in SFM_KEYS + TRAIN_KEYS}
    gravar_json(d / "state.json", st)
    sfm(scene, retoma=True)


def lichtfeld(scene):
    refazer(scene, "train")
    train(scene)


def espera_gpu(d):
    """Uma GPU de 8 GB, um treino por vez. train.log criado = o painel não começa outro LichtFeld; aqui espera o que já roda."""
    (d / "train.log").touch()
    while ajustes()["gpu_um"]:
        try:
            fila = ler_json(ROOT / "fila.json", [])
        except ValueError:
            fila = []
        except OSError:  # fila presa não é fila vazia: começar agora poria dois treinos na GPU
            time.sleep(10)
            continue
        if not any(j["etapa"] == "lichtfeld" and j["status"] == "rodando" and SO.vivo(j.get("pid")) for j in fila):
            return
        time.sleep(10)


def script_de(p):
    """Preset que roda um script da máquina ("script": nome): os comandos ficam no splatcaster.json, chave "scripts",
    nunca no presets.json (que o painel grava pela rede)."""
    return (CFG.get("scripts") or {}).get(p.get("script")) if p.get("script") else None


def script_faltando(p):
    """O que falta na máquina para o preset de script rodar: o script no splatcaster.json, programas e arquivos dos passos."""
    sc = script_de(p)
    if not p.get("script"):
        return []
    if not sc:
        return [f'scripts.{p["script"]} no splatcaster.json']
    falta = []
    for passo in (sc.get("passos") or []) + ([CFG.get("gpu_wrap") or []] if sc.get("gpu") else []):
        for i, a in enumerate(map(str, passo)):
            if "{" in a:
                continue
            if i == 0 and not Path(a).is_absolute():
                ok = shutil.which(a)
            else:
                ok = not Path(a).is_absolute() or Path(a).exists()
            if not ok:
                falta.append(a)
    if sc.get("cwd") and not Path(sc["cwd"]).is_dir():
        falta.append(sc["cwd"])
    return sorted(set(falta)) if sc.get("passos") else [f'scripts.{p["script"]}.passos no splatcaster.json']


def teste_script(scene, r, p):
    """Passos em sequência sobre as fotos ou o COLMAP da cena, saída em runs\\<preset>.
    {input} fotos da cena, {dataset} COLMAP da cena, {saida} a pasta da rodada.
    O resultado entra no painel pelo state.json: "ply" (splat) ou "html" (Any4D e outros players)."""
    base, bd, d, sc = state(scene), sdir(scene), sdir(r), script_de(p)
    if falta := script_faltando(p):
        return save_state(r, train_status="fail", train_error="falta na máquina: " + ", ".join(falta))
    if sc.get("precisa_colmap") and (base.get("sfm_status") != "ok" or not (bd / "dataset").exists()):
        return save_state(r, train_status="fail", train_error="a cena não tem COLMAP ok")
    sub = dict(input=bd / "input", dataset=bd / "dataset", saida=d)
    troca = lambda a: re.sub(r"\{(input|dataset|saida)\}", lambda m: str(sub[m[1]]), str(a))  # noqa: E731
    wrap = [troca(a) for a in CFG.get("gpu_wrap") or []]  # ex.: trava de GPU compartilhada com outros scripts
    gpu = sc.get("gpu") or []  # números (a partir de 1) dos passos que usam a GPU
    t0, log = time.time(), d / "train.log"
    if gpu:
        espera_gpu(d)
    for k, passo in enumerate(sc["passos"], 1):
        rc = run((wrap if k in gpu else []) + [troca(a) for a in passo], log, cwd=sc.get("cwd"))
        if rc:
            return save_state(r, train_status="fail", train_error=f"passo {k} saiu com código {rc}; veja train.log")
    res = {k: str(d / v) for k, v in (sc.get("resultado") or {}).items() if (d / v).is_file()}
    if not res:
        return save_state(r, train_status="fail", train_error="os passos terminaram sem o arquivo de resultado")
    save_state(r, train_status="ok", train_s=round(time.time() - t0), **res)


def copia_db(bd, r, col):
    """reusa_db: o mapper roda sobre as features e os pares que a cena já tem. False = falhou (state gravado)."""
    if not col.get("reusa_db"):
        return True
    src = bd / "distorted" / "db.db"
    if not src.exists():
        save_state(r, sfm_status="fail", sfm_error="a cena não tem distorted\\db.db; rode o COLMAP dela antes")
        return False
    dst = sdir(r) / (col.get("pasta") or "distorted") / "db.db"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def teste(scene, nome):
    """Cena × preset em <cena>\\runs\\<preset>, com o mesmo layout de uma cena. O resultado da cena não é tocado."""
    p, base, bd = preset(nome), state(scene), sdir(scene)
    r = rodada(scene, nome)
    d = sdir(r)
    if (d / "state.json").exists():
        raise RuntimeError(f"a rodada {nome} já existe; apague {d} para repetir")
    save_state(r, preset=nome, frames=base.get("frames"), inicio=time.strftime("%Y-%m-%d %H:%M"))
    if p.get("etapas"):  # pipeline montado no editor: cada passo é um plugin (metodos.py)
        import metodos
        return metodos.roda(scene, r, p)
    if p.get("script"):
        return teste_script(scene, r, p)
    col = p.get("colmap")  # {} = COLMAP de sempre, refeito na rodada; ausente = treina sobre o da cena
    if col is not None:
        if not copia_db(bd, r, col):
            return
        sfm(r, retoma=bool(col.get("reusa_db")), pr=col)
    else:  # preset só de LichtFeld: treina sobre o COLMAP da cena, sem copiar o dataset
        if base.get("sfm_status") != "ok" or not (bd / "dataset").exists():
            save_state(r, sfm_status="fail", sfm_error="a cena não tem COLMAP ok para treinar em cima")
            return
        r["dataset"] = bd / "dataset"
        save_state(r, dataset=str(bd / "dataset"), **{k: base.get(k) for k in ("sfm_status", "sfm_s", "models", "registered", "points", "reproj")})
    if state(r).get("sfm_status") == "ok":
        espera_gpu(d)
        train(r, pr=p.get("lfs"))  # preset só de COLMAP treina como o padrão, para o PSNR ser comparável


# ---------------------------------------------------------------- report
def thumb(src, dst, w=360):
    try:
        with Image.open(src) as im:
            im = im.convert("RGB")
            im.thumbnail((w, w))
            im.save(dst, quality=80)
        return True
    except Exception:
        return False


def report(group="lote"):
    G = GROUPS[group]
    assets = REPORT_DIR / "relatorio_splats_assets"
    assets.mkdir(parents=True, exist_ok=True)
    cards, rows = [], []
    for sc in G["scenes"]:
        st, d, n = state(sc), sdir(sc), sc["name"]
        imgs = sorted((d / "input").rglob("*.jpg")) if (d / "input").exists() else []
        strip = []
        for k, f in enumerate(imgs[:: max(1, len(imgs) // 5)][:5]):
            t = assets / f"{n}_in{k}.jpg"
            if t.exists() or thumb(f, t):
                strip.append(f'<img src="relatorio_splats_assets/{t.name}" loading="lazy" alt="">')
        evals = sorted((d / "lfs_out").rglob("*.png")) + sorted((d / "lfs_out").rglob("*eval*.jpg")) if (d / "lfs_out").exists() else []
        ev = ""
        if evals:
            t = assets / f"{n}_eval.jpg"
            if t.exists() or thumb(evals[-1], t, 900):
                ev = f'<figure><img src="relatorio_splats_assets/{t.name}" loading="lazy" alt=""><figcaption>avaliação: render × foto real (vista de teste)</figcaption></figure>'
        sfm_s = st.get("sfm_status", "pendente")
        tr_s = st.get("train_status", "pendente")
        reg = f"{st.get('registered')}/{st.get('frames')}" if st.get("registered") is not None else f"–/{st.get('frames', '–')}"
        overall = "ok" if tr_s == "ok" else ("fail" if "fail" in (sfm_s, tr_s) else "pend")
        src = sc.get("src") or sc.get("src_glob") or "fotos arrastadas no painel"
        src = "<br>".join(html.escape(s) for s in (src if isinstance(src, list) else [src]))
        err = st.get("sfm_error") or st.get("train_error") or ""
        rows.append(f"<tr class='{overall}'><td><a href='#{n}'>{n}</a></td><td>{sc['verdict']}</td><td>{sc['kind']}</td>"
                    f"<td>{reg}</td><td>{st.get('points', '–')}</td><td>{st.get('reproj') or '–'}</td>"
                    f"<td>{sfm_s}</td><td>{tr_s}</td><td>{st.get('psnr') or '–'}</td><td>{html.escape(err)}</td></tr>")
        cards.append(f"""<section class="card {overall}" id="{n}"><h2>{n} <span class="tag {sc['verdict']}">{sc['verdict']}</span></h2>
<p class="src">{src}</p>
<dl><dt>Entrada</dt><dd>{st.get('frames', '–')} imagens ({sc['kind']})</dd>
<dt>COLMAP</dt><dd>{sfm_s} · registradas {reg} · {st.get('points', '–')} pontos · erro {st.get('reproj') or '–'} px · {st.get('models', '–')} modelo(s) · {st.get('sfm_s', '–')} s</dd>
<dt>LichtFeld</dt><dd>{tr_s} · {ITERS} iter · PSNR {st.get('psnr') or '–'} · {st.get('train_s', '–')} s · PLY {st.get('ply_mb') or '–'} MB</dd>
{f'<dt>Erro</dt><dd class="err">{html.escape(err)}</dd>' if err else ''}
{f'<dt>PLY</dt><dd><code>{html.escape(st["ply"])}</code></dd>' if st.get('ply') else ''}</dl>
<div class="strip">{''.join(strip)}</div>{ev}</section>""")
    ok = sum(1 for sc in G["scenes"] if state(sc).get("train_status") == "ok")
    page = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Testes de Splatting</title><style>
:root{{--bg:#f6f5f2;--fg:#1d1d1b;--mut:#6b6a66;--card:#fff;--line:#dedcd6;--ok:#2f7d4f;--fail:#b3402e;--pend:#9a7b16}}
@media (prefers-color-scheme:dark){{:root:not([data-theme=light]){{--bg:#151514;--fg:#ecebe7;--mut:#9b9a95;--card:#1f1f1d;--line:#34332f;--ok:#5fbf86;--fail:#e0735f;--pend:#d8b54a}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0;padding:24px 16px;max-width:1200px;margin-inline:auto}}
h1{{margin:0 0 4px}} .mut{{color:var(--mut)}} table{{border-collapse:collapse;width:100%;font-size:13px;margin:20px 0;display:block;overflow-x:auto}}
th,td{{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;white-space:nowrap}} td:last-child{{white-space:normal;min-width:200px}}
tr.ok td:first-child{{border-left:4px solid var(--ok)}} tr.fail td:first-child{{border-left:4px solid var(--fail)}} tr.pend td:first-child{{border-left:4px solid var(--pend)}}
a{{color:inherit}} .card{{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--pend);border-radius:8px;padding:16px;margin:16px 0}}
.card.ok{{border-left-color:var(--ok)}} .card.fail{{border-left-color:var(--fail)}} .card h2{{margin:0;font-size:18px}}
.src{{color:var(--mut);font-size:12px;word-break:break-all}} dl{{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px;margin:8px 0}} dt{{color:var(--mut)}} dd{{margin:0}}
.err{{color:var(--fail)}} .strip{{display:flex;gap:6px;overflow-x:auto}} .strip img{{height:110px;border-radius:4px}}
figure{{margin:10px 0 0}} figure img{{max-width:100%;border-radius:4px}} figcaption{{font-size:12px;color:var(--mut)}}
.tag{{font-size:11px;padding:2px 6px;border-radius:10px;border:1px solid var(--line);vertical-align:middle;font-weight:500}}
.tag.reprovado{{color:var(--fail)}} .tag.apto{{color:var(--ok)}} .tag.fraco{{color:var(--pend)}} code{{font-size:12px;word-break:break-all}}
</style></head><body><h1>{G["title"]}</h1>
<p class="mut">LichtFeld Studio 0.5.4 · COLMAP 4.2.1 · RTX 4060 8 GB · {len(G["scenes"])} cenas · {ok} treinadas · atualizado {time.strftime('%Y-%m-%d %H:%M')}</p>
<p class="mut">Pipeline: entrada redimensionada a {ajustes()['max_px']} px → COLMAP (exaustivo para fotos, sequencial para vídeo) → undistort → LichtFeld headless {ITERS} iterações com avaliação. Arquivos de trabalho em <code>{ROOT}\\&lt;cena&gt;</code>.</p>
<table><tr><th>cena</th><th>veredito</th><th>tipo</th><th>registradas</th><th>pontos</th><th>erro px</th><th>COLMAP</th><th>treino</th><th>PSNR</th><th>erro</th></tr>{''.join(rows)}</table>
{''.join(cards)}</body></html>"""
    (REPORT_DIR / G["page"]).write_text(page, encoding="utf8")
    print("relatorio:", REPORT_DIR / G["page"])


if __name__ == "__main__":
    # python splat_runner.py <etapa> [--grupo <grupo>] [cena ...]
    SO.prioridade_baixa()  # colmap/LFS filhos herdam e o build do LichtFeld tem preferência na CPU
    os.environ.setdefault("RUST_LOG", "info")  # o Brush só escreve PSNR e iteração no log com isto
    args = sys.argv[1:]
    stage = args.pop(0) if args else "all"
    group = "lote"
    if "--grupo" in args:
        k = args.index("--grupo"); group = args[k + 1]; del args[k:k + 2]
    nome_preset = None
    if "--preset" in args:
        k = args.index("--preset"); nome_preset = args[k + 1]; del args[k:k + 2]
    only = set(args)
    todo =[s for s in GROUPS[group]["scenes"] if (not only or s["name"] in only) and not state(s).get("deleted")]  # apagada no painel
    if stage == "train":  # melhores cenas (mais imagens registradas) saem primeiro
        todo.sort(key=lambda s: -(state(s).get("registered") or 0))
    stages = {"prep": [prep], "sfm": [sfm], "train": [train], "all": [prep, sfm, train],
              "colmap": [colmap], "lichtfeld": [lichtfeld], "retomar": [retomar]}  # colmap/lichtfeld = refazer, usados pela fila do painel
    for fn in stages.get(stage, []):
        for s in todo:
            print(f"[{fn.__name__}] {s['name']}", flush=True)
            try:
                fn(s)
            except Exception as e:
                key = {"colmap": "sfm", "retomar": "sfm", "lichtfeld": "train"}.get(fn.__name__, fn.__name__)
                save_state(s, **{f"{key}_status": "fail", f"{key}_error": repr(e)[:300]})
                print("  ERRO", e, flush=True)
            report(group)
    if stage == "report":
        report(group)
    if stage == "teste":  # python splat_runner.py teste --preset <nome> --grupo <g> <cena>; sem relatório no Drive
        for s in todo:
            print(f"[teste {nome_preset}] {s['name']}", flush=True)
            try:
                teste(s, nome_preset)
            except Exception as e:
                r = rodada(s, nome_preset)
                key = "train" if state(r).get("sfm_status") == "ok" else "sfm"
                if (sdir(r) / "state.json").exists() and not state(r).get(f"{key}_status"):
                    save_state(r, **{f"{key}_status": "fail", f"{key}_error": repr(e)[:300]})
                print("  ERRO", e, flush=True)
