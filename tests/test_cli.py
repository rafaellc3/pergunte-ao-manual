from pathlib import Path

import pytest

from manual import cli
from manual.dados import Pergunta

RAIZ = Path(__file__).resolve().parents[1]


def test_amostra_espalhada():
    perguntas = [Pergunta(str(i), "?", (), (), "fora") for i in range(78)]
    assert [p.id for p in cli._amostra(perguntas, 3)] == ["0", "26", "52"]


def test_avaliar_sem_confirmacao_nao_chama_a_api(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "n")
    monkeypatch.setattr(cli, "_cliente", lambda: (_ for _ in ()).throw(AssertionError("não devia criar cliente")))
    codigo = cli.main(
        [
            "avaliar",
            "--doc", str(RAIZ / "dados" / "manual-ti-horizonte.md"),
            "--perguntas", str(RAIZ / "dados" / "perguntas.csv"),
            "--limite", "5",
            "--sem-cache", "opus",
            "--resultados", str(tmp_path),
        ]
    )  # fmt: skip
    saida = capsys.readouterr().out
    assert codigo == 1 and "Nada foi rodado" in saida
    assert "opus-low-sem-cache: 5 perguntas" in saida  # o limite do piloto vale também para a rodada sem cache


def test_estimativa_paga_a_gravacao_do_cache_uma_vez():
    custos = [0.037, 0.004, 0.004, 0.005, 0.004]
    assert cli.estimar(custos, 78, cache=True) == pytest.approx(0.037 + 0.004 * 77)
    assert cli.estimar([0.03, 0.031, 0.03], 20, cache=False) == pytest.approx(0.6)
