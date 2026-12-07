# Crivo: recomendador de filmes com estatística e Bayes

Projeto final de **CIN0142 – Estatística e Probabilidade para Computação** (CIn/UFPE, Profa. Maíra Santana), Base D: avaliação de filmes.
Grupo: Gabriel, Tiago Lucena, Marcela Paranhos, Gustavo Leão e Daniel Acioly.

O **Crivo** é um recomendador interativo de filmes. A pessoa responde algumas perguntas (gênero, década, tempo disponível, "obra-prima ou entretenimento" e, opcionalmente, quais streamings assina) e o sistema sugere **um filme por vez**, ordenado pela **nota ponderada pelos votos** (a mesma ideia do Top 250 do IMDb). A cada "Aceito" ou "Quero outro", o sistema atualiza, pelo **Teorema de Bayes**, a chance de você aceitar cada gênero, década e categoria, e reordena a fila.

As regras do sistema saem da análise estatística da base: medidas de posição e dispersão, histogramas e boxplots, intervalos de confiança de 95%, testes de hipóteses para a média, correlação de Pearson e qui-quadrado. Os cortes de "obra-prima" e "entretenimento" vêm da distribuição da nota ponderada, das notas e dos votos, e os testes mostram que gênero, década e indicação ao Oscar mudam a nota.

![Interface do Crivo](app/screenshot_app.png)

## Estrutura

```
dados/
  filmes_limpos.csv       base limpa: 33.462 filmes x 44 colunas (saída de src/limpeza.py)
  filmes_categorias.csv   um filme por linha com WR, obra_prima, entretenimento, faixa_duracao
  correcao_votos.csv      decisão filme a filme da correção dos votos
  mapa_generos.csv        191 rótulos do IMDb -> 17 grupos de gênero
  cortes.json             C, m, cortes das categorias e percentis (lido pelo app)
  bruto/                  (não versionado) CSV original da Base dos Dados
src/limpeza.py            limpeza e correção dos votos
notebooks/
  analise.ipynb           análise estatística executada, com saídas
  gerar_notebook.py       gera e executa o analise.ipynb
  figuras_relatorio.py    gera as figuras A–E usadas no relatório
figuras/                  figuras da análise e do relatório
app/                      interface Streamlit, modelo bayesiano e simulação (ver app/README.md)
docs/
  limpeza.md              detalhes da limpeza e da correção dos votos
  resumo_analise.md       resultados da análise em resumo
```

## Como reproduzir

Requisitos: Python 3.10+.

```bash
pip install -r requirements.txt
```

**1. Limpeza** (opcional: `dados/filmes_limpos.csv` já está no repositório)

Baixe o CSV original da base IMDb na [Base dos Dados](https://basedosdados.org/) (`world_imdb_movies_top_movies_per_year.csv`, 33.600 filmes) e salve em `dados/bruto/`. Da raiz do repositório:

```bash
python src/limpeza.py                                   # usa dados/correcao_votos.csv
python src/limpeza.py --entrada caminho/para/o.csv      # se o CSV estiver em outro lugar
python src/limpeza.py --ratings title.ratings.tsv.gz    # refaz a correção dos votos com o arquivo oficial do IMDb
```

O arquivo bruto não é versionado; com ele, a limpeza reproduz `dados/filmes_limpos.csv` byte a byte.

**2. Análise estatística**

```bash
cd notebooks
python gerar_notebook.py analise.ipynb                  # gera e executa o notebook
python figuras_relatorio.py                             # figuras do relatório
```

Lê `dados/filmes_limpos.csv` e grava `dados/cortes.json` e `dados/filmes_categorias.csv`.

**3. Recomendador**

```bash
cd app
streamlit run app.py        # abre em http://localhost:8501
python simular.py           # usuários simulados: com Bayes x sem Bayes (~40 s)
```

**Filtro de streaming (opcional).** Usa a API do TMDB para saber em quais streamings do Brasil cada filme está. Crie uma conta em [themoviedb.org](https://www.themoviedb.org/), gere a credencial em *Configurações → API* e exporte o **Token de Leitura da API** (o longo, que começa com `eyJ`) antes de rodar:

```bash
export TMDB_READ_TOKEN='seu_token'          # macOS/Linux
# $env:TMDB_READ_TOKEN = 'seu_token'        # Windows (PowerShell)
cd app && streamlit run app.py
```

A "Chave da API" (v3, a curta) também funciona, pela variável `TMDB_API_KEY`; se as duas existirem, vale o token. **Nunca coloque a credencial no código, no README nem em commit.** Sem ela, o app mostra "Streaming indisponível" e funciona normalmente sem essa pergunta. As consultas ficam em cache em `app/.cache_tmdb.json` (ignorado pelo git, válido por 7 dias); detalhes em `app/README.md`.

## Principais números

| | |
|---|---|
| Base | 33.462 filmes, 1960–2024 |
| Nota ponderada | C = 6,155 (média das notas), m = 12.750 votos (3º quartil) |
| Obra-prima | nota ponderada ≥ 7,47 (10% melhores entre filmes com pelo menos m votos) ou indicado ao Oscar com ≥ 7,03 (25% melhores) |
| Entretenimento | votos ≥ 12.750 e nota entre 5,5 e 7,0 (1º e 3º quartis) |
| Nota x gênero | IC 95%: Terror 5,26 [5,21; 5,31], Documentário 7,13 [7,09; 7,17]; 14 de 17 gêneros diferem da média (teste z) |
| Nota x década | de 5,91 (anos 80) a 6,46 (anos 2010): diferença pequena |
| Nota x Oscar | indicados 7,07 x 6,09 (teste z unilateral, z = 36,5) |
| Nota x votos | Pearson r = 0,23; qui-quadrado 3.031,5 (9 gl), C = 0,29 |
| Simulação | com Bayes, 46% a 129% mais aceites em 20 sugestões nos perfis com gosto definido (IC 95% com t não se sobrepõem); sem diferença no perfil aleatório |

Detalhes em `notebooks/analise.ipynb`, `docs/resumo_analise.md` e `app/README.md`.

## Limitações conhecidas

- **A base não é uma amostra aleatória.** São os ~500 filmes mais populares de cada ano segundo o IMDb. Filmes pouco conhecidos ficam de fora, e as conclusões valem para filmes populares, não para "todos os filmes".
- **Votos corrigidos.** O scraping original inflou em 10x os votos exibidos com casa decimal ("3.3K" virou 33.000). 10.830 filmes foram corrigidos cruzando o `id` com o arquivo oficial `title.ratings.tsv.gz` do IMDb, versão de **27/11/2026**. Os votos continuam na escala da data da coleta (não foram atualizados), e 69 filmes ficaram marcados como `votos_incerto` (excluídos dos testes).
- **`oscars` conta indicações, não vitórias.** A variável usada na análise é "indicado ao Oscar" (`oscars > 0`).
- **Filtro de streaming.** Depende do TMDB, que repassa dados do JustWatch: a disponibilidade é a do momento da consulta (cache de até 7 dias) e pode ter erros ou atrasos em relação ao catálogo real. Só os 200 candidatos com maior WR são consultados a cada sessão, então o filtro restringe a fila a esses filmes. Conta só assinatura e serviços gratuitos (aluguel e compra ficam de fora), e canais vendidos dentro de outra loja (ex.: "Amazon Channel") não aparecem na lista de escolha. Filmes que o TMDB não respondeu após 4 tentativas saem do filtro e o app avisa quantos foram. O código foi testado com respostas simuladas da API (`app/test_streaming.py`).
- **Parâmetros do Bayes** (λ = 2 e o começo com 1 aceite e 1 recusa fictícios) foram escolhidos a olho e validados apenas com usuários simulados, não com pessoas reais.
- 337 filmes sem gênero ficam fora do recomendador; `win`, `budget` e as colunas de bilheteria foram descartadas por estarem vazias ou muito incompletas.
