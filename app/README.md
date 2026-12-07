# Crivo: recomendador interativo de filmes (v1)

Interface em Streamlit que sugere **um filme por vez** da base limpa
(`../dados/filmes_limpos.csv`, 33.125 filmes com gênero), ordenado pela **nota
ponderada pelos votos** e reordenado a cada resposta por **atualização
bayesiana** das preferências.

## Como rodar
```bash
cd app
pip install -r requirements.txt
streamlit run app.py          # abre em http://localhost:8501
python simular.py             # testes com perfis simulados (~40 s)
```
A base é lida de `../dados/filmes_limpos.csv`; para outro caminho, defina `CRIVO_CSV`.
Filtro de streaming (opcional): `export TMDB_READ_TOKEN='...'` antes de rodar (ver abaixo).
Testes do módulo de streaming, sem rede: `python -m pytest test_streaming.py -q`.

## Arquivos
| Arquivo | O que faz |
|---|---|
| `app.py` | Interface: perguntas na barra lateral, card do filme, botões Aceito / Quero outro, painel "o que o Crivo aprendeu" (priori × posteriori). |
| `dados.py` | Carrega a base, calcula WR, categoria e percentis; filtros das perguntas. |
| `estatistica.py` | WR, **cortes** de obra-prima/entretenimento e percentis por gênero. Lê `../dados/cortes.json` (gerado pela análise); sem ele, calcula cortes provisórios. |
| `bayes.py` | Aprendizado das preferências pelo Teorema de Bayes e reordenação (abaixo). |
| `recomendador.py` | Sessão: filtros + ranking + próxima sugestão + justificativa em uma frase. |
| `streaming.py` | **Módulo opcional** (TMDB, watch providers BR): cliente com novas tentativas, cache em disco e filtro. Desligado sem credencial. |
| `test_streaming.py` | 15 testes do `streaming.py` com respostas simuladas da API (sem rede, sem chave). |
| `simular.py` | Usuários-robô para testar o sistema; saída em `resultado_simulacao.txt`. |

## Fluxo
1. **Perguntas**: gênero (um ou mais; vazio = qualquer), década (idem), tempo
   disponível (duração ≤ limite), obra-prima / entretenimento / tanto faz,
   streamings (só com credencial do TMDB). Esses são filtros **duros**.
2. **Ranking inicial**: z(WR) entre os candidatos que passaram nos filtros.
3. **Sugestão** do 1º da fila, com justificativa estatística, por exemplo:
   > Nota 8,5 no IMDb, melhor que 99% dos 4.049 filmes de Terror da base. Teve 998 mil
   > votos (mais que 99% dos filmes), então essa nota é confiável. É uma obra-prima:
   > está entre os 10% mais bem avaliados.

   Depois de algumas respostas, a frase ganha o motivo bayesiano ("Subiu na fila porque
   filmes dos anos 70 aparecem 1,3x mais nos seus aceites do que na base"). O motivo
   nunca cita o que o próprio filtro fixou (ex.: "obras-primas" quando só se pediu obra-prima).
4. **Aceito / Quero outro** → atualização bayesiana → reordenação → próximo filme.
5. **Nova rodada**: mudar as perguntas e clicar em Começar de novo. Com "Usar perfil
   cinematográfico" desligado (padrão), a rodada aprende do zero; ligado, herda o que o
   Crivo aprendeu, a lista e os filmes já vistos (`Sessao.herdar`). O perfil fica só na
   aba do navegador: recarregar a página zera tudo. "Limpar filtros" volta as perguntas
   ao padrão sem mexer na rodada em andamento.

## Filtro de streaming (TMDB)

**Configurar.** Em themoviedb.org → *Configurações → API*, copie o **Token de
Leitura da API** (v4, começa com `eyJ`) e exporte no terminal onde vai rodar o app:

```bash
export TMDB_READ_TOKEN='seu_token'      # macOS/Linux (vale só para esse terminal)
$env:TMDB_READ_TOKEN = 'seu_token'      # Windows (PowerShell)
streamlit run app.py
```

Alternativa: a "Chave da API" (v3) em `TMDB_API_KEY`. O token é preferido porque
vai no cabeçalho `Authorization`, não na URL. Para não digitar toda vez, coloque o
`export` no `~/.zshrc`/`~/.bashrc` (nunca em arquivo do repositório). Credencial
nunca entra no código nem em commit.

**Como funciona.** Com a credencial, a barra lateral pergunta "Quais streamings você
assina?" (lista do próprio TMDB para o Brasil). Ao clicar em Começar, o app pega os
200 candidatos de maior WR que passaram nos outros filtros e, para cada um, faz
`/find/{id do IMDb}` → `/movie/{id}/watch/providers` e lê `results.BR`. Conta
`flatrate` (assinatura), `free` e `ads`; aluguel e compra não contam. Variantes como
"Netflix Standard with Ads" viram "Netflix". O card do filme mostra "Onde assistir (BR)"
com a atribuição "dados JustWatch via TMDB".

| Situação | Comportamento |
|---|---|
| Sem `TMDB_READ_TOKEN`/`TMDB_API_KEY` | "Streaming indisponível"; o resto do app funciona. |
| Credencial recusada (HTTP 401) | Mesmo aviso, com o motivo; a sessão segue sem filtro. |
| Limite de taxa (HTTP 429) | Espera o `Retry-After` (máx. 30 s) e tenta de novo, até 4 vezes. |
| Erro 5xx ou de rede | Novas tentativas com espera de 0,5 s, 1 s, 2 s. |
| Filme falhou nas 4 tentativas | Fica fora do filtro, não vai para o cache; o app avisa quantos. |
| Filme não existe no TMDB / sem streaming no BR | Lista vazia (fica fora do filtro). |

**Cache.** `app/.cache_tmdb.json` (ignorado pelo git; outro caminho com
`CRIVO_TMDB_CACHE`), validade de 7 dias. A primeira busca faz até 400 chamadas
(8 em paralelo); as seguintes com os mesmos filmes não fazem nenhuma. Apague o
arquivo para forçar a atualização.

## Estatística usada
**Nota ponderada (fórmula do IMDb Top 250, "WR" no código)**

WR = v/(v+m)·R + m/(v+m)·C, com R = nota do filme, v = votos, m = 3º quartil dos votos
(12.750) e C = média das notas (6,155). É uma média ponderada: com poucos votos a nota fica perto da média da base (C);
com muitos votos, perto da nota do próprio filme.

**Categorias** (valores de `../dados/cortes.json`, gerado por `../notebooks/analise.ipynb`;
contagens entre os 33.125 filmes com gênero)
- Obra-prima: WR ≥ 7,474 (10% melhores entre os filmes com votos ≥ m) **ou**
  indicado ao Oscar com WR ≥ 7,030 → 1.176 filmes (1.203 na base inteira, contando os sem gênero).
- Entretenimento: votos ≥ 12.750 (3º quartil) e 5,5 ≤ nota ≤ 7,0 → 4.474 filmes (4.607 na base inteira).
- Outro: o restante (27.475).

Conferido contra `../dados/filmes_categorias.csv` da análise: concordância de 100%
filme a filme. Se `cortes.json` sumir, `estatistica.calcular_cortes` refaz
cortes provisórios (10% melhores na base inteira, sem a regra do Oscar).

**Percentil na justificativa**: % de filmes do mesmo grupo de gênero com nota
estritamente menor (empates não contam).

## Como o Crivo aprende (`bayes.py`)
Para cada característica (gênero, década, categoria) e cada valor v dela (ex.: Terror):

| Peça | Definição |
|---|---|
| P(v) | Proporção de filmes com v na base. |
| P(aceite \| v) | (aceites de v + 1) / (sugestões de v + 2): frequência de aceites, começando com 1 aceite e 1 recusa fictícios. No gênero, um filme com k gêneros dá 1/k de crédito a cada um. |
| P(v \| aceite) | Teorema de Bayes: P(aceite \| v)·P(v) / Σ_u P(aceite \| u)·P(u) |
| Razão | P(v \| aceite) / P(v): acima de 1, a pessoa aceita v mais do que o normal. |
| Fila | nota ponderada padronizada (z) + λ · Σ log(razão), λ = 2 |

Usamos a razão, e não só P(v | aceite), para que gêneros comuns na base (Drama,
Comédia) não subam só por serem comuns. Sem respostas, todas as razões valem 1 e
a fila é só pela nota ponderada.

## Testes com perfis simulados (`python simular.py`)
Cada robô responde às perguntas (filtros) e tem um **gosto oculto**: aceita com
probabilidade 0,8 o que bate com o gosto e 0,05 o resto. 20 sugestões, 30
repetições por perfil; comparação com o mesmo ranking sem Bayes (λ = 0).

| Perfil (filtros → gosto oculto) | Aceites em 20, com Bayes | sem Bayes | 1º aceite (mediana), com / sem |
|---|---|---|---|
| ≤120 min, resto livre → só Terror | 5,3 (dp 2,6) | 2,6 (dp 1,2) | 4ª / 10ª sugestão |
| Ação ou Ficção → só anos 80–90 | 12,4 (dp 2,4) | 7,1 (dp 1,2) | 3ª / 4ª |
| Entretenimento → Comédia ou Romance | 12,9 (dp 2,8) | 8,8 (dp 1,4) | 2ª / 5ª |
| Drama → obra-prima de 2000+ | 13,0 (dp 2,2) | 5,7 (dp 1,4) | 3ª / 3ª |
| Controle: aceita 30% ao acaso | 5,9 | 5,9 | 3ª / 3ª |

Leitura: quando existe um padrão nas respostas, o Bayes aumenta os aceites de
46% a 129%; quando as respostas são aleatórias (controle), não piora nada. O
perfil Terror com filtros soltos é o que aprende mais devagar (5 em 20): só ~12%
dos 28 mil candidatos são de Terror, e λ = 2 ainda deixa a qualidade pesar.
Ressalva: o robô é idealizado (gosto fixo e probabilidades escolhidas por nós);
isso mostra que o mecanismo funciona, não a satisfação de usuários reais.
A interface também foi testada no navegador (Playwright): filtro Terror,
Começar, 2 recusas e 2 aceites, sem erros (`screenshot_app.png`).

## Suposições desta versão (trocar quando houver decisão do grupo)
- **Cortes**: vêm da análise (`../dados/cortes.json`). Se ela mudar os cortes, basta
  regerar o JSON; o app relê ao reiniciar.
- **λ = 2** e o começo com 1 aceite e 1 recusa fictícios escolhidos por nós e testados só
  com usuários simulados; ajustáveis no app ("Ajuste fino").
- As perguntas são filtros duros; o Bayes atua **dentro** do conjunto filtrado
  (se você escolheu só 1980, a década não tem o que aprender).
- 337 filmes sem gênero ficam fora do recomendador.
- Streaming: consulta só os 200 melhores por WR a cada sessão, então com o filtro
  a fila fica restrita a esses filmes. Os dados são do JustWatch via TMDB (podem
  atrasar em relação ao catálogo real) e foram testados com respostas simuladas.
- Votos são os da data da coleta (ver `../docs/limpeza.md`).
