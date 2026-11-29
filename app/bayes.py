"""
bayes.py — atualização bayesiana das preferências a cada Aceito / Quero outro.

MODELO (o mesmo texto está no README, seção "Fórmula"):

Para cada dimensão d ∈ {gênero, década, categoria} e cada valor v dessa
dimensão (ex.: d = gênero, v = Terror):

  Priori      P(v)        = proporção de filmes da base com o valor v
                            (gênero: participação de v no total de rótulos de
                            grupo; década e categoria: frequência relativa).

  Parâmetro   θ_v = P(aceite | v), probabilidade de a pessoa aceitar um filme
              com o valor v. Priori de θ_v: Beta(α0, β0) = Beta(1, 1) (uniforme,
              ou seja, no começo não sabemos nada: E[θ_v] = 0,5 para todo v).

  Verossim.   Cada sugestão é um ensaio de Bernoulli. Se o filme tem o valor v:
                aceite  -> α_v += w      recusa -> β_v += w
              w = 1 para década e categoria; w = 1/k para gênero, quando o
              filme tem k grupos (o crédito do aceite é dividido entre eles).
              Pela conjugação Beta–Bernoulli, a posteriori de θ_v continua Beta:
                θ_v | dados ~ Beta(α_v, β_v),  E[θ_v] = α_v / (α_v + β_v)

  Posteriori  P(v | aceite) = E[θ_v] · P(v) / Σ_u E[θ_u] · P(u)      (Bayes)
              = "dado que a pessoa aceita um filme, qual a chance de ele ser v".

  Reordenação Usamos a razão posteriori/priori (lift):
                lift(v) = P(v | aceite) / P(v) = E[θ_v] / P(aceite)
              lift > 1: a pessoa aceita v mais do que a média; lift < 1: menos.
              (Usar a razão em vez da posteriori pura evita que gêneros muito
              frequentes na base, como Drama, ganhem só por serem comuns.)

              pref(filme) = Σ_d log( média dos lift(v) para os valores v do filme em d )
              score(filme) = z(WR) + λ · pref(filme)

              z(WR) = WR padronizado entre os candidatos que passaram nos filtros.
              λ (padrão 2) controla quanto o histórico pesa contra a qualidade.
              Antes de qualquer resposta, todos os lift valem 1, pref = 0 e o
              ranking é só pelo WR.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

DIMENSOES = ("genero", "decada", "categoria")
NOMES_DIM = {"genero": "gênero", "decada": "década", "categoria": "categoria"}


def valores_do_filme(filme: pd.Series) -> dict[str, list]:
    """Valores de cada dimensão para um filme (gênero é multivalorado)."""
    return {
        "genero": list(filme["lista_generos"]),
        "decada": [int(filme["decada"])],
        "categoria": [filme["categoria"]],
    }


class Preferencias:
    def __init__(self, base: pd.DataFrame, alfa0: float = 1.0, beta0: float = 1.0):
        self.alfa0, self.beta0 = alfa0, beta0
        self.alfa = {d: defaultdict(lambda: alfa0) for d in DIMENSOES}
        self.beta = {d: defaultdict(lambda: beta0) for d in DIMENSOES}
        self.priori = self._priori(base)
        self.historico: list[tuple[str, bool]] = []  # (id, aceitou)

    # -- priori -------------------------------------------------------------
    @staticmethod
    def _priori(base: pd.DataFrame) -> dict[str, dict]:
        gen = base["lista_generos"].explode().value_counts(normalize=True)
        dec = base["decada"].value_counts(normalize=True)
        cat = base["categoria"].value_counts(normalize=True)
        return {
            "genero": gen.to_dict(),
            "decada": {int(k): v for k, v in dec.items()},
            "categoria": cat.to_dict(),
        }

    # -- atualização ---------------------------------------------------------
    def observar(self, filme: pd.Series, aceitou: bool) -> None:
        """Incorpora um aceite (True) ou recusa (False)."""
        for d, vals in valores_do_filme(filme).items():
            w = 1.0 / len(vals)
            for v in vals:
                if aceitou:
                    self.alfa[d][v] += w
                else:
                    self.beta[d][v] += w
        self.historico.append((filme["id"], aceitou))

    # -- quantidades do modelo ----------------------------------------------
    def p_aceite_dado(self, d: str, v) -> float:
        """E[θ_v] = α_v / (α_v + β_v)."""
        a, b = self.alfa[d][v], self.beta[d][v]
        return a / (a + b)

    def posteriori(self, d: str) -> pd.Series:
        """P(v | aceite) para todos os valores v da dimensão d."""
        pri = pd.Series(self.priori[d])
        lik = pd.Series({v: self.p_aceite_dado(d, v) for v in pri.index})
        post = lik * pri
        return post / post.sum()

    def lifts(self, d: str) -> dict:
        """lift(v) = P(v|aceite)/P(v)."""
        post = self.posteriori(d)
        pri = pd.Series(self.priori[d])
        return (post / pri).to_dict()

    def pref(self, candidatos: pd.DataFrame) -> pd.Series:
        """pref(filme) para cada linha de `candidatos`."""
        cols = [c for c in candidatos.columns if c.startswith("G_")]
        v = self.pref_vetor(
            candidatos[cols].to_numpy(dtype=float), [c[2:] for c in cols],
            candidatos["decada"].to_numpy(), candidatos["categoria"].to_numpy(),
        )
        return pd.Series(v, index=candidatos.index)

    def pref_vetor(self, M: np.ndarray, grupos: list[str],
                   decadas: np.ndarray, categorias: np.ndarray) -> np.ndarray:
        """
        Versão vetorizada (numpy) de pref.
          M: matriz indicadora filme x grupo de gênero (0/1), colunas = `grupos`
        gênero: média dos lifts dos k grupos do filme = (M · lift) / k
        """
        lg, ld, lc = self.lifts("genero"), self.lifts("decada"), self.lifts("categoria")
        vet = np.array([lg.get(g, 1.0) for g in grupos])
        g = np.log((M @ vet) / M.sum(axis=1))
        dd = np.log(pd.Series(decadas).map(ld).fillna(1.0).to_numpy(dtype=float))
        c = np.log(pd.Series(categorias).map(lc).fillna(1.0).to_numpy(dtype=float))
        return g + dd + c

    def tabela(self, d: str) -> pd.DataFrame:
        """Priori, P(aceite|v), posteriori e lift, para mostrar na interface."""
        pri = pd.Series(self.priori[d], name="priori")
        post = self.posteriori(d).rename("posteriori")
        lik = pd.Series({v: self.p_aceite_dado(d, v) for v in pri.index}, name="P(aceite|v)")
        t = pd.concat([pri, lik, post], axis=1)
        t["lift"] = t["posteriori"] / t["priori"]
        return t.sort_values("lift", ascending=False)
