"""Roda as perguntas com gabarito em um modelo e grava cada resposta.

Cada variante (modelo + esforço + com ou sem cache) tem uma pasta com:
- resultados.jsonl: uma linha por (pergunta, repetição) que produziu resposta;
- erros.jsonl: uma linha por tentativa que falhou antes de produzir resposta.

Rodar de novo retoma de onde parou. Com cache ligado, a primeira pergunta pendente roda
sozinha, para gravar o cache; as demais seguem em paralelo e o leem. Chamadas paralelas
disparadas juntas não aproveitam o cache que a outra ainda está gravando.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import anthropic

from .dados import Pergunta
from .documento import Documento
from .nota import acertou, citou
from .precos import apelido, custo_sem_cache_usd, custo_usd
from .respondedor import FalhaDeResposta, Resposta, responder

TEMPO_LIMITE_S = 120.0


@dataclass(frozen=True)
class Variante:
    modelo: str
    esforco: str
    cache: bool = True

    @property
    def nome(self) -> str:
        return f"{apelido(self.modelo)}-{self.esforco}" + ("" if self.cache else "-sem-cache")


@dataclass
class Resumo:
    variante: str
    feitos: int
    pulados: int
    falhas: int
    custo_usd: float


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _chaves_feitas(caminho: Path) -> set[tuple[str, int]]:
    if not caminho.exists():
        return set()
    with caminho.open(encoding="utf-8") as arquivo:
        return {(d["id"], d["rep"]) for d in (json.loads(linha) for linha in arquivo if linha.strip())}


def _linha(pergunta: Pergunta, rep: int, variante: Variante, r: Resposta, documento: Documento) -> dict[str, Any]:
    ok = not r.truncada
    return {
        "id": pergunta.id,
        "rep": rep,
        "variante": variante.nome,
        "documento": documento.nome,
        "modelo_pedido": variante.modelo,
        "modelo": r.modelo,
        "esforco": variante.esforco,
        "cache": variante.cache,
        "tipo": pergunta.tipo,
        "encontrado": r.encontrado,
        "resposta": r.resposta,
        "secoes": r.secoes,
        "secoes_esperadas": list(pergunta.secoes),
        "gabarito": " ; ".join(" | ".join(g) for g in pergunta.chaves) or "(fora do documento)",
        "confianca": r.confianca,
        "acerto": ok and acertou(pergunta, r.encontrado, r.resposta),
        "citacao": citou(pergunta, r.secoes) if ok else None,
        "status": "ok" if ok else "truncado",
        "motivo_parada": r.motivo_parada,
        "uso": r.uso,
        "custo_usd": round(custo_usd(variante.modelo, r.uso), 8),
        "custo_sem_cache_usd": round(custo_sem_cache_usd(variante.modelo, r.uso), 8),
        "latencia_s": r.latencia_s,
        "em": _agora(),
    }


async def avaliar(
    cliente: Any,
    documento: Documento,
    perguntas: Iterable[Pergunta],
    variante: Variante,
    pasta: Path,
    *,
    repeticoes: int = 1,
    concorrencia: int = 6,
    tempo_limite_s: float = TEMPO_LIMITE_S,
) -> Resumo:
    perguntas = list(perguntas)
    destino = pasta / variante.nome
    destino.mkdir(parents=True, exist_ok=True)
    arquivo_resultados = destino / "resultados.jsonl"
    arquivo_erros = destino / "erros.jsonl"

    feitas = _chaves_feitas(arquivo_resultados)
    pendentes = [(p, r) for r in range(repeticoes) for p in perguntas if (p.id, r) not in feitas]
    semaforo = asyncio.Semaphore(concorrencia)
    resumo = Resumo(variante.nome, 0, len(perguntas) * repeticoes - len(pendentes), 0, 0.0)

    def gravar(caminho: Path, dado: dict[str, Any]) -> None:
        with caminho.open("a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(dado, ensure_ascii=False) + "\n")

    def falhou(pergunta: Pergunta, rep: int, classe: str, mensagem: str, modelo=None, uso=None) -> None:
        custo = custo_usd(variante.modelo, uso) if uso else 0.0
        gravar(
            arquivo_erros,
            {
                "id": pergunta.id,
                "rep": rep,
                "variante": variante.nome,
                "classe": classe,
                "mensagem": mensagem,
                "modelo": modelo,
                "uso": uso,
                "custo_usd": round(custo, 8),
                "em": _agora(),
            },
        )
        resumo.falhas += 1
        resumo.custo_usd += custo

    async def uma(pergunta: Pergunta, rep: int) -> None:
        async with semaforo:
            try:
                r = await asyncio.wait_for(
                    responder(
                        cliente,
                        documento,
                        pergunta.pergunta,
                        modelo=variante.modelo,
                        esforco=variante.esforco,
                        cache=variante.cache,
                    ),
                    timeout=tempo_limite_s,
                )
            except FalhaDeResposta as falha:
                falhou(pergunta, rep, falha.classe, str(falha), falha.modelo, falha.uso)
                return
            except asyncio.TimeoutError:
                falhou(pergunta, rep, "tempo_esgotado", f"Passou de {tempo_limite_s:.0f} s.")
                return
            except anthropic.APIError as erro:
                falhou(pergunta, rep, "erro_api", f"{type(erro).__name__}: {erro}")
                return
            linha = _linha(pergunta, rep, variante, r, documento)
            gravar(arquivo_resultados, linha)
            resumo.feitos += 1
            resumo.custo_usd += linha["custo_usd"]

    if pendentes and variante.cache:
        await uma(*pendentes[0])
        pendentes = pendentes[1:]
    await asyncio.gather(*(uma(p, r) for p, r in pendentes))
    return resumo


def renotar(pasta_variante: Path, perguntas: Iterable[Pergunta]) -> int:
    """Recalcula acerto e citação das respostas gravadas com o gabarito atual, sem chamar a API.

    Serve para corrigir uma chave do gabarito que rejeitou uma resposta certa. Devolve quantas
    notas mudaram. Respostas de perguntas que não existem mais no gabarito ficam como estão.
    """
    arquivo = pasta_variante / "resultados.jsonl"
    por_id = {p.id: p for p in perguntas}
    linhas = [json.loads(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines() if linha.strip()]
    mudou = 0
    for linha in linhas:
        pergunta = por_id.get(linha["id"])
        if pergunta is None or linha["status"] != "ok":
            continue
        acerto = acertou(pergunta, linha["encontrado"], linha["resposta"])
        citacao = citou(pergunta, linha["secoes"])
        gabarito = " ; ".join(" | ".join(g) for g in pergunta.chaves) or "(fora do documento)"
        if (acerto, citacao, gabarito) != (linha["acerto"], linha["citacao"], linha["gabarito"]):
            mudou += acerto != linha["acerto"]
            linha.update(acerto=acerto, citacao=citacao, gabarito=gabarito)
    arquivo.write_text("".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in linhas), encoding="utf-8")
    return mudou
