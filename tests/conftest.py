"""Cliente falso: devolve respostas no formato do SDK sem chamar a API."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from manual.documento import Documento

DOC = Documento(
    "teste.md",
    "# Manual\n\n## 1. Senhas\n\n### 1.1 Tamanho\n\nMínimo de 12 caracteres.\n\n"
    "### 1.2 Validade\n\nA senha expira em 90 dias.\n\n## 2. Salas\n\nA sala Ipê cabe 8 pessoas.\n",
)


def resposta(
    dados: dict[str, Any] | str | None = None,
    *,
    modelo: str = "claude-haiku-5-5",
    parada: str = "end_turn",
    entrada: int = 20,
    gravado: int = 0,
    lido: int = 0,
    saida: int = 60,
) -> SimpleNamespace:
    texto = dados if isinstance(dados, str) else json.dumps(dados or {})
    return SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking="..."), SimpleNamespace(type="text", text=texto)],
        model=modelo,
        stop_reason=parada,
        usage=SimpleNamespace(
            input_tokens=entrada,
            output_tokens=saida,
            cache_creation_input_tokens=gravado,
            cache_read_input_tokens=lido,
        ),
    )


def dados(resposta_texto="Mínimo de 12 caracteres.", secoes=("1.1",), confianca=0.9, encontrado=True):
    return {"encontrado": encontrado, "resposta": resposta_texto, "secoes": list(secoes), "confianca": confianca}


class ClienteFalso:
    """`responder(pedido) -> resposta | Exception`. Guarda cada pedido recebido."""

    def __init__(self, responder):
        self.pedidos: list[dict[str, Any]] = []
        self._responder = responder
        self.messages = SimpleNamespace(create=self._create)

    async def _create(self, **pedido: Any) -> SimpleNamespace:
        self.pedidos.append(pedido)
        saida = self._responder(pedido)
        if isinstance(saida, BaseException):
            raise saida
        return saida


def texto_da_pergunta(pedido: dict[str, Any]) -> str:
    return pedido["messages"][0]["content"]


@pytest.fixture
def doc() -> Documento:
    return DOC
