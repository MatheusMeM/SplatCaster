"""Tira de um PLY 3DGS as gaussianas com opacidade (sigmoide do logit) abaixo do limiar.
  python limpa.py entrada.ply saida.ply 0.05
"""
import sys

import numpy as np


def limpa(src, dst, limiar):
    with open(src, "rb") as f:
        cab = []
        while (l := f.readline()) and l.strip() != b"end_header":
            cab.append(l)
        dados = f.read()
    if not cab or cab[0].strip() != b"ply" or not any(b"binary_little_endian" in l for l in cab):
        raise ValueError("só PLY binário little endian")
    TIPO = {b"float": "<f4", b"float32": "<f4", b"double": "<f8", b"uchar": "u1", b"uint8": "u1", b"int": "<i4", b"uint": "<u4"}
    props = [(l.split()[2].decode(), TIPO[l.split()[1]]) for l in cab if l.startswith(b"property")]
    n = next(int(l.split()[2]) for l in cab if l.startswith(b"element vertex"))
    v = np.frombuffer(dados, dtype=np.dtype(props), count=n)
    fica = v[1 / (1 + np.exp(-v["opacity"].astype(np.float64))) >= limiar]
    cab = [f"element vertex {len(fica)}\n".encode() if l.startswith(b"element vertex") else l for l in cab]
    with open(dst, "wb") as f:
        f.write(b"".join(cab) + b"end_header\n" + fica.tobytes())
    return n, len(fica)


if __name__ == "__main__":
    antes, depois = limpa(sys.argv[1], sys.argv[2], float(sys.argv[3]))
    print(f"{antes} -> {depois} gaussianas ({antes - depois} removidas)")
