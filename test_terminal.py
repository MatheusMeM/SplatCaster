"""Terminal da página Agents com um programa falso no lugar do Claude Code: abrir, teclar, redesenhar, fechar.
  C:\\Python313\\python.exe test_terminal.py
"""
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent))
import terminal as T  # noqa: E402

T.PASTA = Path(tempfile.mkdtemp()) / "claude_code"
eco = [sys.executable, "-u", "-c", "print('pronto ção');\nwhile True: print('eco:' + input())"]
out, fim = [], threading.Event()


def ate(txt, s=10):
    t = time.time()
    while txt not in b"".join(out).decode("utf8"):
        assert time.time() - t < s, (txt, b"".join(out))
        time.sleep(.05)


fila = dict(faixas={}, pausada=True, historico=[dict(n="cena", etapa="colmap", status="falhou", erro="linha 1\nlinha 2")])
D = SimpleNamespace(scenes_json=lambda: [dict(group="g", name="cena_ção", kind="photos", frames=21, psnr=12.3)], controle=lambda: fila,
                    aviso_vram_fila=lambda g: None, plano=SimpleNamespace(agora=lambda: 1 / 0))
T.grava_contexto(D)
ctx = (T.PASTA / "splatcaster.md").read_text(encoding="utf8")
assert "g/cena_ção · kind: photos · frames: 21 · psnr: 12.3" in ctx and "not read: ZeroDivisionError" in ctx, ctx
(T.PASTA / "CLAUDE.md").write_text("@splatcaster.md\nminha nota", encoding="utf8")
T.grava_contexto(D)
assert "minha nota" in (T.PASTA / "CLAUDE.md").read_text(encoding="utf8"), "a nota da pessoa fica"

try:
    T.tecla("x")
    raise SystemExit("tecla sem sessão deveria falhar")
except RuntimeError:
    pass
assert T.abrir(8799, 90, 25, eco)["aberto"]
cfg = json.loads((T.PASTA / "splatcaster_mcp.json").read_text(encoding="utf8"))
assert cfg["mcpServers"]["splatcaster"]["url"] == "http://127.0.0.1:8799/mcp"
threading.Thread(target=lambda: (T.saida(out.append), fim.set()), daemon=True).start()
ate("pronto ção")
T.tecla("oi\r")
ate("eco:oi")
p = T._s["p"]
T.abrir(8799, 90, 25, eco)
assert T._s["p"] is p, "abrir de novo mantém a sessão"
T.tamanho(120, 40)


def cai(b):  # página que volta recebe a tela guardada; página fechada encerra o envio
    assert b"eco:oi" in b
    raise ConnectionResetError


try:
    T.saida(cai)
    raise SystemExit("a queda da página deveria sair de saida()")
except ConnectionResetError:
    pass
T.fechar()
assert fim.wait(10), "saida() termina com a sessão"
assert not T.estado()["aberto"]
print("ok")
