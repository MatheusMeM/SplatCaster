"""Motores: achar, recusar versão errada, apontar e gravar. Programas falsos em pasta temporária; não lê nem grava o splatcaster.json real.
  python test_motores.py
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="test_motores_"))
(TMP / "splatcaster.json").write_text(json.dumps(dict(root=str(TMP / "dados"), colmap=str(TMP / "sumiu.exe"), meu="fica")), encoding="utf8")
os.environ["SPLATCASTER_CONFIG"] = str(TMP / "splatcaster.json")
sys.path.insert(0, str(Path(__file__).parent))
import motores as E  # noqa: E402

R = E.R
os.environ["PATH"] = str(TMP / "vazio")


def falso(p):
    p = p.with_name(p.name + E.EXE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")
    return p


def erro(fn, *a, tem):
    try:
        fn(*a)
    except (ValueError, RuntimeError) as e:
        assert tem in str(e), e
        return
    raise AssertionError(f"devia falhar: {a}")


assert E.faltando() == ["colmap", "ffmpeg", "treino"]
erro(E.exige, tem="COLMAP")
col, velho = falso(TMP / "a" / "b" / "bin" / "colmap"), falso(TMP / "velho" / "colmap")
ff, _, so_ff = falso(TMP / "ff" / "ffmpeg"), falso(TMP / "ff" / "ffprobe"), falso(TMP / "so" / "ffmpeg")
br = falso(TMP / "brush" / "brush_app")
falso(TMP / "node_modules" / "colmap")  # pasta pulada
prova = E.prova
assert "não abriu" in prova("colmap", col)  # arquivo que não é programa
E.prova = lambda pid, p: "versão sem as opções" if Path(p).parent.name in ("velho", "so") else None

E.procurar([TMP])
while E.estado()["busca"]["estado"] != "pronta":
    time.sleep(.02)
A = E.estado()["busca"]["achados"]
assert {a["caminho"] for a in A} == {str(p) for p in (col, velho, ff, so_ff, br)}, A
assert [bool(a["erro"]) for a in A] == [False] * 3 + [True] * 2, "os que servem vêm primeiro"
assert E.faltando() == ["colmap", "ffmpeg", "treino"], "procurar não muda nada sozinho"

erro(E.usar, "colmap", str(velho), tem="versão")
erro(E.usar, "colmap", str(ff), tem="escolha o arquivo")
erro(E.usar, "colmap", str(TMP / "nada"), tem="não achei")
E.usar("colmap", str(TMP / "a" / "b"))  # a pasta também vale
E.usar("ffmpeg", f'"{ff}"')
assert E.usar("treino", str(br))["faltando"] == []
E.exige()
c = json.loads(R.CONFIG.read_text(encoding="utf8"))
assert c["meu"] == "fica" and c["colmap"] == str(col) and c["brush"] == str(br) and c["path_extra"] == [str(ff.parent)], c
assert R.COLMAP == str(col) and R.brush() == br
br.unlink()
assert E.faltando() == ["treino"]
print("test_motores ok")
