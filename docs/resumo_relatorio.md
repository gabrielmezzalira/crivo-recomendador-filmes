# Crivo: resumo da análise estatística (texto para o relatório)

> Gerado a partir de `analise.ipynb`. Números arredondados; figuras em `figuras/`. Trechos marcados com ⚠️ são decisões do grupo que podem ser revistas.

## Caracterização da base

A base analisada contém 33.462 filmes lançados entre 1960 e 2024, extraídos do IMDb e disponibilizados pela Base dos Dados. Ela reúne os cerca de 500 filmes mais populares de cada ano, de modo que não constitui uma amostra aleatória do cinema, mas um recorte dos títulos mais vistos. As variáveis principais são a nota média dos usuários (`nota_imdb`, quantitativa contínua de 1 a 10), o número de votos (quantitativa discreta), a duração em minutos (quantitativa contínua), o gênero (qualitativa nominal multivalorada, agrupada em 17 categorias), a década (qualitativa ordinal), a classificação indicativa (qualitativa nominal) e o número de indicações ao Oscar, do qual derivamos a variável binária "indicado ao Oscar". Antes da análise, os votos foram corrigidos de um erro de coleta que multiplicava por 10 os valores exibidos com casa decimal (10.830 filmes afetados).

## Estatística descritiva

Comédia (26,3%) e Drama (24,2%) concentram metade dos filmes pelo gênero principal; considerando todos os gêneros de cada filme (média de 2,5 por título), Drama aparece em 55% da base. As décadas têm cerca de 5 mil filmes cada, exceto 2020–2024 (2.837). A classificação R/16+ é a mais frequente (30,2%), e 23,4% dos filmes não têm classificação informada (Figuras 01–03).

A nota tem média 6,16, mediana 6,3, moda 6,4, quartis 5,5 e 7,0 e desvio-padrão 1,15 (CV = 18,6%), com leve assimetria negativa (−0,57). Os votos apresentam cauda longa extrema: a média (30.170) é quase 14 vezes a mediana (2.200), com CV de 361% e assimetria de 9,4. Por isso, os votos foram resumidos por mediana e quartis (Q1 = 517; Q3 = 12.750) e analisados em escala log10, na qual a distribuição é quase simétrica (assimetria 0,25). A duração tem mediana de 98 minutos e IQR de 20 minutos; a curtose elevada decorre de poucos outliers reais (máximo de 5.220 min), motivo pelo qual se adotaram medidas robustas (Figura 04).

Por gênero, as maiores medianas de nota são de Documentário (7,2), Guerra/Histórico (7,0) e Animação (6,9), e a menor é de Terror (5,3). Por década, as medianas seguem um padrão em U: 6,3 nos anos 1960, 6,0 em 1970–1980, 6,6 em 2010 e 6,3 em 2020–2024 (Figuras 05–06).

## Distribuição das notas e escolha dos testes

A hipótese de normalidade da nota foi rejeitada pelos testes de D'Agostino-Pearson (K² = 1.670; p < 0,001), Shapiro-Wilk em amostra aleatória de 5.000 filmes (W = 0,980; p < 0,001) e Anderson-Darling (A² = 176,9, acima do valor crítico de 0,75 a 5%). Como, com n ≈ 33 mil, desvios mínimos já levam à rejeição, a decisão também considerou a forma da distribuição: o histograma e o QQ-plot (Figura 07) mostram uma cauda inferior longa, coerente com a assimetria negativa e a curtose positiva (0,33). Além disso, o teste de Levene rejeitou a homogeneidade de variâncias entre gêneros (p < 0,001) e entre décadas (p < 0,001), violando outro pressuposto da ANOVA. Optou-se, portanto, por testes não paramétricos baseados em postos (Kruskal-Wallis, Mann-Whitney e Spearman), robustos a assimetria, outliers e heterocedasticidade. Dado o tamanho da amostra, a interpretação se apoia nos tamanhos de efeito, e não apenas nos p-valores.

## Nota ponderada e categorias do recomendador

Para evitar que filmes com poucos votos dominem o ranking, adotou-se a média bayesiana usada pelo IMDb, WR = v/(v+m)·R + m/(v+m)·C, em que R é a nota do filme, v seus votos, C = 6,16 a nota média da base e m o peso da priori. ⚠️ O parâmetro m foi fixado no terceiro quartil dos votos (m = 12.750). A escolha é estável: a correlação de Spearman entre os rankings obtidos com m no P50, P75 e P90 dos votos fica entre 0,98 e 0,997.

As categorias usadas pelo sistema foram definidas por percentis. ⚠️ **Obra-prima**: WR igual ou superior ao P90 calculado entre os 8.366 filmes qualificados (votos ≥ m), isto é, WR ≥ 7,47; o critério é reforçado pela indicação ao Oscar, que admite filmes indicados com WR ≥ 7,03 (P75 dos qualificados). O percentil foi calculado entre os qualificados porque, na base inteira, o WR da maioria dos filmes fica próximo de C, e o P90 cairia para 6,77, incluindo filmes de nota 6,8. São 1.203 obras-primas (3,6% da base). **Entretenimento**: votos acima do Q3 (≥ 12.750) e nota entre Q1 e Q3 (5,5 a 7,0), totalizando 4.607 filmes (13,8%). As duas categorias são mutuamente exclusivas por construção. ⚠️ Para o tempo disponível, a duração foi dividida pelos quartis em curta (≤ 90 min), média (90–110 min) e longa (> 110 min). Todos os cortes foram gravados em `cortes.json` (Figura 08).

## Testes de hipóteses

Todos os testes usaram α = 0,05 e excluíram os 69 filmes com contagem de votos incerta; a análise de sensibilidade com esses filmes alterou os tamanhos de efeito em no máximo 0,001.

| Teste | Estatística | p | Efeito | Magnitude |
|---|---|---|---|---|
| Kruskal-Wallis: nota × gênero principal | H(16) = 4.520,9 | < 0,001 | ε² = 0,137 | médio |
| Kruskal-Wallis: nota × década | H(6) = 992,3 | < 0,001 | ε² = 0,030 | pequeno |
| Mann-Whitney (unilateral): indicados ao Oscar > não indicados | U = 50.536.324 | < 0,001 | r = 0,54 | grande |
| Mann-Whitney: idem, apenas filmes com votos ≥ Q3 | U = 6.901.756 | < 0,001 | r = 0,47 | médio |
| Spearman: nota × votos | ρ = 0,302 | < 0,001 | ρ = 0,30 | médio |

**Nota × gênero.** O teste de Kruskal-Wallis foi aplicado ao gênero principal, garantindo que cada filme pertença a um único grupo (independência). Rejeitou-se a hipótese nula de distribuições iguais, com efeito médio (ε² = 0,137). O pós-teste de Dunn com correção de Holm indicou diferença em 102 dos 136 pares; Terror difere de todos os demais gêneros, com notas sistematicamente mais baixas (Figura 09). Como as variâncias diferem entre os grupos, o resultado é interpretado como dominância estocástica: filmes de certos gêneros tendem a receber notas maiores. Para o recomendador, isso indica que a posição de uma nota deve ser avaliada dentro do gênero.

**Nota × década.** As décadas diferem significativamente, mas com efeito pequeno (ε² = 0,030); entre décadas vizinhas, apenas 1970 e 1980 não diferem. O padrão é afetado por viés de sobrevivência, pois nas décadas antigas a base retém apenas os filmes ainda populares hoje. Conclui-se que a década funciona como preferência do usuário, e não como indicador de qualidade.

**Nota × indicação ao Oscar.** Com hipótese alternativa unilateral, fixada antes da análise, o teste de Mann-Whitney mostrou que filmes indicados tendem a ter notas maiores (medianas 7,1 e 6,2), com efeito grande (correlação rank-biserial r = 0,54): um filme indicado escolhido ao acaso tem nota maior que um não indicado em cerca de 77% das comparações. Restringindo a filmes de popularidade semelhante (votos ≥ Q3), o efeito se mantém médio (r = 0,47), indicando que não é explicado apenas pela popularidade (Figura 10). Esse resultado sustenta o uso da indicação como reforço, e não como critério único, da categoria obra-prima.

**Nota × votos.** A correlação de Spearman foi escolhida pela cauda longa dos votos e pela relação não linear. Há associação positiva de magnitude média (ρ = 0,30): a nota mediana sobe lentamente entre mil e 100 mil votos e acentuadamente acima disso (Figura 11). A associação é mais forte nos filmes de 1960–1990 (ρ entre 0,37 e 0,48) do que nos de 2010 em diante (ρ < 0,10), o que é compatível com o viés de sobrevivência dos títulos antigos. O resultado justifica o uso da nota ponderada, mas não permite inferência causal.

## Desafios e limitações

- A base não é aleatória: contém os ~500 filmes mais populares de cada ano, o que restringe a generalização, introduz viés de sobrevivência nas décadas antigas e limita a amplitude dos votos.
- As notas do IMDb refletem o perfil dos usuários da plataforma e podem ser afetadas por avaliações coordenadas (*review bombing*).
- Os votos correspondem à data da coleta; lançamentos de 2023–2024 estão subcontados, e 69 filmes têm contagem incerta.
- A coluna de Oscar registra indicações, não vitórias; a coluna de vitórias veio zerada na fonte.
- Para garantir independência nos testes, usou-se apenas o gênero principal, descartando parte da informação multivalorada.
- Com n ≈ 33 mil, praticamente todos os testes são significativos; as conclusões se apoiam nos tamanhos de efeito.
- Os cortes por percentil e o valor de m são decisões de projeto, embora a análise de sensibilidade indique estabilidade do ranking.
- A disponibilidade em streamings ainda não foi analisada, pois depende da integração com a API do TMDB.
