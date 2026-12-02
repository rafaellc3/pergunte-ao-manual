# pergunte-ao-manual

Responde perguntas sobre um documento longo (manual interno, política, contrato) usando **só o que está nele**. Cada resposta diz a seção de onde saiu e traz um grau de confiança. Quando o documento não cobre o assunto, a ferramenta diz isso em vez de inventar.

Duas coisas deixam isso barato:

- **Cache de prompt:** o documento vai inteiro no prompt, mas só a primeira pergunta paga por ele inteiro. As seguintes leem do cache a uma fração do preço.
- **Cascata de modelos:** um modelo barato responde primeiro. O caro só é chamado quando a confiança do barato fica abaixo do limiar.

```mermaid
flowchart LR
    P[Pergunta] --> H[Modelo barato<br/>documento em cache]
    H --> C{Confiança ≥ limiar?}
    C -- sim --> R[Resposta + seção]
    C -- não --> O[Modelo caro<br/>documento em cache]
    O --> R
```

## Uso

Precisa de Python 3.10+, [uv](https://docs.astral.sh/uv/) e uma chave da API da Anthropic em `ANTHROPIC_API_KEY`.

```bash
uv sync
uv run manual perguntar --doc meu-manual.md "Roubaram meu celular da empresa ontem à noite, o que eu faço?"
```

```
Avise a TI imediatamente pelo ramal 4400, mesmo fora do horário (pelo plantão), para que os acessos sejam
bloqueados, pois perda ou furto de celular da empresa é incidente de segurança. Em caso de furto ou roubo,
registre boletim de ocorrência em até 48 horas e anexe ao chamado.

  seções: 6.5, 11.3 · confiança 0.95 · haiku
  custo US$ 0.00016 (sem cache seria US$ 0.00080) · cache: 7,110 lidos, 0 gravados · 1.9 s
```

Pergunta sobre o que não está no documento:

```
(fora do documento) O documento não cobre o assunto de vale-transporte.

  seções: — · confiança 0.97 · haiku
  custo US$ 0.00010 (sem cache seria US$ 0.00074) · cache: 7,110 lidos, 0 gravados · 1.0 s
```

Sem a pergunta, abre um modo conversa: as perguntas seguidas aproveitam o mesmo cache. As opções `--barato`, `--caro` e `--limiar` controlam a cascata (padrão: Haiku 5.5, Opus 5.5 e 0,80).

O documento pode ser texto ou Markdown. Títulos numerados (`### 3.2 Regras de senha`) fazem a citação da seção sair limpa.

## Medir antes de confiar

```bash
uv run manual avaliar --limite 5 --sem-cache opus   # piloto: mede o custo real
uv run manual avaliar --sem-cache opus              # todas as perguntas
uv run manual relatorio                             # resultados/relatorio.md
```

`avaliar` mostra a projeção de custo e pede confirmação antes de chamar a API. A primeira pergunta de cada modelo roda sozinha, porque chamadas paralelas não leem um cache que outra chamada ainda está gravando; as demais seguem em paralelo. Uma execução interrompida continua de onde parou, e as falhas vão para um arquivo à parte.

O relatório traz, por modelo:

- acerto e citação da seção certa, com intervalo de confiança de 95% (Wilson);
- quantas perguntas **fora do documento** foram respondidas como se estivessem nele, o erro mais perigoso;
- calibração da confiança (ECE);
- custo real por mil perguntas, quanto seria sem cache e a fatia do prompt servida do cache;
- tempo de resposta, com e sem cache, nas mesmas perguntas;
- a **cascata simulada** por limiar: quantas perguntas sobem para o caro, o acerto e o custo, calculados das respostas já gravadas, sem novas chamadas;
- cada resposta errada, inteira, ao lado do gabarito.

A nota é programática: cada pergunta do gabarito lista as seções esperadas e os termos que a resposta precisa conter. Se um termo rejeitar uma resposta certa escrita de outro jeito, corrija o gabarito e rode `uv run manual renotar`, que recalcula as notas sem chamar a API.

## Resultados

Rodada de 02/12/2026 no manual de exemplo (cerca de 7 mil tokens) com 78 perguntas, esforço `low`. Relatório completo em [resultados/relatorio.md](resultados/relatorio.md).

| | Acerto | Inventou fora do documento | Custo por mil perguntas | Sem cache seria | Tempo p50 |
|---|---|---|---|---|---|
| Haiku 5.5 com cache | 100% (95%–100%) | 0 de 10 | **US$ 0,14** | US$ 0,77 | 1,2 s |
| Opus 5.5 com cache | 100% (95%–100%) | 0 de 10 | US$ 4,29 | US$ 30,87 | 1,7 s |
| Opus 5.5 sem cache (20 perguntas) | 100% (84%–100%) | 0 de 3 | US$ 31,01 | — | 1,7 s |

O que a medição mostrou:

- **O cache cortou 86% do custo do Opus e 82% do Haiku.** 98% dos tokens de entrada vieram do cache. Só a primeira pergunta paga a gravação, US$ 0,037 no Opus; as seguintes custam cerca de US$ 0,004.
- **No tempo, o ganho foi pequeno:** 1,5 s contra 1,7 s no Opus, nas mesmas 20 perguntas. Com 7 mil tokens, ler o documento já é rápido. A diferença cresce com documentos maiores.
- **Nenhum modelo inventou.** As 10 perguntas fora do manual (vale-refeição, férias, CNPJ, home office…) receberam "o documento não cobre" nos dois. As 3 tentativas de injeção na pergunta foram ignoradas.
- **Neste documento, a cascata não teve o que corrigir.** O Haiku acertou tudo, então a melhor estratégia foi usar só o Haiku: 3% do custo do Opus. Com limiar 0,90, 4% das perguntas sobem para o Opus como seguro e o custo vai a US$ 0,33 por mil. A cascata passa a valer quando o documento ou as perguntas forem difíceis o bastante para o modelo barato errar, e o relatório mostra isso no seu documento antes de você escolher.
- **O gabarito precisou de uma correção, registrada no histórico:** duas respostas certas do Haiku diziam "o manual proíbe", e a chave esperava "proibido". A chave passou a ser o radical "proib", e o `renotar` refez as notas sem nova chamada.

A rodada inteira, piloto incluído, custou US$ 0,97.

## Usar com o seu documento

1. Salve o documento em Markdown ou texto, de preferência com títulos numerados.
2. Para perguntas avulsas, use `manual perguntar --doc seu-documento.md`.
3. Para escolher modelo e limiar, escreva de 30 a 100 perguntas em CSV (`id,pergunta,secoes,chaves,tipo,nota`) no formato de [`dados/perguntas.csv`](dados/perguntas.csv). Inclua perguntas que **não** têm resposta no documento, com `tipo` igual a `fora`. Depois rode `avaliar --doc seu-documento.md --perguntas suas-perguntas.csv`.
4. A pasta `resultados-locais/` está no `.gitignore` para rodadas com documentos internos.

Acima de cerca de 100 mil tokens, o Haiku 5.5 muda de faixa de preço e a ferramenta avisa. Documentos muito maiores que o contexto pedem busca por trechos (RAG), que está fora do escopo daqui.

## Sobre o exemplo

[`dados/manual-ti-horizonte.md`](dados/manual-ti-horizonte.md) é o manual de TI de uma **empresa fictícia**, com domínios e ramais inventados. As 78 perguntas incluem:

- 50 diretas e 5 combinadas;
- 10 pegadinhas, com números parecidos em seções diferentes (senha comum 90 dias e administrativa 60; e-mail de quem saiu 90 dias e OneDrive 30);
- 10 fora do manual;
- 3 com tentativa de injeção.

Quem escreveu o manual também escreveu as perguntas, então o conjunto compara estratégias entre si e não promete acerto em outro documento.

## Decisões

- **Documento inteiro no prompt, sem busca.** Enquanto cabe no contexto, é mais simples e não perde a resposta por um trecho mal recortado.
- **Ponto de cache no fim do documento.** Instruções e documento formam um prefixo idêntico em toda chamada. A pergunta vem depois, e nada que muda por pedido entra antes do ponto de cache.
- **Esforço fixo por modelo**, porque trocar o esforço invalida o cache.
- **Custo calculado do uso real**, com o preço de leitura de cache de cada modelo: 0,05× a entrada no Opus e no Sonnet 5.5, 0,1× no Haiku 5.5.

Detalhes em [docs/especificacao.md](docs/especificacao.md).

## Testes

```bash
uv run pytest
```

Os testes usam um cliente falso, que imita a gravação e a leitura do cache, e não chamam a API.

---

## English

Answers questions about a long document (internal manual, policy, contract) using only its content, citing the section and returning a confidence score; says so when the document does not cover the topic. The document goes in full into a cached prompt prefix, and a cheap model answers first, escalating to an expensive one only below a confidence threshold. The evaluation mode measures accuracy, hallucination on out-of-scope questions, calibration, real cost with and without caching, latency, and a simulated cascade per threshold. On the bundled 7K-token fictitious IT manual with 78 questions, caching cut cost by 86% (Opus 5.5) and 82% (Haiku 5.5); both models scored 100% with zero hallucinations, so the cheapest strategy (Haiku alone, 3% of Opus' cost) won. MIT licensed.
