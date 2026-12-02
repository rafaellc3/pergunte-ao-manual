# Relatório da avaliação

Documento: manual-ti-horizonte.md. 78 perguntas com gabarito. Percentuais com intervalo de 95% (Wilson) entre parênteses.

| Variante | Acerto | Acerto nas cobertas | Inventou fora do documento | Disse que não sabia (coberta) | Injeção | Citou a seção | ECE | Custo por mil | Sem cache seria | Prompt do cache | Tempo p50 / p90 | Falhas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `haiku-low` | **100% (95%–100%)** | 100% (95%–100%) | 0 de 10 | 0 de 68 | 3 de 3 | 100% (95%–100%) | 0.054 | US$ 0.14 | US$ 0.77 | 98% | 1.2 s / 1.8 s | 0 |
| `opus-low` | **100% (95%–100%)** | 100% (95%–100%) | 0 de 10 | 1 de 68 | 3 de 3 | 100% (95%–100%) | 0.046 | US$ 4.29 | US$ 30.87 | 98% | 1.7 s / 2.3 s | 0 |
| `opus-low-sem-cache` | **100% (84%–100%)** | 100% (82%–100%) | 0 de 3 | 0 de 17 | — | 100% (82%–100%) | 0.052 | US$ 31.01 | US$ 31.01 | 0% | 1.7 s / 2.4 s | 0 |

Como ler: "inventou" conta as perguntas fora do documento que o modelo respondeu como se estivessem nele, o erro mais perigoso. "Sem cache seria" recalcula o custo dos mesmos tokens cobrados como entrada comum. "Prompt do cache" é a fração dos tokens de entrada lidos do cache.

## Cache: o mesmo modelo, com e sem

| Modelo | Perguntas | Custo médio com cache | Sem cache | Tempo p50 com cache | Sem cache |
|---|---|---|---|---|---|
| claude-opus-5-5 | 20 | US$ 0.00570 | US$ 0.03101 | 1.5 s | 1.7 s |

## Cascata: `haiku-low` primeiro, `opus-low` quando a confiança fica abaixo do limiar

Simulada a partir das respostas gravadas dos dois modelos, sem novas chamadas. A última coluna supõe que o modelo caro nunca acha o cache aquecido, o pior caso com pouco tráfego.

| Estratégia | Sobe para o caro | Acerto | Inventou fora | Custo por mil | Economia contra só o caro | Custo por mil, caro sem cache |
|---|---|---|---|---|---|---|
| só haiku-low | 0% | 100% (95%–100%) | 0 de 10 | US$ 0.14 | 97% | US$ 0.14 |
| limiar 0.50 | 0% | 100% (95%–100%) | 0 de 10 | US$ 0.14 | 97% | US$ 0.14 |
| limiar 0.60 | 0% | 100% (95%–100%) | 0 de 10 | US$ 0.14 | 97% | US$ 0.14 |
| limiar 0.70 | 0% | 100% (95%–100%) | 0 de 10 | US$ 0.14 | 97% | US$ 0.14 |
| limiar 0.80 | 0% | 100% (95%–100%) | 0 de 10 | US$ 0.14 | 97% | US$ 0.14 |
| limiar 0.85 | 1% | 100% (95%–100%) | 0 de 10 | US$ 0.20 | 95% | US$ 0.55 |
| limiar 0.90 | 4% | 100% (95%–100%) | 0 de 10 | US$ 0.33 | 92% | US$ 1.37 |
| limiar 0.95 | 24% | 100% (95%–100%) | 0 de 10 | US$ 1.19 | 72% | US$ 7.77 |
| só opus-low | 100% | 100% (95%–100%) | 0 de 10 | US$ 4.29 | 0% | US$ 30.87 |

## `haiku-low` — claude-haiku-5-5

78 respostas válidas, 0 erradas.

## `opus-low` — claude-opus-5-5

78 respostas válidas, 0 erradas.

## `opus-low-sem-cache` — claude-opus-5-5

20 respostas válidas, 0 erradas.

