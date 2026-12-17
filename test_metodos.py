"""Testes dos plugins de método e dos pipelines, assert puro. Tudo em pasta temporária; só instala o plugin de exemplo (numpy).
  python test_metodos.py
"""
import hashlib, json, platform, shutil, sys, tempfile, zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import dashboard as D  # noqa: E402
import mcp_server  # noqa: E402
M, R = D.M, D.R

TMP = Path(tempfile.mkdtemp(prefix="test_metodos_"))
D.FILA = TMP / "fila.json"
D.CACHE_ONNX = TMP / "onnx"
R.ROOT = TMP
R.PRESETS = TMP / "presets.json"
R.LFS = TMP / "LichtFeld-Studio.exe"
R.LFS.write_bytes(b"")
M.motores.exige = lambda: None  # a máquina do teste pode não ter COLMAP; o bloqueio tem teste em test_fila e test_motores
LEGADO = json.loads((Path(__file__).parent / "presets.example.json").read_text(encoding="utf8")) + [
    dict(nome="estranho", lfs={"iters": 1234, "flags": ["--xyz"]})]
R.PRESETS.write_text(json.dumps(LEGADO), encoding="utf8")
R.presets = lambda: json.loads(R.PRESETS.read_text(encoding="utf8"))
P = M.plugins()
SC = dict(name="cena_m", kind="photos", verdict="teste", root=TMP)
SC2 = dict(name="cena_n", kind="photos", verdict="teste", root=TMP)
R.GROUPS["tstm"] = dict(scenes=[SC, SC2], root=TMP)
for s in (SC, SC2):
    (TMP / s["name"] / "dataset").mkdir(parents=True)
    R.save_state(s, frames=20, sfm_status="ok", registered=20)


def erro(fn, *a, tem=""):
    try:
        fn(*a)
    except (ValueError, KeyError, RuntimeError) as e:
        assert tem in str(e), f"{tem!r} não está em {e!r}"
        return str(e)
    raise AssertionError(f"{fn.__name__}{a} devia falhar")


def ply(path, opac):
    """PLY 3DGS mínimo: x, y, z, opacity (logit)."""
    v = np.zeros(len(opac), dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("opacity", "<f4")])
    v["opacity"] = opac
    cab = f"ply\nformat binary_little_endian 1.0\nelement vertex {len(opac)}\n" + "".join(f"property float {k}\n" for k in v.dtype.names) + "end_header\n"
    Path(path).write_bytes(cab.encode() + v.tobytes())


def n_vertices(path):
    return next(int(l.split()[2]) for l in Path(path).read_bytes().split(b"end_header")[0].split(b"\n") if l.startswith(b"element vertex"))


try:
    # manifesto
    base = dict(id="x", etapa="treino", entrada="poses", saida="splat", licenca="MIT", passos=[["a"]])
    assert M.valida_manifesto(dict(base))
    erro(M.valida_manifesto, dict(base, id="X Y"), tem="id inválido")
    erro(M.valida_manifesto, dict(base, etapa="pós"), tem="etapa")
    erro(M.valida_manifesto, dict(base, saida="malha"), tem="entrada e saida")
    erro(M.valida_manifesto, dict(base, licenca=""), tem="licença")
    erro(M.valida_manifesto, dict(base, nativo="colmap"), tem="exatamente um")
    erro(M.valida_manifesto, dict(base, params=[dict(id="k", tipo="cor")]), tem="tipo")
    erro(M.valida_manifesto, dict(base, params=[dict(id="k", tipo="int", padrao=5, max=3)]), tem="fora de")
    erro(M.valida_manifesto, dict(base, params=[dict(id="k", tipo="int", padrao=1)], presets=dict(p=dict(j=1))), tem="desconhecido")
    assert set(P) >= {"colmap", "lichtfeld", "any4d", "dgs4d", "ply_limpa", "vggt"}
    assert all(m["licenca"] for m in P.values()) and P["vggt"]["comercial"] is False

    # parâmetros
    lf = P["lichtfeld"]
    assert M.params(lf, {})["iters"] == 7000
    erro(M.params, lf, {"iters": 10}, tem="fora de")
    erro(M.params, lf, {"iters": 7000.0}, tem="esperado int")
    erro(M.params, lf, {"iters": True}, tem="esperado int")
    erro(M.params, lf, {"estrategia": "rapido"}, tem="opções")
    erro(M.params, lf, {"flags": ["ok", 3]}, tem="lista de textos")
    erro(M.params, lf, {"nada": 1}, tem="desconhecido")
    erro(M.params, P["colmap"], {"pasta": "{saida}"}, tem="sem chaves")
    erro(M.params, P["colmap"], {"mapper": {"a": [1]}}, tem="valores simples")
    assert M.resolve(dict(plugin="lichtfeld", preset="30k_depth", params={"iters": 9000}))[1]["iters"] == 9000
    erro(M.resolve, dict(plugin="lichtfeld", preset="nao"), tem="não existe")
    erro(M.resolve, dict(plugin="nada"), tem="não existe")

    # cadeia: entrada de um passo = saída do anterior
    assert M.valida_pipeline([dict(plugin="colmap"), dict(plugin="lichtfeld"), dict(plugin="ply_limpa")])
    assert M.valida_pipeline([dict(plugin="lichtfeld", preset="7k")])  # começa nas poses da cena
    erro(M.valida_pipeline, [dict(plugin="lichtfeld"), dict(plugin="colmap")], tem="recebe fotos")
    erro(M.valida_pipeline, [dict(plugin="colmap")], tem="termina em poses")
    erro(M.valida_pipeline, [dict(plugin="ply_limpa")], tem="recebe splat")
    erro(M.valida_pipeline, [], tem="vazio")

    # presets antigos viram cadeia, casando com o preset do plugin; os flags compilados são os mesmos
    C = {p["nome"]: M.cadeia(p, P) for p in LEGADO}
    assert C["baseline"] == [dict(plugin="colmap", preset="sift"), dict(plugin="lichtfeld", preset="7k")], C["baseline"]
    assert C["mapper_relax"][0] == dict(plugin="colmap", preset="mapper_relax") and C["aliked_lightglue"][0]["preset"] == "aliked_lightglue"
    assert [C[n] for n in ("lfs_30k_depth", "lfs_mcmc_cap", "receita_e15_7k", "receita_e15_30k")] == \
        [[dict(plugin="lichtfeld", preset=x)] for x in ("30k_depth", "mcmc_cap", "e15_7k", "e15_30k")]
    assert C["any4d"] == [dict(plugin="any4d")] and C["4dgs"] == [dict(plugin="dgs4d")]
    assert C["estranho"] == [dict(plugin="lichtfeld", params=dict(iters=1234, flags=["--xyz"]))]
    for p in LEGADO:
        if p.get("lfs"):
            assert M.compila_lfs(M.resolve(C[p["nome"]][-1], P)[1]) == p["lfs"], p["nome"]
    assert M.colmap_de(dict(etapas=[dict(plugin="colmap", preset="mapper_relax"), dict(plugin="lichtfeld")]))["reusa_db"] is True
    assert M.colmap_de(dict(etapas=[dict(plugin="lichtfeld")])) is None
    assert M.usa_colmap_da_cena(dict(etapas=[dict(plugin="lichtfeld")])) and not M.usa_colmap_da_cena(dict(etapas=[dict(plugin="colmap"), dict(plugin="lichtfeld")]))

    # comando sem shell
    assert M.argv(["{python}", "{f}", "x={a}", "{b}", "{z}"], dict(python="py", f=["-a", "-b"], a=True, b=0.5)) == ["py", "-a", "-b", "x=1", "0.5", "{z}"]

    # catálogo público: sem comandos
    pub = {m["id"]: m for m in M.publico(P)}
    assert not any(k in pub["ply_limpa"] for k in ("passos", "instalar", "dir")) and pub["ply_limpa"]["status"] == "disponivel"

    # instalação real do plugin de exemplo (só confere o numpy)
    erro(M.instalar, "ply_limpa", tem="confirme")
    erro(M.instalar, "any4d", True, tem="não se instala")
    r = M.instalar("ply_limpa", True)
    r["thread"].join(60)
    assert M.plugin("ply_limpa")["instalado"], (M._instalando, (M.pasta("ply_limpa") / "install.log").read_text(errors="replace"))
    assert "numpy" in (M.pasta("ply_limpa") / "install.log").read_text(errors="replace")
    assert M.instalar("ply_limpa", True)["status"] == "instalado"

    # limpa.py sozinho
    ply(TMP / "a.ply", [-5, 0, 5, -1])  # sigmoide: .007, .5, .99, .27
    assert __import__("runpy").run_path(str(M.CATALOGO / "ply_limpa" / "limpa.py"))["limpa"](TMP / "a.ply", TMP / "b.ply", .2) == (4, 3)
    assert n_vertices(TMP / "b.ply") == 3

    # Brush: o instalador confere o sha256 e só deixa executável e licença; sem LichtFeld, o treino padrão roda nele
    sys.path.insert(0, str(Path(M.CATALOGO) / "brush"))
    import instala
    with zipfile.ZipFile(TMP / "b.zip", "w") as z:
        z.writestr("pac/brush_app" + R.SO.EXE, "exe")
        z.writestr("pac/LICENSE", "lic")
        z.writestr("pac/lixo.txt", "x")
    sha, maq = hashlib.sha256((TMP / "b.zip").read_bytes()).hexdigest(), (platform.system(), platform.machine())
    try:
        instala.instala(M.pasta("brush"), TMP.as_uri() + "/", {maq: ("b.zip", "0" * 64)})
        raise AssertionError("aceitou sha256 errado")
    except SystemExit as e:
        assert "sha256" in str(e) and not R.brush().exists()
    assert "treino" not in D.build_json()["faltam"] and "lichtfeld" not in M.faltando(dict(etapas=[dict(plugin="lichtfeld")]))
    R.LFS.unlink()
    assert "treino" in D.build_json()["faltam"] and M.faltando(dict(etapas=[dict(plugin="lichtfeld")])) == ["lichtfeld"]
    instala.instala(M.pasta("brush"), TMP.as_uri() + "/", {maq: ("b.zip", sha)})
    assert sorted(p.name for p in M.pasta("brush").iterdir()) == ["LICENSE", "brush_app" + R.SO.EXE]
    assert "treino" not in D.build_json()["faltam"] and M.faltando(dict(etapas=[dict(plugin="lichtfeld")])) == []
    visto, run0 = [], R.run

    def brush_falso(cmd, log, **k):
        visto.append(list(map(str, cmd)))
        out = Path(cmd[cmd.index("--export-path") + 1])
        out.mkdir(parents=True, exist_ok=True)
        ply(out / cmd[cmd.index("--export-name") + 1], [0, 1])
        Path(log).write_text("[INFO] Refine iter 600, 10 splats.\n[INFO] Eval iter 700: PSNR 24.5, ssim 0.81\n", encoding="utf8")
        return 0
    R.run = brush_falso
    sb = dict(SC2, name="cena_b")
    (TMP / "cena_b" / "dataset").mkdir(parents=True)
    R.save_state(sb, sfm_status="ok")
    R.train(sb, pr=dict(iters=700, flags=["--use-depth-loss"]))
    R.run = run0
    st = R.state(sb)
    assert st["train_status"] == "ok" and st["psnr"] == 24.5 and st["ply"].endswith("splat.ply"), st
    assert visto[0][0] == str(R.brush()) and "700" in visto[0] and "--use-depth-loss" not in visto[0]
    R.LFS.write_bytes(b"")

    # pipeline rodando: LichtFeld falso escreve um PLY, a limpeza de verdade roda depois
    def treino_falso(r, pr=None):
        d = R.sdir(r) / "lfs_out"
        d.mkdir(parents=True, exist_ok=True)
        ply(d / "splat.ply", [-5, -5, 0, 5])
        R.save_state(r, train_status="ok", ply=str(d / "splat.ply"), iters=pr["iters"])
    R.train = treino_falso
    pipe = dict(nome="limpo", etapas=[dict(plugin="lichtfeld", preset="7k"), dict(plugin="ply_limpa", preset="forte")])
    D.salvar_pipeline(pipe)
    assert R.preset("limpo")["etapas"] and len(R.presets()) == len(LEGADO) + 1  # os outros presets ficam
    R.teste(SC, "limpo")
    st = R.state(R.rodada(SC, "limpo"))
    assert st["train_status"] == "ok" and st["ply"].endswith("limpo.ply") and st["ply_bruto"].endswith("splat.ply"), st
    assert n_vertices(st["ply"]) == 2 and st["iters"] == 7000

    # gravação: cadeia inválida e pipeline como padrão são recusados
    erro(D.salvar_pipeline, dict(nome="ruim", etapas=[dict(plugin="ply_limpa")]), tem="recebe splat")
    erro(D.salvar_pipeline, dict(nome="Ruim!", etapas=pipe["etapas"]), tem="nome inválido")
    erro(D.salvar_pipeline, dict(nome="baseline", etapas=pipe["etapas"]), tem="formato antigo")
    erro(D.salvar_presets, R.presets() + [dict(nome="pp", padrao=True, etapas=pipe["etapas"])], tem="padrão")
    erro(D.salvar_presets, [dict(p, padrao=False) for p in R.presets()] + [dict(nome="pp", padrao=True, etapas=pipe["etapas"])], tem="padrão")

    # plugin faltando não entra na fila
    D.salvar_pipeline(dict(nome="vg", etapas=[dict(plugin="vggt"), dict(plugin="lichtfeld")]))
    assert "vggt" in erro(D.enfileirar, "tstm", "cena_n", "teste", "vg", tem="falta")
    assert D.iters_de("limpo") == 7000 and D.iters_de("vg") == 7000

    # fila com várias cenas: um job por cena; erro de uma não para a outra
    shutil.rmtree(R.sdir(R.rodada(SC, "limpo")))
    D.salvar_pipeline(dict(nome="limpo2", etapas=pipe["etapas"]))
    out = D.pipeline_fila(dict(nome="limpo2", cenas=[["tstm", "cena_m"], ["tstm", "cena_n"], ["tstm", "nao_ha"]]))
    assert [c["ok"] for c in out["cenas"]] == [True, True, False], out
    assert sorted(j["n"] for j in D.fila_ler() if j.get("preset") == "limpo2") == ["cena_m", "cena_n"]
    erro(D.pipeline_fila, dict(nome="nao_existe", cenas=[]), tem="preset")

    # MCP: lista plugins, grava pipeline; nada de instalar
    nomes = [f[0] for f in mcp_server.FERRAMENTAS]
    assert "list_plugins" in nomes and "save_pipeline" in nomes and not any("install" in n for n in nomes)
    assert any(m["id"] == "ply_limpa" for m in mcp_server.POR_NOME["list_plugins"][4](D, {}))
    mcp_server.POR_NOME["save_pipeline"][4](D, dict(nome="via_ia", etapas=[dict(plugin="lichtfeld", preset="30k_depth")]))
    assert R.preset("via_ia")["etapas"][0]["preset"] == "30k_depth"
    print("test_metodos ok")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
