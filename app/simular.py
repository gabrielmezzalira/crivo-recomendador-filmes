"""
simular.py — testa o recomendador com perfis simulados (usuários-robô).

Cada perfil tem filtros declarados (o que a pessoa responde nas perguntas) e
um gosto OCULTO (o que ela de fato aceita). O robô aceita com probabilidade
0,8 se o filme bate com o gosto oculto e 0,05 caso contrário.

Comparamos, com 30 repetições por perfil:
  * com Bayes  (λ = 2): ranking z(WR) + λ·pref, atualizado a cada resposta
  * sem Bayes  (λ = 0): ranking só por WR (lista fixa)
Métricas: aceites nas 20 primeiras sugestões e sugestões até o 1º aceite.

Rodar:  python simular.py
"""
import numpy as np
import pandas as pd

import dados
from recomendador import Sessao

PERFIS = {
    "Filtros soltos; gosta só de Terror": dict(
        filtros=dict(duracao_max=120),
        gosta=lambda f: "Terror" in f["lista_generos"]),
    "Ação/Ficção; gosta só de anos 80-90": dict(
        filtros=dict(generos=["Ação", "Ficção científica"]),
        gosta=lambda f: f["decada"] in (1980, 1990)),
    "Entretenimento; gosta de Comédia ou Romance": dict(
        filtros=dict(categoria="entretenimento"),
        gosta=lambda f: bool({"Comédia", "Romance"} & set(f["lista_generos"]))),
    "Drama; gosta de obra-prima recente (2000+)": dict(
        filtros=dict(generos=["Drama"]),
        gosta=lambda f: f["decada"] >= 2000 and f["categoria"] == "obra-prima"),
    "Controle: aceita 30% ao acaso": dict(
        filtros=dict(),
        gosta=None),
}
N_SUG, N_REP, P_SIM, P_NAO = 20, 30, 0.8, 0.05


def rodar(df, pct, cortes, perfil, usar_bayes, seed):
    rng = np.random.default_rng(seed)
    s = Sessao(df, pct, cortes, usar_bayes=usar_bayes, **perfil["filtros"])
    aceites, primeiro = 0, None
    for i in range(N_SUG):
        f = s.proximo()
        if f is None:
            break
        p = 0.3 if perfil["gosta"] is None else (P_SIM if perfil["gosta"](f) else P_NAO)
        ok = rng.random() < p
        s.responder(f, ok)
        if ok:
            aceites += 1
            primeiro = primeiro or i + 1
    return aceites, primeiro or N_SUG + 1, len(s.candidatos)


def main():
    df, cortes, pct = dados.carregar_base()
    linhas = []
    for nome, perfil in PERFIS.items():
        for bayes in (True, False):
            r = np.array([rodar(df, pct, cortes, perfil, bayes, seed) for seed in range(N_REP)])
            linhas.append({
                "perfil": nome, "modo": "com Bayes" if bayes else "sem Bayes",
                "candidatos": int(r[0, 2]),
                "aceites/20 (média)": r[:, 0].mean(), "dp": r[:, 0].std(ddof=1),
                "sugestões até 1º aceite (mediana)": np.median(r[:, 1]),
            })
    t = pd.DataFrame(linhas)
    pd.set_option("display.width", 200)
    print(t.round(2).to_string(index=False))
    return t


if __name__ == "__main__":
    main()
