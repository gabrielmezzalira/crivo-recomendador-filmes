"""
dados.py — carga da base limpa e filtros "duros" das perguntas do fluxo.
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

import estatistica as est

# Caminho padrão: ../dados/filmes_limpos.csv. Pode ser trocado
# pela variável de ambiente CRIVO_CSV.
CSV_PADRAO = Path(__file__).resolve().parent.parent / "dados" / "filmes_limpos.csv"

GRUPOS = [
    "Ação", "Animação", "Aventura", "Comédia", "Crime", "Documentário", "Drama",
    "Esporte", "Família", "Fantasia", "Faroeste", "Ficção científica",
    "Guerra/Histórico", "Música/Musical", "Romance", "Suspense/Mistério", "Terror",
]
DECADAS = [1960, 1970, 1980, 1990, 2000, 2010, 2020]
CATEGORIAS = ["obra-prima", "entretenimento", "outro"]


def carregar_base(caminho: str | Path | None = None):
    """
    Lê o CSV, calcula WR, categoria e percentis.
    Devolve (df, cortes, percentis_longos).
    """
    caminho = Path(caminho or os.environ.get("CRIVO_CSV", CSV_PADRAO))
    df = pd.read_csv(caminho)
    # Sem gênero não dá para recomendar por gênero nem calcular percentil: fora.
    df = df.dropna(subset=["grupos_genero"]).reset_index(drop=True)
    df["lista_generos"] = df["grupos_genero"].str.split("|")
    # Matriz indicadora filme x grupo (colunas "G_<grupo>"), usada para
    # vetorizar o cálculo das preferências em bayes.Preferencias.pref
    dummies = df["grupos_genero"].str.get_dummies(sep="|").reindex(columns=GRUPOS, fill_value=0)
    df[[f"G_{g}" for g in GRUPOS]] = dummies.to_numpy()

    cortes = est.carregar_cortes(df)
    df["wr"] = est.nota_ponderada(df["nota_imdb"], df["votos"], cortes["m"], cortes["C"])
    df["categoria"] = est.classificar(df, cortes)
    # % da base com MENOS votos que o filme (popularidade)
    df["pct_votos"] = (df["votos"].rank(method="min") - 1) / len(df) * 100
    pct = est.percentis_por_genero(df)
    return df, cortes, pct


def filtrar(
    df: pd.DataFrame,
    generos: list[str] | None = None,
    decadas: list[int] | None = None,
    duracao_max: int | None = None,
    categoria: str | None = None,
) -> pd.DataFrame:
    """
    Filtros duros (o que a pessoa disse que quer). Lista vazia/None = qualquer.
      generos   : filme entra se tiver PELO MENOS um dos grupos escolhidos
      decadas   : filme entra se a década estiver na lista
      duracao_max: duração <= limite (filmes sem duração saem quando há limite)
      categoria : 'obra-prima' | 'entretenimento' | None (tanto faz)
    """
    mask = pd.Series(True, index=df.index)
    if generos:
        alvo = set(generos)
        mask &= df["lista_generos"].apply(lambda gs: bool(alvo.intersection(gs)))
    if decadas:
        mask &= df["decada"].isin(decadas)
    if duracao_max:
        mask &= df["duracao_min"].le(duracao_max)  # NaN -> False
    if categoria in ("obra-prima", "entretenimento"):
        mask &= df["categoria"].eq(categoria)
    return df[mask]
