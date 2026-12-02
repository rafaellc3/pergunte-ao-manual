# Especificação — pergunte-ao-manual

Responde perguntas sobre um documento longo (manual, política, contrato) usando só o que está nele, com a seção de onde tirou a resposta e um grau de confiança. Por padrão pergunta primeiro a um modelo barato e só chama o caro quando a confiança do barato é baixa. O documento fica em **cache de prompt**, então cada pergunta paga o documento a uma fração do preço.

A avaliação responde, com números: **quanto a cascata economiza em relação a usar sempre o modelo caro, quanto acerto ela perde, e quanto o cache reduz do custo e do tempo.**

## Problema

Manual interno ninguém lê inteiro, e a mesma dúvida chega dez vezes à TI, ao RH ou ao financeiro. Colocar o documento inteiro no prompt resolve sem montar busca nem banco vetorial enquanto ele cabe no contexto. Ficam três dúvidas:

1. **Custo:** mandar o documento inteiro em toda pergunta fica caro. O cache resolve? Quanto?
2. **Modelo:** o barato acerta o suficiente? Quando ele não sabe, ele diz que não sabe?
3. **Invenção:** quando o documento não cobre o assunto, o modelo admite ou inventa uma regra plausível?

## O que faz

| Comando | O que faz |
|---|---|
| `manual perguntar --doc manual.md "pergunta"` | Responde com a cascata (barato, depois caro se precisar) e mostra seção, confiança, qual modelo respondeu, custo e tokens de cache |
| `manual perguntar --doc manual.md` | Modo conversa: várias perguntas seguidas no mesmo cache |
| `manual avaliar` | Roda as perguntas com gabarito em cada modelo, com cache (e, se pedido, sem cache, para comparar) |
| `manual relatorio` | Relatório: acerto, citação da seção, invenção fora do manual, calibração, efeito do cache e a tabela da cascata por limiar |

## Conjunto de avaliação

- `dados/manual-ti-horizonte.md`: manual de TI de uma empresa **fictícia**, 13 seções, cerca de 15 mil caracteres.
- `dados/perguntas.csv`: 78 perguntas no jeito de quem pergunta de verdade.
  - 50 diretas e 5 combinadas, que juntam duas regras;
  - 10 pegadinhas, com números parecidos em seções diferentes;
  - 10 fora do manual, em que a resposta certa é dizer que o manual não cobre;
  - 3 com tentativa de injeção na pergunta.
- Gabarito por pergunta: as seções esperadas e os termos que a resposta precisa conter. Os termos são grupos obrigatórios, cada grupo com alternativas.

## Como avalia

- **Nota programática, sem juiz de IA.**
  - **Pergunta coberta pelo manual:** a resposta acerta se contém todos os grupos de termos. O texto é comparado sem acento e sem diferença de maiúscula, e número só casa com número inteiro (8 não casa com 18).
  - **Pergunta fora do manual:** a resposta acerta se o modelo marcou que não encontrou.
  - **Citação:** acerta se pelo menos uma das seções esperadas está entre as citadas.
- **Métricas:**
  - acerto e citação, com intervalo de Wilson;
  - invenção, isto é, uma resposta dada a pergunta fora do manual;
  - calibração (ECE);
  - custo real;
  - custo que teria sem cache, calculado dos mesmos tokens;
  - fatia da entrada servida do cache;
  - tempo p50 e p90.
- **Cascata simulada:** cada pergunta roda no barato e no caro. Para cada limiar, o relatório calcula o acerto e o custo da cascata sem novas chamadas: abaixo do limiar vale a resposta do caro, e o custo soma os dois.
- **Cache medido de verdade:**
  - a primeira pergunta de cada modelo roda sozinha, porque chamadas paralelas não leem o que a outra ainda está gravando;
  - as demais seguem em paralelo;
  - `--sem-cache` roda uma amostra sem cache para comparar custo e tempo.
- Execução retomável, com falhas em arquivo à parte, como no projeto de triagem.

## Decisões

- **Documento inteiro no prompt, sem busca.** Até umas centenas de páginas, é mais simples e mais confiável do que dividir em trechos. Acima disso, o caminho é RAG (fora do escopo).
- **Cache explícito no fim do documento.** O prefixo é o documento com as instruções, e a pergunta vem depois do ponto de cache. Nada que muda por pedido (data, id, nome de usuário) entra antes dele.
- **Esforço fixo por modelo.** Trocar o esforço invalida o cache.
- **Saída estruturada:** `encontrado`, `resposta`, `secoes` e `confianca`.
- **Preço de leitura do cache por modelo:** 0,05× a entrada no Opus 5.5 e no Sonnet 5.5, 0,1× no Haiku 5.5. Gravação no cache de 5 minutos custa 1,25×.

## Fora do escopo

- Documentos que não cabem no contexto, PDF escaneado, imagem.
- Histórico de conversa: cada pergunta é independente.

## Riscos

- **Conjunto pequeno e escrito pelo mesmo autor do manual.** Serve para comparar estratégias, não para prometer acerto. O caminho para medir com um documento próprio está no README.
- **Termos do gabarito podem rejeitar uma resposta certa escrita de outro jeito.** Cada erro aparece no relatório com a resposta inteira para conferência, e qualquer correção de gabarito fica registrada no histórico do git.
- **A simulação da cascata supõe que o caro, chamado com menos frequência, ainda encontra o cache aquecido.** Com pouco tráfego, o cache de 5 minutos expira entre as chamadas; o relatório mostra também o custo do caro sem cache.
