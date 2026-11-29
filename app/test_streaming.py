"""
Testes do streaming.py com respostas simuladas do TMDB (nenhuma chamada real).
Rodar da pasta app/:   python -m pytest test_streaming.py -q
"""
import json

import pytest
import requests

import streaming as stm


class Resp:
    def __init__(self, status=200, corpo=None, headers=None):
        self.status_code, self._corpo, self.headers = status, corpo or {}, headers or {}

    def json(self):
        return self._corpo


class SessaoFalsa:
    """Responde por caminho; cada rota pode ter uma fila de respostas."""

    def __init__(self, rotas):
        self.rotas = {k: list(v) if isinstance(v, list) else [v] for k, v in rotas.items()}
        self.chamadas = []

    def get(self, url, params=None, headers=None, timeout=None):
        caminho = url.removeprefix(stm.API)
        self.chamadas.append((caminho, dict(params or {}), dict(headers or {})))
        fila = self.rotas.get(caminho)
        if not fila:
            return Resp(404)
        r = fila.pop(0) if len(fila) > 1 else fila[0]
        if isinstance(r, Exception):
            raise r
        return r


def wp(br):
    return Resp(200, {"id": 1, "results": {"BR": br}})


ROTAS = {
    "/find/tt1": Resp(200, {"movie_results": [{"id": 11}]}),
    "/movie/11/watch/providers": wp({"flatrate": [{"provider_name": "Netflix"}],
                                     "rent": [{"provider_name": "Apple TV"}]}),
    "/find/tt2": Resp(200, {"movie_results": [{"id": 22}]}),
    "/movie/22/watch/providers": wp({"ads": [{"provider_name": "Amazon Prime Video with Ads"}]}),
    "/find/tt3": Resp(200, {"movie_results": [{"id": 33}]}),
    "/movie/33/watch/providers": Resp(200, {"results": {"US": {"flatrate": [{"provider_name": "Hulu"}]}}}),
    "/find/tt4": Resp(200, {"movie_results": []}),  # não existe no TMDB
}


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    monkeypatch.setenv("TMDB_READ_TOKEN", "token-de-teste")
    return tmp_path / "cache.json"


def montar(rotas, cache_path, dormidas=None):
    sessao = SessaoFalsa(rotas)
    dormir = (dormidas.append if dormidas is not None else (lambda s: None))
    srv = stm.Streaming(stm.ClienteTMDB(sessao, dormir=dormir), stm.Cache(cache_path))
    return srv, sessao


def test_sem_credencial_fica_indisponivel(monkeypatch):
    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    monkeypatch.delenv("TMDB_READ_TOKEN", raising=False)
    assert not stm.disponivel()
    with pytest.raises(stm.ErroCredencial):
        stm.ClienteTMDB(SessaoFalsa({}))


def test_token_vai_no_cabecalho_e_nao_na_url(ambiente):
    srv, sessao = montar(ROTAS, ambiente)
    srv.provedores("tt1")
    _, params, headers = sessao.chamadas[0]
    assert headers["Authorization"] == "Bearer token-de-teste"
    assert "api_key" not in params


def test_chave_v3_vai_como_parametro(ambiente, monkeypatch):
    monkeypatch.delenv("TMDB_READ_TOKEN")
    monkeypatch.setenv("TMDB_API_KEY", "chave-de-teste")
    srv, sessao = montar(ROTAS, ambiente)
    srv.provedores("tt1")
    _, params, headers = sessao.chamadas[0]
    assert params["api_key"] == "chave-de-teste" and "Authorization" not in headers


def test_provedores_por_tipo_e_pais(ambiente):
    srv, _ = montar(ROTAS, ambiente)
    assert srv.provedores("tt1") == ["Netflix"]              # aluguel (rent) não conta
    assert srv.provedores("tt2") == ["Amazon Prime Video"]   # variante "with Ads" normalizada
    assert srv.provedores("tt3") == []                       # só tem nos EUA
    assert srv.provedores("tt4") == []                       # não achado no TMDB


def test_filtrar_ids(ambiente):
    srv, _ = montar(ROTAS, ambiente)
    ok, desconhecidos = srv.filtrar_ids(["tt1", "tt2", "tt3", "tt4"], ["Netflix"])
    assert ok == {"tt1"} and desconhecidos == 0
    ok, _ = srv.filtrar_ids(["tt1", "tt2"], ["Netflix", "Amazon Prime Video"])
    assert ok == {"tt1", "tt2"}


def test_limite_de_filmes_consultados(ambiente):
    srv, sessao = montar(ROTAS, ambiente)
    srv.filtrar_ids(["tt1", "tt2", "tt3"], ["Netflix"], limite=1)
    assert {c[0] for c in sessao.chamadas} == {"/find/tt1", "/movie/11/watch/providers"}


def test_cache_em_disco_evita_nova_chamada(ambiente):
    srv, sessao = montar(ROTAS, ambiente)
    srv.consultar(["tt1", "tt2"])
    assert json.loads(ambiente.read_text())["tt1"]["p"] == ["Netflix"]
    srv2, sessao2 = montar(ROTAS, ambiente)  # "nova execução" do app
    assert srv2.provedores("tt1") == ["Netflix"]
    assert sessao2.chamadas == []


def test_cache_expirado_consulta_de_novo(ambiente, monkeypatch):
    srv, _ = montar(ROTAS, ambiente)
    srv.consultar(["tt1"])
    agora = stm.time.time()
    monkeypatch.setattr(stm.time, "time", lambda: agora + stm.VALIDADE_S + 1)
    srv2, sessao2 = montar(ROTAS, ambiente)
    srv2.provedores("tt1")
    assert len(sessao2.chamadas) == 2


def test_cache_corrompido_e_ignorado(ambiente):
    ambiente.write_text("{isso não é json")
    srv, _ = montar(ROTAS, ambiente)
    assert srv.provedores("tt1") == ["Netflix"]


def test_429_respeita_retry_after(ambiente):
    rotas = dict(ROTAS)
    rotas["/find/tt1"] = [Resp(429, headers={"Retry-After": "2"}),
                          Resp(200, {"movie_results": [{"id": 11}]})]
    dormidas = []
    srv, _ = montar(rotas, ambiente, dormidas)
    assert srv.provedores("tt1") == ["Netflix"]
    assert dormidas == [2.0]


def test_erro_5xx_e_rede_com_backoff(ambiente):
    rotas = dict(ROTAS)
    rotas["/find/tt1"] = [Resp(503), requests.ConnectionError("caiu"),
                          Resp(200, {"movie_results": [{"id": 11}]})]
    dormidas = []
    srv, _ = montar(rotas, ambiente, dormidas)
    assert srv.provedores("tt1") == ["Netflix"]
    assert dormidas == [0.5, 1.0]


def test_falha_persistente_vira_desconhecido_e_nao_vai_pro_cache(ambiente):
    rotas = dict(ROTAS)
    rotas["/find/tt1"] = Resp(503)
    srv, _ = montar(rotas, ambiente)
    ok, desconhecidos = srv.filtrar_ids(["tt1", "tt2"], ["Netflix", "Amazon Prime Video"])
    assert ok == {"tt2"} and desconhecidos == 1
    assert "tt1" not in json.loads(ambiente.read_text())


def test_401_levanta_erro_de_credencial(ambiente):
    srv, _ = montar({"/find/tt1": Resp(401)}, ambiente)
    with pytest.raises(stm.ErroCredencial):
        srv.filtrar_ids(["tt1"], ["Netflix"])


def test_lista_provedores_ordena_e_limpa(ambiente):
    lista = Resp(200, {"results": [
        {"provider_name": "Globoplay", "display_priorities": {"BR": 3}},
        {"provider_name": "Netflix", "display_priorities": {"BR": 1}},
        {"provider_name": "Netflix Standard with Ads", "display_priorities": {"BR": 2}},
        {"provider_name": "Paramount Plus Apple TV Channel", "display_priorities": {"BR": 4}},
    ]})
    srv, sessao = montar({"/watch/providers/movie": lista}, ambiente)
    assert srv.lista_provedores() == ["Netflix", "Globoplay"]
    assert sessao.chamadas[0][1]["watch_region"] == "BR"


def test_lista_provedores_cai_no_padrao_se_falhar(ambiente):
    srv, _ = montar({"/watch/providers/movie": Resp(503)}, ambiente)
    assert srv.lista_provedores() == stm.PROVEDORES_COMUNS
