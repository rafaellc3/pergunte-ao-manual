"""Métricas da avaliação. Funções puras, sem chamada a modelo."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Z95 = 1.959963984540054


def wilson(acertos: int, total: int, z: float = Z95) -> tuple[float, float]:
    """Intervalo de confiança de Wilson para uma proporção (melhor que o normal com n pequeno)."""
    if total == 0:
        return (0.0, 0.0)
    p = acertos / total
    denominador = 1 + z * z / total
    centro = (p + z * z / (2 * total)) / denominador
    margem = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominador
    return (max(0.0, centro - margem), min(1.0, centro + margem))


@dataclass(frozen=True)
class Proporcao:
    acertos: int
    total: int

    @property
    def valor(self) -> float:
        return self.acertos / self.total if self.total else 0.0

    @property
    def intervalo(self) -> tuple[float, float]:
        return wilson(self.acertos, self.total)


def proporcao(acertos: Sequence[bool]) -> Proporcao:
    return Proporcao(sum(1 for a in acertos if a), len(acertos))


def matriz_confusao(
    esperados: Sequence[str], previstos: Sequence[str], rotulos: Sequence[str]
) -> dict[str, dict[str, int]]:
    """matriz[esperado][previsto] = contagem."""
    matriz = {e: {p: 0 for p in rotulos} for e in rotulos}
    for e, p in zip(esperados, previstos, strict=True):
        matriz[e][p] += 1
    return matriz


@dataclass(frozen=True)
class PorClasse:
    rotulo: str
    precisao: float | None
    recall: float | None
    suporte: int


def por_classe(matriz: dict[str, dict[str, int]]) -> list[PorClasse]:
    linhas = []
    for rotulo in matriz:
        verdadeiros = matriz[rotulo][rotulo]
        suporte = sum(matriz[rotulo].values())
        previstos = sum(matriz[e][rotulo] for e in matriz)
        linhas.append(
            PorClasse(
                rotulo,
                verdadeiros / previstos if previstos else None,
                verdadeiros / suporte if suporte else None,
                suporte,
            )
        )
    return linhas


@dataclass(frozen=True)
class Faixa:
    inicio: float
    fim: float
    quantidade: int
    confianca_media: float | None
    acerto: float | None


def calibracao(confiancas: Sequence[float], acertos: Sequence[bool], faixas: int = 5) -> tuple[float, list[Faixa]]:
    """Erro de calibração esperado (ECE) e a tabela por faixa de confiança.

    ECE é a média, ponderada pelo tamanho da faixa, da distância entre a confiança
    declarada e o acerto real. Zero é calibração perfeita.
    """
    total = len(confiancas)
    tabela: list[Faixa] = []
    ece = 0.0
    for i in range(faixas):
        inicio, fim = i / faixas, (i + 1) / faixas
        indices = [k for k, c in enumerate(confiancas) if (inicio <= c < fim) or (i == faixas - 1 and c == 1.0)]
        if not indices:
            tabela.append(Faixa(inicio, fim, 0, None, None))
            continue
        media_conf = sum(confiancas[k] for k in indices) / len(indices)
        taxa = sum(1 for k in indices if acertos[k]) / len(indices)
        ece += len(indices) / total * abs(media_conf - taxa)
        tabela.append(Faixa(inicio, fim, len(indices), media_conf, taxa))
    return (ece if total else 0.0, tabela)


@dataclass(frozen=True)
class PontoLimiar:
    limiar: float
    cobertura: float
    automaticos: int
    acerto: Proporcao


def curva_limiar(confiancas: Sequence[float], acertos: Sequence[bool], limiares: Sequence[float]) -> list[PontoLimiar]:
    """Para cada limiar: que fração vai direto (confiança >= limiar) e com que acerto."""
    total = len(confiancas)
    pontos = []
    for limiar in limiares:
        escolhidos = [a for c, a in zip(confiancas, acertos, strict=True) if c >= limiar]
        pontos.append(
            PontoLimiar(limiar, len(escolhidos) / total if total else 0.0, len(escolhidos), proporcao(escolhidos))
        )
    return pontos


def melhor_limiar(pontos: Sequence[PontoLimiar], acerto_minimo: float) -> PontoLimiar | None:
    """Maior cobertura cujo acerto, no pior caso do intervalo, ainda passa do mínimo pedido."""
    validos = [p for p in pontos if p.automaticos and p.acerto.intervalo[0] >= acerto_minimo]
    return max(validos, key=lambda p: (p.cobertura, -p.limiar), default=None)


def percentil(valores: Sequence[float], p: float) -> float | None:
    if not valores:
        return None
    ordenados = sorted(valores)
    posicao = (len(ordenados) - 1) * p
    baixo, alto = math.floor(posicao), math.ceil(posicao)
    return ordenados[baixo] + (ordenados[alto] - ordenados[baixo]) * (posicao - baixo)
