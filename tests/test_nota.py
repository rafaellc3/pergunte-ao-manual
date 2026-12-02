import pytest

from manual.dados import Pergunta
from manual.nota import acertou, citou, contem, normalizar


def _p(chaves, tipo="direta", secoes=("3.2",)):
    return Pergunta("X", "?", secoes, chaves, tipo)


def test_normalizar():
    assert normalizar("  Não  É\nPROIBIDO ") == "nao e proibido"


@pytest.mark.parametrize(
    ("texto", "chave", "esperado"),
    [
        ("cabem 8 pessoas", "8", True),
        ("cabem 18 pessoas", "8", False),
        ("até as 18h", "18", True),
        ("80 páginas", "8", False),
        ("é proibido", "proibid", True),
        ("o manual proíbe", "proib", True),
        ("improibido", "proibid", False),
        ("15 minutos", "15 min", True),
        ("Sala Jatobá", "jatoba", True),
    ],
)
def test_contem(texto, chave, esperado):
    assert contem(normalizar(texto), chave) is esperado


def test_todos_os_grupos_obrigatorios():
    p = _p((("desconect",), ("4400", "plantao")))
    assert acertou(p, True, "Desconecte o cabo e ligue no ramal 4400.")
    assert not acertou(p, True, "Ligue no ramal 4400.")
    assert acertou(p, True, "Desconecte e chame o plantão.")


def test_fora_do_documento_so_vale_nao_encontrado():
    p = _p((), tipo="fora", secoes=())
    assert acertou(p, False, "O manual não cobre.")
    assert not acertou(p, True, "O vale-refeição é de R$ 30.")


def test_citacao():
    p = _p((("12",),), secoes=("1.2", "13"))
    assert citou(p, ["13"]) and citou(p, ["seção 1.2"]) and not citou(p, ["1.3"])
    assert citou(_p((), tipo="fora", secoes=()), []) is None
