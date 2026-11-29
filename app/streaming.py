"""
streaming.py — MÓDULO OPCIONAL: filtro por streaming via API do TMDB.

Fica isolado porque depende de uma chave de API que o grupo ainda não tem.
Sem a variável de ambiente TMDB_API_KEY, `disponivel()` devolve False e o app
simplesmente esconde o filtro. Nada aqui é chamado se não houver chave.

Fluxo para cada filme (id do IMDb, ex. tt0111161):
  1. GET /3/find/{imdb_id}?external_source=imdb_id      -> id do TMDB
  2. GET /3/movie/{tmdb_id}/watch/providers              -> provedores por país
  3. Pega results["BR"]["flatrate"] (assinatura) e devolve os nomes.

ATENÇÃO (não testado contra a API real, por falta de chave):
  * A API tem limite de requisições; consultamos só os N melhores candidatos
    (padrão 200) e guardamos em cache (st.cache_data no app ou o dict abaixo).
  * Os dados de streaming vêm do JustWatch via TMDB e exigem atribuição
    ("Dados de streaming: JustWatch") na interface.
"""
from __future__ import annotations

import os

import requests

API = "https://api.themoviedb.org/3"
_cache: dict[str, list[str]] = {}

# Nomes como o TMDB costuma devolver para o Brasil (para o multiselect)
PROVEDORES_COMUNS = [
    "Netflix", "Amazon Prime Video", "Disney Plus", "Max", "Globoplay",
    "Apple TV Plus", "Paramount Plus", "Mubi", "Claro video",
]


def disponivel() -> bool:
    return bool(os.environ.get("TMDB_API_KEY"))


def _get(caminho: str, **params) -> dict:
    params["api_key"] = os.environ["TMDB_API_KEY"]
    r = requests.get(f"{API}{caminho}", params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def provedores(imdb_id: str, pais: str = "BR") -> list[str]:
    """Lista de streamings por assinatura onde o filme está no país."""
    if imdb_id in _cache:
        return _cache[imdb_id]
    nomes: list[str] = []
    try:
        achados = _get(f"/find/{imdb_id}", external_source="imdb_id")["movie_results"]
        if achados:
            wp = _get(f"/movie/{achados[0]['id']}/watch/providers")["results"]
            nomes = [p["provider_name"] for p in wp.get(pais, {}).get("flatrate", [])]
    except (requests.RequestException, KeyError):
        nomes = []  # falha de rede/API: trata como "não sabemos" (fica fora)
    _cache[imdb_id] = nomes
    return nomes


def filtrar_ids(imdb_ids, meus_streamings: list[str], limite: int = 200) -> set[str]:
    """Dos primeiros `limite` ids, devolve os disponíveis em algum streaming da pessoa."""
    alvo = set(meus_streamings)
    return {i for i in list(imdb_ids)[:limite] if alvo.intersection(provedores(i))}
