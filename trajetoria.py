"""Uso: C:\\Python313\\python.exe trajetoria.py <cena> [rodada=aliked_lightglue_30k_depth]
Caminho de câmera suave pelas poses registradas, com deslocamento lateral, renderizado pelo LichtFeld:
<rodada>\\trajetoria.json e <rodada>\\trajetoria.mp4 (1920x1080, 30 fps).

Formato do JSON = sequencer::Timeline::loadFromJson (src/sequencer/timeline.cpp, JSON_VERSION 4):
  {"version", "clip_duration", "keyframes": [{"time", "position"[3], "rotation"[w,x,y,z], "focal_length_mm", "easing"}]}
Pose no espaço do visualizador (coordinate_conventions.hpp, dataWorldToCameraFromVisualizerPose):
  com F = diag(1,-1,-1): R_vis = F · R_c2w(COLMAP) · F, pos_vis = F · centro(COLMAP).
focal_length_mm: vfov = 2·atan(24 / (2·f)) (sensor 35 mm, render_constants.hpp)."""
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import splat_runner as R

W, H, FPS = 1920, 1080, 30
F = np.diag([1.0, -1.0, -1.0])


def poses(sparse):
    with tempfile.TemporaryDirectory() as t:
        subprocess.run([R.COLMAP, "model_converter", "--input_path", str(sparse), "--output_path", t, "--output_type", "TXT"],
                       check=True, capture_output=True, creationflags=R.NW)
        cams = {}
        for ln in Path(t, "cameras.txt").read_text().splitlines():
            if ln and not ln.startswith("#"):
                p = ln.split()
                cams[p[0]] = (float(p[5]), int(p[3]))  # fy, altura (PINHOLE após o undistort: fx fy cx cy)
        lines = [ln for ln in Path(t, "images.txt").read_text().splitlines() if ln and not ln.startswith("#")]
    out = []
    for ln in lines[::2]:  # linha de pose; a seguinte é a de pontos 2D
        p = ln.split()
        qw, qx, qy, qz, tx, ty, tz = map(float, p[1:8])
        w2c = Rotation.from_quat([qx, qy, qz, qw]).as_matrix()
        c2w = w2c.T
        out.append(dict(name=p[9], c2w=c2w, c=-c2w @ np.array([tx, ty, tz]), f=cams[p[8]]))
    return out


def ordem(ps):
    """Cadeia do vizinho mais próximo, começando pela primeira foto por nome.
    Descarta câmera a mais de 5x a distância mediana ao centro: o mapper registra algumas a milhares de unidades."""
    C = np.array([p["c"] for p in ps])
    dd = np.linalg.norm(C - np.median(C, 0), axis=1)
    ps = sorted([p for p, x in zip(ps, dd) if x <= 5 * np.median(dd)], key=lambda p: p["name"])
    rest, chain = ps[1:], [ps[0]]
    while rest:
        c = chain[-1]["c"]
        k = min(range(len(rest)), key=lambda i: np.linalg.norm(rest[i]["c"] - c))
        chain.append(rest.pop(k))
    return chain


def caminho(ps, dur):
    n = len(ps)
    C = np.array([p["c"] for p in ps])
    Q = Rotation.from_matrix(np.array([p["c2w"] for p in ps]))
    nn = np.median([np.linalg.norm(C[i + 1] - C[i]) for i in range(n - 1)])
    amp = max(nn, 0.03 * np.linalg.norm(C.max(0) - C.min(0)))  # deslocamento lateral: fora das posições das fotos
    fy, h = ps[0]["f"]
    fmm = float(np.clip(24.0 * fy / h, 10, 200))
    k = int(round(dur * 2)) + 1  # 2 keyframes por segundo; o Catmull-Rom do LichtFeld suaviza entre eles
    win = max(2, n // k)
    kfs = []
    for j in range(k):
        s = j / (k - 1)
        i = s * (n - 1)
        lo, hi = max(0, int(i) - win), min(n, int(i) + win + 1)
        c = C[lo:hi].mean(0)
        rot = Q[lo:hi].mean().as_matrix()
        c = c + amp * np.sin(2 * np.pi * 2 * s) * rot[:, 0]  # eixo direito da câmera (dados COLMAP)
        rv = F @ rot @ F
        x, y, z, w = Rotation.from_matrix(rv).as_quat()
        kfs.append(dict(time=round(s * dur, 4), position=(F @ c).tolist(), rotation=[w, x, y, z],
                        focal_length_mm=fmm, easing=0))
    return dict(version=4, clip_duration=dur, keyframes=kfs), amp, fmm


if __name__ == "__main__":
    nome = sys.argv[2] if len(sys.argv) > 2 else "aliked_lightglue_30k_depth"
    scene = next(s for s in R.GROUPS["lote"]["scenes"] if s["name"] == sys.argv[1])
    d = R.sdir(R.rodada(scene, nome))
    ps = ordem(poses(d / "dataset" / "sparse" / "0"))
    dur = float(np.clip(len(ps) / 5, 10, 20))
    tl, amp, fmm = caminho(ps, dur)
    js = d / "trajetoria.json"
    js.write_text(json.dumps(tl, indent=1), encoding="utf8")
    ply = R.state(R.rodada(scene, nome)).get("ply")
    log = d / "trajetoria.log"
    rc = R.run([R.LFS, "--render-camera-path", js, "--render-load", ply, "--render-output", d / "trajetoria.mp4",
                "--render-width", W, "--render-height", H, "--render-fps", FPS], log, timeout=3600)
    print(f"render rc {rc}: {len(ps)} poses, {len(tl['keyframes'])} keyframes, {dur:.1f} s, lateral {amp:.3f}, focal {fmm:.1f} mm", flush=True)
