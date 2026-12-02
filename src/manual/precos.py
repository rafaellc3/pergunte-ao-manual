"""Preço por milhão de tokens (USD) e custo a partir do uso real.

Fonte: tabela de preços da Anthropic para a API direta, conferida em 02/12/2026.
- Gravação no cache de 5 minutos: 1,25x a entrada (cache de 1 hora: 2x; não usado aqui).
- Leitura do cache: 0,05x no Opus 5.5 e no Sonnet 5.5; 0,1x no Haiku 5.5.
- O Haiku 5.5 cobra 5x mais acima de 100 mil tokens de prompt; documentos desse tamanho
  geram aviso (ver documento.py) e o custo aqui não cobre essa faixa.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Preco:
    entrada: float
    saida: float
    leitura_cache: float  # multiplicador sobre a entrada

    @property
    def gravacao_cache(self) -> float:
        return 1.25


PRECOS: dict[str, Preco] = {
    "claude-haiku-5-5": Preco(0.10, 0.50, 0.10),
    "claude-sonnet-5-5": Preco(2.00, 10.00, 0.05),
    "claude-opus-5-5": Preco(4.00, 20.00, 0.05),
}

APELIDOS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}


def resolver_modelo(nome: str) -> str:
    return APELIDOS.get(nome.strip().lower(), nome.strip())


def apelido(modelo: str) -> str:
    return next((a for a, m in APELIDOS.items() if m == modelo), modelo)


def _preco(modelo: str) -> Preco:
    if modelo not in PRECOS:
        raise KeyError(f"Sem preço para {modelo}; acrescente em PRECOS.")
    return PRECOS[modelo]


def custo_usd(modelo: str, uso: Mapping[str, int | None]) -> float:
    """Custo real da chamada, com o cache cobrado como cache."""
    p = _preco(modelo)
    entrada = uso.get("input_tokens") or 0
    gravado = uso.get("cache_creation_input_tokens") or 0
    lido = uso.get("cache_read_input_tokens") or 0
    saida = uso.get("output_tokens") or 0
    return (
        entrada * p.entrada
        + gravado * p.entrada * p.gravacao_cache
        + lido * p.entrada * p.leitura_cache
        + saida * p.saida
    ) / 1_000_000


def custo_sem_cache_usd(modelo: str, uso: Mapping[str, int | None]) -> float:
    """Quanto a mesma chamada custaria se todo o prompt fosse cobrado como entrada comum."""
    p = _preco(modelo)
    prompt = sum(uso.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return (prompt * p.entrada + (uso.get("output_tokens") or 0) * p.saida) / 1_000_000
