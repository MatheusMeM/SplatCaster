"""Gravação e leitura dos JSON de estado sob concorrência, assert puro. Servidor isolado, tudo em pasta temporária.
  python test_estado.py
"""
import http.client, io, json, os, shutil, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

if sys.argv[1:2] == ["grava"]:  # processo filho: faz o papel do runner e grava sem parar
    import splat_runner as R
    sc, fim, n = dict(name="dois", root=Path(sys.argv[2])), time.time() + 3, 0
    while time.time() < fim:
        n += 1
        R.save_state(sc, runner=n)
    sys.exit()

TMP = Path(tempfile.mkdtemp(prefix="test_estado_"))
(TMP / "c.json").write_text(json.dumps(dict(root=str(TMP / "data"), relatorio=str(TMP / "rel"))), encoding="utf8")
(TMP / "data").mkdir()
os.environ["SPLATCASTER_CONFIG"] = str(TMP / "c.json")
import dashboard as D  # noqa: E402
from PIL import Image  # noqa: E402
R = D.R
assert R.ROOT == TMP / "data"
falhas = []


def confere(nome, ok, info=""):
    print("ok   " if ok else "FALHA", nome, "" if ok else info)
    if not ok:
        falhas.append(nome)


# ---- envio da página: 4 fotos em paralelo pelo HTTP, com a página lendo o estado ao mesmo tempo
D.H.log_message = lambda *a: None
srv = D.ThreadingHTTPServer(("127.0.0.1", 0), D.H)
D.PORT = srv.server_port
threading.Thread(target=srv.serve_forever, daemon=True).start()


def http_(metodo, path, body=b""):
    c = http.client.HTTPConnection("127.0.0.1", D.PORT, timeout=60)
    c.request(metodo, path, body, {"X-Painel": "1"})
    r = c.getresponse()
    out = r.status, r.read()
    c.close()
    return out


b = io.BytesIO()
Image.effect_noise((400, 300), 60).convert("RGB").save(b, "JPEG")
foto, nome = b.getvalue(), json.loads(http_("POST", "/api/novo", json.dumps(dict(titulo="Moeda 2")))[1])["n"]
parar, leituras = threading.Event(), []


def pagina():
    while not parar.is_set():
        for u in ("/api/state", f"/api/fotos?g=projetos&n={nome}"):
            try:
                leituras.append(http_("GET", u)[0])
            except (OSError, http.client.HTTPException) as e:
                leituras.append(repr(e))


srv.handle_error = lambda *a: None
t = threading.Thread(target=pagina)
t.start()
with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(lambda i: http_("POST", f"/api/upload?g=projetos&n={nome}&arquivo=DST-{i}.jpg", foto), range(300)))
parar.set()
t.join()
ruins = [r for r in res if r[0] != 200]
n = len(list((R.PROJ / nome / "input").glob("*.jpg")))
cena = D.scene("projetos", nome)
confere("300 fotos em paralelo entram todas", not ruins and n == 300, f"{len(ruins)} recusadas, {n} no disco, {ruins[:1]}")
confere("a contagem bate com o disco", R.state(cena)["frames"] == n, R.state(cena))
confere("a página lê o estado durante o envio", set(leituras) == {200}, [x for x in leituras if x != 200][:3])

# foto inválida no meio do envio: recusada, sem sobrar arquivo nem contagem
with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(lambda i: http_("POST", f"/api/upload?g=projetos&n={nome}&arquivo=ruim{i}.jpg", foto if i % 2 else b"x" * 200000), range(40)))
n = len(list((R.PROJ / nome / "input").glob("*.jpg")))
confere("foto inválida não fica na contagem", n == 320 and R.state(cena)["frames"] == n, f"{n} no disco, {R.state(cena)}")
confere("só a foto inválida é recusada", sum(r[0] != 200 for r in res) == 20)
srv.shutdown()

# ---- duas threads gravando chaves diferentes: nenhuma some
sc = dict(name="chaves", root=TMP)
with ThreadPoolExecutor(8) as ex:
    erros = [f.exception() for f in [ex.submit(R.save_state, sc, **{f"k{i}": i}) for i in range(200)]]
try:
    perdidas = 200 - len(R.state(sc))
except ValueError as e:
    perdidas = e
confere("gravações simultâneas não perdem chave", not any(erros) and perdidas == 0, f"perdidas {perdidas}, {[e for e in erros if e][:1]}")

# ---- outro processo grava enquanto este lê: nunca vazio, nunca {}
sc = dict(name="dois", root=TMP)
R.save_state(sc, fixo=1)
p, erros, n = subprocess.Popen([sys.executable, __file__, "grava", str(TMP)], stderr=subprocess.PIPE), [], 0
while p.poll() is None:
    n += 1
    try:
        if R.state(sc).get("fixo") != 1:
            erros.append("estado sem a chave fixa")
    except Exception as e:
        erros.append(repr(e))
confere(f"dois processos, {n} leituras", not erros and p.returncode == 0, f"{len(erros)} erros {erros[:2]} {p.stderr.read()[-300:]}")
confere("nenhum temporário sobra", not list(TMP.rglob("*.tmp")), list(TMP.rglob("*.tmp"))[:3])

# ---- leitor segurando o arquivo: a gravação espera; se não solta, erro e o estado antigo fica inteiro
f = R.sdir(sc) / "state.json"
h = open(f, encoding="utf8")
threading.Timer(.3, h.close).start()
try:
    R.save_state(sc, depois=1)
    ok = R.state(sc)["depois"] == 1
except OSError as e:
    ok = False
confere("gravação espera o leitor soltar", ok)
if os.name == "nt":
    antes = f.read_text(encoding="utf8")
    with open(f, encoding="utf8"):
        try:
            R.save_state(sc, preso=1)
            ok = False
        except PermissionError:
            ok = True
    confere("arquivo preso: erro claro, estado intacto, sem temporário", ok and f.read_text(encoding="utf8") == antes and not list(TMP.rglob("*.tmp")))
    # fila presa por outro programa: erro legível pela API, e a fila de antes continua lá
    D.fila_gravar([dict(id="a", g="projetos", n=nome, etapa="colmap", status="na_fila", criado=1)])
    real = R._insiste

    def preso(fn, s=2):
        raise PermissionError(13, "preso", str(D.FILA))
    R._insiste = preso
    srv = D.ThreadingHTTPServer(("127.0.0.1", 0), D.H)
    D.PORT = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    s, corpo = http_("POST", f"/api/upload?g=projetos&n={nome}&arquivo=z.jpg", foto)
    R._insiste = real
    srv.shutdown()
    confere("arquivo preso responde 503 com o motivo", s == 503 and "em uso" in json.loads(corpo)["error"], (s, corpo))
    confere("a fila não é trocada por uma vazia", [j["id"] for j in D.fila_ler()] == ["a"])
confere("cena sem estado lê vazio", R.state(dict(name="nada", root=TMP)) == {})

shutil.rmtree(TMP, ignore_errors=True)
print("test_estado:", "ok" if not falhas else f"{len(falhas)} falhas")
sys.exit(bool(falhas))
