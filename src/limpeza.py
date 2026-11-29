"""
Crivo – limpeza da base de filmes (CIN0142 – Estatística e Probabilidade)

Entrada : dados/bruto/world_imdb_movies_top_movies_per_year.csv (ou --entrada)   (33.600 filmes, 1960–2024)
          dados/correcao_votos.csv                           (tabela de correção dos votos)
Saída   : dados/filmes_limpos.csv

Uso:
    python src/limpeza.py                       # usa a tabela de correção já gerada
    python src/limpeza.py --ratings title.ratings.tsv.gz
                                                  # regenera a tabela a partir do arquivo
                                                  # oficial do IMDb (datasets.imdbws.com)

Requisitos: Python 3.9+, pandas, numpy.

Passos (detalhados no LEIAME.md):
 1. remove filmes sem nota IMDb (138)
 2. corrige a coluna `vote` (valores com casa decimal foram inflados 10x no scraping:
    "2.6M" -> 26.000.000, "1.2K" -> 12.000)
 3. converte `duration` ("1h 38m") em minutos; corrige 7 linhas com a classificação
    indicativa deslocada para a coluna de duração
 4. separa `genre` (multivalorado, 191 rótulos) e agrupa em 17 grandes grupos
 5. cria a coluna `decada`
 6. descarta `win` (sempre 0), `budget` e as colunas de bilheteria (>45% nulas) e `link`
 7. sinaliza os 19 pares título+ano repetidos (são filmes distintos, com id distinto)
"""

import argparse
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent      # raiz do repositório
PASTA = RAIZ / "dados"                             # saídas e tabelas auxiliares
# CSV bruto (não versionado): baixe da Base dos Dados e coloque em dados/bruto/
CSV_ORIGINAL = PASTA / "bruto" / "world_imdb_movies_top_movies_per_year.csv"
CORRECAO = PASTA / "correcao_votos.csv"
SAIDA = PASTA / "filmes_limpos.csv"


# --------------------------------------------------------------------------------------
# 1. Votos
# --------------------------------------------------------------------------------------
def votos_ambiguos(v: pd.Series) -> pd.Series:
    """Marca os valores de `vote` que PODEM ter sido inflados.

    O IMDb exibe votos como "850", "3.3K", "33K", "330K", "1.2M". O scraping removeu o
    ponto decimal e multiplicou pelo sufixo, então "3.3K" virou 33.000 (10x o real).
    Logo:
      * v < 10.000            -> exato ("850", "3K"): nunca teve decimal
      * 100.000 <= v < 1M     -> exato ("330K")
      * 10.000 <= v < 100.000 -> ambíguo ("33K" correto ou "3.3K" inflado), exceto
                                 múltiplos de 10.000 ("2.0K" seria exibido "2K")
      * v >= 1M               -> ambíguo ("3M" correto ou "1.2M" -> 12M inflado)
    Não dá para decidir só olhando o número; é preciso uma fonte externa.
    """
    return (v >= 10_000) & (((v < 100_000) & ((v // 1000) % 10 != 0)) | (v >= 1_000_000))


def gerar_correcao(df: pd.DataFrame, ratings_path: Path) -> pd.DataFrame:
    """Regenera a tabela de correção cruzando `id` (tconst) com title.ratings.tsv.gz.

    Regra: para cada voto ambíguo v, compara com os votos atuais do IMDb (c).
    Se c/v < 0,6, o valor do CSV é ~10x maior que o real -> fator 10 (divide por 10).
    Votos quase nunca diminuem, e o crescimento desde o scraping raramente passa de
    2x, então os dois casos ficam bem separados (c/v ~0,1–0,2 vs. ~1–2).
    Casos com 0,25 <= c/v < 0,6 ou c/v >= 2,4 (lançamentos de 2023–24 que ganharam
    muitos votos depois da coleta) são marcados como `incerto`.
    """
    r = pd.read_csv(ratings_path, sep="\t", usecols=["tconst", "numVotes"])
    atual = dict(zip(r.tconst, r.numVotes))
    out = df[["id", "vote"]].rename(columns={"vote": "votos_original"}).copy()
    out["fator"] = 1
    out["metodo"] = "formato_inequivoco"
    out["incerto"] = False
    out["razao_2026"] = np.nan
    amb = votos_ambiguos(out.votos_original)
    for i in out.index[amb]:
        c = atual.get(out.at[i, "id"])
        if c is None:
            out.loc[i, ["metodo", "incerto"]] = ["sem_correspondencia_ratings", True]
            continue
        razao = c / out.at[i, "votos_original"]
        out.loc[i, "razao_2026"] = round(razao, 4)
        out.loc[i, "metodo"] = "ratings_exato"
        out.loc[i, "fator"] = 10 if razao < 0.6 else 1
        out.loc[i, "incerto"] = bool(0.25 <= razao < 0.6 or razao >= 2.4)
    return out


def corrigir_votos(df: pd.DataFrame, corr: pd.DataFrame) -> pd.DataFrame:
    corr = corr[["id", "fator", "metodo", "incerto"]]
    df = df.merge(corr, on="id", how="left", validate="one_to_one")
    assert df.fator.notna().all(), "há filmes sem linha na tabela de correção"
    df["votos_original"] = df["vote"]
    df["votos"] = (df["vote"] / df["fator"]).round().astype(int)
    df = df.rename(columns={"fator": "votos_fator", "metodo": "votos_metodo",
                            "incerto": "votos_incerto"})
    return df.drop(columns="vote")


# --------------------------------------------------------------------------------------
# 2. Duração
# --------------------------------------------------------------------------------------
RE_DUR = re.compile(r"^(?:(\d+)h)?\s?(?:(\d+)m)?$")


def duracao_min(s):
    if pd.isna(s):
        return np.nan
    m = RE_DUR.match(str(s).strip())
    if not m or (m.group(1) is None and m.group(2) is None):
        return np.nan
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)


# --------------------------------------------------------------------------------------
# 3. Gêneros: 191 rótulos do IMDb -> 17 grupos
# --------------------------------------------------------------------------------------
# Cada rótulo pode cair em mais de um grupo (ex.: "Romantic Comedy" -> Romance e Comédia).
# A regra é por palavra-chave (ordem não importa, todos os grupos que casarem são usados);
# EXCECOES tem prioridade e substitui as palavras-chave para o rótulo.
GRUPOS = {
    "Ação": ["Action", "Martial Arts", "Kung Fu", "Gun Fu", "Wuxia", "Samurai",
             "Swashbuckler", "Superhero", "Disaster", "Heist", "Car Action", "Sword  Sandal"],
    "Aventura": ["Adventure", "Quest", "Survival", "Road Trip", "Swashbuckler", "Epic"],
    "Animação": ["Animation", "Anime", "Shnen", "Seinen", "Shjo", "Josei", "Isekai",
                 "Iyashikei", "Mecha"],
    "Comédia": ["Comedy", "Satire", "Slapstick", "Parody", "Farce", "Sitcom", "StandUp",
                "Mockumentary", "Bumbling Detective"],
    "Crime": ["Crime", "Gangster", "Heist", "Caper", "Serial Killer", "Police", "Cop",
              "Drug", "Legal", "Detective", "Giallo"],
    "Documentário": ["Documentary", "News", "Talk Show", "Reality TV", "Game Show"],
    "Drama": ["Drama", "Tragedy", "Soap Opera", "Slice of Life"],
    "Esporte": ["Sport", "Basketball", "Football", "Soccer", "Baseball", "Boxing",
                "Motorsport"],
    "Família": ["Family", "Holiday", "Fairy Tale", "Animal Adventure"],
    "Fantasia": ["Fantasy", "Fairy Tale", "Sword  Sorcery", "Superhero", "Isekai"],
    "Faroeste": ["Western"],
    "Ficção científica": ["SciFi", "Cyberpunk", "Steampunk", "Alien", "Time Travel",
                          "Artificial Intelligence", "Kaiju", "Mecha"],
    "Guerra/Histórico": ["History", "Historical", "War", "Biography", "Period",
                         "Costume", "Samurai", "Sword  Sandal", "Docudrama"],
    "Música/Musical": ["Music", "Concert"],
    "Romance": ["Romance", "Romantic"],
    "Suspense/Mistério": ["Thriller", "Mystery", "Whodunnit", "Suspense", "Spy",
                          "Detective", "Giallo"],
    "Terror": ["Horror", "Giallo", "Splatter"],
}
EXCECOES = {
    "Docudrama": ["Drama", "Guerra/Histórico"],
    "Crime Documentary": ["Documentário"],
    "Sports Documentary": ["Documentário", "Esporte"],
    "Music Documentary": ["Documentário", "Música/Musical"],
    "History Documentary": ["Documentário", "Guerra/Histórico"],
    "Military Documentary": ["Documentário", "Guerra/Histórico"],
    "Mockumentary": ["Comédia"],
    "Extreme Sport": ["Esporte"],
    "Water Sport": ["Esporte"],
    "Holiday Animation": ["Animação", "Família"],
    "Teen Drama": ["Drama"],
    "ComingofAge": ["Drama"],
    "Korean Drama": ["Drama"],
    "Romantic Epic": ["Romance"],
    "Political Thriller": ["Suspense/Mistério"],
}


def mapear_rotulo(rotulo: str) -> list:
    if rotulo in EXCECOES:
        return EXCECOES[rotulo]
    gs = [g for g, chaves in GRUPOS.items() if any(k in rotulo for k in chaves)]
    return gs


def tabela_generos(df: pd.DataFrame):
    rotulos = sorted({g.strip() for s in df.genre.dropna() for g in s.split(",")})
    mapa = {r: mapear_rotulo(r) for r in rotulos}
    sem = [r for r, g in mapa.items() if not g]
    assert not sem, f"rótulos sem grupo: {sem}"
    return mapa


# --------------------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ratings", type=Path, default=None,
                    help="title.ratings.tsv.gz do IMDb para regenerar correcao_votos.csv")
    ap.add_argument("--entrada", type=Path, default=CSV_ORIGINAL,
                    help="CSV bruto da Base dos Dados (padrão: dados/bruto/world_imdb_movies_top_movies_per_year.csv)")
    args = ap.parse_args()

    df = pd.read_csv(args.entrada)
    n0 = len(df)
    assert not df.id.duplicated().any()

    # 1) filmes sem nota (também não têm votos)
    df = df[df.rating_imdb.notna()].copy()
    print(f"sem nota removidos: {n0 - len(df)}")

    # 2) votos
    if args.ratings:
        corr = gerar_correcao(df, args.ratings)
        corr.to_csv(CORRECAO, index=False)
        print(f"tabela de correção regenerada a partir de {args.ratings}")
    corr = pd.read_csv(CORRECAO)
    df = corrigir_votos(df, corr)
    print(f"votos divididos por 10: {(df.votos_fator == 10).sum()} | incertos: {df.votos_incerto.sum()}")

    # 3) duração: 7 linhas têm a classificação indicativa (PG-13, TV-G...) em `duration`
    deslocada = df.duration.notna() & df.duration.map(duracao_min).isna()
    df.loc[deslocada & df.rating_mpa.isna(), "rating_mpa"] = df.loc[deslocada, "duration"]
    df["duracao_min"] = df.duration.map(duracao_min)
    df.loc[df.duracao_min == 0, "duracao_min"] = np.nan
    print(f"duração: {deslocada.sum()} linhas deslocadas corrigidas; nulos = {df.duracao_min.isna().sum()}")

    # 4) gêneros
    mapa = tabela_generos(df)
    listas = df.genre.fillna("").map(lambda s: [g.strip() for g in s.split(",") if g.strip()])
    df["generos"] = listas.map("|".join)
    df["n_generos"] = listas.map(len)
    grupos_por_filme = listas.map(
        lambda ls: sorted({g for r in ls for g in mapa[r]}))
    df["grupos_genero"] = grupos_por_filme.map("|".join)
    df["grupo_principal"] = listas.map(lambda ls: mapa[ls[0]][0] if ls else np.nan)
    for g in GRUPOS:
        ascii_ = unicodedata.normalize("NFKD", g).encode("ascii", "ignore").decode()
        col = "g_" + re.sub(r"\W+", "_", ascii_.lower()).strip("_")   # ex.: g_ficcao_cientifica
        df[col] = grupos_por_filme.map(lambda gs, g=g: g in gs)
    pd.DataFrame([(r, "|".join(gs)) for r, gs in mapa.items()],
                 columns=["rotulo_imdb", "grupos"]).to_csv(PASTA / "mapa_generos.csv", index=False)

    # 5) década
    df["decada"] = (df.year // 10 * 10).astype(int)

    # 7) título+ano repetidos: filmes diferentes (ids diferentes) -> mantidos, sinalizados
    dup = df.duplicated(["title", "year"], keep=False)
    df["titulo_ano_repetido"] = dup
    df["titulo_exibicao"] = df.title + " (" + df.year.astype(str) + ")"
    df.loc[dup, "titulo_exibicao"] = (df.title + " (" + df.year.astype(str) + ", "
                                      + df.director.fillna("dir. desconhecido") + ")")[dup]
    print(f"pares título+ano repetidos: {dup.sum() // 2} (mantidos e sinalizados)")

    # 6) colunas descartadas e renomeação
    df = df.drop(columns=["win", "budget", "gross_world_wide", "gross_us_canada",
                          "gross_opening_weekend", "link", "duration", "genre"])
    df = df.rename(columns={
        "title": "titulo", "year": "ano", "rating_mpa": "classificacao",
        "rating_imdb": "nota_imdb", "director": "diretor", "writer": "roteirista",
        "star": "elenco", "country_origin": "pais_origem",
        "filming_location": "local_filmagem", "production_company": "produtora",
        "language": "idioma", "nomination": "indicacoes", "oscar": "oscars"})
    primeiras = ["id", "titulo", "titulo_exibicao", "ano", "decada", "duracao_min",
                 "nota_imdb", "votos", "votos_original", "votos_fator", "votos_metodo",
                 "votos_incerto", "classificacao", "generos", "n_generos", "grupos_genero",
                 "grupo_principal"]
    df = df[primeiras + [c for c in df.columns if c not in primeiras]]
    df.to_csv(SAIDA, index=False)
    print(f"linhas finais: {len(df)} | colunas: {df.shape[1]} -> {SAIDA}")


if __name__ == "__main__":
    main()
