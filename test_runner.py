"""O runner como a fila o abre, e o vigia do treino. Assert puro, sem GPU, tudo em pasta temporária.
  python test_runner.py
"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="test_runner_"))
(TMP / "c.json").write_text(json.dumps(dict(root=str(TMP / "data"), relatorio=str(TMP / "rel"))), encoding="utf8")
os.environ["SPLATCASTER_CONFIG"] = str(TMP / "c.json")
sys.path.insert(0, str(HERE))
import dashboard as D  # noqa: E402
R = D.R
sc = dict(name="c", root=TMP)
R.GROUPS["tst"] = dict(scenes=[sc], root=TMP)

# iniciar() de verdade: -P não pode esconder os módulos vizinhos (18/12: todo job morria no import)
visto = {}
D.R.SO.solto = lambda cmd, **kw: visto.update(cmd=cmd) or type("P", (), dict(pid=1))
j = dict(g="tst", n="c", etapa="lichtfeld")
D.iniciar(j)
i = visto["cmd"].index("lichtfeld")
r = subprocess.run(visto["cmd"][:i] + ["nada", "--grupo", "projetos"], capture_output=True, text=True, encoding="utf8", errors="replace", cwd=TMP)
assert r.returncode == 0, r.stderr

# runner que morre antes de gravar: o erro é o do fila.log, não o estado da rodada anterior
R.save_state(sc, sfm_status="ok", train_status="ok", psnr=30.0)
os.utime(TMP / "c" / "state.json", (j["inicio"] - 60,) * 2)
with open(TMP / "c" / "fila.log", "a", encoding="utf8") as f:
    f.write("Traceback\nModuleNotFoundError: x\n")
D.concluir(j)
assert j["status"] == "falhou" and "ModuleNotFoundError: x" in j["erro"] and j["psnr"] is None, j
R.save_state(sc, train_status="ok")
D.concluir(j)
assert j["status"] == "ok" and j["psnr"] == 30.0, j

# receita padrão: sem preset marcado vale o baseline, como a tela mostra (18/12: editar o baseline não mudava o treino)
base, outro = dict(nome="baseline", lfs=dict(iters=1234, flags=["--sh-degree", "2"])), dict(nome="x", lfs=dict(iters=99))
R.PRESETS.parent.mkdir(parents=True, exist_ok=True)
D.salvar_presets([outro, base])
cmds, vigia = [], R.run_vigiado
R.LFS, R.run_vigiado = Path(sys.executable), lambda cmd, *a, **k: cmds.append(list(map(str, cmd))) or 1
R.save_state(sc, sfm_status="ok", train_status=None)
(TMP / "c" / "train.log").touch()
R.train(sc)
assert cmds[0][cmds[0].index("-i") + 1] == "1234" and cmds[0][-2:] == ["--sh-degree", "2"], cmds
D.salvar_presets([outro | dict(padrao=True), base])
assert R.padrao()["nome"] == "x"
# ajustes da tela Settings no comando de verdade; o que a receita diz vale por cima
def treina(lfs, **aj):
    D.ajustes_gravar(dict.fromkeys(R.AJUSTES) | aj)
    R.save_state(sc, sfm_status="ok", train_status=None)
    R.train(sc, pr=lfs)
    return cmds[-1]
fabrica = dict(R.AJUSTES)
c = treina({})
assert c[c.index("--max-width") + 1] == "1600" and "--no-cpu-cache" not in c, c
c = treina({}, max_px=2400, cache_ram=False)
assert c[c.index("--max-width") + 1] == "2400" and c.count("--no-cpu-cache") == 1, c
c = treina(dict(flags=["--max-width", "900", "--no-cpu-cache"]), max_px=2400, cache_ram=False)
assert c.count("--max-width") == 1 and c[c.index("--max-width") + 1] == "900" and c.count("--no-cpu-cache") == 1, c
R.gpu_lock().mkdir()  # outro treino tem a GPU
n = len(cmds)
treina({})
assert len(cmds) == n and R.gpu_lock().exists()
treina({}, gpu_um=False)
assert len(cmds) == n + 1 and R.gpu_lock().exists()  # treina junto e não solta a trava do outro
R.gpu_lock().rmdir()
R.run_vigiado = vigia

def colmap(pr, **aj):
    D.ajustes_gravar(dict.fromkeys(R.AJUSTES) | aj)
    vistos = []
    R.run = lambda cmd, *a, **k: vistos.append(" ".join(map(str, cmd[1:]))) or 0
    R.save_state(sc, sfm_status=None, frames=9)
    R.sfm(sc | dict(kind="video"), pr=pr)
    return vistos
roda = R.run
f, m, mp = colmap({})
assert "--FeatureExtraction.use_gpu 0" in f and "--FeatureMatching.use_gpu 0" in m and "num_threads" not in f + m + mp
f, m, mp = colmap({}, sift_gpu=True, threads=4)  # image_undistorter também aceita --num_threads (conferido no -h do COLMAP 4)
assert "--FeatureExtraction.use_gpu 1" in f and "--FeatureMatching.use_gpu 1" in m
assert "--FeatureExtraction.num_threads 4" in f and "--FeatureMatching.num_threads 4" in m and "--Mapper.num_threads 4" in mp
f, m, mp = colmap(dict(extractor={"FeatureExtraction.use_gpu": 0}), sift_gpu=True)
assert "--FeatureExtraction.use_gpu 0" in f and f.count("use_gpu") == 1
R.run = roda
D.ajustes_gravar(dict.fromkeys(R.AJUSTES))
assert R.ajustes() == fabrica
# atalhos Test e Final do painel de treino: gravam, recusam fora da faixa e voltam à fábrica
D.ajustes_gravar(dict(it_teste=3000)); assert R.ajustes()['it_teste'] == 3000 and R.ajustes()['it_final'] == 10000
assert not R.ajuste_ok('it_final', 50) and not R.ajuste_ok('it_teste', '5000')
D.ajustes_gravar(dict(it_teste=None)); assert R.ajustes() == fabrica


# vigia: processo mudo é encerrado; processo que escreve devagar termina; o limite total continua
log = TMP / "t.log"
t = time.time()
try:
    R.run_vigiado([sys.executable, "-c", "import time; time.sleep(60)"], log, [log], 600, sem_log=2, passo=.2)
    raise AssertionError("devia travar")
except RuntimeError as e:
    assert "travou" in str(e) and time.time() - t < 20, e
fala = "import time\nfor i in range(8): print(i, flush=True); time.sleep(.5)\nraise SystemExit(3)"
assert R.run_vigiado([sys.executable, "-c", fala], log, [log, TMP / "nao_existe"], 600, sem_log=2, passo=.2) == 3
try:
    R.run_vigiado([sys.executable, "-c", fala], log, [log], 1, sem_log=60, passo=.2)
    raise AssertionError("devia passar do limite")
except RuntimeError as e:
    assert "limite" in str(e), e
print("runner ok")
