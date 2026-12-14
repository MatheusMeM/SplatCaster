"""Uso: C:\\Python313\\python.exe roda_aliked.py <cena>
teste() do runner, com uma diferença: treina só se registrou > 70 % (o runner treina a partir de 60 %)."""
import sys, time
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import splat_runner as R

NOME = "aliked_lightglue"
scene = next(s for s in R.GROUPS["lote"]["scenes"] if s["name"] == sys.argv[1])
base = R.state(scene)
r = R.rodada(scene, NOME)
d = R.sdir(r)
if (d / "state.json").exists():
    raise SystemExit(f"rodada já existe: {d}")
R.save_state(r, preset=NOME, frames=base.get("frames"), inicio=time.strftime("%Y-%m-%d %H:%M"))
R.sfm(r, pr=R.preset(NOME)["colmap"])
st = R.state(r)
frac = (st.get("registered") or 0) / (st.get("frames") or 1)
print(f"sfm {st.get('sfm_status')} registradas {st.get('registered')}/{st.get('frames')} ({frac:.0%}) modelos {st.get('models')}", flush=True)
if st.get("sfm_status") == "ok" and frac > 0.7:
    R.espera_gpu(d)
    R.train(r, pr=None)  # 7000 iterações, --eval: igual ao baseline
    print("train", R.state(r).get("train_status"), R.state(r).get("psnr"), flush=True)
else:
    R.save_state(r, train_status="pulado", train_error="registradas <= 70 %: sem treino")
    print("treino pulado (<= 70 %)", flush=True)
