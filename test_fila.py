"""Testes da fila do painel, assert puro. Não toca a fila nem cenas reais: tudo em pasta temporária.
  python test_fila.py
"""
import json, shutil, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import dashboard as D  # noqa: E402
R = D.R

TMP = Path(tempfile.mkdtemp(prefix="test_fila_"))
D.FILA = TMP / "fila.json"
D.CACHE_ONNX = TMP / "onnx"  # cache vazio: todo modelo ONNX "falta"
R.ROOT = TMP  # espera_gpu e caminhos do runner
PRESETS = [
    dict(nome="baseline", colmap={}, lfs={"iters": 7000, "flags": []}),
    dict(nome="p_relax", colmap={"reusa_db": True, "mapper": {"Mapper.min_num_matches": 10}}),
    dict(nome="p_ruim", colmap={"reusa_db": True, "extractor": {"FeatureExtraction.type": "ALIKED_N16ROT"}}),
    dict(nome="p_loma", colmap={"extractor": {"FeatureExtraction.type": "LOMA"}, "matcher_flags": {"FeatureMatching.type": "LOMA_B"}}),
    dict(nome="p_lfs", lfs={"iters": 30000, "flags": ["--enable-mip"]}),
]
R.presets = lambda: [dict(p) for p in PRESETS]

SC = dict(name="cena_t", kind="photos", verdict="teste", root=TMP)
SC2 = dict(name="cena_u", kind="photos", verdict="teste", root=TMP)
R.GROUPS["tst"] = dict(scenes=[SC, SC2], root=TMP)
d = TMP / "cena_t"
(d / "distorted").mkdir(parents=True)
(d / "distorted" / "db.db").write_bytes(b"x")
(d / "dataset").mkdir()
R.save_state(SC, frames=21, sfm_status="ok", registered=21, points=1000, reproj=.8, train_status="ok", psnr=20.0)
R.save_state(SC2, frames=30, sfm_status="ok", registered=30)

PROCS, PID = [], [1000]


def fake_iniciar(j):  # o runner "nasce": PID novo com a linha de comando do splat_runner
    PID[0] += 1
    PROCS.append(dict(pid=PID[0], ppid=0, nome="python.exe", cmd=f"python.exe splat_runner.py {j['etapa']} --grupo {j['g']} {j['n']}"))
    j.update(status="rodando", pid=PID[0], inicio=time.time(), espera=None)


def morre(j):  # o processo do job termina
    R.save_state(D.rodada_de(j))  # o runner de verdade sempre grava o estado antes de sair
    PROCS[:] = [p for p in PROCS if p["pid"] != j["pid"]]


D.iniciar = fake_iniciar
D.processos = lambda: list(PROCS)
job = lambda etapa, preset=None: next(j for j in D.fila_ler() if j["etapa"] == etapa and j.get("preset") == preset)  # noqa: E731


def erro(fn, *a, tipo=RuntimeError):
    try:
        fn(*a)
    except tipo as e:
        return str(e)
    raise AssertionError(f"{fn.__name__}{a} devia falhar com {tipo.__name__}")


try:
    # sem motores: nada entra na fila, o erro diz o que falta, e o que já esperava não começa
    D.motores.faltando = lambda: ["colmap", "treino"]
    for a in (("colmap",), ("lichtfeld",), ("teste", "baseline")):
        m = erro(D.enfileirar, "tst", "cena_t", *a)
        assert "COLMAP" in m and "Brush" in m and "ffmpeg" not in m, m
    assert not D.fila_ler()
    D.fila_gravar([dict(id="s", g="tst", n="cena_t", etapa="colmap", status="na_fila", criado=0)])
    D.fila_passo()
    assert D.fila_ler()[0]["status"] == "na_fila" and "COLMAP" in D.fila_ler()[0]["espera"], D.fila_ler()
    D.fila_gravar([])
    D.motores.faltando = lambda: []

    # piso de registro
    assert R.piso(150) == 90 and R.piso(21) == 20 and R.piso(0) == 20
    assert not R.sfm_ok(dict(sfm_status="ok", registered=2, frames=150))
    assert R.sfm_ok(dict(sfm_status="ok", registered=147, frames=150))
    assert not R.sfm_ok(dict(sfm_status="ok", registered=14, frames=21))  # piso literal: 20 de 21
    assert not R.sfm_ok(dict(sfm_status="fail", registered=150, frames=150))
    assert R.flags({"Mapper.x": 1, "--A.b": "c"}) == ["--Mapper.x", 1, "--A.b", "c"]

    # enfileirar
    D.enfileirar("tst", "cena_t", "colmap")
    assert "já está na fila" in erro(D.enfileirar, "tst", "cena_t", "colmap")
    D.enfileirar("tst", "cena_t", "teste", "p_relax")
    assert "já está na fila" in erro(D.enfileirar, "tst", "cena_t", "teste", "p_relax")
    erro(D.enfileirar, "tst", "cena_t", "teste", "nao_existe", tipo=KeyError)
    assert "extrator" in erro(D.enfileirar, "tst", "cena_t", "teste", "p_ruim")
    erro(D.enfileirar, "tst", "cena_t", "outra", tipo=KeyError)

    # fila_passo: COLMAP da cena começa; o teste da mesma cena espera a cena liberar
    D.fila_passo()
    assert job("colmap")["status"] == "rodando"
    assert job("teste", "p_relax")["status"] == "na_fila" and "cena liberar" in job("teste", "p_relax")["espera"]
    # servidor "reiniciado": nada em memória, o job continua rodando enquanto o PID do runner existir
    D.fila_passo()
    assert job("colmap")["status"] == "rodando"
    morre(job("colmap"))
    D.fila_passo()  # conclui (state ok) e no mesmo passo o teste já começa
    assert job("colmap")["status"] == "ok"
    assert job("teste", "p_relax")["status"] == "rodando"

    # GPU: o teste chegou no treino -> LichtFeld da fila espera
    run = d / "runs" / "p_relax"
    run.mkdir(parents=True, exist_ok=True)
    R.save_state(R.rodada(SC, "p_relax"), frames=21, sfm_status="ok", registered=21)
    (run / "train.log").touch()
    assert "ocupada" in erro(D.enfileirar, "tst", "cena_t", "lichtfeld")  # a cena do teste fica presa até ele acabar
    D.enfileirar("tst", "cena_u", "lichtfeld")
    D.fila_passo()
    assert job("lichtfeld")["status"] == "na_fila" and "GPU" in job("lichtfeld")["espera"], job("lichtfeld")

    # controle com teste rodando e LichtFeld na fila não quebra; o teste aparece como "cena · preset"
    C = D.controle()
    it = next(i for i in C["faixas"]["teste"] if i["status"] == "rodando")
    assert it["titulo"] == "cena_t · p_relax" and it["preset"] == "p_relax", it
    assert C["faixas"]["lichtfeld"][0]["etapa"] == "lichtfeld"

    # teste termina: a rodada não deu treino ok -> falhou com o erro dela; o state.json da cena não muda
    antes = (d / "state.json").read_text(encoding="utf8")
    R.save_state(R.rodada(SC, "p_relax"), train_status="fail", train_error="exit 1")
    morre(job("teste", "p_relax"))
    D.fila_passo()
    assert job("teste", "p_relax")["status"] == "falhou" and job("teste", "p_relax")["erro"] == "exit 1"
    assert (d / "state.json").read_text(encoding="utf8") == antes
    assert "já existe" in erro(D.enfileirar, "tst", "cena_t", "teste", "p_relax")  # nunca sobrescreve

    # sem modelo ONNX no cache: o teste fica aguardando download
    D.enfileirar("tst", "cena_t", "teste", "p_loma")
    D.fila_passo()
    assert sorted(D.onnx_faltando("p_loma")) == ["loma_descriptor_dedode_g", "loma_detector", "loma_matcher_B"]
    assert job("teste", "p_loma")["status"] == "na_fila" and "aguardando download" in job("teste", "p_loma")["espera"]
    D.cancelar(job("teste", "p_loma")["id"])
    assert job("teste", "p_loma")["status"] == "cancelado"

    # comparação: cena atual + rodadas
    rs = D.runs_json("tst", "cena_t")["runs"]
    assert rs[0]["base"] and rs[0]["psnr"] == 20.0 and [r["preset"] for r in rs[1:]] == ["p_relax"]

    # estimativa: preset só de LichtFeld = só treino, escalado pelas iterações
    tip = (200, {"photos": .05, "video": 1.0, "pano": 15.0})
    assert D.estimativa(R.rodada(SC, "p_lfs"), "teste", tip) == 200 * 30000 / 7000

    # histórico curto: ativos ficam, encerrados só os 30 últimos
    jobs = [dict(id=str(i), g="tst", n="cena_t", etapa="colmap", status="ok", criado=i) for i in range(50)]
    jobs.append(dict(id="x", g="tst", n="cena_t", etapa="colmap", status="na_fila", criado=0.5))
    D.fila_gravar(jobs)
    j2 = D.fila_ler()
    assert len(j2) == 31 and any(j["id"] == "x" for j in j2) and not any(j["id"] == "0" for j in j2)

    # trava comum da GPU (.gpu_lock das threads de treino): LichtFeld da fila espera
    D.fila_gravar([dict(id="L", g="tst", n="cena_u", etapa="lichtfeld", status="na_fila", criado=time.time())])
    R.gpu_lock().mkdir()
    D.fila_passo()
    assert D.fila_ler()[0]["status"] == "na_fila", D.fila_ler()[0]
    R.gpu_lock().rmdir()
    assert R.gpu_lock() == TMP / ".gpu_lock"

    # ordem: o usuário reordena a fila; fila_passo e controle seguem a ordem nova
    t0 = time.time()
    D.fila_gravar([dict(id=i, g="tst", n="cena_u", etapa="colmap", status="na_fila", criado=t0 + k) for k, i in enumerate("ABC")])
    assert D.fila_ordem(["C"])["ids"] == ["C", "A", "B"]
    assert [j["id"] for j in D.fila_ler()] == ["C", "A", "B"]
    D.fila_ordem(["B", "A"])
    assert [j["id"] for j in D.fila_ler()] == ["B", "A", "C"]
    assert "fora da fila" in erro(D.fila_ordem, ["Z"])
    # pausa: nada novo começa; o que roda termina e é concluído; despausar volta a iniciar
    PROCS.clear()
    D.fila_pausar(True)
    D.fila_passo()
    assert all(j["status"] == "na_fila" and j["espera"] == "fila pausada" for j in D.fila_ler())
    D.fila_pausar(False)
    D.fila_passo()
    js = D.fila_ler()
    assert js[0]["id"] == "B" and js[0]["status"] == "rodando" and js[1]["status"] == "na_fila", js
    D.fila_pausar(True)
    morre(js[0]); D.fila_passo()
    js = D.fila_ler()
    assert next(j for j in js if j["id"] == "B")["status"] != "rodando" and all(j["status"] != "rodando" for j in js), js
    D.fila_pausar(False)
    assert not D.pausa_arq().exists()

    # encerrar pela tela: só o que a lista de processos mostra, e a árvore inteira
    agora, encerra, mortos = D.plano.agora, R.SO.encerra, []
    D.plano.agora, R.SO.encerra = (lambda: dict(procs=[dict(pid=4242, nome="LichtFeld-Studio.exe")], gpu=None)), mortos.append
    assert "não está mais" in erro(D.encerrar_proc, 4) and not mortos  # PID fora da lista (o Explorer, por exemplo) não morre
    assert D.encerrar_proc(4242) == dict(ok=True) and mortos == [4242]
    D.plano.agora, R.SO.encerra = agora, encerra

    # ajustes da tela Settings
    F = R.AJUSTES
    assert not R.ajustes_arq().exists() and R.ajustes() == F and F["gpu_um"] and not F["sift_gpu"]  # sem arquivo = fábrica
    for ruim in ({"threads": True}, {"threads": -1}, {"gpu_um": 1}, {"x": 1}, {"vw_fundo": "url(x)"}, {"vw_controle": "<b>"}, {"max_px": 99999}):
        assert "ajuste inválido" in erro(D.ajustes_gravar, ruim, tipo=ValueError)
    assert "objeto" in erro(D.ajustes_gravar, [], tipo=ValueError)
    R.ajustes_arq().write_text("{quebrado", encoding="utf8")
    assert R.ajustes() == F
    assert D.ajustes_gravar({"threads": 4, "vw_fov": 55})["mudados"] == {"threads": 4}  # igual à fábrica não fica no arquivo
    assert D.ajustes_gravar({"threads": None})["mudados"] == {}

    def passo(*js, **aj):  # fila nova com estes jobs (id, cena, etapa) e ajustes; True = roda, texto = por que espera
        PROCS.clear()
        D.ajustes_gravar(dict.fromkeys(F) | aj)
        D.fila_gravar([dict(id=i, g="tst", n=n, etapa=e, status="na_fila", criado=k) for k, (i, n, e) in enumerate(js)])
        D.fila_passo()
        return {j["id"]: j["status"] == "rodando" or j["espera"] for j in D.fila_ler() if j["status"] in ("rodando", "na_fila")}
    R.save_state(SC, sfm_status="ok", train_status=None)
    R.save_state(SC2, sfm_status="ok", train_status=None)
    ocup = "GPU ocupada por outro trabalho da fila"
    T, C = ("T", "cena_t", "lichtfeld"), ("C", "cena_u", "colmap")
    assert passo(T, C) == {"T": True, "C": True}  # SIFT na CPU: COLMAP e treino juntos, como sempre
    assert sorted(passo(T, C, sift_gpu=True).values(), key=str) == [ocup, True]  # SIFT na GPU: um dos dois espera
    assert passo(C, sift_gpu=True) == {"C": True}
    padrao, R.padrao = R.padrao, lambda: dict(colmap=dict(extractor={"FeatureExtraction.use_gpu": 1}))  # a receita liga a GPU por conta própria
    assert sorted(passo(T, C).values(), key=str) == [ocup, True]
    R.padrao = padrao
    D.ajustes_gravar({"sift_gpu": None})  # voltou para a CPU com o SIFT ainda na GPU: o treino espera esse COLMAP
    D.fila_gravar(D.fila_ler() + [dict(id="T", g="tst", n="cena_t", etapa="lichtfeld", status="na_fila", criado=9)])
    D.fila_passo()
    assert next(j for j in D.fila_ler() if j["id"] == "T")["espera"] == ocup
    # teste de receita que já chegou no treino: o treino da fila espera por ele com a regra ligada, e roda junto com ela desligada
    D.ajustes_gravar(dict.fromkeys(F))
    PROCS.clear()
    X = dict(id="X", g="tst", n="cena_u", etapa="teste", preset="p_lfs", status="rodando", pid=77, inicio=time.time(), criado=0)
    (D.R.sdir(D.rodada_de(X)) / "train.log").parent.mkdir(parents=True, exist_ok=True)
    (D.R.sdir(D.rodada_de(X)) / "train.log").touch()
    PROCS.append(dict(pid=77, ppid=0, nome="python.exe", cmd="python.exe splat_runner.py teste --grupo tst cena_u"))
    for regra, esperado in ((True, "a GPU está com o teste"), (False, None)):
        D.ajustes_gravar({"gpu_um": regra})
        D.fila_gravar([X, dict(id="T", g="tst", n="cena_t", etapa="lichtfeld", status="na_fila", criado=1)])
        D.fila_passo()
        t = next(j for j in D.fila_ler() if j["id"] == "T")
        assert (esperado in t["espera"]) if esperado else t["status"] == "rodando", t
    # o runner do teste também não espera o treino da fila com a regra desligada (com ela ligada ficaria aqui, de 10 em 10 s)
    R.espera_gpu(D.R.sdir(D.rodada_de(X)))
    (D.R.sdir(D.rodada_de(X)) / "train.log").unlink()
    R.gpu_lock().mkdir()  # trava de outro treino: vale com a regra ligada, não com ela desligada
    assert "travada" in passo(T)["T"]
    assert passo(T, gpu_um=False) == {"T": True}
    R.gpu_lock().rmdir()
    agora = D.plano.agora
    D.plano.agora = lambda: dict(gpu=dict(mem_mb=5000, mem_total_mb=8188))
    assert passo(T, vram_mb=6000) == {"T": True}  # de fábrica só avisa
    assert passo(T, vram_mb=6000, vram_espera=True) == {"T": "esperando VRAM livre"}
    assert passo(T, vram_mb=3000, vram_espera=True) == {"T": True}
    assert passo(C, vram_mb=6000, vram_espera=True) == {"C": True}  # COLMAP na CPU não usa VRAM
    D.plano.agora = agora
    D.ajustes_gravar(dict.fromkeys(F))
    assert R.ajustes() == F
    D.fila_gravar([])
    PROCS.clear()

    # aviso de VRAM: função pura, números inventados
    G = dict(mem_mb=5200, mem_total_mb=8188)
    apps = [dict(pid=1, nome="dwm", mb=1800), dict(pid=2, nome="blender", mb=1900), dict(pid=3, nome="chrome", mb=120), dict(pid=4, nome="python", mb=2000)]
    v = D.aviso_vram(G, apps, 6000, nossos={4})
    assert v["livre_mb"] == 2988 and [x["nome"] for x in v["apps"]] == ["blender"], v  # sem sistema, sem o nosso, sem o pequeno
    assert D.aviso_vram(dict(mem_mb=1900, mem_total_mb=8188), apps, 6000) is None
    assert D.aviso_vram(None, apps, 6000) is None
    D.vram_apps = lambda: apps
    D.fila_gravar([dict(id="V", g="tst", n="cena_u", etapa="lichtfeld", status="na_fila", criado=time.time())])
    assert D.aviso_vram_fila(G)["n"] == "cena_u"
    D.fila_gravar([dict(id="V", g="tst", n="cena_u", etapa="lichtfeld", status="rodando", pid=4, criado=time.time())])
    assert D.aviso_vram_fila(G) is None  # treino nosso rodando: a VRAM ocupada é dele
    D.fila_gravar([])

    # presets: nome vira pasta, só a-z0-9_
    # preset de script: sem o script no splatcaster.json não entra na fila; com ele, não espera o COLMAP da cena
    PRESETS += [dict(nome="p_a4d", script="a4d_t"), dict(nome="p_nada", script="nao_configurado")]
    R.CFG["scripts"] = {"a4d_t": {"passos": [[sys.executable, "-c", "1"]], "resultado": {"html": "x.html"}}}
    assert "nao_configurado" in erro(D.enfileirar_teste, "tst", "cena_u", "p_nada")
    assert not D.usa_colmap_da_cena(R.preset("p_a4d")) and D.usa_colmap_da_cena(R.preset("p_lfs"))
    D.enfileirar_teste("tst", "cena_u", "p_a4d")
    assert any(j.get("preset") == "p_a4d" for j in D.fila_ler())
    D.R.PRESETS = TMP / "presets.json"
    assert "nome inválido" in erro(D.salvar_presets, [dict(nome="..\\x")], tipo=ValueError)
    assert "padrão" in erro(D.salvar_presets, [dict(nome="a", padrao=True), dict(nome="b", padrao=True)], tipo=ValueError)
    assert "script" in erro(D.salvar_presets, [dict(nome="a", script="x", padrao=True)], tipo=ValueError)
    D.salvar_presets([dict(nome="a", padrao=True)])
    assert json.loads((TMP / "presets.json").read_text(encoding="utf8"))[0]["padrao"] is True

    # treino novo na página de um estudo do Drive: copia os arquivos, herda as poses e enfileira na cena ligada
    from PIL import Image
    D.ESTUDOS, R.PROJ = TMP / "estudos", TMP / "_projetos"
    R.GROUPS["projetos"] = dict(scenes=[], root=R.PROJ)
    est = D.ESTUDOS / "bule do chá"
    for sub in ("imagens", "sparse", "docs"):
        (est / sub).mkdir(parents=True)
    for i in range(3):
        Image.new("RGB", (64, 48), (i * 40, 90, 90)).save(est / "imagens" / f"f{i}.jpg")
    for n in ("images.bin", "points3D.bin", "cameras.bin"):
        (est / "sparse" / n).write_bytes((3).to_bytes(8, "little"))
    (est / "v1.ply").write_bytes(b"ply")
    (est / "docs" / "painel.json").write_text(json.dumps(dict(titulo="Bule", ply="v1.ply", sparse="sparse", imagens="imagens")), encoding="utf8")
    card = lambda: [c for c in D.scenes_json() if c.get("titulo") == "Bule"]  # noqa: E731
    assert len(card()) == 1 and card()[0]["treina"] and card()[0]["poses"]
    assert "preset" in erro(D.enfileirar, "estudos", "bule do chá", "teste", "nao_existe", tipo=Exception).lower() and not R.PROJ.exists()
    D.enfileirar("estudos", "bule do chá", "teste", "p_lfs")
    cena = R.GROUPS["projetos"]["scenes"][0]
    st = R.state(cena)
    assert cena["name"] == "bule_do_cha" and st["sfm_status"] == "ok" and st["registered"] == 3 and st["frames"] == 3, st
    assert len(list((R.PROJ / "bule_do_cha/dataset/images").iterdir())) == 3 and len(list((est / "imagens").iterdir())) == 3
    c, = card()  # um card só, o do estudo, com o job da cena ligada
    assert c["group"] == "estudos" and [j["preset"] for j in c["jobs"]] == ["p_lfs"] and c["cena"]["n"] == "bule_do_cha", c
    D.enfileirar("estudos", "bule do chá", "teste", "baseline")  # segundo preset com o primeiro na fila
    assert len(R.GROUPS["projetos"]["scenes"]) == 1 and len(card()[0]["jobs"]) == 2

    # repetir um preset: só com refaz, e o resultado antigo só sai quando o novo começa
    D.fila_gravar([])
    run = R.sdir(R.rodada(cena, "p_lfs"))
    run.mkdir(parents=True)
    (run / "state.json").write_text("{}", encoding="utf8")
    assert card()[0]["rodadas"] == {"p_lfs": ""}
    assert "já existe" in erro(D.enfileirar, "estudos", "bule do chá", "teste", "p_lfs")
    D.enfileirar("estudos", "bule do chá", "teste", "p_lfs", True)
    assert job("teste", "p_lfs")["refaz"] and (run / "state.json").exists()
    vazio = D.ESTUDOS / "vazio"
    vazio.mkdir()
    assert "não tem fotos" in erro(D.cena_do_estudo, "vazio")
    print("test_fila: ok")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
