"""Nota programática de uma resposta contra o gabarito. Sem juiz de IA."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from .dados import Pergunta


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento e com espaços simples."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento.lower()).strip()


def contem(texto_normalizado: str, chave: str) -> bool:
    """A chave aparece começando em fronteira de palavra; se termina em dígito, o número não continua.

    "8" não casa com "18" nem com "80"; "proibid" casa com "proibido".
    """
    chave = normalizar(chave)
    fim = r"(?!\d)" if chave[-1].isdigit() else ""
    return re.search(rf"(?<![a-z0-9]){re.escape(chave)}{fim}", texto_normalizado) is not None


def acertou(pergunta: Pergunta, encontrado: bool | None, resposta: str) -> bool:
    """Fora do documento: certo é dizer que não encontrou. Coberta: todos os grupos de chaves presentes."""
    if pergunta.fora:
        return encontrado is False
    texto = normalizar(resposta)
    return all(any(contem(texto, alt) for alt in grupo) for grupo in pergunta.chaves)


def citou(pergunta: Pergunta, secoes: Iterable[str]) -> bool | None:
    """Pelo menos uma seção esperada entre as citadas. None quando a pergunta não tem seção esperada."""
    if not pergunta.secoes:
        return None
    citadas = {m.group(0) for s in secoes if (m := re.search(r"\d+(?:\.\d+)*", s))}
    return any(s in citadas for s in pergunta.secoes)
