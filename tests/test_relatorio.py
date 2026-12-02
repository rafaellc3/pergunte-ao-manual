import json

import pytest

from manual.relatorio import analisar, gerar, simular_cascata


def _linha(id_, tipo, acerto, confianca, custo, custo_sem, *, encontrado=True, variante="haiku-low", cache=True):
    return {
        "id": id_, "rep": 0, "variante": variante, "documento": "manual.md", "modelo_pedido": "m", "modelo": "m",
        "esforco": "low", "cache": cache, "tipo": tipo, "encontrado": encontrado, "resposta": "resp | x",
        "secoes": ["1.1"], "secoes_esperadas": ["1.1"], "gabarito": "12", "confianca": confianca,
        "acerto": acerto, "citacao": True if tipo != "fora" else None, "status": "ok", "motivo_parada": "end_turn",
        "uso": {"input_tokens": 20, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 980,
                "output_tokens": 50},
        "custo_usd": custo, "custo_sem_cache_usd": custo_sem, "latencia_s": 1.0, "em": "",
    }  # fmt: skip


def _gravar(pasta, nome, linhas):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / nome).write_text("".join(json.dumps(linha) + "\n" for linha in linhas), encoding="utf-8")


@pytest.fixture
def pasta(tmp_path):
    _gravar(
        tmp_path / "haiku-low",
        "resultados.jsonl",
        [
            _linha("A", "direta", True, 0.95, 0.001, 0.002),
            _linha("B", "direta", False, 0.5, 0.001, 0.002),
            _linha("C", "fora", False, 0.9, 0.001, 0.002, encontrado=True),
        ],
    )
    _gravar(
        tmp_path / "opus-low",
        "resultados.jsonl",
        [
            _linha("A", "direta", True, 0.9, 0.01, 0.03, variante="opus-low"),
            _linha("B", "direta", True, 0.9, 0.01, 0.03, variante="opus-low"),
            _linha("C", "fora", True, 0.9, 0.01, 0.03, encontrado=False, variante="opus-low"),
        ],
    )
    _gravar(
        tmp_path / "opus-low-sem-cache",
        "resultados.jsonl",
        [_linha("A", "direta", True, 0.9, 0.03, 0.03, variante="opus-low-sem-cache", cache=False)],
    )
    return tmp_path


def test_analise(pasta):
    a = analisar(pasta / "haiku-low")
    assert (a.acerto.acertos, a.acerto.total) == (1, 3)
    assert (a.inventou.acertos, a.inventou.total) == (1, 1)
    assert a.fatia_cache == pytest.approx(980 / 1000)
    assert a.custo_por_mil == pytest.approx(1.0) and a.custo_por_mil_sem_cache == pytest.approx(2.0)


def test_cascata(pasta):
    pontos = simular_cascata(analisar(pasta / "haiku-low"), analisar(pasta / "opus-low"), limiares=(0.8, 0.99))
    so_barato, l80, l99, so_caro = pontos
    assert so_barato.subiu == 0 and so_barato.acerto.acertos == 1
    assert l80.subiu == 1 and l80.acerto.acertos == 2  # B sobe e o Opus acerta; C fica no Haiku, que inventou
    assert l80.inventou.acertos == 1
    assert l99.subiu == 3 and l99.acerto.acertos == 3
    assert l80.custo_por_mil == pytest.approx((0.003 + 0.01) / 3 * 1000)
    assert so_caro.custo_por_mil == pytest.approx(10.0) and so_caro.custo_por_mil_caro_frio == pytest.approx(30.0)


def test_relatorio(pasta):
    texto = gerar(pasta)
    assert "## Cache: o mesmo modelo, com e sem" in texto
    assert "`haiku-low` primeiro, `opus-low`" in texto
    assert "resp / x" in texto  # barra vertical não quebra a tabela
    assert "| limiar 0.80 |" in texto


def test_sem_resultados(tmp_path):
    with pytest.raises(FileNotFoundError):
        gerar(tmp_path)
