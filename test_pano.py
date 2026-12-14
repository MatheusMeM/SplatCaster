"""Checa que vista k olha para lon = yaw_k e que o rig do COLMAP (cam_from_rig) bate com a amostragem."""
import math, sys
import numpy as np
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import splat_runner as R

c = R.VIEW_PX // 2
for (lon, lat), yaw, cam in zip(R.view_rays(), R.VIEW_YAWS, R.rig_config()[0]["cameras"]):
    a = math.radians(yaw)
    assert abs(math.remainder(lon[c, c] - a, 2 * math.pi)) < 0.01 and abs(lat[c, c]) < 0.01, yaw
    assert lat[0, c] > 0.7 and lat[-1, c] < -0.7  # topo da imagem olha para cima
    w, x, y, z = cam.get("cam_from_rig_rotation", [1, 0, 0, 0])
    Rcr = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    d = Rcr.T @ [0, 0, 1]  # eixo óptico da vista k no referencial do rig (= cam0)
    assert abs(math.remainder(math.atan2(d[0], d[2]) - a, 2 * math.pi)) < 1e-6, yaw
print("ok")
