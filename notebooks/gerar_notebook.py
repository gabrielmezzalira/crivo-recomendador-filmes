"""Gera analise.ipynb (Crivo) a partir de células definidas aqui."""
import nbformat as nbf
import sys

cells = []
def md(s): cells.append(nbf.v4.new_markdown_cell(s.strip("\n")))
def code(s): cells.append(nbf.v4.new_code_cell(s.strip("\n")))

md(r"""
# Crivo — Análise estatística da base de filmes

**CIN0142 – Estatística e Probabilidade para Computação (CIn/UFPE)** · Projeto final, Base D (avaliação de filmes)

Este notebook caracteriza a base limpa (`filmes_limpos.csv`, 33.462 filmes, 1960–2024), descreve a distribuição das variáveis, define a **nota ponderada (WR)** e os **cortes das categorias** usados pelo recomendador (salvos em `cortes.json`) e testa hipóteses sobre nota × gênero, década, Oscar e popularidade.

Roteiro:
1. Configuração e carga
2. Frequências (gênero, década, classificação)
3. Medidas de posição e dispersão (geral, por gênero, por década)
4. Distribuição das notas e normalidade → escolha paramétrico × não paramétrico
5. Nota ponderada (WR) e categorias obra-prima / entretenimento → `cortes.json`
6. Testes de hipóteses (Kruskal-Wallis, Mann-Whitney, Spearman) com tamanho de efeito
7. Análise de sensibilidade e limitações

> **Como reproduzir:** rodar com a pasta `notebooks/` como diretório de trabalho (o notebook lê `../dados/filmes_limpos.csv` e grava em `../figuras/`, `../dados/cortes.json` e `../dados/filmes_categorias.csv`). Dependências: `pandas`, `numpy`, `scipy`, `matplotlib`, `seaborn`.

**Suposições marcadas com ⚠️** ao longo do texto são decisões do grupo que podem ser revistas.
""")

md("## 1. Configuração e carga")
code(r"""
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

SEED = 42                      # semente única para tudo que for aleatório (amostra do Shapiro)
ALPHA = 0.05                   # nível de significância de todos os testes
FIG = Path("../figuras"); FIG.mkdir(exist_ok=True)

# Paleta: azul = série principal, laranja = grupo de comparação, cinza = referência
AZUL, LARANJA, CINZA = "#257de0", "#f47230", "#8a8a8a"
sns.set_theme(style="whitegrid", context="notebook",
              rc={"grid.color": "#e6e6e6", "axes.edgecolor": "#bdbdbd",
                  "axes.spines.top": False, "axes.spines.right": False,
                  "figure.dpi": 110, "savefig.dpi": 200, "savefig.bbox": "tight"})
pd.set_option("display.float_format", lambda x: f"{x:,.3f}")
pd.set_option("display.max_columns", 30)

def salvar(fig, nome):
    # Salva a figura em figuras/<nome>.png (usada no relatório e nos slides)
    fig.savefig(FIG / f"{nome}.png")
    plt.show()
""")

code(r"""
df = pd.read_csv("../dados/filmes_limpos.csv")

# A coluna `oscars` do CSV original ("oscar") conta INDICAÇÕES ao Oscar, não vitórias:
# ex.: True Grit (2010) e The Turning Point (1977) aparecem com 10 e 11 e não venceram nenhum.
# A coluna `win` (vitórias) veio sempre zerada e foi descartada na limpeza.
df["indicado_oscar"] = df["oscars"] > 0
df["log_votos"] = np.log10(df["votos"])           # votos têm cauda longa → escala log10

# Base dos testes: exclui os 69 filmes com votos incertos (ver LEIAME.md); sensibilidade na seção 7
dft = df[~df["votos_incerto"]].copy()

print(f"Base completa: {len(df):,} filmes | base dos testes: {len(dft):,} (sem votos_incerto)")
print(f"Anos: {df.ano.min()}–{df.ano.max()} | indicados ao Oscar: {df.indicado_oscar.sum():,}")
df[["titulo", "ano", "oscars", "indicacoes"]].sort_values("oscars", ascending=False).head(5)
""")

md(r"""
**Tipos de variáveis usadas**

| Variável | Tipo | Observação |
|---|---|---|
| `nota_imdb` | quantitativa contínua (discretizada em 0,1) | 1 a 10, média das avaliações dos usuários |
| `votos` | quantitativa discreta | nº de avaliações na data da coleta; cauda longa → analisada em log10 |
| `duracao_min` | quantitativa contínua | 181 nulos; outliers reais (máx. 5.220 min) |
| `grupo_principal` | qualitativa nominal (17 grupos) | grupo do 1º rótulo de gênero do IMDb |
| `grupos_genero` | qualitativa nominal multivalorada | um filme pode ter vários grupos |
| `decada` | qualitativa ordinal | 1960…2020 (2020 cobre só 2020–24) |
| `classificacao` | qualitativa nominal | classificação indicativa (MPA/TV); 23% nula |
| `indicado_oscar` | qualitativa binária | derivada de `oscars` (nº de indicações) |
""")

# ---------------------------------------------------------------- 2
md("## 2. Distribuições de frequência")
code(r"""
def tabela_freq(s, ordenar_por_indice=False):
    # Frequência absoluta, relativa (%) e relativa acumulada (%)
    f = s.value_counts(dropna=False)
    if ordenar_por_indice:
        f = f.sort_index()
    t = pd.DataFrame({"freq_abs": f, "freq_rel_%": 100 * f / f.sum()})
    t["freq_acum_%"] = t["freq_rel_%"].cumsum()
    return t

freq_genero = tabela_freq(df["grupo_principal"].fillna("Sem gênero"))
freq_genero
""")

code(r"""
# Gênero como variável multivalorada: cada filme conta em todos os seus grupos
generos_exp = df["grupos_genero"].dropna().str.split("|").explode()
freq_genero_multi = (generos_exp.value_counts()
                     .to_frame("filmes_com_o_grupo")
                     .assign(**{"%_dos_filmes": lambda t: 100 * t.iloc[:, 0] / len(df)}))
print(f"Média de grupos por filme: {df['grupos_genero'].dropna().str.count(r'\|').add(1).mean():.2f}")
freq_genero_multi
""")

code(r"""
fig, axes = plt.subplots(1, 2, figsize=(13, 5.5), sharey=False)
for ax, serie, titulo in [
    (axes[0], df["grupo_principal"].value_counts(), "Gênero principal (1 por filme)"),
    (axes[1], freq_genero_multi.iloc[:, 0], "Filmes que têm o grupo (multivalorado)")]:
    serie = serie.sort_values()
    ax.barh(serie.index, serie.values, color=AZUL, height=0.7)
    ax.set_title(titulo, loc="left", fontsize=11)
    ax.set_xlabel("Nº de filmes")
    ax.grid(axis="y", visible=False)
fig.suptitle("Frequência de gêneros", x=0.01, ha="left", fontweight="bold")
fig.tight_layout()
salvar(fig, "01_freq_generos")
""")

code(r"""
freq_decada = tabela_freq(df["decada"], ordenar_por_indice=True)
display(freq_decada)

fig, ax = plt.subplots(figsize=(8, 4))
ax.bar(freq_decada.index.astype(str) + "s", freq_decada["freq_abs"], color=AZUL, width=0.65)
for x, v in zip(range(len(freq_decada)), freq_decada["freq_abs"]):
    ax.text(x, v + 60, f"{v:,}".replace(",", "."), ha="center", fontsize=9)
ax.set_title("Filmes por década (2020 cobre apenas 2020–2024)", loc="left", fontweight="bold")
ax.set_ylabel("Nº de filmes"); ax.grid(axis="x", visible=False)
salvar(fig, "02_freq_decadas")
""")

code(r"""
# Classificação indicativa: agrupamos os 25+ rótulos em categorias interpretáveis
def agrupar_classificacao(c):
    if pd.isna(c):                                   return "Sem informação"
    if c in ("G", "TV-G", "TV-Y", "TV-Y7", "TV-Y7-FV"): return "Livre (G)"
    if c in ("PG", "TV-PG", "GP", "M", "M/PG"):        return "PG (orientação)"
    if c in ("PG-13", "TV-14", "TV-13", "13+"):        return "PG-13 / 13+"
    if c in ("R", "16+", "MA-17"):                     return "R / 16+"
    if c in ("NC-17", "X", "TV-MA", "18+"):            return "Adulto (NC-17/X/18+)"
    if c in ("Not Rated", "Unrated"):                  return "Não classificado"
    if c in ("Approved", "Passed"):                    return "Antigo (Approved/Passed)"
    return "Outros"

df["classif_grupo"] = df["classificacao"].map(agrupar_classificacao)
ordem_classif = ["Livre (G)", "PG (orientação)", "PG-13 / 13+", "R / 16+", "Adulto (NC-17/X/18+)",
                 "Não classificado", "Antigo (Approved/Passed)", "Outros", "Sem informação"]
freq_classif = tabela_freq(df["classif_grupo"]).reindex([c for c in ordem_classif if c in df["classif_grupo"].unique()])
freq_classif["freq_acum_%"] = freq_classif["freq_rel_%"].cumsum()
display(freq_classif)

fig, ax = plt.subplots(figsize=(8, 4.5))
s = freq_classif["freq_abs"][::-1]
cores = [CINZA if i in ("Sem informação", "Não classificado", "Outros") else AZUL for i in s.index]
ax.barh(s.index, s.values, color=cores, height=0.7)
ax.set_title("Classificação indicativa (agrupada)", loc="left", fontweight="bold")
ax.set_xlabel("Nº de filmes"); ax.grid(axis="y", visible=False)
salvar(fig, "03_freq_classificacao")
""")

# ---------------------------------------------------------------- 3
md(r"""
## 3. Medidas de posição e dispersão

Para cada variável quantitativa: média, mediana, moda, quartis (Q1, Q3), amplitude interquartil (IQR), desvio-padrão (DP), coeficiente de variação (CV = DP/média), assimetria e curtose (excesso, normal = 0).
""")
code(r"""
def descritivas(s):
    s = s.dropna()
    q1, q2, q3 = s.quantile([.25, .5, .75])
    return pd.Series({
        "n": len(s), "média": s.mean(), "mediana": q2, "moda": s.mode().iloc[0],
        "Q1": q1, "Q3": q3, "IQR": q3 - q1, "DP": s.std(ddof=1),
        "CV_%": 100 * s.std(ddof=1) / s.mean(), "mín": s.min(), "máx": s.max(),
        "assimetria": stats.skew(s), "curtose_excesso": stats.kurtosis(s)})

desc_geral = pd.DataFrame({
    "nota_imdb": descritivas(df["nota_imdb"]),
    "votos": descritivas(df["votos"]),
    "log10(votos)": descritivas(df["log_votos"]),
    "duracao_min": descritivas(df["duracao_min"])}).T
desc_geral
""")
md(r"""
Leitura rápida: a nota é concentrada (CV ≈ 19%) e levemente assimétrica à esquerda (média < mediana). Os votos têm **cauda longa extrema** (média ≈ 14× a mediana, CV > 300%): média e DP não resumem bem essa variável, por isso usamos mediana/IQR e o log10, que deixa a distribuição quase simétrica. A duração tem curtose enorme por causa de poucos outliers reais; a mediana (98 min) e o IQR são as medidas adequadas.
""")

code(r"""
fig, axes = plt.subplots(1, 3, figsize=(15, 4))
axes[0].hist(df["votos"], bins=80, color=AZUL)
axes[0].set_title("Votos (escala original)", loc="left"); axes[0].set_xlabel("votos")
axes[1].hist(df["log_votos"], bins=60, color=AZUL)
axes[1].set_title("Votos em log10", loc="left"); axes[1].set_xlabel("log10(votos)")
for q, nome in zip(df["log_votos"].quantile([.25, .5, .75]), ["Q1", "mediana", "Q3"]):
    axes[1].axvline(q, color=CINZA, ls="--", lw=1); axes[1].text(q, axes[1].get_ylim()[1]*0.95, f" {nome}", fontsize=8, color="#555")
p99 = df["duracao_min"].quantile(.99)
axes[2].hist(df["duracao_min"].clip(upper=p99), bins=60, color=AZUL)
axes[2].set_title(f"Duração (cortada no P99 = {p99:.0f} min)", loc="left"); axes[2].set_xlabel("minutos")
for ax in axes: ax.set_ylabel("Nº de filmes")
fig.tight_layout()
salvar(fig, "04_hist_votos_duracao")
""")

code(r"""
def resumo_por(grupo, base=df):
    g = base.groupby(grupo)
    t = pd.DataFrame({
        "n": g.size(),
        "nota_média": g["nota_imdb"].mean(), "nota_mediana": g["nota_imdb"].median(),
        "nota_moda": g["nota_imdb"].agg(lambda s: s.mode().iloc[0]),
        "nota_Q1": g["nota_imdb"].quantile(.25), "nota_Q3": g["nota_imdb"].quantile(.75),
        "nota_DP": g["nota_imdb"].std(), "nota_CV_%": 100 * g["nota_imdb"].std() / g["nota_imdb"].mean(),
        "votos_mediana": g["votos"].median(), "log10votos_média": g["log_votos"].mean(),
        "log10votos_DP": g["log_votos"].std(),
        "duração_mediana": g["duracao_min"].median(), "duração_IQR": g["duracao_min"].quantile(.75) - g["duracao_min"].quantile(.25)})
    return t

desc_genero = resumo_por("grupo_principal").sort_values("nota_mediana", ascending=False)
desc_genero
""")
code(r"""
desc_decada = resumo_por("decada")
desc_decada
""")

code(r"""
ordem_gen = desc_genero.index.tolist()
fig, ax = plt.subplots(figsize=(10, 7))
sns.boxplot(data=df, y="grupo_principal", x="nota_imdb", order=ordem_gen, color="#cfe2f8",
            linecolor=AZUL, fliersize=1.2, linewidth=1, ax=ax)
ax.axvline(df["nota_imdb"].median(), color=LARANJA, ls="--", lw=1.3, label=f"mediana geral = {df['nota_imdb'].median():.1f}")
ax.set_title("Nota IMDb por gênero principal (ordenado pela mediana)", loc="left", fontweight="bold")
ax.set_xlabel("nota IMDb"); ax.set_ylabel(""); ax.legend(loc="lower left", frameon=False)
salvar(fig, "05_box_nota_genero")

fig, ax = plt.subplots(figsize=(9, 4.5))
sns.boxplot(data=df, x="decada", y="nota_imdb", color="#cfe2f8", linecolor=AZUL, fliersize=1.2, linewidth=1, ax=ax)
ax.axhline(df["nota_imdb"].median(), color=LARANJA, ls="--", lw=1.3, label="mediana geral")
ax.set_title("Nota IMDb por década", loc="left", fontweight="bold")
ax.set_xlabel("década"); ax.set_ylabel("nota IMDb"); ax.legend(frameon=False)
salvar(fig, "06_box_nota_decada")
""")

# ---------------------------------------------------------------- 4
md(r"""
## 4. Distribuição das notas e normalidade

Pergunta: a nota segue uma normal? Isso decide entre testes paramétricos (ANOVA, t de Student, Pearson) e não paramétricos (Kruskal-Wallis, Mann-Whitney, Spearman).

Evidências usadas: (i) histograma com a normal de mesma média e DP sobreposta; (ii) QQ-plot; (iii) assimetria e curtose; (iv) testes formais — D'Agostino-Pearson (n completo, baseado em assimetria + curtose), Anderson-Darling e Shapiro-Wilk numa amostra aleatória de 5.000 (o Shapiro não é confiável para n maior). ⚠️ Com n ≈ 33 mil qualquer desvio mínimo dá p ≈ 0; por isso a decisão pesa também a **forma** (gráficos e coeficientes) e a homogeneidade de variâncias entre grupos (Levene).
""")
code(r"""
nota = dft["nota_imdb"]
mu, sd = nota.mean(), nota.std()

fig, axes = plt.subplots(1, 2, figsize=(13, 4.6))
axes[0].hist(nota, bins=np.arange(1, 10.1, 0.2), density=True, color=AZUL, alpha=0.85, label="notas observadas")
x = np.linspace(1, 10, 300)
axes[0].plot(x, stats.norm.pdf(x, mu, sd), color=LARANJA, lw=2, label=f"Normal(μ={mu:.2f}, σ={sd:.2f})")
axes[0].set_title("Histograma da nota com normal ajustada", loc="left"); axes[0].set_xlabel("nota IMDb"); axes[0].set_ylabel("densidade")
axes[0].legend(frameon=False)
(osm, osr), (slope, inter, r) = stats.probplot(nota, dist="norm")
axes[1].scatter(osm, osr, s=3, color=AZUL, alpha=0.35, rasterized=True)
axes[1].plot(osm, slope * osm + inter, color=LARANJA, lw=1.8, label="referência normal")
axes[1].set_title("QQ-plot da nota contra a normal", loc="left"); axes[1].set_xlabel("quantis teóricos"); axes[1].set_ylabel("quantis observados")
axes[1].legend(frameon=False)
fig.tight_layout()
salvar(fig, "07_normalidade_nota")
""")
code(r"""
amostra = nota.sample(5000, random_state=SEED)
k2, p_dag = stats.normaltest(nota)
w, p_sw = stats.shapiro(amostra)
with warnings.catch_warnings():
    warnings.simplefilter("ignore", FutureWarning)   # aviso de API do SciPy ≥ 1.17, sem efeito no resultado
    ad = stats.anderson(nota, dist="norm")
lev_g = stats.levene(*[g["nota_imdb"].values for _, g in dft.dropna(subset=["grupo_principal"]).groupby("grupo_principal")], center="median")
lev_d = stats.levene(*[g["nota_imdb"].values for _, g in dft.groupby("decada")], center="median")

normalidade = pd.DataFrame([
    ["Assimetria", stats.skew(nota), "—", "< 0: cauda à esquerda (filmes muito mal avaliados)"],
    ["Curtose (excesso)", stats.kurtosis(nota), "—", "> 0: caudas mais pesadas que a normal"],
    ["D'Agostino-Pearson K²", k2, p_dag, "H0: normal"],
    ["Shapiro-Wilk (amostra n=5000)", w, p_sw, "H0: normal"],
    ["Anderson-Darling A²", ad.statistic, f"crítico 5% = {ad.critical_values[2]:.3f}", "rejeita se A² > crítico"],
    ["Levene (mediana) entre gêneros", lev_g.statistic, lev_g.pvalue, "H0: variâncias iguais"],
    ["Levene (mediana) entre décadas", lev_d.statistic, lev_d.pvalue, "H0: variâncias iguais"],
], columns=["medida/teste", "estatística", "p-valor", "leitura"])
normalidade
""")
md(r"""
**Decisão: testes não paramétricos.** A nota rejeita a normalidade em todos os testes, e não só pelo tamanho da amostra: a assimetria negativa e a curtose positiva aparecem no QQ-plot como uma cauda inferior longa (filmes com nota 1–4 muito abaixo da reta). Além disso, o Levene rejeita a igualdade de variâncias entre gêneros e entre décadas, o que viola outro pressuposto da ANOVA. Embora o Teorema Central do Limite torne a média amostral aproximadamente normal com n grande, os testes baseados em postos (Kruskal-Wallis, Mann-Whitney, Spearman) são robustos à cauda e aos outliers, não exigem homocedasticidade e respondem à pergunta que interessa ao recomendador (*filmes de um grupo tendem a ter notas maiores?*). Para os votos a escolha é ainda mais clara (assimetria extrema mesmo em log).
""")

# ---------------------------------------------------------------- 5
md(r"""
## 5. Nota ponderada (WR) e categorias do recomendador

A nota bruta é enganosa para filmes com poucos votos (uma nota 9,0 com 40 votos vale menos que 8,5 com 500 mil). Usamos a fórmula de média bayesiana do IMDb (*weighted rating*):

$$WR = \frac{v}{v+m}\,R + \frac{m}{v+m}\,C$$

onde $R$ é a nota do filme, $v$ seus votos, $C$ a nota média da base e $m$ o número de votos a partir do qual a própria nota passa a pesar mais que a média geral. Interpretação bayesiana: $C$ é a *priori* e $m$ é o "peso" dela, equivalente a $m$ votos fictícios com nota $C$.

**Escolha de m por percentil dos votos.** ⚠️ Adotamos **m = P75 dos votos**: um filme precisa de tantos votos quanto 75% da base para que sua nota pese metade. Comparamos com P50 e P90 para mostrar que o ranking é estável (sensibilidade abaixo).
""")
code(r"""
C = df["nota_imdb"].mean()
m_cands = {"P50": df["votos"].quantile(.50), "P75": df["votos"].quantile(.75), "P90": df["votos"].quantile(.90)}
M_ESCOLHIDO = "P75"
m = m_cands[M_ESCOLHIDO]

def weighted_rating(R, v, m, C):
    return v / (v + m) * R + m / (v + m) * C

for k, mv in m_cands.items():
    df[f"wr_{k}"] = weighted_rating(df["nota_imdb"], df["votos"], mv, C)
df["wr"] = df[f"wr_{M_ESCOLHIDO}"]

print(f"C (nota média) = {C:.3f}")
for k, mv in m_cands.items():
    print(f"m = {k} dos votos = {mv:,.0f}")

# Sensibilidade: correlação de postos entre os rankings e sobreposição do top 1%
sens = pd.DataFrame(index=m_cands, columns=m_cands, dtype=float)
for a in m_cands:
    for b in m_cands:
        sens.loc[a, b] = stats.spearmanr(df[f"wr_{a}"], df[f"wr_{b}"]).statistic
print("\nSpearman entre os WR com diferentes m:"); display(sens)
top = {k: set(df.nlargest(int(len(df) * 0.01), f"wr_{k}")["id"]) for k in m_cands}
print(f"Sobreposição do top 1% P75 x P50: {len(top['P75'] & top['P50']) / len(top['P75']):.0%} | P75 x P90: {len(top['P75'] & top['P90']) / len(top['P75']):.0%}")
""")
code(r"""
print("Top 15 por WR (m = P75):")
df.nlargest(15, "wr")[["titulo", "ano", "grupo_principal", "nota_imdb", "votos", "wr"]]
""")

md(r"""
### Categorias

- **Obra-prima:** WR ≥ P90 do WR **calculado entre os filmes qualificados** (votos ≥ m), como o IMDb faz no Top 250. ⚠️ Motivo: como ~75% dos filmes têm poucos votos, o WR deles fica colado em C ≈ 6,15; o P90 sobre a base inteira cai para ≈ 6,77 e classificaria como obra-prima filmes de nota 6,8 (inclusive alguns que também seriam "entretenimento"). Entre os qualificados o corte fica em ≈ 7,47 (nota mínima 7,5). O corte sobre a base inteira fica registrado em `cortes.json` como alternativa.
- ⚠️ *Reforço pelo Oscar:* filmes indicados ao Oscar com WR ≥ P75 dos qualificados também entram (reconhecimento crítico externo compensa ficar um pouco abaixo do corte). O rótulo `obra_prima_criterio` registra por qual regra o filme entrou.
- **Entretenimento:** votos ≥ Q3 dos votos (filme popular, muita gente viu) **e** nota entre Q1 e Q3 (nem ruim nem consagrado: a faixa central de qualidade).
- **Tempo disponível:** ⚠️ faixas de duração pelos quartis (curto ≤ Q1, médio entre Q1 e Q3, longo > Q3), para a pergunta "quanto tempo você tem?".

Os cortes são calculados na base completa (o recomendador ranqueia todos os filmes) e gravados em `cortes.json`.
""")
code(r"""
qualificados = df["votos"] >= m
wr_p75, wr_p90 = df.loc[qualificados, "wr"].quantile([.75, .90])   # percentis entre os qualificados
wr_p90_base = df["wr"].quantile(.90)                                   # alternativa: P90 sobre a base inteira
print(f"Filmes qualificados (votos ≥ m): {qualificados.sum():,}")
v_q3 = df["votos"].quantile(.75)
n_q1, n_q3 = df["nota_imdb"].quantile([.25, .75])
d_q1, d_q2, d_q3 = df["duracao_min"].quantile([.25, .5, .75])

por_wr = df["wr"] >= wr_p90
por_oscar = df["indicado_oscar"] & (df["wr"] >= wr_p75) & ~por_wr
df["obra_prima"] = por_wr | por_oscar
df["obra_prima_criterio"] = np.select([por_wr, por_oscar], ["WR>=P90q", "Oscar+WR>=P75q"], default="")
df["entretenimento"] = (df["votos"] >= v_q3) & df["nota_imdb"].between(n_q1, n_q3)
df["faixa_duracao"] = pd.cut(df["duracao_min"], [0, d_q1, d_q3, np.inf], labels=["curto", "medio", "longo"])

cat = pd.Series({
    "obra-prima (total)": df["obra_prima"].sum(),
    "  via WR ≥ P90 (qualificados)": por_wr.sum(),
    "  via Oscar + WR ≥ P75 (qualificados)": por_oscar.sum(),
    "entretenimento": df["entretenimento"].sum(),
    "nas duas categorias": (df["obra_prima"] & df["entretenimento"]).sum(),
    "em nenhuma": (~df["obra_prima"] & ~df["entretenimento"]).sum()}, name="filmes").to_frame()
cat["%_da_base"] = 100 * cat["filmes"] / len(df)
display(cat)
print(f"Cortes: WR P75q = {wr_p75:.3f} | WR P90q = {wr_p90:.3f} | (P90 base inteira = {wr_p90_base:.3f}) | votos Q3 = {v_q3:,.0f} | nota Q1–Q3 = {n_q1}–{n_q3} | duração Q1/Q3 = {d_q1:.0f}/{d_q3:.0f} min")
""")
code(r"""
fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
axes[0].hist(df["wr"], bins=80, color=AZUL)
axes[0].axvline(wr_p90, color=LARANJA, lw=2, label=f"P90 qualificados = {wr_p90:.2f} (obra-prima)")
axes[0].axvline(wr_p75, color=LARANJA, lw=1.2, ls="--", label=f"P75 qualificados = {wr_p75:.2f} (com Oscar)")
axes[0].axvline(C, color=CINZA, lw=1, ls=":", label=f"C = {C:.2f}")
axes[0].set_title(f"Distribuição do WR (m = {m:,.0f} votos)", loc="left"); axes[0].set_xlabel("WR"); axes[0].set_ylabel("Nº de filmes")
axes[0].legend(frameon=False)

amostra_plot = df.sample(8000, random_state=SEED)
base = amostra_plot[~amostra_plot["obra_prima"] & ~amostra_plot["entretenimento"]]
axes[1].scatter(base["log_votos"], base["nota_imdb"], s=3, color="#c8c8c8", label="demais", rasterized=True)
for mask, cor, rot in [(amostra_plot["entretenimento"], LARANJA, "entretenimento"), (amostra_plot["obra_prima"], AZUL, "obra-prima")]:
    sub = amostra_plot[mask]
    axes[1].scatter(sub["log_votos"], sub["nota_imdb"], s=6, color=cor, label=rot, rasterized=True)
axes[1].set_title("Categorias no plano votos × nota (amostra de 8.000)", loc="left")
axes[1].set_xlabel("log10(votos)"); axes[1].set_ylabel("nota IMDb"); axes[1].legend(frameon=False, markerscale=3)
fig.tight_layout()
salvar(fig, "08_wr_categorias")
""")
code(r"""
cortes = {
    "descricao": "Cortes do recomendador Crivo, calculados em analise.ipynb sobre filmes_limpos.csv",
    "n_filmes": int(len(df)),
    "weighted_rating": {
        "formula": "WR = v/(v+m)*R + m/(v+m)*C",
        "C_nota_media": round(float(C), 4),
        "m_votos": float(m), "m_criterio": f"{M_ESCOLHIDO} dos votos",
        "m_alternativos": {k: float(v) for k, v in m_cands.items()}},
    "obra_prima": {
        "regra": "wr >= wr_p90 OR (indicado_oscar AND wr >= wr_p75_com_oscar)",
        "percentis_calculados_em": "filmes qualificados (votos >= m_votos)",
        "n_qualificados": int(qualificados.sum()),
        "wr_p90": round(float(wr_p90), 4), "wr_p75_com_oscar": round(float(wr_p75), 4),
        "alternativa_wr_p90_base_inteira": round(float(wr_p90_base), 4),
        "indicado_oscar": "oscars > 0 (coluna conta indicacoes ao Oscar)",
        "n_filmes": int(df["obra_prima"].sum())},
    "entretenimento": {
        "regra": "votos >= votos_q3 AND nota_q1 <= nota_imdb <= nota_q3",
        "votos_q3": float(v_q3), "nota_q1": float(n_q1), "nota_q3": float(n_q3),
        "n_filmes": int(df["entretenimento"].sum())},
    "duracao_min": {"q1": float(d_q1), "mediana": float(d_q2), "q3": float(d_q3),
                    "faixas": {"curto": f"<= {d_q1:.0f}", "medio": f"{d_q1:.0f} < d <= {d_q3:.0f}", "longo": f"> {d_q3:.0f}"}},
    "percentis_nota": {f"p{int(q*100)}": float(df["nota_imdb"].quantile(q)) for q in (.10, .25, .5, .75, .90)},
    "percentis_votos": {f"p{int(q*100)}": float(df["votos"].quantile(q)) for q in (.10, .25, .5, .75, .90)},
    "percentis_wr": {f"p{int(q*100)}": round(float(df["wr"].quantile(q)), 4) for q in (.10, .25, .5, .75, .80, .90, .95)},
}
Path("../dados/cortes.json").write_text(json.dumps(cortes, ensure_ascii=False, indent=2), encoding="utf-8")

# Tabela pronta para o recomendador: um filme por linha com WR e categorias
cols = ["id", "titulo_exibicao", "ano", "decada", "duracao_min", "faixa_duracao", "nota_imdb", "votos",
        "grupos_genero", "grupo_principal", "indicado_oscar", "wr", "obra_prima", "obra_prima_criterio", "entretenimento"]
df[cols].to_csv("../dados/filmes_categorias.csv", index=False)
print(json.dumps(cortes, ensure_ascii=False, indent=2))
""")

# ---------------------------------------------------------------- 6
md(r"""
## 6. Testes de hipóteses

Todos com α = 0,05, sobre a base sem os 69 filmes de votos incertos. Como n é muito grande, **quase qualquer diferença dá p < 0,05**; a interpretação prática se apoia no **tamanho de efeito**:

| Teste | Efeito | Pequeno | Médio | Grande |
|---|---|---|---|---|
| Kruskal-Wallis | ε² = H/(n−1) | 0,01 | 0,08 | 0,26 |
| Mann-Whitney | correlação rank-biserial r | 0,1 | 0,3 | 0,5 |
| Spearman | ρ | 0,1 | 0,3 | 0,5 |

(referências: Tomczak & Tomczak, 2014; Cohen, 1988)
""")
code(r"""
def classifica(valor, cortes):
    a = abs(valor)
    return "desprezível" if a < cortes[0] else "pequeno" if a < cortes[1] else "médio" if a < cortes[2] else "grande"

def kruskal(base, grupo, var="nota_imdb"):
    # Kruskal-Wallis + épsilon² (Tomczak & Tomczak, 2014)
    grupos = [g[var].values for _, g in base.groupby(grupo)]
    H, p = stats.kruskal(*grupos)
    n = sum(len(g) for g in grupos)
    eps2 = H / (n - 1)
    return H, p, eps2, n, len(grupos)

def dunn(base, grupo, var="nota_imdb"):
    # Pós-teste de Dunn (1964) com correção para empates e ajuste de Holm
    d = base[[grupo, var]].dropna().copy()
    d["posto"] = stats.rankdata(d[var])
    N = len(d)
    _, t = np.unique(d[var], return_counts=True)
    corr_emp = (t**3 - t).sum() / (12 * (N - 1))
    r = d.groupby(grupo)["posto"].agg(["mean", "size"])
    linhas = []
    nomes = r.index.tolist()
    for i in range(len(nomes)):
        for j in range(i + 1, len(nomes)):
            a, b = nomes[i], nomes[j]
            se = np.sqrt((N * (N + 1) / 12 - corr_emp) * (1 / r.loc[a, "size"] + 1 / r.loc[b, "size"]))
            z = (r.loc[a, "mean"] - r.loc[b, "mean"]) / se
            linhas.append([a, b, z, 2 * stats.norm.sf(abs(z))])
    out = pd.DataFrame(linhas, columns=["grupo_A", "grupo_B", "z", "p"])
    # Holm: ordena p, multiplica pelo nº de comparações restantes, garante monotonicidade
    ordem = out["p"].argsort().values
    k = len(out)
    ajust = np.minimum(1, np.maximum.accumulate(out["p"].values[ordem] * (k - np.arange(k))))
    out.loc[out.index[ordem], "p_holm"] = ajust
    out["mediana_A"] = out["grupo_A"].map(d.groupby(grupo)[var].median())
    out["mediana_B"] = out["grupo_B"].map(d.groupby(grupo)[var].median())
    return out

resultados = []   # tabela-resumo final
""")

md(r"""
### 6.1 Nota × gênero principal (Kruskal-Wallis)

- **Justificativa:** comparar a nota (não normal, variâncias desiguais) entre 17 grupos independentes → alternativa não paramétrica à ANOVA de um fator.
- **H0:** as distribuições da nota são iguais em todos os gêneros. **H1:** pelo menos um gênero tende a ter notas diferentes (dominância estocástica).
- **Pressupostos:** (1) observações independentes — cada filme entra uma única vez, pelo `grupo_principal` (por isso não usamos o gênero multivalorado aqui); (2) variável ao menos ordinal — sim; (3) para ler o resultado como diferença de **medianas**, as distribuições deveriam ter forma parecida; como o Levene mostrou dispersões diferentes, a leitura correta é de **dominância estocástica** (um gênero tende a ter notas maiores), complementada pelas medianas.
- **Pós-teste:** Dunn com ajuste de Holm para as 136 comparações.
""")
code(r"""
base_g = dft.dropna(subset=["grupo_principal"])
H, p, eps2, n, k = kruskal(base_g, "grupo_principal")
print(f"H = {H:,.1f} | gl = {k-1} | p = {p:.2e} | n = {n:,} | ε² = {eps2:.3f} ({classifica(eps2, (.01, .08, .26))})")
resultados.append(["Kruskal-Wallis: nota × gênero principal", f"H({k-1}) = {H:,.1f}", p, f"ε² = {eps2:.3f}", classifica(eps2, (.01, .08, .26)), n])

dunn_g = dunn(base_g, "grupo_principal")
print(f"Pares com diferença significativa (Holm): {(dunn_g.p_holm < ALPHA).sum()} de {len(dunn_g)}")
dunn_g.sort_values("z", key=abs, ascending=False).head(10)
""")
code(r"""
# Mapa dos p-valores ajustados do Dunn (ordem = mediana da nota)
nomes = desc_genero.index.tolist()
mat = pd.DataFrame(np.nan, index=nomes, columns=nomes)
for _, r_ in dunn_g.iterrows():
    mat.loc[r_.grupo_A, r_.grupo_B] = mat.loc[r_.grupo_B, r_.grupo_A] = r_.p_holm
sig = (mat < ALPHA).astype(float).where(mat.notna())
fig, ax = plt.subplots(figsize=(10, 8.5))
sns.heatmap(sig, cmap=sns.color_palette(["#eeeeee", AZUL], as_cmap=True), cbar=False,
            linewidths=2, linecolor="white", square=True, ax=ax, mask=mat.isna())
ax.set_title("Dunn-Holm: pares de gêneros com notas significativamente diferentes (azul = p < 0,05)", loc="left", fontsize=11, fontweight="bold")
ax.set_xlabel(""); ax.set_ylabel(""); ax.grid(False)
plt.setp(ax.get_xticklabels(), rotation=60, ha="right")
salvar(fig, "09_dunn_generos")
""")
md(r"""
**Interpretação:** rejeitamos H0 — as notas diferem entre gêneros, e o efeito não é trivial. o ε² ≈ 0,14 indica efeito **médio** (o gênero explica cerca de 14% da variação nos postos da nota) e 102 dos 136 pares diferem após o ajuste de Holm. Documentário (mediana 7,2), Guerra/Histórico (7,0) e Animação (6,9) ocupam o topo; Terror (5,3) é o único gênero que difere de todos os outros, com notas sistematicamente mais baixas, seguido de Ação e Ficção científica (5,9). **Consequência para o Crivo:** o percentil de uma nota deve ser lido *dentro do gênero* (um 6,5 em Terror é relativamente melhor que um 6,5 em Documentário), o que justifica oferecer cortes por gênero numa versão futura e não penalizar gêneros inteiros no ranking geral.
""")

md(r"""
### 6.2 Nota × década (Kruskal-Wallis)

- **Justificativa e pressupostos:** os mesmos de 6.1; cada filme pertence a uma única década (grupos independentes). Década é ordinal, então além do KW olhamos as comparações entre décadas vizinhas (Dunn-Holm).
- **H0:** a distribuição da nota é igual em todas as décadas. **H1:** pelo menos uma década difere.
""")
code(r"""
H, p, eps2, n, k = kruskal(dft, "decada")
print(f"H = {H:,.1f} | gl = {k-1} | p = {p:.2e} | n = {n:,} | ε² = {eps2:.3f} ({classifica(eps2, (.01, .08, .26))})")
resultados.append(["Kruskal-Wallis: nota × década", f"H({k-1}) = {H:,.1f}", p, f"ε² = {eps2:.3f}", classifica(eps2, (.01, .08, .26)), n])
dunn_d = dunn(dft, "decada")
vizinhas = dunn_d[dunn_d.grupo_B - dunn_d.grupo_A == 10]
vizinhas
""")
md(r"""
**Interpretação:** as décadas diferem estatisticamente, mas o ε² ≈ 0,03 indica efeito **pequeno**: a época, sozinha, explica pouco da nota. O padrão das medianas é em U: 6,3 nos anos 1960, queda para 6,0 em 1970–80, subida até 6,6 em 2010 e recuo para 6,3 em 2020–24 (só 1970 × 1980 não difere entre décadas vizinhas). A tendência das medianas (tabela da seção 3) deve ser lida com cuidado por causa do **viés de sobrevivência** da base: para décadas antigas só aparecem os 500 filmes mais lembrados hoje de cada ano, enquanto nas recentes entram também títulos populares de qualidade média. Para o recomendador, isso sugere que o filtro de década é uma preferência do usuário, não um indicador de qualidade.
""")

md(r"""
### 6.3 Nota × indicação ao Oscar (Mann-Whitney U)

- **Justificativa:** dois grupos independentes (indicado × não indicado), nota não normal e grupos muito desbalanceados (≈ 6% indicados) → Mann-Whitney em vez do t de Student.
- **H0:** a nota de um filme indicado não tende a ser maior nem menor que a de um não indicado, P(X > Y) = 0,5. **H1 (unilateral):** filmes indicados tendem a ter notas maiores, P(X > Y) > 0,5. A direção é fixada antes de olhar os dados, porque a indicação é um reconhecimento de qualidade.
- **Pressupostos:** independência entre e dentro dos grupos (cada filme uma vez); variável ordinal; leitura como dominância estocástica (formas diferentes).
- **Efeito:** correlação rank-biserial r = 2·U/(n₁n₂) − 1 (equivale ao delta de Cliff).
- ⚠️ **Confundidor:** filmes indicados também são muito mais votados; repetimos o teste só entre filmes com votos ≥ Q3 para ver se o efeito sobrevive.
""")
code(r"""
def mann_whitney(base, rotulo):
    x = base.loc[base["indicado_oscar"], "nota_imdb"]
    y = base.loc[~base["indicado_oscar"], "nota_imdb"]
    U, p = stats.mannwhitneyu(x, y, alternative="greater")
    r_rb = 2 * U / (len(x) * len(y)) - 1
    print(f"[{rotulo}] n indicados = {len(x):,} (mediana {x.median():.1f}) | n não indicados = {len(y):,} (mediana {y.median():.1f})")
    print(f"   U = {U:,.0f} | p = {p:.2e} | r rank-biserial = {r_rb:.3f} ({classifica(r_rb, (.1, .3, .5))}) | P(indicado > não indicado) ≈ {(r_rb + 1) / 2:.2f}")
    return U, p, r_rb, len(x) + len(y)

U, p, r_rb, n = mann_whitney(dft, "todos os filmes")
resultados.append(["Mann-Whitney (unilateral): nota indicados ao Oscar > não indicados", f"U = {U:,.0f}", p, f"r = {r_rb:.3f}", classifica(r_rb, (.1, .3, .5)), n])
U2, p2, r2, n2 = mann_whitney(dft[dft["votos"] >= dft["votos"].quantile(.75)], "só votos ≥ Q3")
resultados.append(["Mann-Whitney: idem, só filmes com votos ≥ Q3", f"U = {U2:,.0f}", p2, f"r = {r2:.3f}", classifica(r2, (.1, .3, .5)), n2])

fig, ax = plt.subplots(figsize=(7, 4))
sns.violinplot(data=dft.assign(grupo=np.where(dft.indicado_oscar, "Indicado ao Oscar", "Não indicado")),
               x="grupo", y="nota_imdb", order=["Não indicado", "Indicado ao Oscar"],
               palette=[CINZA, AZUL], hue="grupo", legend=False, inner="quartile", cut=0, linewidth=1, ax=ax)
ax.set_title("Nota IMDb: indicados ao Oscar × não indicados", loc="left", fontweight="bold")
ax.set_xlabel(""); ax.set_ylabel("nota IMDb")
salvar(fig, "10_oscar_nota")
""")
md(r"""
**Interpretação:** rejeitamos H0: filmes indicados ao Oscar tendem a ter notas maiores, com efeito **grande** (r ≈ 0,54: um indicado sorteado tem nota maior que um não indicado sorteado em ~77% das vezes; medianas 7,1 × 6,2). Entre filmes igualmente populares (votos ≥ Q3) o efeito cai para médio (r ≈ 0,47) mas continua presente, ou seja, não é só reflexo da popularidade. Isso sustenta usar a indicação ao Oscar como **reforço** do critério de obra-prima (seção 5), mas não como critério único, porque muitos filmes muito bem avaliados nunca foram indicados (documentários, filmes não anglófonos).
""")

md(r"""
### 6.4 Nota × popularidade (correlação de Spearman)

- **Justificativa:** relação entre duas variáveis quantitativas, uma com cauda longa extrema e relação possivelmente não linear → Spearman (postos) em vez de Pearson. Como o log é monotônico, ρ é o mesmo para votos e log10(votos).
- **H0:** ρ = 0 (não há associação monotônica). **H1:** ρ ≠ 0.
- **Pressupostos:** pares independentes (um por filme) e relação aproximadamente monotônica (verificada no gráfico de densidade abaixo; há uma leve queda na faixa de poucos votos, discutida na interpretação). Spearman não exige normalidade nem linearidade.
""")
code(r"""
rho, p = stats.spearmanr(dft["nota_imdb"], dft["votos"])
r_pearson_log = stats.pearsonr(dft["nota_imdb"], dft["log_votos"]).statistic
print(f"ρ de Spearman = {rho:.3f} | p = {p:.2e} | n = {len(dft):,} ({classifica(rho, (.1, .3, .5))}) | ρ² ≈ {rho**2:.2f}")
print(f"(comparação) Pearson nota × log10(votos) = {r_pearson_log:.3f}")
resultados.append(["Spearman: nota × votos", f"ρ = {rho:.3f}", p, f"ρ = {rho:.3f}", classifica(rho, (.1, .3, .5)), len(dft)])

por_dec = dft.groupby("decada").apply(lambda g: stats.spearmanr(g["nota_imdb"], g["votos"]).statistic, include_groups=False).rename("ρ_spearman")
display(por_dec.to_frame())

fig, ax = plt.subplots(figsize=(8, 5))
hb = ax.hexbin(dft["log_votos"], dft["nota_imdb"], gridsize=55, cmap="Blues", mincnt=1, bins="log")
fig.colorbar(hb, ax=ax, label="nº de filmes (escala log)")
# mediana da nota por faixa de log-votos, para evidenciar a forma (monotônica?) da relação
faixas = pd.cut(dft["log_votos"], np.arange(0.5, 7.01, 0.25))
med = dft.groupby(faixas, observed=True)["nota_imdb"].median()
ax.plot([i.mid for i in med.index], med.values, color=LARANJA, lw=2.2, label="mediana da nota por faixa")
ax.set_title(f"Nota × votos (ρ de Spearman = {rho:.2f})", loc="left", fontweight="bold")
ax.set_xlabel("log10(votos)"); ax.set_ylabel("nota IMDb"); ax.legend(frameon=False, loc="lower right")
salvar(fig, "11_nota_votos")
""")
md(r"""
**Interpretação:** há associação positiva, significativa e de magnitude **média** (ρ ≈ 0,30): filmes mais votados tendem a ter notas maiores. A associação é bem mais forte nos filmes antigos (ρ ≈ 0,37–0,48 em 1960–90) do que nos recentes (ρ < 0,10 a partir de 2010): para filmes antigos, ainda ser votado hoje já é sinal de qualidade (sobrevivência), enquanto lançamentos recentes recebem votos pela divulgação, sejam bons ou ruins. A linha de medianas mostra que a relação **não é linear nem estritamente monotônica**: a mediana cai entre ~10 e ~250 votos (faixa com poucos filmes e notas ruidosas), sobe devagar entre mil e 100 mil votos e dispara acima de 100 mil (de ≈ 6,7 para ≈ 8,8). Por isso Spearman (postos) é mais adequado que Pearson. Duas leituras, não excludentes: filmes bons atraem mais público, e filmes pouco vistos têm notas mais ruidosas. Para o Crivo, isso justifica a nota ponderada: sem ela, o ranking misturaria notas confiáveis (centenas de milhares de votos) com notas de poucas dezenas de avaliações. ⚠️ Correlação não implica causalidade, e o recorte "mais populares por ano" restringe a faixa de votos (efeito de restrição de amplitude).
""")

# ---------------------------------------------------------------- 7
md("## 7. Resumo dos testes e análise de sensibilidade")
code(r"""
tab_res = pd.DataFrame(resultados, columns=["teste", "estatística", "p-valor", "tamanho de efeito", "magnitude", "n"])
tab_res["decisão (α=0,05)"] = np.where(tab_res["p-valor"] < ALPHA, "rejeita H0", "não rejeita H0")
tab_res["p-valor"] = tab_res["p-valor"].map(lambda v: "< 0,001" if v < 1e-3 else f"{v:.3f}")
tab_res.to_csv(FIG / "tabela_testes.csv", index=False)
tab_res
""")
code(r"""
# Sensibilidade: refaz os testes incluindo os 69 filmes com votos incertos
sens_rows = []
for nome, base in [("sem incertos (principal)", dft), ("com incertos", df)]:
    bg = base.dropna(subset=["grupo_principal"])
    _, _, e_g, _, _ = kruskal(bg, "grupo_principal")
    _, _, e_d, _, _ = kruskal(base, "decada")
    x = base.loc[base.indicado_oscar, "nota_imdb"]; y = base.loc[~base.indicado_oscar, "nota_imdb"]
    U_, _ = stats.mannwhitneyu(x, y, alternative="greater")
    rho_ = stats.spearmanr(base["nota_imdb"], base["votos"]).statistic
    sens_rows.append([nome, len(base), e_g, e_d, 2 * U_ / (len(x) * len(y)) - 1, rho_])
pd.DataFrame(sens_rows, columns=["base", "n", "ε² gênero", "ε² década", "r Oscar", "ρ nota×votos"])
""")
md(r"""
Os tamanhos de efeito praticamente não mudam com a inclusão dos 69 filmes de votos incertos, então as conclusões não dependem dessa decisão.

### Desafios e limitações

1. **A base não é uma amostra aleatória:** são os ~500 filmes mais populares de cada ano no IMDb. As conclusões valem para "filmes populares de 1960–2024", não para o cinema em geral; há viés de sobrevivência nas décadas antigas e restrição de amplitude nos votos.
2. **Avaliações do IMDb não são uma medida neutra de qualidade:** refletem o público do site (majoritariamente anglófono, jovem e masculino) e estão sujeitas a *review bombing*.
3. **Votos congelados na data da coleta:** filmes de 2023–24 estão subcontados; 69 filmes têm votos incertos (excluídos dos testes, sem impacto nos resultados).
4. **"Oscars" são indicações, não vitórias:** a coluna de vitórias veio zerada. O teste mede o efeito de ser indicado.
5. **Gênero multivalorado:** para garantir independência nos testes usamos só o gênero principal (1º rótulo), o que descarta informação.
6. **n grande:** praticamente todo teste é significativo; por isso as conclusões se apoiam nos tamanhos de efeito.
7. **Cortes por percentil e m = P75 são escolhas de projeto** (⚠️), não derivadas de um critério ótimo; a sensibilidade mostra que o ranking é estável para m entre P50 e P90.
8. **Streamings ainda fora da análise:** dependem da integração com a API do TMDB.
""")

nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, sys.argv[1])
print("ok", len(cells), "células")
