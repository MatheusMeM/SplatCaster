"""Cancelar a instalação de um plugin: mata o passo e os filhos dele e apaga a pasta, sem nada pela metade.
  python test_cancelar.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import metodos as M  # noqa: E402

R = M.R
R.ROOT = Path(tempfile.mkdtemp(prefix="test_cancelar_"))
NETO = R.ROOT / "neto.pid"
# o passo abre um filho (como o micromamba abre downloads), grava um arquivo pela metade e fica baixando para sempre
filho = "import time; time.sleep(600)"
passo = ["{python}", "-c", "import pathlib,subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c',sys.argv[2]]); "
         "pathlib.Path(sys.argv[1]).write_text(str(p.pid)); open('meio.part','wb').write(b'x'*1000); time.sleep(600)", str(NETO), filho]
m = dict(id="falso", dir=str(R.ROOT), instalar=[passo, ["{python}", "-c", "open('segundo','w')"]], instalado=False)
M.plugin = lambda pid: m

assert M.cancelar("falso")["status"] == "parado", "sem instalação, cancelar não faz nada"
M.instalar("falso", True)
t = time.time()
while not (M.pasta("falso") / "meio.part").exists():
    assert time.time() - t < 20, "o passo não começou"
    time.sleep(.1)
neto = int(NETO.read_text())
r = M.cancelar("falso")
assert r == dict(ok=True, status="cancelado"), r
assert not M.pasta("falso").exists(), "sobrou a pasta"
assert "falso" not in M._instalando and not M._proc
time.sleep(1)
assert not R.SO.vivo(neto), "o filho do passo continua rodando"
assert not (R.ROOT / "plugins" / "falso" / "segundo").exists(), "o passo seguinte rodou depois do cancelar"
assert M.cancelar("falso")["status"] == "parado"
print("test_cancelar ok")
