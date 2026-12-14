"""Parser do estado.md e leitura dos docs. Só leitura, assert puro.
  C:\\Python313\\python.exe test_plano.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import plano as P  # noqa: E402

e = P.parse_estado("""# Estado X
Atualizado: 2026-12-06 15:15 · por: alguém
## Agora
- [~] treino rodando
  - onde: `_trabalho\\E04\\`
  - peso: 4 GB
## Etapas
### Rodada 0
- [x] R0.1 feito
- [ ] R0.2 pendente
### Rodada 1
- [!] 1B falhou
## Ferramentas
| A | B |
|---|---|
| colmap | `C:\\x\\y` |
<!--
- [x] comentário não conta
-->
""")
assert e["titulo"] == "Estado X" and e["atualizado"].startswith("2026-12-06 15:15")
ag, et, fe = e["secoes"]
assert ag["itens"][0]["estado"] == "rodando" and ag["itens"][0]["campos"]["peso"] == "4 GB"
assert [(i["estado"], i["grupo"]) for i in et["itens"]] == [("feito", "Rodada 0"), ("pendente", "Rodada 0"), ("falhou", "Rodada 1")]
assert fe["tabela"]["cab"] == ["A", "B"] and fe["tabela"]["linhas"] == [["colmap", "`C:\\x\\y`"]] and not fe["itens"]
assert P.caminhos(ag["itens"][0]["campos"]["onde"]) == ["_trabalho\\E04\\"]

# arquivos reais do projeto
real = P.estados()
assert real and all(s["titulo"] for r in real for s in r["secoes"]), "estado.md sem seções"
docs = P.documentos()
assert any(d["nome"] == "estado.md" for d in docs) and all("BACKUP" not in d["nome"] for d in docs)
assert "<table>" in P.doc_html(next(d["p"] for d in docs if d["nome"] == "tentativas.md"))["html"]
for ruim in ("../../x.md", "Painel de Splats/plano.py"):
    try:
        P.doc_html(ruim)
        raise AssertionError(ruim)
    except FileNotFoundError:
        pass
print("ok")
