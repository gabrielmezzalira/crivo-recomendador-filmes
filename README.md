# Crivo: recomendador de filmes com estatística e Bayes

Projeto final de **CIN0142 – Estatística e Probabilidade para Computação** (CIn/UFPE, Profa. Maíra Santana), Base D: avaliação de filmes.
Grupo: Gabriel, Tiago Lucena, Marcela Paranhos, Gustavo Leão e Daniel Acioly.

O **Crivo** é um recomendador interativo de filmes. A pessoa responde algumas perguntas (gênero, década, tempo disponível, "obra-prima ou entretenimento" e, opcionalmente, quais streamings assina) e o sistema sugere **um filme por vez**, ranqueado pela **nota ponderada pelos votos** (WR, a fórmula do Top 250 do IMDb). A cada "Aceito" ou "Quero outro", as preferências são atualizadas pelo **Teorema de Bayes** (modelo Beta–Bernoulli) e a fila é reordenada.

As regras do sistema não são arbitrárias: saem da análise estatística da base. Os cortes de "obra-prima" e "entretenimento" são percentis da distribuição do WR, das notas e dos votos; os testes de hipóteses (Kruskal–Wallis com pós-teste de Dunn, Mann–Whitney, Spearman) mostram que gênero, década e indicação ao Oscar estão associados à nota, o que justifica usá-los como dimensões do modelo bayesiano.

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
  gerar_notebook.py       gera o analise.ipynb a partir do código-fonte
figuras/                  11 figuras + tabela_testes.csv (usadas no relatório e nos slides)
app/                      interface Streamlit, modelo bayesiano e simulação (ver app/README.md)
docs/
  limpeza.md              detalhes da limpeza e da correção dos votos
  resumo_relatorio.md     texto-base para o relatório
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
python gerar_notebook.py analise.ipynb                  # só se o gerador tiver mudado
jupyter nbconvert --to notebook --execute --inplace analise.ipynb
```

Lê `dados/filmes_limpos.csv` e grava `figuras/`, `dados/cortes.json` e `dados/filmes_categorias.csv`.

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
| WR | C = 6,155 (média das notas), m = 12.750 votos (P75) |
| Obra-prima | WR ≥ 7,474 (P90 entre filmes com votos ≥ m) ou indicado ao Oscar com WR ≥ 7,03 |
| Entretenimento | votos ≥ 12.750 e nota entre 5,5 e 7,0 |
| Nota x gênero | Kruskal–Wallis, ε² = 0,137 (efeito médio) |
| Nota x década | Kruskal–Wallis, ε² = 0,030 (efeito pequeno) |
| Nota x Oscar | Mann–Whitney, r = 0,54 |
| Simulação | com Bayes, 40% a 130% mais aceites em 20 sugestões nos perfis com gosto definido; sem diferença no perfil aleatório |

Detalhes em `notebooks/analise.ipynb`, `docs/resumo_relatorio.md` e `app/README.md`.

## Limitações conhecidas

- **A base não é uma amostra aleatória.** São os ~500 filmes mais populares de cada ano segundo o IMDb. Filmes pouco conhecidos ficam de fora, e as conclusões valem para filmes populares, não para "todos os filmes".
- **Votos corrigidos.** O scraping original inflou em 10x os votos exibidos com casa decimal ("3.3K" virou 33.000). 10.830 filmes foram corrigidos cruzando o `id` com o arquivo oficial `title.ratings.tsv.gz` do IMDb, versão de **27/11/2026**. Os votos continuam na escala da data da coleta (não foram atualizados), e 69 filmes ficaram marcados como `votos_incerto` (excluídos dos testes).
- **`oscars` conta indicações, não vitórias.** A variável usada na análise é "indicado ao Oscar" (`oscars > 0`).
- **Filtro de streaming.** Depende do TMDB, que repassa dados do JustWatch: a disponibilidade é a do momento da consulta (cache de até 7 dias) e pode ter erros ou atrasos em relação ao catálogo real. Só os 200 candidatos com maior WR são consultados a cada sessão, então o filtro restringe a fila a esses filmes. Conta só assinatura e serviços gratuitos (aluguel e compra ficam de fora), e canais vendidos dentro de outra loja (ex.: "Amazon Channel") não aparecem na lista de escolha. Filmes que o TMDB não respondeu após 4 tentativas saem do filtro e o app avisa quantos foram. O código foi testado com respostas simuladas da API (`app/test_streaming.py`).
- **Parâmetros do Bayes** (λ = 2, priori Beta(1, 1)) foram escolhidos a olho e validados apenas com usuários simulados, não com pessoas reais.
- 337 filmes sem gênero ficam fora do recomendador; `win`, `budget` e as colunas de bilheteria foram descartadas por estarem vazias ou muito incompletas.
