"""Baixa a build oficial do Brush para este sistema, confere o sha256 e deixa só o executável e a licença na pasta do plugin.
  python instala.py <pasta>
"""
import hashlib
import platform
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

URL = "https://github.com/ArthurBrussee/brush/releases/download/v0.3.0/"
BUILDS = {
    ("Windows", "AMD64"): ("brush-app-x86_64-pc-windows-msvc.zip", "b68e3e9cf052d51bf3ee30776fa5a364de7f2ba13b58443128ff797bb7bcfcd6"),
    ("Darwin", "arm64"): ("brush-app-aarch64-apple-darwin.tar.xz", "65b2631398c839be3c1d4d7160fe2326389dec87830aac0710985e6690a1048c"),
}


def instala(dst, url=URL, builds=BUILDS):
    maq = (platform.system(), platform.machine())
    if maq not in builds:
        raise SystemExit(f"o Brush não tem build pronta para {' '.join(maq)}")
    arq, sha = builds[maq]
    dst = Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst) as t:
        pac = Path(t) / arq
        print("baixando", url + arq, flush=True)
        with urllib.request.urlopen(url + arq, timeout=60) as r, open(pac, "wb") as f:
            shutil.copyfileobj(r, f)
        with open(pac, "rb") as f:
            if (h := hashlib.file_digest(f, "sha256").hexdigest()) != sha:
                raise SystemExit(f"sha256 não confere: {h}")
        sai = Path(t) / "x"
        if arq.endswith(".zip"):
            with zipfile.ZipFile(pac) as z:
                z.extractall(sai)
        else:
            with tarfile.open(pac) as z:
                z.extractall(sai, filter="data")
        exe = next(p for p in sai.rglob("brush_app*") if p.is_file() and p.suffix in ("", ".exe"))
        for p in [*sai.rglob("LICENSE*"), exe]:  # o executável por último: ele presente = instalado
            shutil.copy2(p, dst / p.name)
    (dst / exe.name).chmod(0o755)
    print("pronto:", dst / exe.name)


if __name__ == "__main__":
    instala(sys.argv[1])
