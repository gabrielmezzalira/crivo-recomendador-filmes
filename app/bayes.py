"""
bayes.py — como o Crivo aprende com cada "Aceito" / "Quero outro".

Para cada característica (gênero, década, categoria) e cada valor dela
(ex.: gênero = Terror):

  P(v)            proporção de filmes da base com o valor v.

  P(aceite | v)   frequência de aceites entre os filmes com v que já sugerimos,
                  começando com 1 aceite e 1 recusa fictícios:
                      (aceites + 1) / (sugestões + 2)
                  Antes de qualquer resposta, vale 1/2 para todo v.
                  (No código: alfa conta aceites + 1 e beta conta recusas + 1.
                  No gênero, um filme com k gêneros dá 1/k de crédito a cada um.)

  P(v | aceite)   Teorema de Bayes:
                      P(aceite | v) · P(v) / Σ_u P(aceite | u) · P(u)

  Razão           P(v | aceite) / P(v) ("lift"): acima de 1, a pessoa aceita v
                  mais do que o normal; abaixo de 1, menos. Usamos a razão para
                  que gêneros muito comuns, como Drama, não subam só por serem comuns.

  Fila            score = nota ponderada padronizada (z) + λ · Σ log(razão)
                  λ (padrão 2) diz quanto as respostas pesam contra a nota.
                  Antes de qualquer resposta, todas as razões valem 1 e a fila
                  é só pela nota ponderada.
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
