"""The side menu never changes: one shell (index.html), and every other page is either framed by it or a redirect to it. Run: python test_ui.py"""
import json
import re
from pathlib import Path

W = Path(__file__).parent / "web"
QUADRO = {"fotos.html", "viewer.html"}  # run inside the shell (quadro.js sends them there when opened alone)


def demo():
    js = (W / "splatcaster.js").read_text(encoding="utf-8")
    for f in W.glob("*.html"):
        h = f.read_text(encoding="utf-8")
        assert (f.name == "index.html") == ('id="rail"' in h), f"{f.name}: only index.html has the menu"
        if f.name in QUADRO:
            assert "quadro.js" in h and "data-rota=" in h, f"{f.name}: must load quadro.js"
        elif f.name != "index.html":
            assert 'location.replace("./' in h and "<body" not in h, f"{f.name}: a page outside the shell"
        for velha in re.findall(r'href="(\w+\.html)', h + js):
            assert velha == "index.html", f"{f.name}: link to the old page {velha}"
    en, pt = (json.loads((W / "locales" / f"{x}.json").read_text(encoding="utf-8")) for x in ("en", "pt-BR"))
    assert en.keys() == pt.keys(), en.keys() ^ pt.keys()
    usadas = set()
    for f in [*W.glob("*.js"), *W.glob("*.html")]:
        s = f.read_text(encoding="utf-8")
        usadas |= set(re.findall(r'\b(?:tx?|T|H)\("([a-z]\w*(?:\.\w+)*)"', s)) | set(re.findall(r'data-t[atp]?="([\w.]+)"', s))
    falta = {k for k in usadas - en.keys() if not k.endswith(("_", "."))}  # "vw.v_" + name: a prefix
    assert not falta, f"missing in locales: {falta}"
    for k in en:  # same placeholders in both languages
        ph = [set(re.findall(r"\{(\w+)\}", json.dumps(x[k]))) for x in (en, pt)]
        assert ph[0] == ph[1], f"{k}: {ph}"
    print("ok")


if __name__ == "__main__":
    demo()
