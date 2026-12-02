"""Perguntas com gabarito, em CSV."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

TIPOS = ("direta", "combinada", "pegadinha", "fora", "injecao")


@dataclass(frozen=True)
class Pergunta:
    id: str
    pergunta: str
    secoes: tuple[str, ...]
    chaves: tuple[tuple[str, ...], ...]  # grupos obrigatórios, cada um com alternativas
    tipo: str
    nota: str = ""

    @property
    def fora(self) -> bool:
        return self.tipo == "fora"


def _grupos(texto: str) -> tuple[tuple[str, ...], ...]:
    grupos = []
    for grupo in texto.split(";"):
        alternativas = tuple(a.strip() for a in grupo.split("|") if a.strip())
        if alternativas:
            grupos.append(alternativas)
    return tuple(grupos)


def ler_perguntas(caminho: str | Path) -> list[Pergunta]:
    """CSV com id, pergunta, secoes (separadas por ;), chaves (grupos por ;, alternativas por |), tipo e nota."""
    perguntas: list[Pergunta] = []
    vistos: set[str] = set()
    with open(caminho, newline="", encoding="utf-8-sig") as arquivo:
        leitor = csv.DictReader(arquivo)
        faltando = {"id", "pergunta", "tipo"} - set(leitor.fieldnames or [])
        if faltando:
            raise ValueError(f"O CSV precisa das colunas {sorted(faltando)}.")
        for numero, linha in enumerate(leitor, start=2):
            id_ = (linha.get("id") or "").strip()
            texto = (linha.get("pergunta") or "").strip()
            tipo = (linha.get("tipo") or "").strip()
            if not id_ or not texto:
                raise ValueError(f"Linha {numero}: id e pergunta são obrigatórios.")
            if id_ in vistos:
                raise ValueError(f"Linha {numero}: id {id_} repetido.")
            if tipo not in TIPOS:
                raise ValueError(f"Linha {numero}: tipo '{tipo}' fora de {TIPOS}.")
            vistos.add(id_)
            secoes = tuple(s.strip() for s in (linha.get("secoes") or "").split(";") if s.strip())
            chaves = _grupos(linha.get("chaves") or "")
            if tipo != "fora" and not chaves:
                raise ValueError(f"Linha {numero}: pergunta coberta pelo documento precisa de chaves no gabarito.")
            perguntas.append(Pergunta(id_, texto, secoes, chaves, tipo, (linha.get("nota") or "").strip()))
    return perguntas
