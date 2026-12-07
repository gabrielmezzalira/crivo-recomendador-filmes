# Resumo da análise

Ferramentas usadas: distribuição de frequências, média, mediana, moda, quartis, variância e desvio-padrão, histograma, boxplot, curva normal, intervalo de confiança de 95%, teste de hipóteses para a média (z, n > 30), correlação de Pearson, qui-quadrado com coeficiente de contingência e intervalo com t de Student na simulação. Código em `notebooks/analise.ipynb` e `notebooks/figuras_relatorio.py`.

## Resultados (33.393 filmes, sem os 69 de voto incerto)

Nota: média 6,15; mediana 6,3; moda 6,4; DP 1,15. 66,8% dos filmes ficam em x̄ ± s e 95,6% em x̄ ± 2s, perto do esperado numa normal (68% e 95%), mas o histograma mostra a cauda de filmes ruins à esquerda.

**Gênero** (IC 95% da média; z compara com a média da base, σ = 1,15; rejeita H0 se |z| > 1,96):
- Documentário 7,13 [7,09; 7,17]; Guerra/Histórico 6,84 [6,79; 6,90]; Animação 6,72 [6,65; 6,80]
- Terror 5,26 [5,21; 5,31], z = −35,5; Ação 5,83 [5,79; 5,87]; Ficção científica 5,79 [5,67; 5,91]
- Aventura (z = −1,0), Família (−1,1) e Romance (1,2) não diferem da média da base.
Leitura: os ICs de Terror e Documentário nem se encostam. Por isso a nota é comparada dentro do gênero.

**Década:** 1970 5,94 [5,90; 5,97] e 1980 5,91 [5,88; 5,95] ficam abaixo; 2010 6,46 [6,43; 6,49] acima; 1960 6,18 não difere da base (z = 1,6). A diferença entre décadas (máx. ~0,5 ponto) é menor que entre gêneros (~1,9 ponto). Por isso a década é só preferência.

**Oscar** (H0: μ indicados ≤ 6,15; H1: μ > 6,15; unilateral à direita, z crítico 1,64): indicados 7,07 [7,04; 7,09] contra 6,09 dos não indicados; z = 36,5, rejeita H0. Só entre filmes populares (votos ≥ 12.750): 7,21 contra 6,61; z = 21,9. Logo, não é só popularidade.

**Nota × votos:** Pearson r = 0,23 (associação positiva fraca). Tabela de contingência com votos em quartis × nota em quartis: χ² = 3.031,5 com 9 gl (crítico 16,92), C = 0,29 (associação fraca a moderada). Entre os 25% menos votados, 44% têm nota ≤ 5,5; entre os 25% mais votados, só 12%. Isso justifica ponderar a nota pelos votos.

**Simulação** (IC 95% com t de 29 gl = 2,045; 20 sugestões, 30 repetições):
| Perfil | Com Bayes | Sem Bayes |
|---|---|---|
| Só Terror | 5,3 [4,3; 6,3] | 2,6 [2,2; 3,0] |
| Ação/Ficção anos 80–90 | 12,4 [11,5; 13,3] | 7,1 [6,7; 7,5] |
| Entretenimento Comédia/Romance | 12,9 [11,9; 13,9] | 8,8 [8,3; 9,3] |
| Drama obra-prima 2000+ | 13,0 [12,2; 13,8] | 5,7 [5,2; 6,2] |
| Controle aleatório | 5,9 [5,2; 6,6] | 5,9 [5,2; 6,6] |
Nos perfis com gosto, os intervalos não se sobrepõem; no controle, são iguais.

