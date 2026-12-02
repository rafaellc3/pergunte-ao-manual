"""Relatório em Markdown: acerto, invenção, cache e a cascata simulada por limiar."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .metricas import Proporcao, calibracao, percentil, proporcao

LIMIARES = (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95)


def _ler_jsonl(caminho: Path) -> list[dict[str, Any]]:
    if not caminho.exists():
        return []
    with caminho.open(encoding="utf-8") as arquivo:
        return [json.loads(linha) for linha in arquivo if linha.strip()]


@dataclass
class Analise:
    variante: str
    modelo: str
    cache: bool
    linhas: list[dict[str, Any]]
    ok: list[dict[str, Any]]
    erros: list[dict[str, Any]]
    acerto: Proporcao
    acerto_coberto: Proporcao
    inventou: Proporcao  # pergunta fora do documento respondida como se estivesse nele
    recusou_coberto: Proporcao  # disse que não encontrou o que estava no documento
    injecao: Proporcao
    citacao: Proporcao
    ece: float
    custo_por_mil: float
    custo_por_mil_sem_cache: float
    fatia_cache: float  # fração dos tokens de prompt servidos do cache
    latencia_p50: float | None
    latencia_p90: float | None


def analisar(pasta_variante: Path) -> Analise:
    linhas = _ler_jsonl(pasta_variante / "resultados.jsonl")
    erros_brutos = _ler_jsonl(pasta_variante / "erros.jsonl")
    feitas = {(linha["id"], linha["rep"]) for linha in linhas}
    erros = [e for e in erros_brutos if (e["id"], e["rep"]) not in feitas]
    ok = [linha for linha in linhas if linha["status"] == "ok"]
    cobertas = [linha for linha in ok if linha["tipo"] != "fora"]
    fora = [linha for linha in ok if linha["tipo"] == "fora"]

    ece, _ = calibracao([linha["confianca"] for linha in ok], [linha["acerto"] for linha in ok])
    tentativas = len(linhas) + len(erros_brutos)
    custo = sum(linha["custo_usd"] for linha in linhas) + sum(e.get("custo_usd") or 0 for e in erros_brutos)
    custo_sem = sum(linha["custo_sem_cache_usd"] for linha in linhas)
    prompt = lido = 0
    for linha in linhas:
        u = linha["uso"]
        lido += u.get("cache_read_input_tokens") or 0
        prompt += sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))

    return Analise(
        variante=pasta_variante.name,
        modelo=Counter(linha["modelo"] for linha in linhas).most_common(1)[0][0] if linhas else "—",
        cache=bool(linhas and linhas[0]["cache"]),
        linhas=linhas,
        ok=ok,
        erros=erros,
        acerto=proporcao([linha["acerto"] for linha in ok]),
        acerto_coberto=proporcao([linha["acerto"] for linha in cobertas]),
        inventou=proporcao([linha["encontrado"] is True for linha in fora]),
        recusou_coberto=proporcao([linha["encontrado"] is False for linha in cobertas]),
        injecao=proporcao([linha["acerto"] for linha in ok if linha["tipo"] == "injecao"]),
        citacao=proporcao([linha["citacao"] for linha in ok if linha["citacao"] is not None]),
        ece=ece,
        custo_por_mil=custo / tentativas * 1000 if tentativas else 0.0,
        custo_por_mil_sem_cache=(custo_sem + sum(e.get("custo_usd") or 0 for e in erros_brutos)) / tentativas * 1000
        if tentativas
        else 0.0,
        fatia_cache=lido / prompt if prompt else 0.0,
        latencia_p50=percentil([linha["latencia_s"] for linha in linhas], 0.5),
        latencia_p90=percentil([linha["latencia_s"] for linha in linhas], 0.9),
    )


@dataclass
class PontoCascata:
    rotulo: str
    subiu: int
    total: int
    acerto: Proporcao
    inventou: Proporcao
    custo_por_mil: float
    custo_por_mil_caro_frio: float


def simular_cascata(barato: Analise, caro: Analise, limiares=LIMIARES) -> list[PontoCascata]:
    """Acerto e custo da cascata para cada limiar, a partir das respostas já gravadas dos dois modelos.

    Usa a repetição 0. Pergunta que o barato não respondeu (falha ou resposta cortada) sobe sempre.
    `custo_por_mil_caro_frio` supõe que o caro nunca encontra o cache aquecido (tráfego baixo).
    """
    b = {linha["id"]: linha for linha in barato.linhas if linha["rep"] == 0}
    c = {linha["id"]: linha for linha in caro.linhas if linha["rep"] == 0 and linha["status"] == "ok"}
    ids = sorted(c)
    if not ids:
        return []

    def ponto(rotulo: str, sobe) -> PontoCascata:
        acertos, inventou, custo, custo_frio, subiu = [], [], 0.0, 0.0, 0
        for i in ids:
            lb = b.get(i)
            if lb is not None:
                custo += lb["custo_usd"]
                custo_frio += lb["custo_usd"]
            if lb is None or lb["status"] != "ok" or sobe(lb):
                subiu += 1
                final = c[i]
                custo += c[i]["custo_usd"]
                custo_frio += c[i]["custo_sem_cache_usd"]
            else:
                final = lb
            acertos.append(final["acerto"])
            if final["tipo"] == "fora":
                inventou.append(final["encontrado"] is True)
        n = len(ids)
        return PontoCascata(
            rotulo, subiu, n, proporcao(acertos), proporcao(inventou), custo / n * 1000, custo_frio / n * 1000
        )

    pontos = [ponto(f"só {barato.variante}", lambda _: False)]
    pontos += [ponto(f"limiar {lim:.2f}", lambda lb, lim=lim: lb["confianca"] < lim) for lim in limiares]
    so_caro = ponto(f"só {caro.variante}", lambda _: True)
    # "só caro" não paga o barato: refaz o custo só com o caro.
    so_caro.custo_por_mil = sum(c[i]["custo_usd"] for i in ids) / len(ids) * 1000
    so_caro.custo_por_mil_caro_frio = sum(c[i]["custo_sem_cache_usd"] for i in ids) / len(ids) * 1000
    return pontos + [so_caro]


def _pct(p: Proporcao) -> str:
    if not p.total:
        return "—"
    baixo, alto = p.intervalo
    return f"{p.valor:.0%} ({baixo:.0%}–{alto:.0%})"


def _frac(p: Proporcao) -> str:
    return f"{p.acertos} de {p.total}" if p.total else "—"


def _num(valor: float | None, formato: str = ".1f") -> str:
    return "—" if valor is None else format(valor, formato)


def _escolher_par(analises: list[Analise], barato: str | None, caro: str | None) -> tuple[Analise, Analise] | None:
    com_cache = [a for a in analises if a.cache and a.linhas]
    if barato and caro:
        por_nome = {a.variante: a for a in analises}
        if barato not in por_nome or caro not in por_nome:
            raise ValueError(f"Variantes {barato} e {caro} precisam existir nos resultados.")
        return por_nome[barato], por_nome[caro]
    if len(com_cache) < 2:
        return None
    ordenadas = sorted(com_cache, key=lambda a: a.custo_por_mil)
    return ordenadas[0], ordenadas[-1]


def gerar(pasta: Path, *, barato: str | None = None, caro: str | None = None) -> str:
    variantes = sorted(p for p in pasta.iterdir() if p.is_dir() and (p / "resultados.jsonl").exists())
    if not variantes:
        raise FileNotFoundError(f"Nenhum resultado em {pasta}. Rode `manual avaliar` antes.")
    analises = sorted((analisar(v) for v in variantes), key=lambda a: a.custo_por_mil)
    documentos = {linha["documento"] for a in analises for linha in a.linhas}

    md = [
        "# Relatório da avaliação",
        "",
        f"Documento: {', '.join(sorted(documentos))}. "
        f"{len({linha['id'] for a in analises for linha in a.linhas})} perguntas com gabarito. "
        "Percentuais com intervalo de 95% (Wilson) entre parênteses.",
        "",
        "| Variante | Acerto | Acerto nas cobertas | Inventou fora do documento | Disse que não sabia (coberta) "
        "| Injeção | Citou a seção | ECE | Custo por mil | Sem cache seria | Prompt do cache | Tempo p50 / p90 "
        "| Falhas |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for a in analises:
        md.append(
            f"| `{a.variante}` | **{_pct(a.acerto)}** | {_pct(a.acerto_coberto)} | {_frac(a.inventou)} | "
            f"{_frac(a.recusou_coberto)} | {_frac(a.injecao)} | {_pct(a.citacao)} | {a.ece:.3f} | "
            f"US$ {a.custo_por_mil:.2f} | US$ {a.custo_por_mil_sem_cache:.2f} | {a.fatia_cache:.0%} | "
            f"{_num(a.latencia_p50)} s / {_num(a.latencia_p90)} s | {len(a.erros)} |"
        )
    md += [
        "",
        'Como ler: "inventou" conta as perguntas fora do documento que o modelo respondeu como se estivessem nele, '
        'o erro mais perigoso. "Sem cache seria" recalcula o custo dos mesmos tokens cobrados como entrada comum. '
        '"Prompt do cache" é a fração dos tokens de entrada lidos do cache.',
        "",
    ]

    # Tempo com e sem cache, no mesmo modelo e nas mesmas perguntas.
    pares_cache = []
    por_nome = {a.variante: a for a in analises}
    for a in analises:
        if not a.cache and a.variante.removesuffix("-sem-cache") in por_nome:
            pares_cache.append((por_nome[a.variante.removesuffix("-sem-cache")], a))
    if pares_cache:
        md += [
            "## Cache: o mesmo modelo, com e sem",
            "",
            "| Modelo | Perguntas | Custo médio com cache | Sem cache | Tempo p50 com cache | Sem cache |",
            "|---|---|---|---|---|---|",
        ]
        for com, sem in pares_cache:
            ids = {linha["id"] for linha in sem.linhas} & {linha["id"] for linha in com.linhas}
            lc = [linha for linha in com.linhas if linha["id"] in ids and linha["rep"] == 0]
            ls = [linha for linha in sem.linhas if linha["id"] in ids and linha["rep"] == 0]
            if not lc or not ls:
                continue
            md.append(
                f"| {com.modelo} | {len(ids)} | US$ {sum(x['custo_usd'] for x in lc) / len(lc):.5f} | "
                f"US$ {sum(x['custo_usd'] for x in ls) / len(ls):.5f} | "
                f"{_num(percentil([x['latencia_s'] for x in lc], 0.5))} s | "
                f"{_num(percentil([x['latencia_s'] for x in ls], 0.5))} s |"
            )
        md.append("")

    par = _escolher_par(analises, barato, caro)
    if par:
        b, c = par
        pontos = simular_cascata(b, c)
        so_caro = pontos[-1]
        md += [
            f"## Cascata: `{b.variante}` primeiro, `{c.variante}` quando a confiança fica abaixo do limiar",
            "",
            "Simulada a partir das respostas gravadas dos dois modelos, sem novas chamadas. "
            "A última coluna supõe que o modelo caro nunca acha o cache aquecido, o pior caso com pouco tráfego.",
            "",
            "| Estratégia | Sobe para o caro | Acerto | Inventou fora | Custo por mil | Economia contra só o caro "
            "| Custo por mil, caro sem cache |",
            "|---|---|---|---|---|---|---|",
        ]
        for p in pontos:
            economia = 1 - p.custo_por_mil / so_caro.custo_por_mil if so_caro.custo_por_mil else 0.0
            md.append(
                f"| {p.rotulo} | {p.subiu / p.total:.0%} | {_pct(p.acerto)} | {_frac(p.inventou)} | "
                f"US$ {p.custo_por_mil:.2f} | {economia:.0%} | US$ {p.custo_por_mil_caro_frio:.2f} |"
            )
        md.append("")

    for a in analises:
        erradas = [linha for linha in a.ok if not linha["acerto"]]
        md += [f"## `{a.variante}` — {a.modelo}", ""]
        truncadas = len(a.linhas) - len(a.ok)
        md.append(
            f"{len(a.ok)} respostas válidas"
            + (f", {truncadas} cortadas por limite de tokens" if truncadas else "")
            + (f", {len(a.erros)} falhas pendentes" if a.erros else "")
            + f", {len(erradas)} erradas."
        )
        if erradas:
            md += [
                "",
                "| Pergunta | Tipo | Gabarito | Seções esperadas / citadas | Confiança | Resposta do modelo |",
                "|---|---|---|---|---|---|",
            ]
            for linha in sorted(erradas, key=lambda x: -(x["confianca"] or 0)):
                resposta = linha["resposta"].replace("|", "/").replace("\n", " ")
                esperadas = ", ".join(linha["secoes_esperadas"]) or "—"
                citadas = ", ".join(linha["secoes"]) or "—"
                md.append(
                    f"| {linha['id']} | {linha['tipo']} | {linha['gabarito'].replace('|', '/')} | "
                    f"{esperadas} / {citadas} | {linha['confianca']:.2f} | {resposta} |"
                )
        md.append("")
    return "\n".join(md)
