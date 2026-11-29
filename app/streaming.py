"""
streaming.py — filtro por streaming via API do TMDB (provedores no Brasil).

Credencial (NUNCA no código nem no repositório; só em variável de ambiente):
  * TMDB_READ_TOKEN : "Token de Leitura da API" (v4, bearer). Preferido: vai no
                      cabeçalho Authorization e não aparece em URL nem em log.
  * TMDB_API_KEY    : "Chave da API" (v3). Usada só se não houver o token.
Sem nenhuma das duas, `disponivel()` devolve False e o app mostra
"streaming indisponível" e segue sem essa pergunta.

Fluxo para cada filme (id do IMDb, ex. tt0111161):
  1. GET /3/find/{imdb_id}?external_source=imdb_id   -> id do TMDB
  2. GET /3/movie/{tmdb_id}/watch/providers           -> provedores por país
  3. Junta results["BR"] em "flatrate" (assinatura), "free" e "ads" (grátis).

Custo e robustez:
  * Cache em disco (JSON, padrão app/.cache_tmdb.json, fora do git) com validade
    de 7 dias: o mesmo filme não é consultado de novo entre execuções.
  * HTTP 429 (limite de taxa): espera o Retry-After (ou backoff exponencial) e
    tenta de novo; 5xx e falhas de rede também têm novas tentativas.
  * HTTP 401: credencial inválida -> ErroCredencial (o app desliga o filtro).
  * Filme que falhou após as tentativas fica como "desconhecido" (None): sai do
    filtro, não vai para o cache e o app informa quantos foram assim.

Os dados de streaming vêm do JustWatch via TMDB e exigem atribuição
("Dados de streaming: JustWatch") na interface.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

API = "https://api.themoviedb.org/3"
PAIS = "BR"
TIPOS = ("flatrate", "free", "ads")  # o que conta como "está no meu streaming"
VALIDADE_S = 7 * 24 * 3600           # catálogos mudam: refaz a consulta após 7 dias
TENTATIVAS = 4
TIMEOUT_S = 10
CACHE_PADRAO = Path(__file__).resolve().parent / ".cache_tmdb.json"

# Usada se a lista de provedores do TMDB não puder ser obtida.
PROVEDORES_COMUNS = [
    "Netflix", "Amazon Prime Video", "Disney Plus", "HBO Max", "Globoplay",
    "Apple TV+", "Paramount Plus", "MUBI", "Claro video",
]


class ErroCredencial(RuntimeError):
    """Token/chave recusado pelo TMDB (HTTP 401)."""


# ---------------------------------------------------------------------------
# Credencial e HTTP
# ---------------------------------------------------------------------------
def _credencial() -> tuple[str, str] | None:
    token = os.environ.get("TMDB_READ_TOKEN", "").strip()
    if token:
        return "bearer", token
    chave = os.environ.get("TMDB_API_KEY", "").strip()
    if chave:
        return "api_key", chave
    return None


def disponivel() -> bool:
    return _credencial() is not None


def _espera(resp: requests.Response | None, tentativa: int) -> float:
    """Segundos até a próxima tentativa: Retry-After se vier, senão 0,5·2^t."""
    if resp is not None:
        try:
            return min(float(resp.headers.get("Retry-After", "")), 30.0)
        except ValueError:
            pass
    return 0.5 * 2 ** tentativa


class ClienteTMDB:
    """Cliente mínimo com novas tentativas. `sessao` pode ser um dublê nos testes."""

    def __init__(self, sessao=None, dormir=time.sleep):
        cred = _credencial()
        if cred is None:
            raise ErroCredencial("defina TMDB_READ_TOKEN ou TMDB_API_KEY")
        self._tipo, self._valor = cred
        self._sessao = sessao or requests.Session()
        self._dormir = dormir

    def get(self, caminho: str, **params) -> dict | None:
        """JSON da resposta; None se o recurso não existe (404)."""
        headers = {"accept": "application/json"}
        if self._tipo == "bearer":
            headers["Authorization"] = f"Bearer {self._valor}"
        else:
            params["api_key"] = self._valor
        ultimo_erro: Exception | None = None
        for t in range(TENTATIVAS):
            resp = None
            try:
                resp = self._sessao.get(f"{API}{caminho}", params=params,
                                        headers=headers, timeout=TIMEOUT_S)
            except requests.RequestException as e:  # rede, timeout
                ultimo_erro = e
            else:
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code == 404:
                    return None
                if resp.status_code == 401:
                    raise ErroCredencial("TMDB recusou a credencial (HTTP 401)")
                if resp.status_code != 429 and resp.status_code < 500:
                    # Outros 4xx não melhoram tentando de novo
                    raise requests.HTTPError(f"TMDB HTTP {resp.status_code} em {caminho}")
                ultimo_erro = requests.HTTPError(f"TMDB HTTP {resp.status_code} em {caminho}")
            if t < TENTATIVAS - 1:
                self._dormir(_espera(resp, t))
        raise ultimo_erro or RuntimeError("falha desconhecida")


# ---------------------------------------------------------------------------
# Cache em disco
# ---------------------------------------------------------------------------
class Cache:
    """dict imdb_id -> {"p": [nomes] , "t": epoch}, persistido em JSON."""

    def __init__(self, caminho: str | Path | None = None):
        self.caminho = Path(caminho or os.environ.get("CRIVO_TMDB_CACHE", CACHE_PADRAO))
        self._lock = threading.Lock()
        try:
            self._d: dict = json.loads(self.caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._d = {}

    def get(self, chave: str) -> list[str] | None:
        item = self._d.get(chave)
        if item and time.time() - item.get("t", 0) < VALIDADE_S:
            return item["p"]
        return None

    def set(self, chave: str, valor: list[str]) -> None:
        with self._lock:
            self._d[chave] = {"p": valor, "t": time.time()}

    def salvar(self) -> None:
        with self._lock:
            try:
                tmp = self.caminho.with_suffix(".tmp")
                tmp.write_text(json.dumps(self._d, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.caminho)  # escrita atômica
            except OSError:
                pass  # sem permissão de escrita: segue só com o cache em memória


# ---------------------------------------------------------------------------
# Nomes dos provedores
# ---------------------------------------------------------------------------
_VARIANTE = re.compile(r"\s+(standard|basic|premium)?\s*with ads$", re.I)


def normalizar(nome: str) -> str:
    """'Netflix Standard with Ads' -> 'Netflix'; 'Amazon Prime Video with Ads' -> 'Amazon Prime Video'."""
    return _VARIANTE.sub("", nome.strip())


def _nomes(bloco: dict) -> list[str]:
    nomes = {normalizar(p["provider_name"]) for tipo in TIPOS for p in bloco.get(tipo, [])}
    return sorted(nomes)


# ---------------------------------------------------------------------------
# API pública usada pelo app
# ---------------------------------------------------------------------------
class Streaming:
    def __init__(self, cliente: ClienteTMDB | None = None, cache: Cache | None = None,
                 pais: str = PAIS):
        self.cliente = cliente or ClienteTMDB()
        self.cache = cache or Cache()
        self.pais = pais

    def lista_provedores(self, limite: int = 25) -> list[str]:
        """Streamings do país, na ordem de destaque do TMDB (sem 'Channel' e variantes)."""
        try:
            dados = self.cliente.get("/watch/providers/movie", watch_region=self.pais,
                                     language="pt-BR") or {}
        except ErroCredencial:
            raise
        except Exception:
            return PROVEDORES_COMUNS
        res = sorted(dados.get("results", []),
                     key=lambda p: p.get("display_priorities", {}).get(self.pais,
                                                                       p.get("display_priority", 999)))
        nomes: list[str] = []
        for p in res:
            n = normalizar(p["provider_name"])
            if "channel" not in n.lower() and n not in nomes:
                nomes.append(n)
        return nomes[:limite] or PROVEDORES_COMUNS

    def provedores(self, imdb_id: str) -> list[str] | None:
        """Streamings (assinatura ou grátis) do filme no país; None = não foi possível saber."""
        em_cache = self.cache.get(imdb_id)
        if em_cache is not None:
            return em_cache
        try:
            achado = self.cliente.get(f"/find/{imdb_id}", external_source="imdb_id") or {}
            filmes = achado.get("movie_results", [])
            nomes: list[str] = []
            if filmes:
                wp = self.cliente.get(f"/movie/{filmes[0]['id']}/watch/providers") or {}
                nomes = _nomes(wp.get("results", {}).get(self.pais, {}))
        except ErroCredencial:
            raise
        except Exception:
            return None  # não entra no cache: tenta de novo na próxima vez
        self.cache.set(imdb_id, nomes)
        return nomes

    def consultar(self, imdb_ids, limite: int = 200, threads: int = 8) -> dict[str, list[str] | None]:
        """Consulta os primeiros `limite` ids em paralelo e salva o cache no fim."""
        ids = list(dict.fromkeys(imdb_ids))[:limite]
        try:
            with ThreadPoolExecutor(max_workers=threads) as ex:
                resultado = dict(zip(ids, ex.map(self.provedores, ids)))
        finally:
            self.cache.salvar()
        return resultado

    def filtrar_ids(self, imdb_ids, meus_streamings: list[str], limite: int = 200):
        """
        Devolve (permitidos, n_desconhecidos): ids, entre os `limite` primeiros,
        disponíveis em algum streaming da pessoa, e quantos não puderam ser checados.
        """
        alvo = {normalizar(s) for s in meus_streamings}
        res = self.consultar(imdb_ids, limite)
        permitidos = {i for i, nomes in res.items() if nomes and alvo.intersection(nomes)}
        desconhecidos = sum(v is None for v in res.values())
        return permitidos, desconhecidos
