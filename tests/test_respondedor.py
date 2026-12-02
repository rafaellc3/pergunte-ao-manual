import pytest
from conftest import ClienteFalso, dados, resposta

from manual.documento import ESQUEMA
from manual.respondedor import MAX_TOKENS, FalhaDeResposta, responder


async def test_responde_e_monta_o_pedido(doc):
    cliente = ClienteFalso(lambda _: resposta(dados(), gravado=900))
    r = await responder(cliente, doc, "Tamanho da senha?", modelo="claude-haiku-5-5")

    assert r.encontrado and r.secoes == ["1.1"] and r.confianca == 0.9
    assert r.modelo_pedido == "claude-haiku-5-5"
    assert r.uso["cache_creation_input_tokens"] == 900
    pedido = cliente.pedidos[0]
    assert pedido["max_tokens"] == MAX_TOKENS
    assert pedido["system"] == doc.sistema()
    assert pedido["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": ESQUEMA}}
    assert pedido["messages"][0]["content"].startswith("<pergunta>")


async def test_sem_cache_nao_marca_o_prefixo(doc):
    cliente = ClienteFalso(lambda _: resposta(dados()))
    await responder(cliente, doc, "x", modelo="claude-haiku-5-5", cache=False)
    assert "cache_control" not in cliente.pedidos[0]["system"][0]


async def test_secao_com_ponto_final_e_normalizada(doc):
    cliente = ClienteFalso(lambda _: resposta(dados(secoes=("1.1.",))))
    r = await responder(cliente, doc, "x", modelo="claude-haiku-5-5")
    assert r.secoes == ["1.1"]


@pytest.mark.parametrize(
    ("saida", "classe"),
    [
        (resposta(dados(), modelo="claude-opus-5-5"), "modelo_trocado"),
        (resposta("", parada="refusal"), "recusa"),
        (resposta("não é json"), "formato"),
        (resposta('{"resposta": "sem os outros campos"}'), "formato"),
    ],
)
async def test_falhas(doc, saida, classe):
    with pytest.raises(FalhaDeResposta) as erro:
        await responder(ClienteFalso(lambda _: saida), doc, "x", modelo="claude-haiku-5-5")
    assert erro.value.classe == classe


async def test_cortada(doc):
    r = await responder(ClienteFalso(lambda _: resposta("", parada="max_tokens")), doc, "x", modelo="claude-haiku-5-5")
    assert r.truncada and r.confianca is None
