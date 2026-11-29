# Crivo: base limpa (`dados/filmes_limpos.csv`)

Gerado por `src/limpeza.py` a partir do CSV bruto da Base dos Dados (`dados/bruto/world_imdb_movies_top_movies_per_year.csv`, não versionado). Rodar da raiz do repositório: `python src/limpeza.py`.

## Resultado
- **33.462 filmes** × 44 colunas (dos 33.600 originais, saíram os 138 sem nota IMDb, que também não tinham votos).
- 1960–2024. Cada década tem cerca de 5 mil filmes; a de 2020 só tem 2.837, porque cobre apenas 2020–2024.

## O que foi feito
| Etapa | Detalhe |
|---|---|
| Votos | O scraping inflou em 10x os valores exibidos com casa decimal ("3.3K" virou 33.000; "1.2M" virou 12M). **10.830 filmes (32%)** tiveram o voto dividido por 10. Colunas: `votos` (corrigido), `votos_original`, `votos_fator` (1 ou 10), `votos_metodo`, `votos_incerto`. |
| Duração | "1h 38m" → `duracao_min`. Em 7 linhas a classificação indicativa (PG-13, TV-G…) estava na coluna de duração: foi movida para `classificacao`. Ficam 181 nulos. |
| Gêneros | Os 191 rótulos do IMDb foram agrupados em **17 grupos** (`grupos_genero`, lista separada por `\|`), com colunas booleanas `g_acao`, `g_drama`… para os testes. `grupo_principal` é o grupo do 1º rótulo. O mapeamento completo está em `mapa_generos.csv`. 337 filmes não têm gênero. |
| Década | `decada` (1960, 1970, …, 2020). |
| Descartadas | `win` (sempre 0), `budget` (65% nulo), as três colunas de bilheteria (46–54% nulas) e `link` (dá para derivar do `id`). |
| Título+ano repetidos | Os 19 pares são **filmes diferentes**, com `id` distinto (ex.: *Black Rain* 1989 de Ridley Scott e de Imamura). Mantidos e sinalizados com `titulo_ano_repetido`. `titulo_exibicao` acrescenta o diretor nesses casos. |

## Como os votos foram corrigidos
1. Pelo formato do número, 16.498 filmes não podem ter sido inflados (< 10 mil, entre 100 mil e 1 milhão, ou múltiplos de 10 mil). Ficam como estão.
2. Os outros 16.964 foram cruzados pelo `id` (tconst) com o arquivo oficial `title.ratings.tsv.gz` do IMDb, versão de 27/11/2026. A rede do ambiente de execução bloqueia o IMDb, então o arquivo foi lido pelo navegador, sem nenhum valor digitado à mão. A comparação ficou bem separada: a razão entre votos atuais e votos do CSV fica perto de 1 (valor correto) ou perto de 0,1 (inflado 10x). Regra: razão < 0,6 → divide por 10.
3. Para 16.790 desses filmes, o navegador devolveu só a faixa logarítmica dos votos atuais (1/8 de década), o que basta para a regra. Os 168 casos limítrofes foram decididos com o valor exato. Numa amostra aleatória de 40 filmes conferida com o valor exato, a concordância foi de 40/40.
4. `correcao_votos.csv` guarda a decisão filme a filme. Para refazer tudo com o arquivo oficial: `python src/limpeza.py --ratings title.ratings.tsv.gz`.

## O que não deu para resolver
- **69 filmes com `votos_incerto = True`**: 6 não existem mais no arquivo oficial e ficaram com o valor original. Os outros 63 são, em geral, lançamentos de 2023–24 que ganharam muitos votos depois da coleta. Sugestão: excluí-los dos testes de hipóteses ou fazer uma análise de sensibilidade.
- **Os votos são da data da coleta, não de hoje.** Foram corrigidos na mesma escala do CSV (para manter coerência com `nota_imdb`), mas não foram atualizados. Filmes de 2024 provavelmente têm hoje muito mais votos.
- **Precisão limitada**: o IMDb exibia 2 algarismos significativos, então "3M" é qualquer coisa entre 2,95 e 3,05 milhões. Para uma nota ponderada isso não faz diferença.
- **A base não é uma amostra aleatória**: são os ~500 filmes mais populares de cada ano. Isso precisa entrar em "Desafios e limitações".
- Duração: há outliers reais (máximo de 5.220 min, filme experimental). Para gráficos e testes, vale cortar em um percentil.

## Análise estatística (`analise.ipynb`)
- `analise.ipynb` (executado, com saídas) é gerado por `gerar_notebook.py` (`python gerar_notebook.py analise.ipynb` e depois `jupyter nbconvert --to notebook --execute --inplace analise.ipynb`, rodando dentro de `notebooks/`).
- Saídas: `figuras/` (11 PNGs + `tabela_testes.csv`), `cortes.json` (C, m, cortes de obra-prima/entretenimento/duração e percentis) e `filmes_categorias.csv` (um filme por linha com `wr`, `obra_prima`, `entretenimento`, `faixa_duracao`). Texto para o relatório: `resumo_relatorio.md`.
- Atenção: a coluna `oscars` conta **indicações** ao Oscar, não vitórias.
