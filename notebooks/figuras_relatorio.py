"""Análise do Crivo só com o conteúdo dado em CIN0142 (Aulas 2–13).
Gera figuras em ../figuras_aula/ e imprime os números usados no relatório."""
import json, numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt, seaborn as sns
from scipy import stats

BASE = '../dados/'
OUT = '../figuras/'
sns.set_theme(style='whitegrid', font_scale=1.0)
AZUL, LAR = '#2b7bd6', '#f07030'

d = pd.read_csv(BASE + 'filmes_limpos.csv', low_memory=False)
d = d[d.votos_incerto != True].dropna(subset=['nota_imdb'])      # 33.393 filmes
nota = d.nota_imdb
mu, s, N = nota.mean(), nota.std(ddof=0), len(nota)
print(f'N={N} média={mu:.2f} mediana={nota.median()} moda={nota.mode()[0]} DP={s:.2f} var={s**2:.2f}')
print('quartis nota', nota.quantile([.25, .5, .75]).tolist(), 'votos', d.votos.quantile([.25, .5, .75]).tolist())
print(f'votos: média={d.votos.mean():.0f} mediana={d.votos.median():.0f} DP={d.votos.std(ddof=0):.0f}')
print(f'duração: média={d.duracao_min.mean():.1f} mediana={d.duracao_min.median()} DP={d.duracao_min.std(ddof=0):.1f}')
dentro1 = ((nota > mu - s) & (nota < mu + s)).mean(); dentro2 = ((nota > mu - 2*s) & (nota < mu + 2*s)).mean()
print(f'x±s: {dentro1:.3f}  x±2s: {dentro2:.3f}')

# Fig A: histograma + normal (Aulas 3 e 9)
fig, ax = plt.subplots(figsize=(7, 4))
ax.hist(nota, bins=np.arange(1, 10.01, 0.2), density=True, color=AZUL, alpha=.55, edgecolor='white')
x = np.linspace(1, 10, 400); ax.plot(x, stats.norm.pdf(x, mu, s), color=LAR, lw=2, label=f'normal N({mu:.2f}; {s:.2f}²)')
ax.axvspan(mu - s, mu + s, color='gray', alpha=.12, label=f'x̄ ± s: {dentro1:.0%} dos filmes')
ax.set_xlabel('nota IMDb'); ax.set_ylabel('densidade'); ax.legend(loc='upper left', fontsize=9)
ax.set_title('Distribuição da nota com a curva normal', loc='left', fontweight='bold')
fig.tight_layout(); fig.savefig(OUT + 'A_hist_normal.png', dpi=200); plt.close()

# IC 95% e teste z por grupo (Aulas 11–13). σ da base conhecido; n > 30 em todos os grupos (TLC).
def resumo(col):
    rows = []
    for g, x in d.groupby(col).nota_imdb:
        m, ep = x.mean(), x.std() / np.sqrt(len(x))
        z = (m - mu) / (s / np.sqrt(len(x)))
        rows.append(dict(grupo=g, n=len(x), media=m, ic_inf=m - 1.96*ep, ic_sup=m + 1.96*ep, z=z))
    return pd.DataFrame(rows)
gen = resumo('grupo_principal').sort_values('media'); dec = resumo('decada')
print(gen.round(2).to_string(index=False)); print(dec.round(2).to_string(index=False))

fig, ax = plt.subplots(figsize=(7, 5.2))
cores = [LAR if abs(z) > 1.96 else 'gray' for z in gen.z]
ax.errorbar(gen.media, range(len(gen)), xerr=[gen.media - gen.ic_inf, gen.ic_sup - gen.media], fmt='o', color=AZUL, ecolor=AZUL, capsize=3)
ax.axvline(mu, color=LAR, ls='--', label=f'média da base = {mu:.2f}')
ax.set_yticks(range(len(gen))); ax.set_yticklabels(gen.grupo); ax.set_xlabel('nota média (IC 95%)')
for i, (z, m) in enumerate(zip(gen.z, gen.ic_sup)):
    if abs(z) <= 1.96: ax.text(m + .03, i, 'não difere', va='center', fontsize=8, color='gray')
ax.legend(loc='lower right', fontsize=9); ax.set_title('Nota média por gênero principal', loc='left', fontweight='bold')
fig.tight_layout(); fig.savefig(OUT + 'B_ic_genero.png', dpi=200); plt.close()

# Oscar: teste z unilateral à direita (H0: μ ≤ média da base)
osc = d.oscars > 0
xi = d[osc].nota_imdb; zo = (xi.mean() - mu) / (s / np.sqrt(len(xi)))
pop = d[d.votos >= 12750]; mp, sp = pop.nota_imdb.mean(), pop.nota_imdb.std(ddof=0)
xp = pop[pop.oscars > 0].nota_imdb; zp = (xp.mean() - mp) / (sp / np.sqrt(len(xp)))
print(f'Oscar: indicados n={len(xi)} média={xi.mean():.2f} | não={d[~osc].nota_imdb.mean():.2f} | z={zo:.1f}')
print(f'Populares: média={mp:.2f} indicados n={len(xp)} média={xp.mean():.2f} z={zp:.1f}')
fig, ax = plt.subplots(figsize=(6, 3))
sns.boxplot(x=d.nota_imdb, y=np.where(osc, 'Indicado ao Oscar', 'Não indicado'), color='#d6e4f5', ax=ax, fliersize=1.5)
ax.set_xlabel('nota IMDb'); ax.set_ylabel(''); ax.set_title('Nota de indicados e não indicados ao Oscar', loc='left', fontweight='bold')
fig.tight_layout(); fig.savefig(OUT + 'C_oscar.png', dpi=200); plt.close()

# Nota × votos: Pearson e qui-quadrado com coeficiente de contingência (Aula 5)
r = stats.pearsonr(d.nota_imdb, d.votos)[0]
fv = pd.qcut(d.votos, 4, labels=['25% menos votados', '2º quarto', '3º quarto', '25% mais votados'])
fn = pd.cut(d.nota_imdb, [0, 5.5, 6.3, 7.0, 10], labels=['até 5,5', '5,6–6,3', '6,4–7,0', 'acima de 7,0'])
tab = pd.crosstab(fv, fn); chi2, p, gl, _ = stats.chi2_contingency(tab)
C = np.sqrt(chi2 / (chi2 + tab.values.sum()))
print(f'Pearson r={r:.2f}; qui2={chi2:.1f} gl={gl} crítico={stats.chi2.ppf(.95, gl):.2f} C={C:.2f}')
prop = pd.crosstab(fv, fn, normalize='index'); print((prop * 100).round(0))
fig, ax = plt.subplots(figsize=(7, 3.4))
(prop * 100).plot.barh(stacked=True, ax=ax, color=['#c94c2c', '#f0a070', '#9cc3ee', AZUL], width=.7)
ax.set_xlabel('% dos filmes'); ax.set_ylabel(''); ax.invert_yaxis()
ax.legend(title='nota', bbox_to_anchor=(1, 1), fontsize=8, title_fontsize=8)
ax.set_title('Faixa de nota por quarto de votos', loc='left', fontweight='bold')
fig.tight_layout(); fig.savefig(OUT + 'D_votos_nota.png', dpi=200); plt.close()

# Nota ponderada e categorias (médias ponderadas e quartis/percentis já em cortes.json)
c = json.load(open(BASE + 'cortes.json'))
C0, m = c['weighted_rating']['C_nota_media'], c['weighted_rating']['m_votos']
d['wr'] = d.votos / (d.votos + m) * d.nota_imdb + m / (d.votos + m) * C0
q = d[d.votos >= m]
fig, ax = plt.subplots(figsize=(7, 3.4))
ax.hist(q.wr, bins=60, color=AZUL, alpha=.6, edgecolor='white')
ax.set_ylim(0, ax.get_ylim()[1]*1.45); ymax = ax.get_ylim()[1]
for v, lab, h, ha, dx in [(c['obra_prima']['wr_p90'], '10% melhores:\nobra-prima (≥ 7,47)', .97, 'left', .05),
                          (c['obra_prima']['wr_p75_com_oscar'], '25% melhores:\nobra-prima se\nindicado ao Oscar (≥ 7,03)', .97, 'right', -.05)]:
    ax.axvline(v, color=LAR, ls='--'); ax.text(v + dx, ymax*h, lab, fontsize=7.5, color=LAR, ha=ha, va='top')
ax.set_xlabel('nota ponderada (filmes com ao menos 12.750 votos)'); ax.set_ylabel('nº de filmes')
ax.set_title('Nota ponderada e corte da obra-prima', loc='left', fontweight='bold')
fig.tight_layout(); fig.savefig(OUT + 'E_nota_ponderada.png', dpi=200); plt.close()

# Simulação: IC 95% com t-Student, n = 30 (Aula 12)
t = stats.t.ppf(.975, 29)
sim = {'Só Terror': [(5.3, 2.6), (2.6, 1.2)], 'Ação/Ficção anos 80–90': [(12.4, 2.4), (7.1, 1.2)],
       'Comédia/Romance': [(12.9, 2.8), (8.8, 1.4)], 'Drama obra-prima 2000+': [(13.0, 2.2), (5.7, 1.4)],
       'Controle aleatório': [(5.9, 1.9), (5.9, 1.9)]}
print(f't(29)={t:.3f}')
for k, v in sim.items():
    print(k, ['%.1f [%.1f; %.1f]' % (a, a - t*b/np.sqrt(30), a + t*b/np.sqrt(30)) for a, b in v])
