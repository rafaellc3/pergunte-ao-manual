import json

import anthropic
from conftest import ClienteFalso, dados, resposta, texto_da_pergunta

from manual.avaliacao import Variante, avaliar, renotar
from manual.dados import Pergunta

PERGUNTAS = [
    Pergunta("A", "Tamanho da senha?", ("1.1",), (("12",),), "direta"),
    Pergunta("B", "Valor do vale-refeição?", (), (), "fora"),
    Pergunta("C", "Validade da senha?", ("1.2",), (("90",),), "direta"),
]
HAIKU = Variante("claude-haiku-5-5", "low")


def _ler(caminho):
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]


def _modelo_com_cache():
    """Imita a API: a primeira chamada grava o cache, as seguintes leem."""
    estado = {"gravado": False}

    def responder(pedido):
        texto = texto_da_pergunta(pedido)
        com_cache = "cache_control" in pedido["system"][0]
        if com_cache and estado["gravado"]:
            uso = {"lido": 1000}
        elif com_cache:
            estado["gravado"] = True
            uso = {"gravado": 1000}
        else:
            uso = {"entrada": 1020}
        if "vale" in texto:
            return resposta(dados("O manual não cobre.", (), 0.9, False), **uso)
        if "Validade" in texto:
            return resposta(dados("Expira em 60 dias.", ("1.2",), 0.6), **uso)
        return resposta(dados(), **uso)

    return responder


async def test_grava_nota_custo_e_cache(tmp_path, doc):
    cliente = ClienteFalso(_modelo_com_cache())
    resumo = await avaliar(cliente, doc, PERGUNTAS, HAIKU, tmp_path)

    linhas = {linha["id"]: linha for linha in _ler(tmp_path / "haiku-low" / "resultados.jsonl")}
    assert linhas["A"]["acerto"] and linhas["A"]["citacao"]
    assert linhas["B"]["acerto"] and linhas["B"]["citacao"] is None
    assert not linhas["C"]["acerto"] and linhas["C"]["citacao"]
    assert linhas["C"]["gabarito"] == "90"
    # a primeira roda sozinha e grava; as outras leem
    assert linhas["A"]["uso"]["cache_creation_input_tokens"] == 1000
    assert linhas["B"]["uso"]["cache_read_input_tokens"] == 1000
    assert linhas["B"]["custo_usd"] < linhas["B"]["custo_sem_cache_usd"]
    assert resumo.feitos == 3 and resumo.falhas == 0


async def test_sem_cache_tem_pasta_propria(tmp_path, doc):
    cliente = ClienteFalso(_modelo_com_cache())
    await avaliar(cliente, doc, PERGUNTAS[:1], Variante("claude-haiku-5-5", "low", cache=False), tmp_path)
    linha = _ler(tmp_path / "haiku-low-sem-cache" / "resultados.jsonl")[0]
    assert linha["cache"] is False and linha["custo_usd"] == linha["custo_sem_cache_usd"]


async def test_retoma_e_falhas(tmp_path, doc):
    def falha(pedido):
        if "vale" in texto_da_pergunta(pedido):
            return anthropic.APIConnectionError(request=None)
        return resposta(dados())

    resumo = await avaliar(ClienteFalso(falha), doc, PERGUNTAS, HAIKU, tmp_path)
    assert resumo.falhas == 1 and _ler(tmp_path / "haiku-low" / "erros.jsonl")[0]["classe"] == "erro_api"

    novo = ClienteFalso(_modelo_com_cache())
    resumo = await avaliar(novo, doc, PERGUNTAS, HAIKU, tmp_path)
    assert len(novo.pedidos) == 1 and resumo.pulados == 2


async def test_renotar_corrige_gabarito_sem_chamar_a_api(tmp_path, doc):
    await avaliar(ClienteFalso(_modelo_com_cache()), doc, PERGUNTAS, HAIKU, tmp_path)
    corrigidas = [*PERGUNTAS[:2], Pergunta("C", "Validade da senha?", ("1.2",), (("60", "90"),), "direta")]
    assert renotar(tmp_path / "haiku-low", corrigidas) == 1
    linhas = {linha["id"]: linha for linha in _ler(tmp_path / "haiku-low" / "resultados.jsonl")}
    assert linhas["C"]["acerto"] and linhas["C"]["gabarito"] == "60 | 90"
    assert renotar(tmp_path / "haiku-low", corrigidas) == 0
