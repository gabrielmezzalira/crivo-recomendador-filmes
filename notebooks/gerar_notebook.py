"""Gera analise_aula.ipynb: a análise do Crivo só com o conteúdo das Aulas 2–13 de CIN0142."""
import nbformat as nbf
from nbclient import NotebookClient
nb = nbf.v4.new_notebook(); C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s)); code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Crivo – análise estatística da base de filmes

Usamos só o que vimos na disciplina: distribuição de frequências, medidas de posição e dispersão, histograma e boxplot, curva normal, intervalo de confiança, teste de hipóteses para a média, correlação de Pearson e qui-quadrado.

Base: `filmes_limpos.csv` (saída de `limpeza.py`), sem os 69 filmes com voto duvidoso.""")
code("""import json, numpy as np, pandas as pd, matplotlib.pyplot as plt, seaborn as sns
from scipy import stats
sns.set_theme(style='whitegrid')
d = pd.read_csv('../dados/filmes_limpos.csv', low_memory=False)
d = d[d.votos_incerto != True].dropna(subset=['nota_imdb'])
print(len(d), 'filmes')""")
md("## 1. Distribuição de frequências")
code("""(d.grupo_principal.value_counts(normalize=True) * 100).round(1)""")
code("""d.decada.value_counts().sort_index()""")
md("## 2. Medidas de posição e dispersão")
code("""def medidas(x):
    return pd.Series({'média': x.mean(), 'mediana': x.median(), 'moda': x.mode()[0],
                      'Q1': x.quantile(.25), 'Q3': x.quantile(.75),
                      'variância': x.var(ddof=0), 'desvio-padrão': x.std(ddof=0)})
pd.DataFrame({'nota': medidas(d.nota_imdb), 'votos': medidas(d.votos), 'duração': medidas(d.duracao_min.dropna())}).round(2)""")
md("A média dos votos é quase 14 vezes a mediana: poucos filmes têm milhões de votos. Para os votos, mediana e quartis descrevem melhor.")
md("## 3. A nota se parece com uma normal?")
code("""nota = d.nota_imdb; mu, s = nota.mean(), nota.std(ddof=0)
print('dentro de x̄ ± s :', round(((nota > mu - s) & (nota < mu + s)).mean(), 3), '(normal: 0,68)')
print('dentro de x̄ ± 2s:', round(((nota > mu - 2*s) & (nota < mu + 2*s)).mean(), 3), '(normal: 0,95)')
plt.hist(nota, bins=np.arange(1, 10.01, .2), density=True, alpha=.6)
x = np.linspace(1, 10, 300); plt.plot(x, stats.norm.pdf(x, mu, s)); plt.xlabel('nota'); plt.show()""")
md("## 4. Boxplot da nota por gênero")
code("""ordem = d.groupby('grupo_principal').nota_imdb.median().sort_values(ascending=False).index
plt.figure(figsize=(8, 6)); sns.boxplot(data=d, x='nota_imdb', y='grupo_principal', order=ordem, fliersize=1); plt.show()""")
md("""## 5. Intervalo de confiança e teste z por gênero e por década

H0: a nota média do grupo é igual à média da base; H1: é diferente. Todos os grupos têm n > 30 (Teorema do Limite Central), e usamos o desvio-padrão da base como σ conhecido. Rejeitamos H0 se |z| > 1,96 (α = 5%).""")
code("""def ic_e_teste(col):
    linhas = []
    for g, x in d.groupby(col).nota_imdb:
        m, ep = x.mean(), x.std() / np.sqrt(len(x))
        z = (m - mu) / (s / np.sqrt(len(x)))
        linhas.append([g, len(x), m, m - 1.96*ep, m + 1.96*ep, z, 'rejeita H0' if abs(z) > 1.96 else 'não rejeita'])
    return pd.DataFrame(linhas, columns=['grupo', 'n', 'média', 'IC inf', 'IC sup', 'z', 'decisão']).round(2)
ic_e_teste('grupo_principal').sort_values('média')""")
code("""ic_e_teste('decada')""")
md("""## 6. Oscar: teste unilateral

H0: μ(indicados) ≤ média da base; H1: μ(indicados) > média da base. Rejeitamos H0 se z > 1,64.""")
code("""osc = d.oscars > 0
xi = d[osc].nota_imdb
print('indicados:', round(xi.mean(), 2), '| não indicados:', round(d[~osc].nota_imdb.mean(), 2))
print('z =', round((xi.mean() - mu) / (s / np.sqrt(len(xi))), 1))
pop = d[d.votos >= 12750]; mp, sp = pop.nota_imdb.mean(), pop.nota_imdb.std(ddof=0)
xp = pop[pop.oscars > 0].nota_imdb
print('só populares: indicados', round(xp.mean(), 2), 'x média', round(mp, 2), '| z =', round((xp.mean() - mp) / (sp / np.sqrt(len(xp))), 1))""")
md("## 7. Nota × votos: Pearson e qui-quadrado")
code("""print('Pearson r =', round(stats.pearsonr(d.nota_imdb, d.votos)[0], 2))
plt.scatter(d.votos, d.nota_imdb, s=1, alpha=.2); plt.xscale('log'); plt.xlabel('votos (escala log só para o gráfico)'); plt.ylabel('nota'); plt.show()""")
code("""faixa_votos = pd.qcut(d.votos, 4, labels=['1º quarto', '2º quarto', '3º quarto', '4º quarto'])
faixa_nota = pd.cut(d.nota_imdb, [0, 5.5, 6.3, 7.0, 10], labels=['até 5,5', '5,6–6,3', '6,4–7,0', 'acima de 7,0'])
tab = pd.crosstab(faixa_votos, faixa_nota); print(tab)
chi2, p, gl, esperado = stats.chi2_contingency(tab)
C = np.sqrt(chi2 / (chi2 + tab.values.sum()))
print(f'qui-quadrado = {chi2:.1f}, gl = {gl}, valor crítico (5%) = {stats.chi2.ppf(.95, gl):.2f}, C = {C:.2f}')
(pd.crosstab(faixa_votos, faixa_nota, normalize='index') * 100).round(0)""")
md("""## 8. Nota ponderada e categorias (gera `cortes.json`, lido pelo app)

Nota ponderada = v/(v+m)·R + m/(v+m)·C, com C = média das notas e m = 3º quartil dos votos. Aqui usamos a base completa (33.462 filmes), porque o recomendador ordena todos os filmes.

- **Obra-prima:** entre os 10% melhores pela nota ponderada, contando só os filmes com pelo menos m votos; ou indicado ao Oscar e entre os 25% melhores.
- **Entretenimento:** pelo menos m votos (3º quartil) e nota entre o 1º e o 3º quartil.
- **Tempo disponível:** curto até o 1º quartil da duração, médio até o 3º, longo acima.""")
code("""from pathlib import Path
base = pd.read_csv('../dados/filmes_limpos.csv', low_memory=False)
base['indicado_oscar'] = base['oscars'] > 0
C0 = base['nota_imdb'].mean()
m_cands = {k: base['votos'].quantile(q) for k, q in {'P50': .5, 'P75': .75, 'P90': .9}.items()}
m = m_cands['P75']
base['wr'] = base['votos'] / (base['votos'] + m) * base['nota_imdb'] + m / (base['votos'] + m) * C0
qualificados = base['votos'] >= m
wr_p75, wr_p90 = base.loc[qualificados, 'wr'].quantile([.75, .90])
wr_p90_base = base['wr'].quantile(.90)
v_q3 = base['votos'].quantile(.75)
n_q1, n_q3 = base['nota_imdb'].quantile([.25, .75])
d_q1, d_q2, d_q3 = base['duracao_min'].quantile([.25, .5, .75])
por_wr = base['wr'] >= wr_p90
por_oscar = base['indicado_oscar'] & (base['wr'] >= wr_p75) & ~por_wr
base['obra_prima'] = por_wr | por_oscar
base['obra_prima_criterio'] = np.select([por_wr, por_oscar], ['WR>=P90q', 'Oscar+WR>=P75q'], default='')
base['entretenimento'] = (base['votos'] >= v_q3) & base['nota_imdb'].between(n_q1, n_q3)
base['faixa_duracao'] = pd.cut(base['duracao_min'], [0, d_q1, d_q3, np.inf], labels=['curto', 'medio', 'longo'])
print(f'C = {C0:.2f} | m = {m:,.0f} | obra-prima: {wr_p90:.2f} (ou {wr_p75:.2f} com Oscar) -> {base.obra_prima.sum()} filmes | entretenimento: {base.entretenimento.sum()} filmes')
base.nlargest(10, 'wr')[['titulo', 'ano', 'nota_imdb', 'votos', 'wr']]""")
code("""cortes = {
    'descricao': 'Cortes do recomendador Crivo, calculados em analise.ipynb sobre filmes_limpos.csv',
    'n_filmes': int(len(base)),
    'weighted_rating': {'formula': 'WR = v/(v+m)*R + m/(v+m)*C', 'C_nota_media': round(float(C0), 4),
                        'm_votos': float(m), 'm_criterio': 'P75 dos votos',
                        'm_alternativos': {k: float(v) for k, v in m_cands.items()}},
    'obra_prima': {'regra': 'wr >= wr_p90 OR (indicado_oscar AND wr >= wr_p75_com_oscar)',
                   'percentis_calculados_em': 'filmes qualificados (votos >= m_votos)',
                   'n_qualificados': int(qualificados.sum()),
                   'wr_p90': round(float(wr_p90), 4), 'wr_p75_com_oscar': round(float(wr_p75), 4),
                   'alternativa_wr_p90_base_inteira': round(float(wr_p90_base), 4),
                   'indicado_oscar': 'oscars > 0 (coluna conta indicacoes ao Oscar)',
                   'n_filmes': int(base['obra_prima'].sum())},
    'entretenimento': {'regra': 'votos >= votos_q3 AND nota_q1 <= nota_imdb <= nota_q3',
                       'votos_q3': float(v_q3), 'nota_q1': float(n_q1), 'nota_q3': float(n_q3),
                       'n_filmes': int(base['entretenimento'].sum())},
    'duracao_min': {'q1': float(d_q1), 'mediana': float(d_q2), 'q3': float(d_q3),
                    'faixas': {'curto': f'<= {d_q1:.0f}', 'medio': f'{d_q1:.0f} < d <= {d_q3:.0f}', 'longo': f'> {d_q3:.0f}'}},
    'percentis_nota': {f'p{int(q*100)}': float(base['nota_imdb'].quantile(q)) for q in (.10, .25, .5, .75, .90)},
    'percentis_votos': {f'p{int(q*100)}': float(base['votos'].quantile(q)) for q in (.10, .25, .5, .75, .90)},
    'percentis_wr': {f'p{int(q*100)}': round(float(base['wr'].quantile(q)), 4) for q in (.10, .25, .5, .75, .80, .90, .95)},
}
Path('../dados/cortes.json').write_text(json.dumps(cortes, ensure_ascii=False, indent=2), encoding='utf-8')
cols = ['id', 'titulo_exibicao', 'ano', 'decada', 'duracao_min', 'faixa_duracao', 'nota_imdb', 'votos',
        'grupos_genero', 'grupo_principal', 'indicado_oscar', 'wr', 'obra_prima', 'obra_prima_criterio', 'entretenimento']
base[cols].to_csv('../dados/filmes_categorias.csv', index=False)
print('cortes.json e filmes_categorias.csv gravados')""")
md("""## 9. Simulação: intervalo de confiança com t de Student

30 repetições de 20 sugestões (resultados de `app/simular.py`). n = 30 e σ desconhecido: t com 29 graus de liberdade.""")
code("""t = stats.t.ppf(.975, 29)
sim = {'Só Terror': [(5.3, 2.6), (2.6, 1.2)], 'Ação/Ficção anos 80–90': [(12.4, 2.4), (7.1, 1.2)],
       'Comédia/Romance': [(12.9, 2.8), (8.8, 1.4)], 'Drama obra-prima 2000+': [(13.0, 2.2), (5.7, 1.4)],
       'Controle aleatório': [(5.9, 1.9), (5.9, 1.9)]}
pd.DataFrame({k: ['%.1f [%.1f; %.1f]' % (a, a - t*b/np.sqrt(30), a + t*b/np.sqrt(30)) for a, b in v] for k, v in sim.items()},
             index=['com Bayes', 'sem Bayes']).T""")
nb['cells'] = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
import sys, os
out = sys.argv[1] if len(sys.argv) > 1 else 'analise_aula.ipynb'
NotebookClient(nb, timeout=600, kernel_name='python3', resources={'metadata': {'path': os.path.dirname(os.path.abspath(out))}}).execute()
nbf.write(nb, out); print('ok', out)
