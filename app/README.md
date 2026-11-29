# Crivo: recomendador interativo de filmes (v1)

Interface em Streamlit que sugere **um filme por vez** da base limpa
(`../dados/filmes_limpos.csv`, 33.125 filmes com gênero), ordenado pela **nota
ponderada pelos votos (WR)** e reordenado a cada resposta por **atualização
bayesiana** das preferências.

## Como rodar
```bash
cd app
pip install -r requirements.txt
streamlit run app.py          # abre em http://localhost:8501
python simular.py             # testes com perfis simulados (~40 s)
```
A base é lida de `../dados/filmes_limpos.csv`; para outro caminho, defina `CRIVO_CSV`.
Filtro de streaming (opcional): `export TMDB_API_KEY=...` antes de rodar.

## Arquivos
| Arquivo | O que faz |
|---|---|
| `app.py` | Interface: perguntas na barra lateral, card do filme, botões Aceito / Quero outro, painel "o que o Crivo aprendeu" (priori × posteriori). |
| `dados.py` | Carrega a base, calcula WR, categoria e percentis; filtros das perguntas. |
| `estatistica.py` | WR, **cortes** de obra-prima/entretenimento e percentis por gênero. Lê `../dados/cortes.json` (gerado pela análise); sem ele, calcula cortes provisórios. |
| `bayes.py` | Modelo Beta–Bernoulli das preferências e reordenação (fórmula abaixo). |
| `recomendador.py` | Sessão: filtros + ranking + próxima sugestão + justificativa em uma frase. |
| `streaming.py` | **Módulo opcional** (TMDB, watch providers BR). Desligado sem chave; não testado contra a API real. |
| `simular.py` | Usuários-robô para testar o sistema; saída em `resultado_simulacao.txt`. |

## Fluxo
1. **Perguntas**: gênero (um ou mais; vazio = qualquer), década (idem), tempo
   disponível (duração ≤ limite), obra-prima / entretenimento / tanto faz,
   streamings (só com chave do TMDB). Esses são filtros **duros**.
2. **Ranking inicial**: z(WR) entre os candidatos que passaram nos filtros.
3. **Sugestão** do 1º da fila, com justificativa estatística, por exemplo:
   > Nota 8,2 supera 99% dos 4.049 filmes de Terror da base, com 488 mil votos
   > (mais votado que 99% da base) e nota ponderada WR 8,15, acima do P90 (7,47)
   > que define obra-prima.

   Depois de algumas respostas, a frase ganha o motivo bayesiano
   ("subiu na fila porque você aceita gênero Ficção científica 1,3x mais que a média").
4. **Aceito / Quero outro** → atualização bayesiana → reordenação → próximo filme.

## Estatística usada
**Nota ponderada (WR, fórmula do IMDb Top 250)**

WR = v/(v+m)·R + m/(v+m)·C, com R = nota do filme, v = votos, m = P75 dos votos
(12.750) e C = média das notas (6,155). É a média a posteriori de um modelo em
que a nota "a priori" de qualquer filme é C, com peso de m votos.

**Categorias** (valores de `../dados/cortes.json`, gerado por `../notebooks/analise.ipynb`;
contagens entre os 33.125 filmes com gênero)
- Obra-prima: WR ≥ 7,474 (P90 do WR entre filmes com votos ≥ m) **ou**
  indicado ao Oscar com WR ≥ 7,030 → 1.176 filmes.
- Entretenimento: votos ≥ P75 (12.750) e 5,5 ≤ nota ≤ 7,0 → 4.474 filmes.
- Outro: o restante (27.475).

Conferido contra `../dados/filmes_categorias.csv` da análise: concordância de 100%
filme a filme. Se `cortes.json` sumir, `estatistica.calcular_cortes` refaz
cortes provisórios (P90 na base inteira, sem a regra do Oscar).

**Percentil na justificativa**: % de filmes do mesmo grupo de gênero com nota
estritamente menor (empates não contam).

## Fórmula da atualização bayesiana (`bayes.py`)
Dimensões d ∈ {gênero, década, categoria}; v = valor da dimensão (ex.: Terror).

| Peça | Definição |
|---|---|
| Priori P(v) | Proporção de v na base (gênero: participação nos rótulos de grupo). |
| θ_v = P(aceite \| v) | Priori Beta(1, 1): no início, E[θ_v] = 0,5 para todo v. |
| Verossimilhança | Cada sugestão é um ensaio de Bernoulli. Aceite: α_v += w; recusa: β_v += w, para cada valor v do filme (w = 1/k no gênero, se o filme tem k grupos; w = 1 nas outras). Por conjugação, θ_v \| dados ~ Beta(α_v, β_v). |
| Posteriori | P(v \| aceite) = E[θ_v]·P(v) / Σ_u E[θ_u]·P(u) |
| Lift | lift(v) = P(v \| aceite) / P(v) |
| Score | score = z(WR) + λ · Σ_d log(média dos lift dos valores do filme em d), λ = 2 |

Usamos o lift (posteriori ÷ priori), e não a posteriori pura, para que gêneros
frequentes na base (Drama, Comédia) não subam só por serem comuns. Sem
respostas, todos os lift = 1 e o ranking é só o WR.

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
40% a 130%; quando as respostas são aleatórias (controle), não piora nada. O
perfil Terror com filtros soltos é o que aprende mais devagar (5 em 20): só ~12%
dos 28 mil candidatos são de Terror, e λ = 2 ainda deixa a qualidade pesar.
Ressalva: o robô é idealizado (gosto fixo e probabilidades escolhidas por nós);
isso mostra que o mecanismo funciona, não a satisfação de usuários reais.
A interface também foi testada no navegador (Playwright): filtro Terror,
Começar, 2 recusas e 2 aceites, sem erros (`screenshot_app.png`).

## Suposições desta versão (trocar quando houver decisão do grupo)
- **Cortes**: vêm da análise (`../dados/cortes.json`). Se ela mudar os cortes, basta
  regerar o JSON; o app relê ao reiniciar.
- **λ = 2** e priori **Beta(1, 1)** escolhidos a olho e validados só pela
  simulação; ajustáveis no app ("Ajuste avançado").
- As perguntas são filtros duros; o Bayes atua **dentro** do conjunto filtrado
  (se você escolheu só 1980, a década não tem o que aprender).
- 337 filmes sem gênero ficam fora do recomendador.
- Streaming: consulta só os 200 melhores por WR (limite da API); sem chave, não
  foi testado. Exibir "Dados de streaming: JustWatch" se for usado.
- Votos são os da data da coleta (ver `../docs/limpeza.md`).
