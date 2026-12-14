"""Resumo dos treinos: cena, registradas, status, PSNR, tempo, MB do PLY."""
import json
from splat_runner import ROOT

for p in sorted(ROOT.glob("**/state.json")):
    s = json.loads(p.read_text(encoding="utf8"))
    if s.get("sfm_status") != "ok":
        continue
    print(f"{p.parent.name:22} {s.get('registered', '-'):>4}/{s.get('frames', '-'):<4} {s.get('train_status', 'pendente'):8} "
          f"psnr={s.get('psnr') or '-':<8} {s.get('train_s') or '-':>5}s {s.get('ply_mb') or '-':>6}MB {s.get('train_error') or ''}")
