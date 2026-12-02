from conftest import ClienteFalso, dados, resposta

from manual.cascata import perguntar

HAIKU, OPUS = "claude-haiku-5-5", "claude-opus-5-5"


def _por_modelo(confianca_haiku, falha_haiku=None):
    def responder(pedido):
        if pedido["model"] == HAIKU:
            return falha_haiku or resposta(dados(confianca=confianca_haiku), lido=1000)
        return resposta(dados(confianca=0.95), modelo=OPUS, lido=1000)

    return responder


async def test_confianca_alta_fica_no_barato(doc):
    cliente = ClienteFalso(_por_modelo(0.9))
    r = await perguntar(cliente, doc, "x", barato=HAIKU, caro=OPUS, limiar=0.8)
    assert not r.subiu and r.final.modelo_pedido == HAIKU and len(cliente.pedidos) == 1


async def test_confianca_baixa_sobe_e_soma_o_custo(doc):
    cliente = ClienteFalso(_por_modelo(0.5))
    r = await perguntar(cliente, doc, "x", barato=HAIKU, caro=OPUS, limiar=0.8)
    assert r.subiu and r.final.modelo_pedido == OPUS
    assert r.custo_usd == sum(t.custo_usd for t in r.tentativas) > r.tentativas[0].custo_usd
    assert r.custo_sem_cache_usd > r.custo_usd


async def test_falha_do_barato_sobe(doc):
    cliente = ClienteFalso(_por_modelo(0.9, falha_haiku=resposta("", parada="refusal")))
    r = await perguntar(cliente, doc, "x", barato=HAIKU, caro=OPUS, limiar=0.8)
    assert r.subiu and r.falhas == [f"{HAIKU}: recusa"] and r.final.modelo_pedido == OPUS


async def test_cortada_no_barato_sobe(doc):
    cliente = ClienteFalso(_por_modelo(0.9, falha_haiku=resposta("", parada="max_tokens")))
    r = await perguntar(cliente, doc, "x", barato=HAIKU, caro=OPUS, limiar=0.8)
    assert r.subiu and r.final.modelo_pedido == OPUS
