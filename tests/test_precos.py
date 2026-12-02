import pytest

from manual.precos import apelido, custo_sem_cache_usd, custo_usd, resolver_modelo

USO = {
    "input_tokens": 1_000_000,
    "cache_creation_input_tokens": 1_000_000,
    "cache_read_input_tokens": 1_000_000,
    "output_tokens": 100_000,
}


def test_leitura_do_cache_por_modelo():
    # Opus 5.5: 4,00 + 5,00 (gravação 1,25x) + 0,20 (leitura 0,05x) + 2,00 de saída
    assert custo_usd("claude-opus-5-5", USO) == pytest.approx(11.20)
    # Haiku 5.5: 0,10 + 0,125 + 0,01 (leitura 0,1x) + 0,05
    assert custo_usd("claude-haiku-5-5", USO) == pytest.approx(0.285)


def test_sem_cache_cobra_tudo_como_entrada():
    assert custo_sem_cache_usd("claude-opus-5-5", USO) == pytest.approx(14.00)


def test_modelo_sem_preco():
    with pytest.raises(KeyError):
        custo_usd("claude-desconhecido", {})


def test_apelidos():
    assert resolver_modelo(" Opus ") == "claude-opus-5-5" and apelido("claude-haiku-5-5") == "haiku"
