"""Uma pergunta, uma chamada ao modelo, com saída estruturada e o uso de cache registrado."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from .documento import ESQUEMA, Documento, mensagem_da_pergunta
from .precos import custo_sem_cache_usd, custo_usd

# Folga para o raciocínio, que é sempre ligado nos modelos atuais e conta dentro de max_tokens.
MAX_TOKENS = 4000


class FalhaDeResposta(Exception):
    """Falha que não deve virar nota: recusa, modelo trocado ou resposta fora do formato."""

    def __init__(self, classe: str, mensagem: str, *, modelo: str | None = None, uso: dict | None = None):
        super().__init__(mensagem)
        self.classe = classe
        self.modelo = modelo
        self.uso = uso


@dataclass
class Resposta:
    encontrado: bool | None
    resposta: str
    secoes: list[str]
    confianca: float | None
    modelo: str
    modelo_pedido: str = ""
    uso: dict[str, int | None] = field(default_factory=dict)
    latencia_s: float = 0.0
    motivo_parada: str = "end_turn"

    @property
    def truncada(self) -> bool:
        return self.motivo_parada == "max_tokens"

    @property
    def custo_usd(self) -> float:
        return custo_usd(self.modelo_pedido, self.uso)

    @property
    def custo_sem_cache_usd(self) -> float:
        return custo_sem_cache_usd(self.modelo_pedido, self.uso)

    def para_dict(self) -> dict[str, Any]:
        return asdict(self)


def _uso(resposta: Any) -> dict[str, int | None]:
    u = resposta.usage
    return {
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
        "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", None),
        "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", None),
    }


async def responder(
    cliente: Any,
    documento: Documento,
    pergunta: str,
    *,
    modelo: str,
    esforco: str = "low",
    cache: bool = True,
) -> Resposta:
    """Responde uma pergunta sobre o documento. `cliente` é um anthropic.AsyncAnthropic (ou um falso, nos testes)."""
    inicio = time.monotonic()
    resposta = await cliente.messages.create(
        model=modelo,
        max_tokens=MAX_TOKENS,
        system=documento.sistema(cache=cache),
        messages=[{"role": "user", "content": mensagem_da_pergunta(pergunta)}],
        output_config={"effort": esforco, "format": {"type": "json_schema", "schema": ESQUEMA}},
    )
    latencia = round(time.monotonic() - inicio, 3)
    uso = _uso(resposta)

    if not resposta.model.startswith(modelo):
        raise FalhaDeResposta(
            "modelo_trocado", f"Pedido {modelo}, servido {resposta.model}.", modelo=resposta.model, uso=uso
        )
    if resposta.stop_reason == "refusal":
        raise FalhaDeResposta("recusa", "O modelo recusou a pergunta.", modelo=resposta.model, uso=uso)
    if resposta.stop_reason == "max_tokens":
        return Resposta(None, "", [], None, resposta.model, modelo, uso, latencia, "max_tokens")

    texto = next((b.text for b in resposta.content if b.type == "text"), "")
    try:
        dados = json.loads(texto)
        encontrado = bool(dados["encontrado"])
        confianca = min(max(float(dados["confianca"]), 0.0), 1.0)
        secoes = [str(s).strip().rstrip(".") for s in dados.get("secoes", [])]
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as erro:
        raise FalhaDeResposta("formato", f"Resposta fora do formato: {erro}", modelo=resposta.model, uso=uso) from erro

    return Resposta(
        encontrado=encontrado,
        resposta=str(dados.get("resposta", "")),
        secoes=secoes,
        confianca=confianca,
        modelo=resposta.model,
        modelo_pedido=modelo,
        uso=uso,
        latencia_s=latencia,
        motivo_parada=resposta.stop_reason,
    )
