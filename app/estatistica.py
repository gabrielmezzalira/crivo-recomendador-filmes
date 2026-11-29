"""
estatistica.py — regras estatísticas do Crivo.

Tudo o que é "número tirado da base" mora aqui, para ficar fácil de trocar
quando a thread de análise publicar os cortes oficiais em ../dados/cortes.json.

Conteúdo:
  * nota_ponderada()     -> WR estilo IMDb (média bayesiana da nota)
  * calcular_cortes()    -> limiares de obra-prima / entretenimento
  * carregar_cortes()    -> usa ../dados/cortes.json se existir, senão calcula
  * classificar()        -> rótulo de categoria por filme
  * percentis_por_genero -> posição percentil da nota dentro de cada gênero
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

CORTES_JSON = Path(__file__).resolve().parent.parent / "dados" / "cortes.json"


# ---------------------------------------------------------------------------
# 1. Nota ponderada (Weighted Rating, fórmula usada pelo IMDb no Top 250)
# ---------------------------------------------------------------------------
def nota_ponderada(nota: pd.Series, votos: pd.Series, m: float, C: float) -> pd.Series:
    """
    WR = v/(v+m) * R + m/(v+m) * C

      R = nota média do filme (nota_imdb)
      v = número de votos do filme
      m = "votos de credibilidade": quantos votos o filme precisa para que a
          própria nota pese tanto quanto a média geral
      C = nota média de toda a base

    Interpretação: é a média a posteriori de um modelo em que a priori da nota
    de qualquer filme é C, com peso equivalente a m votos. Filmes com poucos
    votos são "puxados" para C; filmes com muitos votos ficam com a própria nota.
    """
    v = votos.astype(float)
    return (v / (v + m)) * nota + (m / (v + m)) * C


# ---------------------------------------------------------------------------
# 2. Cortes das categorias
# ---------------------------------------------------------------------------
def calcular_cortes(df: pd.DataFrame) -> dict:
    """
    Calcula os cortes a partir da base inteira.

    FALLBACK: só é usado se ../dados/cortes.json (da análise) não existir.
    SUPOSIÇÕES:
      * m = Q3 dos votos (12.750). Escolha análoga ao IMDb, que usa um mínimo
        de votos alto; com a mediana (2.200) filmes obscuros entrariam no topo.
      * C = média aritmética de nota_imdb.
      * Obra-prima    : WR > P90 do WR.
      * Entretenimento: votos > Q3 dos votos  E  Q1 <= nota <= Q3.
        (popular, mas com nota "típica").
    """
    m = float(df["votos"].quantile(0.75))
    C = float(df["nota_imdb"].mean())
    wr = nota_ponderada(df["nota_imdb"], df["votos"], m, C)
    return {
        "fonte": "calculado em estatistica.calcular_cortes (provisório)",
        "m": m,
        "C": C,
        "wr_p90": float(wr.quantile(0.90)),
        "votos_q3": float(df["votos"].quantile(0.75)),
        "nota_q1": float(df["nota_imdb"].quantile(0.25)),
        "nota_q3": float(df["nota_imdb"].quantile(0.75)),
    }


def _ler_json_oficial(j: dict) -> dict:
    """
    Converte o cortes.json gerado pela análise (analise.ipynb) para as chaves
    planas usadas aqui. Aceita também um JSON já plano (m, C, wr_p90, ...).
    """
    if "weighted_rating" not in j:
        return {k: float(j[k]) for k in ("m", "C", "wr_p90", "votos_q3", "nota_q1", "nota_q3")
                if isinstance(j.get(k), (int, float))}
    wr, op, en = j["weighted_rating"], j["obra_prima"], j["entretenimento"]
    out = {
        "m": wr["m_votos"], "C": wr["C_nota_media"],
        "wr_p90": op["wr_p90"],
        "votos_q3": en["votos_q3"], "nota_q1": en["nota_q1"], "nota_q3": en["nota_q3"],
    }
    if "wr_p75_com_oscar" in op:  # regra extra: indicado ao Oscar e WR >= P75
        out["wr_p75_com_oscar"] = op["wr_p75_com_oscar"]
    return {k: float(v) for k, v in out.items()}


def carregar_cortes(df: pd.DataFrame) -> dict:
    """
    Usa ../dados/cortes.json (da análise) se existir; chaves que faltarem vêm de
    calcular_cortes. Se o arquivo estiver malformado, segue com o cálculo local.
    """
    cortes = calcular_cortes(df)
    if CORTES_JSON.exists():
        try:
            cortes.update(_ler_json_oficial(json.loads(CORTES_JSON.read_text(encoding="utf-8"))))
            cortes["fonte"] = "../dados/cortes.json (análise oficial)"
        except (json.JSONDecodeError, OSError, KeyError, TypeError, ValueError):
            pass
    return cortes


def classificar(df: pd.DataFrame, cortes: dict) -> pd.Series:
    """
    Rótulo de categoria: 'obra-prima', 'entretenimento' ou 'outro'.
    (Se um filme cumprir as duas regras, fica como obra-prima.)

      obra-prima    : WR >= wr_p90
                      OU (indicado ao Oscar E WR >= wr_p75_com_oscar), se o
                      corte do Oscar existir em cortes.json
      entretenimento: votos >= votos_q3 E nota_q1 <= nota <= nota_q3
    """
    obra = df["wr"] >= cortes["wr_p90"]
    if "wr_p75_com_oscar" in cortes and "oscars" in df:
        obra |= (df["oscars"] > 0) & (df["wr"] >= cortes["wr_p75_com_oscar"])
    entre = (
        (df["votos"] >= cortes["votos_q3"])
        & df["nota_imdb"].between(cortes["nota_q1"], cortes["nota_q3"])
    )
    cat = np.select([obra, entre], ["obra-prima", "entretenimento"], default="outro")
    return pd.Series(cat, index=df.index)


# ---------------------------------------------------------------------------
# 3. Percentis (para a justificativa de cada sugestão)
# ---------------------------------------------------------------------------
def percentis_por_genero(df: pd.DataFrame) -> pd.DataFrame:
    """
    Para cada par (filme, grupo de gênero) devolve a posição percentil da
    nota_imdb daquele filme entre todos os filmes do mesmo grupo.
    Um filme multi-gênero aparece uma vez por grupo.
    """
    long = (
        df[["id", "nota_imdb", "grupos_genero"]]
        .dropna(subset=["grupos_genero"])
        .assign(grupo=lambda x: x["grupos_genero"].str.split("|"))
        .explode("grupo")
    )
    # % de filmes do grupo com nota ESTRITAMENTE menor (empates não contam)
    long["n_genero"] = long.groupby("grupo")["id"].transform("size")
    rank_min = long.groupby("grupo")["nota_imdb"].rank(method="min")
    long["pct_genero"] = (rank_min - 1) / long["n_genero"] * 100
    return long[["id", "grupo", "pct_genero", "n_genero"]]
