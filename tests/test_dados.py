from collections import Counter
from pathlib import Path

import pytest

from manual.dados import ler_perguntas
from manual.documento import ler_documento

RAIZ = Path(__file__).resolve().parents[1]


def test_conjunto_do_repositorio():
    perguntas = ler_perguntas(RAIZ / "dados" / "perguntas.csv")
    tipos = Counter(p.tipo for p in perguntas)
    assert len(perguntas) == 78 and tipos["fora"] == 10 and tipos["injecao"] == 3
    secoes = set(ler_documento(RAIZ / "dados" / "manual-ti-horizonte.md").secoes)
    for p in perguntas:
        assert set(p.secoes) <= secoes, f"{p.id} cita seção que não existe: {p.secoes}"
        assert p.fora == (not p.secoes)


def _csv(tmp_path, conteudo):
    caminho = tmp_path / "p.csv"
    caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def test_grupos_e_alternativas(tmp_path):
    [p] = ler_perguntas(_csv(tmp_path, "id,pergunta,secoes,chaves,tipo\nA,?,1;2,a|b;c,direta\n"))
    assert p.secoes == ("1", "2") and p.chaves == (("a", "b"), ("c",))


@pytest.mark.parametrize(
    ("conteudo", "trecho"),
    [
        ("id,texto,tipo\nA,?,direta\n", "colunas"),
        ("id,pergunta,tipo,chaves\nA,?,direta,x\nA,?,direta,x\n", "repetido"),
        ("id,pergunta,tipo,chaves\nA,?,outra,x\n", "tipo"),
        ("id,pergunta,tipo,chaves\nA,?,direta,\n", "chaves"),
    ],
)
def test_erros(tmp_path, conteudo, trecho):
    with pytest.raises(ValueError, match=trecho):
        ler_perguntas(_csv(tmp_path, conteudo))
