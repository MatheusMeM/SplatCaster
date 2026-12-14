"""Uso: C:\\Python313\\python.exe roda_30k_depth.py <cena> [flags extras do LichtFeld...]
Treina 30000 it + --use-depth-loss sobre uma cópia do dataset de runs\\aliked_lightglue (mesmas imagens = mesmo split de --eval).
Saída em <cena>\\runs\\aliked_lightglue_30k_depth. Não toca no run de 7000."""
import shutil, sys, time
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import splat_runner as R  # o import já põe CUDA 12.8 + cuDNN 9 no PATH

NOME, ORIGEM = "aliked_lightglue_30k_depth", "aliked_lightglue"
scene = next(s for s in R.GROUPS["lote"]["scenes"] if s["name"] == sys.argv[1])
src = R.sdir(R.rodada(scene, ORIGEM))
r = R.rodada(scene, NOME)
d = R.sdir(r)
if (d / "state.json").exists():
    raise SystemExit(f"rodada já existe: {d}")
d.mkdir(parents=True)
# cópia: o MoGe-2 grava os mapas de profundidade dentro do dataset; o de 7000 fica intacto
shutil.copytree(src / "dataset", d / "dataset")
st0 = R.state(R.rodada(scene, ORIGEM))
R.save_state(r, preset=NOME, origem=str(src), frames=st0.get("frames"), inicio=time.strftime("%Y-%m-%d %H:%M"),
             **{k: st0.get(k) for k in ("sfm_status", "models", "registered", "points", "reproj")})
R.train(r, pr={"iters": 30000, "flags": ["--use-depth-loss"] + sys.argv[2:]})
st = R.state(r)
print("train", st.get("train_status"), st.get("psnr"), st.get("train_s"), st.get("train_error"), flush=True)
