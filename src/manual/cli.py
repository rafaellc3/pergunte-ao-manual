"""Linha de comando: `manual perguntar`, `manual avaliar` e `manual relatorio`."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from .avaliacao import Variante, avaliar, renotar
from .cascata import perguntar
from .dados import Pergunta, ler_perguntas
from .documento import Documento, ler_documento
from .precos import PRECOS, apelido, resolver_modelo
from .relatorio import gerar

ESFORCOS = ("low", "medium", "high", "xhigh", "max")
DOC_PADRAO = "dados/manual-ti-horizonte.md"


def _cliente():
    import anthropic

    return anthropic.AsyncAnthropic(max_retries=4)


def _modelo(nome: str) -> str:
    modelo = resolver_modelo(nome)
    if modelo not in PRECOS:
        raise SystemExit(f"Modelo desconhecido: {nome}. Use haiku, sonnet, opus ou um id da tabela de preços.")
    return modelo


# --------------------------------------------------------------------------- perguntar


def _mostrar(resultado, limiar: float) -> None:
    r = resultado.final
    if r.truncada:
        print("A resposta foi cortada pelo limite de tokens.")
        return
    print()
    print(r.resposta if r.encontrado else f"(fora do documento) {r.resposta}")
    secoes = ", ".join(r.secoes) or "—"
    caminho = " → ".join(apelido(t.modelo_pedido) for t in resultado.tentativas)
    motivo = f", subiu porque a confiança ficou abaixo de {limiar:.2f}" if len(resultado.tentativas) > 1 else ""
    if resultado.falhas:
        motivo = f", subiu por falha ({'; '.join(resultado.falhas)})"
    lido = sum(t.uso.get("cache_read_input_tokens") or 0 for t in resultado.tentativas)
    gravado = sum(t.uso.get("cache_creation_input_tokens") or 0 for t in resultado.tentativas)
    print(f"\n  seções: {secoes} · confiança {r.confianca:.2f} · {caminho}{motivo}")
    print(
        f"  custo US$ {resultado.custo_usd:.5f} (sem cache seria US$ {resultado.custo_sem_cache_usd:.5f}) · "
        f"cache: {lido:,} lidos, {gravado:,} gravados · {sum(t.latencia_s for t in resultado.tentativas):.1f} s"
    )


async def _perguntar(args: argparse.Namespace) -> int:
    documento = ler_documento(args.doc)
    barato, caro = _modelo(args.barato), _modelo(args.caro)
    cliente = _cliente()

    async def uma(texto: str) -> None:
        resultado = await perguntar(
            cliente, documento, texto, barato=barato, caro=caro, limiar=args.limiar, esforco=args.esforco
        )
        _mostrar(resultado, args.limiar)

    if args.pergunta:
        await uma(args.pergunta)
        return 0

    print(f"Perguntas sobre {documento.nome} (~{documento.tokens_estimados:,} tokens). Linha vazia encerra.")
    while True:
        try:
            texto = input("\n> ").strip()
        except EOFError:
            break
        if not texto:
            break
        await uma(texto)
    return 0


# --------------------------------------------------------------------------- avaliar


def _amostra(perguntas: list[Pergunta], limite: int | None) -> list[Pergunta]:
    """Amostra espalhada pelo conjunto, que vem agrupado por tipo."""
    if not limite or limite >= len(perguntas):
        return perguntas
    passo = len(perguntas) / limite
    return [perguntas[int(i * passo)] for i in range(limite)]


def _custos_medidos(pasta: Path, variante: Variante) -> list[float]:
    arquivo = pasta / variante.nome / "resultados.jsonl"
    if not arquivo.exists():
        return []
    return [json.loads(linha)["custo_usd"] for linha in arquivo.open(encoding="utf-8") if linha.strip()]


def estimar(custos: list[float], n: int, *, cache: bool) -> float:
    """Projeção para n perguntas a partir do que já foi medido.

    Com cache, só uma pergunta paga a gravação (a mais cara); as outras custam a mediana.
    """
    ordenados = sorted(custos)
    mediana = ordenados[len(ordenados) // 2]
    if cache and n > 0:
        return ordenados[-1] + mediana * (n - 1)
    return mediana * n


def _variantes(args: argparse.Namespace) -> list[Variante]:
    variantes = [Variante(_modelo(m), args.esforco, True) for m in args.modelos.split(",") if m.strip()]
    if args.sem_cache:
        variantes += [Variante(_modelo(m), args.esforco, False) for m in args.sem_cache.split(",") if m.strip()]
    return variantes


async def _avaliar(args: argparse.Namespace) -> int:
    documento: Documento = ler_documento(args.doc)
    todas = ler_perguntas(args.perguntas)
    pasta = Path(args.resultados)
    variantes = _variantes(args)
    planos = []
    for v in variantes:
        limite = args.limite
        if not v.cache and args.limite_sem_cache:
            limite = min(args.limite_sem_cache, args.limite or args.limite_sem_cache)
        planos.append((v, _amostra(todas, limite)))

    print(f"Documento {documento.nome}: ~{documento.tokens_estimados:,} tokens. Plano:")
    total_estimado, sem_medicao = 0.0, False
    for v, perguntas in planos:
        custos = _custos_medidos(pasta, v)
        n = len(perguntas) * args.repeticoes
        if not custos:
            sem_medicao = True
            print(f"  {v.nome}: {n} perguntas, custo ainda não medido")
        else:
            estimado = estimar(custos, n, cache=v.cache)
            total_estimado += estimado
            print(f"  {v.nome}: {n} perguntas, ~US$ {estimado:.2f} (medido em {len(custos)} perguntas)")
    if sem_medicao and not args.limite:
        print("  Dica: rode antes com --limite 5 para medir o custo real por pergunta.")
    if not sem_medicao:
        print(f"  Total estimado (sem descontar o que já está gravado): ~US$ {total_estimado:.2f}")

    if not args.sim:
        resposta = input("Rodar? Isto chama a API e tem custo. [s/N] ").strip().lower()
        if resposta not in ("s", "sim"):
            print("Nada foi rodado.")
            return 1

    cliente = _cliente()
    for v, perguntas in planos:
        resumo = await avaliar(
            cliente, documento, perguntas, v, pasta, repeticoes=args.repeticoes, concorrencia=args.concorrencia
        )
        print(
            f"{resumo.variante}: {resumo.feitos} novas, {resumo.pulados} já gravadas, {resumo.falhas} falhas, "
            f"US$ {resumo.custo_usd:.4f} nesta execução."
        )
    print(f"Pronto. Gere o relatório com: manual relatorio --resultados {pasta}")
    return 0


# --------------------------------------------------------------------------- renotar


def _renotar(args: argparse.Namespace) -> int:
    perguntas = ler_perguntas(args.perguntas)
    pasta = Path(args.resultados)
    for variante in sorted(p for p in pasta.iterdir() if (p / "resultados.jsonl").exists()):
        print(f"{variante.name}: {renotar(variante, perguntas)} notas mudaram")
    return 0


# --------------------------------------------------------------------------- relatorio


def _relatorio(args: argparse.Namespace) -> int:
    pasta = Path(args.resultados)
    texto = gerar(pasta, barato=args.barato, caro=args.caro)
    saida = Path(args.saida) if args.saida else pasta / "relatorio.md"
    saida.write_text(texto + "\n", encoding="utf-8")
    print(f"Relatório em {saida}")
    return 0


# --------------------------------------------------------------------------- entrada


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="manual", description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("perguntar", help="responde perguntas sobre um documento, com cascata e cache")
    p.add_argument("pergunta", nargs="?", help="a pergunta; sem ela, abre o modo conversa")
    p.add_argument("--doc", default=DOC_PADRAO, help="documento em texto ou Markdown")
    p.add_argument("--barato", default="haiku")
    p.add_argument("--caro", default="opus")
    p.add_argument("--limiar", type=float, default=0.8, help="abaixo disto, pergunta também ao modelo caro")
    p.add_argument("--esforco", default="low", choices=ESFORCOS)

    a = sub.add_parser("avaliar", help="mede modelos nas perguntas com gabarito")
    a.add_argument("--doc", default=DOC_PADRAO)
    a.add_argument("--perguntas", default="dados/perguntas.csv")
    a.add_argument("--modelos", default="haiku,opus", help="modelos com cache, separados por vírgula")
    a.add_argument("--sem-cache", default="", help="modelos para rodar também sem cache, para comparar")
    a.add_argument("--limite-sem-cache", type=int, default=20, help="perguntas na rodada sem cache")
    a.add_argument("--esforco", default="low", choices=ESFORCOS)
    a.add_argument("--repeticoes", type=int, default=1)
    a.add_argument("--limite", type=int, help="usa só N perguntas, espalhadas pelo conjunto (piloto)")
    a.add_argument("--resultados", default="resultados")
    a.add_argument("--concorrencia", type=int, default=6)
    a.add_argument("--sim", action="store_true", help="não pede confirmação antes de gastar")

    n = sub.add_parser("renotar", help="recalcula as notas com o gabarito atual, sem chamar a API")
    n.add_argument("--perguntas", default="dados/perguntas.csv")
    n.add_argument("--resultados", default="resultados")

    r = sub.add_parser("relatorio", help="gera o relatório em Markdown")
    r.add_argument("--resultados", default="resultados")
    r.add_argument("--barato", help="variante barata da cascata (padrão: a de menor custo com cache)")
    r.add_argument("--caro", help="variante cara da cascata (padrão: a de maior custo com cache)")
    r.add_argument("--saida")

    args = parser.parse_args(argv)
    if args.comando == "perguntar":
        return asyncio.run(_perguntar(args))
    if args.comando == "avaliar":
        return asyncio.run(_avaliar(args))
    if args.comando == "renotar":
        return _renotar(args)
    return _relatorio(args)


if __name__ == "__main__":
    sys.exit(main())
