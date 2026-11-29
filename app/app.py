"""
app.py — interface Streamlit do Crivo (recomendador de filmes).

Rodar (da pasta app/):   streamlit run app.py

Fluxo:
  1. Barra lateral: perguntas (gênero, década, tempo disponível, obra-prima ou
     entretenimento; streaming só aparece com TMDB_READ_TOKEN ou TMDB_API_KEY).
  2. "Começar" cria uma Sessao (recomendador.py) com os filtros.
  3. Um filme por vez, com a justificativa estatística.
  4. "Aceito" / "Quero outro" -> atualização bayesiana (bayes.py) -> próximo.
"""
import pandas as pd
import streamlit as st

import dados
import streaming
from bayes import NOMES_DIM
from recomendador import Sessao

st.set_page_config(page_title="Crivo", page_icon="🎬", layout="wide")


@st.cache_resource(show_spinner="Carregando a base de 33 mil filmes...")
def base():
    """Carrega uma vez por servidor (WR, categorias e percentis já calculados)."""
    return dados.carregar_base()


@st.cache_resource(show_spinner=False)
def _servico_streaming():
    """Cliente TMDB + cache em disco (um por servidor)."""
    return streaming.Streaming()


def servico_streaming():
    """None se não houver credencial (checado a cada execução, sem ficar preso no cache)."""
    return _servico_streaming() if streaming.disponivel() else None


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def lista_streamings() -> list[str]:
    return servico_streaming().lista_provedores()


df, cortes, pct = base()
ss = st.session_state
srv = servico_streaming()
if ss.get("streaming_off"):  # credencial recusada nesta sessão
    srv = None

# ---------------------------------------------------------------------------
# Barra lateral: perguntas
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("🎬 Crivo")
    st.caption("Recomendação de filmes guiada por estatística.")
    with st.form("perguntas"):
        generos = st.multiselect("Que gênero você quer ver?", dados.GRUPOS,
                                 placeholder="Qualquer gênero")
        decadas = st.multiselect("De que década?", dados.DECADAS,
                                 format_func=lambda d: f"Anos {str(d)[2:]}" if d < 2000 else f"{d}s",
                                 placeholder="Qualquer década")
        sem_limite = st.checkbox("Não tenho limite de tempo", value=False)
        duracao = st.slider("Tempo disponível (min)", 60, 240, 130, step=10,
                            disabled=sem_limite)
        tipo = st.radio("Obra-prima ou entretenimento?",
                        ["Tanto faz", "Obra-prima", "Entretenimento"], horizontal=False)
        meus_streamings = []
        if srv is not None:
            try:
                opcoes = lista_streamings()
            except streaming.ErroCredencial:
                ss.streaming_off, srv, opcoes = True, None, []
            if srv is not None:
                meus_streamings = st.multiselect("Quais streamings você assina?", opcoes,
                                                 placeholder="Qualquer um (não filtra)")
        with st.expander("Ajuste avançado"):
            lam = st.slider("λ: peso do seu histórico vs. qualidade (WR)", 0.0, 5.0, 2.0, 0.5,
                            help="0 = ranking só pela nota ponderada; maior = aprende mais rápido.")
        comecar = st.form_submit_button("Começar", type="primary", width="stretch")
    if srv is None:
        motivo = ("o TMDB recusou a credencial" if ss.get("streaming_off")
                  else "defina TMDB_READ_TOKEN ou TMDB_API_KEY")
        st.caption(f"Streaming indisponível ({motivo}). O resto do app funciona normalmente.")
    else:
        st.caption("Dados de streaming: JustWatch, via TMDB.")

    with st.expander("Como as categorias foram definidas"):
        st.markdown(
            f"""
- **Nota ponderada (WR)**: $WR = \\frac{{v}}{{v+m}}R + \\frac{{m}}{{v+m}}C$,
  com $m$ = {cortes['m']:,.0f} votos (Q3) e $C$ = {cortes['C']:.2f} (média da base).
- **Obra-prima**: WR > P90 = **{cortes['wr_p90']:.2f}**.
- **Entretenimento**: votos > Q3 ({cortes['votos_q3']:,.0f}) e nota entre
  Q1 ({cortes['nota_q1']:.1f}) e Q3 ({cortes['nota_q3']:.1f}).

Fonte dos cortes: `{cortes['fonte']}`
""".replace(",", ".")
        )

# ---------------------------------------------------------------------------
# Criação da sessão
# ---------------------------------------------------------------------------
if comecar:
    categoria = {"Obra-prima": "obra-prima", "Entretenimento": "entretenimento"}.get(tipo)
    ids = None
    if meus_streamings and srv is not None:
        pre = dados.filtrar(df, generos, decadas, None if sem_limite else duracao, categoria)
        topo = pre.sort_values("wr", ascending=False)["id"]
        try:
            with st.spinner("Consultando streamings no TMDB (até 200 filmes; depois fica em cache)..."):
                ids, n_desc = srv.filtrar_ids(topo, meus_streamings)
            if n_desc:
                st.toast(f"{n_desc} filmes não puderam ser checados no TMDB e ficaram de fora.")
        except streaming.ErroCredencial:
            ss.streaming_off = True
            st.toast("O TMDB recusou a credencial: seguindo sem filtro de streaming.")
            ids = None
    ss.sessao = Sessao(df, pct, cortes, generos=generos, decadas=decadas,
                       duracao_max=None if sem_limite else duracao,
                       categoria=categoria, lam=lam, ids_permitidos=ids)
    ss.atual = ss.sessao.proximo()

if "sessao" not in ss:
    st.header("Responda às perguntas ao lado e clique em Começar")
    st.markdown(
        "O Crivo sugere **um filme por vez**, ordenado pela nota ponderada pelos votos. "
        "A cada *Aceito* ou *Quero outro*, ele atualiza suas preferências pelo "
        "Teorema de Bayes e reordena a fila."
    )
    st.stop()

s: Sessao = ss.sessao


def responder(aceitou: bool):
    """Callback dos botões: atualiza a posteriori e busca o próximo filme."""
    if ss.atual is not None:
        s.responder(ss.atual, aceitou)
    ss.atual = s.proximo()


# ---------------------------------------------------------------------------
# Card do filme
# ---------------------------------------------------------------------------
col_card, col_info = st.columns([3, 2], gap="large")
with col_card:
    st.caption(f"{len(s.candidatos):,} filmes passam nos seus filtros · "
               f"sugestão nº {len(s.vistos)}".replace(",", "."))
    f = ss.atual
    if f is None:
        st.warning("Acabaram os filmes com esses filtros. Afrouxe as respostas ao lado.")
    else:
        with st.container(border=True):
            st.subheader(f["titulo_exibicao"])  # já traz o ano (e o diretor se houver homônimo)
            dur = f"{int(f['duracao_min'])} min" if pd.notna(f["duracao_min"]) else "duração n/d"
            st.write(f"{' · '.join(f['lista_generos'])}  |  {dur}  |  "
                     f"Direção: {f['diretor'] if pd.notna(f['diretor']) else 'n/d'}")
            if pd.notna(f["elenco"]):
                st.caption(f"Elenco: {f['elenco']}")
            m1, m2, m3 = st.columns(3)
            m1.metric("Nota IMDb", f"{f['nota_imdb']:.1f}".replace(".", ","))
            m2.metric("Votos", f"{f['votos']:,}".replace(",", "."))
            m3.metric("WR", f"{f['wr']:.2f}".replace(".", ","))
            st.markdown(f"Categoria: **{f['categoria']}**")
            if srv is not None:
                try:
                    onde = srv.provedores(f["id"])
                except streaming.ErroCredencial:
                    onde = None
                if onde is not None:
                    st.caption("Onde assistir (BR): " + (", ".join(onde) or
                               "não está em streaming por assinatura agora")
                               + " · dados JustWatch via TMDB")
            st.info(s.justificativa(f), icon="📊")
            st.markdown(f"[Ver no IMDb](https://www.imdb.com/title/{f['id']}/)")
        b1, b2 = st.columns(2)
        b1.button("✅ Aceito", on_click=responder, args=(True,),
                  width="stretch", type="primary")
        b2.button("🔄 Quero outro", on_click=responder, args=(False,),
                  width="stretch")

    if s.aceitos:
        st.markdown("#### Sua lista")
        lista = df[df["id"].isin(s.aceitos)][["titulo_exibicao", "ano", "nota_imdb", "wr"]]
        st.dataframe(lista.rename(columns={"titulo_exibicao": "Filme", "ano": "Ano",
                                           "nota_imdb": "Nota", "wr": "WR"}),
                     hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# Painel "o que o Crivo aprendeu" (bom para a apresentação)
# ---------------------------------------------------------------------------
with col_info:
    n_a = sum(a for _, a in s.pref.historico)
    st.markdown(f"#### O que o Crivo aprendeu\n{n_a} aceites e "
                f"{len(s.pref.historico) - n_a} recusas até agora.")
    dim = st.radio("Dimensão", ["genero", "decada", "categoria"],
                   format_func=lambda d: NOMES_DIM[d], horizontal=True)
    t = s.pref.tabela(dim)
    t.index = t.index.map(str)
    st.bar_chart(t[["priori", "posteriori"]], horizontal=True, height=26 * len(t) + 60,
                 color=["#9aa5b1", "#e4572e"], stack=False)
    st.dataframe(t.style.format("{:.3f}"), width="stretch", height=240)
    with st.expander("Fórmula da atualização"):
        st.latex(r"\theta_v \sim \mathrm{Beta}(\alpha_v,\beta_v),\quad "
                 r"E[\theta_v]=\frac{\alpha_v}{\alpha_v+\beta_v}=P(\text{aceite}\mid v)")
        st.latex(r"P(v\mid \text{aceite})=\frac{P(\text{aceite}\mid v)\,P(v)}"
                 r"{\sum_u P(\text{aceite}\mid u)\,P(u)}")
        st.latex(r"\text{score}=z(WR)+\lambda\sum_d \log\frac{P(v_d\mid\text{aceite})}{P(v_d)}")
        st.caption("Aceite: α_v += 1 para cada valor v do filme (gênero divide o peso "
                   "entre os k grupos do filme). Recusa: β_v += 1. Priori de θ_v: Beta(1, 1); "
                   "priori P(v): proporção na base. Detalhes em bayes.py.")
