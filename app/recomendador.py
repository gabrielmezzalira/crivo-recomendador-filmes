"""
recomendador.py — junta filtros, WR e preferências bayesianas numa sessão.

Uso:
    df, cortes, pct = dados.carregar_base()
    s = Sessao(df, pct, cortes, generos=["Terror"], decadas=[1980], duracao_max=120,
               categoria="obra-prima")
    filme = s.proximo()
    s.responder(filme, aceitou=False)   # "Quero outro"
    filme = s.proximo()
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

import dados
from bayes import Preferencias, valores_do_filme


def _fmt_votos(v: float) -> str:
    if v >= 1e6:
        return f"{v/1e6:.1f} mi".replace(".", ",")
    if v >= 1e3:
        return f"{v/1e3:.0f} mil"
    return f"{int(v)}"


def _milhar(n: float) -> str:
    return f"{int(n):,}".replace(",", ".")


def _fmt(x: float, casas: int = 1) -> str:
    return f"{x:.{casas}f}".replace(".", ",")


class Sessao:
    def __init__(
        self,
        base: pd.DataFrame,
        percentis: pd.DataFrame,
        cortes: dict,
        generos=None,
        decadas=None,
        duracao_max=None,
        categoria=None,
        lam: float = 2.0,
        ids_permitidos: set[str] | None = None,
        usar_bayes: bool = True,
    ):
        self.base, self.cortes, self.lam = base, cortes, lam
        self.generos = list(generos or [])
        # guardados para a justificativa não citar o que o próprio filtro já fixou
        self.decadas = [int(d) for d in (decadas or [])]
        self.categoria = categoria
        self.usar_bayes = usar_bayes
        cand = dados.filtrar(base, self.generos, decadas, duracao_max, categoria)
        if ids_permitidos is not None:  # filtro opcional de streaming
            cand = cand[cand["id"].isin(ids_permitidos)]
        self.candidatos = cand.copy()
        # z(WR) entre os candidatos (se só houver 1, desvio é 0 -> z = 0)
        dp = self.candidatos["wr"].std(ddof=0) or 1.0
        self.candidatos["z_wr"] = (self.candidatos["wr"] - self.candidatos["wr"].mean()) / dp
        self.pref = Preferencias(base)
        self.vistos: set[str] = set()
        self.aceitos: list[str] = []
        self._pct = percentis.set_index(["id", "grupo"])
        # Arrays numpy dos candidatos: deixam cada clique em ~ms em vez de
        # reordenar o DataFrame inteiro
        self._cols_g = [c for c in self.candidatos.columns if c.startswith("G_")]
        self._M = self.candidatos[self._cols_g].to_numpy(dtype=float)
        self._dec = self.candidatos["decada"].to_numpy()
        self._cat = self.candidatos["categoria"].to_numpy()
        self._z = self.candidatos["z_wr"].to_numpy()
        self._votos = self.candidatos["votos"].to_numpy(dtype=float)
        self._ids = self.candidatos["id"].to_numpy()
        self._livre = np.ones(len(self.candidatos), dtype=bool)  # ainda não sugerido

    def herdar(self, anterior: "Sessao") -> None:
        """Continua o aprendizado de uma sessão anterior (filtros novos, mesmo gosto):
        mantém as preferências, a lista de aceitos e não repete filme já sugerido."""
        self.pref = anterior.pref
        self.aceitos = list(anterior.aceitos)
        self.vistos = set(anterior.vistos)
        self._livre &= ~np.isin(self._ids, list(self.vistos))

    # ------------------------------------------------------------------
    def _scores(self) -> tuple[np.ndarray, np.ndarray]:
        """(score, pref) de todos os candidatos: score = z(WR) + λ·pref."""
        if self.usar_bayes and self.pref.historico:
            pref = self.pref.pref_vetor(self._M, [c[2:] for c in self._cols_g], self._dec, self._cat)
        else:
            pref = np.zeros(len(self._z))
        return self._z + self.lam * pref, pref

    def ranking(self, n: int = 10) -> pd.DataFrame:
        """Os n melhores candidatos ainda não vistos (para inspeção/tabela)."""
        score, pref = self._scores()
        idx = np.where(self._livre)[0]
        top = idx[np.lexsort((-self._votos[idx], -score[idx]))][:n]
        r = self.candidatos.iloc[top].copy()
        r["pref"], r["score"] = pref[top], score[top]
        return r

    def proximo(self) -> pd.Series | None:
        """Melhor candidato ainda não sugerido (empate: mais votos)."""
        if not self._livre.any():
            return None
        score, _ = self._scores()
        score = np.where(self._livre, score, -np.inf)
        i = int(np.argmax(score + 1e-12 * self._votos))  # desempate por votos
        self._livre[i] = False
        self.vistos.add(self._ids[i])
        return self.candidatos.iloc[i]

    def responder(self, filme: pd.Series, aceitou: bool) -> None:
        self.pref.observar(filme, aceitou)
        if aceitou:
            self.aceitos.append(filme["id"])

    # ------------------------------------------------------------------
    def justificativa(self, f: pd.Series) -> str:
        """Por que este filme: a evidência estatística em linguagem simples."""
        # gênero de referência: o 1º gênero pedido que o filme tem, senão o principal
        g = next((x for x in self.generos if x in f["lista_generos"]), f["grupo_principal"])
        try:
            pct, n = self._pct.loc[(f["id"], g), ["pct_genero", "n_genero"]]
        except KeyError:
            pct, n = float("nan"), 0
        partes = []
        if n and not math.isnan(pct):
            partes.append(f"Nota {_fmt(f['nota_imdb'])} no IMDb, melhor que {math.floor(pct)}% "
                          f"dos {_milhar(n)} filmes de {g} da base.")
        else:
            partes.append(f"Nota {_fmt(f['nota_imdb'])} no IMDb.")
        partes.append(f"Teve {_fmt_votos(f['votos'])} votos (mais que {math.floor(f['pct_votos'])}% "
                      "dos filmes), então essa nota é confiável."
                      if f["votos"] >= self.cortes["m"] else
                      f"Teve {_fmt_votos(f['votos'])} votos, por isso a nota foi puxada um pouco para a média.")
        if f["categoria"] == "obra-prima":
            partes.append("É uma obra-prima: está entre os 10% mais bem avaliados." if f["wr"] >= self.cortes["wr_p90"]
                          else "É uma obra-prima: indicado ao Oscar e entre os 25% mais bem avaliados.")
        elif f["categoria"] == "entretenimento":
            partes.append("É entretenimento: muito visto e com nota na faixa do meio.")
        # Bayes: se a preferência mexeu de verdade na posição, dizer por quê
        if self.usar_bayes and self.pref.historico:
            motivo = self._motivo_bayes(f)
            if motivo:
                partes.append(motivo)
        return " ".join(partes)

    def _fixado(self, d: str, v) -> bool:
        """True se o valor foi fixado pelo filtro (todo candidato tem): não explica nada."""
        if d == "genero":
            return len(self.generos) == 1 and v == self.generos[0]
        if d == "decada":
            return len(self.decadas) == 1
        return self.categoria is not None

    def _motivo_bayes(self, f: pd.Series) -> str | None:
        """Valor do filme com maior lift (>1,15) para citar na justificativa."""
        melhor = None
        for d, vals in valores_do_filme(f).items():
            ls = self.pref.lifts(d)
            for v in vals:
                lv = ls.get(v, 1.0)
                if lv > 1.15 and not self._fixado(d, v) and (melhor is None or lv > melhor[2]):
                    melhor = (d, v, lv)
        if not melhor:
            return None
        d, v, lv = melhor
        return (f"Subiu na fila porque {rotulo(d, v)} aparecem {_fmt(lv, 1)}x mais "
                "nos seus aceites do que na base.")


def rotulo(d: str, v) -> str:
    """Nome amigável de um valor: 1990 -> 'filmes dos anos 90'."""
    if d == "decada":
        v = int(v)
        return f"filmes dos anos {str(v)[2:]}" if v < 2000 else f"filmes dos anos {v}"
    if d == "categoria":
        return {"obra-prima": "obras-primas", "entretenimento": "filmes de entretenimento"}.get(v, "outros filmes")
    return f"filmes de {v}"
