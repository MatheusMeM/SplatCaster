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
