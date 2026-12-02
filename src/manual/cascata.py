"""Cascata: pergunta ao modelo barato; se a confiança ficar abaixo do limiar, pergunta ao caro."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .documento import Documento
from .respondedor import FalhaDeResposta, Resposta, responder


@dataclass
class ResultadoCascata:
    final: Resposta
    tentativas: list[Resposta] = field(default_factory=list)
    falhas: list[str] = field(default_factory=list)

    @property
    def subiu(self) -> bool:
        return bool(self.falhas) or len(self.tentativas) > 1

    @property
    def custo_usd(self) -> float:
        return sum(r.custo_usd for r in self.tentativas)

    @property
    def custo_sem_cache_usd(self) -> float:
        return sum(r.custo_sem_cache_usd for r in self.tentativas)


async def perguntar(
    cliente: Any,
    documento: Documento,
    pergunta: str,
    *,
    barato: str,
    caro: str,
    limiar: float,
    esforco: str = "low",
) -> ResultadoCascata:
    """Uma pergunta pela cascata. Falha do barato (recusa, formato, resposta cortada) também sobe para o caro."""
    tentativas: list[Resposta] = []
    falhas: list[str] = []
    try:
        r = await responder(cliente, documento, pergunta, modelo=barato, esforco=esforco)
        tentativas.append(r)
        if not r.truncada and r.confianca is not None and r.confianca >= limiar:
            return ResultadoCascata(r, tentativas, falhas)
    except FalhaDeResposta as falha:
        falhas.append(f"{barato}: {falha.classe}")

    r = await responder(cliente, documento, pergunta, modelo=caro, esforco=esforco)
    tentativas.append(r)
    return ResultadoCascata(r, tentativas, falhas)
