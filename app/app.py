"""
app.py — interface Streamlit do Crivo (recomendador de filmes).

Rodar (da pasta app/):   streamlit run app.py

Fluxo:
  1. Barra lateral: perguntas (gênero, década, tempo disponível, obra-prima ou
     entretenimento; streaming só aparece com TMDB_READ_TOKEN ou TMDB_API_KEY).
  2. "Começar" cria uma Sessao (recomendador.py) com os filtros. Com "Usar perfil
     cinematográfico" ligado, a nova herda o aprendizado, a lista e os filmes já
     vistos da anterior; desligado, aprende só com as respostas desta rodada.
     "Limpar filtros" volta as perguntas ao padrão sem mexer na sessão.
  3. Um filme por vez, com a justificativa estatística.
  4. "Aceito" / "Quero outro" -> atualização bayesiana (bayes.py) -> próximo.
"""
import pandas as pd
import streamlit as st

import dados
import streaming
from recomendador import Sessao, _fmt, _milhar, rotulo

st.set_page_config(page_title="Crivo", page_icon="🎬", layout="wide")

AZUL, CINZA = "#257de0", "#9aa5b1"  # as mesmas cores dos slides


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


def nome_decada(d: int) -> str:
    return f"Anos {str(d)[2:]}" if d < 2000 else f"Anos {d}"


df, cortes, pct = base()
ss = st.session_state
srv = servico_streaming()
if ss.get("streaming_off"):  # credencial recusada nesta sessão
    srv = None

# Respostas padrão do formulário. Ficam no session_state para o "Limpar filtros"
# conseguir voltar os widgets a elas (só apagar a chave não limpa um st.form).
PADRAO = {"generos": [], "decadas": [], "duracao": 130, "sem_limite": False,
          "tipo": "Tanto faz", "streamings": [], "lam": 2.0}
for k, v in PADRAO.items():
    if k not in ss:
        ss[k] = v.copy() if isinstance(v, list) else v


def limpar_filtros():
    """Callback do botão Limpar filtros: só as perguntas voltam ao padrão.
    A sessão (filme atual, lista e o que o Crivo aprendeu) continua."""
    for k, v in PADRAO.items():
        ss[k] = v.copy() if isinstance(v, list) else v


# ---------------------------------------------------------------------------
# Barra lateral: perguntas
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("🎬 Crivo")
    st.caption("Um filme por vez, com o motivo da escolha.")
    with st.form("perguntas"):
        generos = st.multiselect("Que gênero você quer ver?", dados.GRUPOS, key="generos",
                                 placeholder="Qualquer gênero")
        decadas = st.multiselect("De que época?", dados.DECADAS, key="decadas",
                                 format_func=nome_decada, placeholder="Qualquer época")
        duracao = st.slider("Quanto tempo você tem?", 60, 240, step=10, key="duracao",
                            format="%d min")
        sem_limite = st.checkbox("Tanto faz a duração", key="sem_limite")
        tipo = st.radio("Que tipo de filme?", ["Tanto faz", "Obra-prima", "Entretenimento"],
                        key="tipo",
                        captions=["", "Os 10% mais bem avaliados", "Muito vistos, com nota mediana"])
        meus_streamings = []
        if srv is not None:
            try:
                opcoes = lista_streamings()
            except streaming.ErroCredencial:
                ss.streaming_off, srv, opcoes = True, None, []
            if srv is not None:
                meus_streamings = st.multiselect("Quais streamings você assina?", opcoes,
                                                 key="streamings",
                                                 placeholder="Qualquer um (não filtra)")
        with st.expander("Ajuste fino"):
            lam = st.slider("Quanto o Crivo aprende com suas respostas", 0.0, 5.0, step=0.5,
                            key="lam",
                            help="0 = ignora suas respostas e ordena só pela nota. "
                                 "Quanto maior, mais rápido a fila se adapta ao seu gosto.")
        usar_perfil = st.toggle(
            "Usar perfil cinematográfico", value=False, key="usar_perfil",
            help="Ligado: o Crivo continua de onde parou, com o que aprendeu nas rodadas "
                 "anteriores, a sua lista e sem repetir filmes. Desligado: cada Começar "
                 "aprende só com as respostas daquela rodada.")
        comecar = st.form_submit_button("Começar", type="primary", width="stretch")
    st.button("Limpar filtros", on_click=limpar_filtros, width="stretch",
              help="Volta as perguntas ao padrão. O filme atual, a sua lista e o que o Crivo aprendeu continuam.")

    if srv is None:
        motivo = ("o TMDB recusou a chave" if ss.get("streaming_off")
                  else "falta a chave do TMDB")
        st.caption(f"Filtro de streaming desligado ({motivo}). O resto funciona normalmente.")
    else:
        st.caption("Dados de streaming: JustWatch, via TMDB.")

    with st.expander("O que é obra-prima e entretenimento?"):
        oscar = ""
        if "wr_p75_com_oscar" in cortes:
            oscar = (f" Indicados ao Oscar entram a partir de "
                     f"{_fmt(cortes['wr_p75_com_oscar'], 2)}.")
        st.markdown(
            f"""
A nota ponderada é a nota do IMDb corrigida pelo número de votos. Filme com poucos votos
fica perto da média geral ({_fmt(cortes['C'], 1)}); com muitos, fica perto da própria nota.
A fila é ordenada por ela.

Obra-prima é filme com nota ponderada de pelo menos {_fmt(cortes['wr_p90'], 2)}, o corte
dos 10% melhores.{oscar}

Entretenimento é filme com pelo menos {_milhar(cortes['votos_q3'])} votos e nota entre
{_fmt(cortes['nota_q1'])} e {_fmt(cortes['nota_q3'])}.
"""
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
            with st.spinner("Vendo onde os filmes estão passando (pode levar alguns segundos)..."):
                ids, n_desc = srv.filtrar_ids(topo, meus_streamings)
            if n_desc:
                st.toast(f"{n_desc} filmes não puderam ser checados nos streamings e ficaram de fora.")
        except streaming.ErroCredencial:
            ss.streaming_off = True
            st.toast("O TMDB recusou a chave: seguindo sem filtro de streaming.")
            ids = None
    nova = Sessao(df, pct, cortes, generos=generos, decadas=decadas,
                  duracao_max=None if sem_limite else duracao,
                  categoria=categoria, lam=lam, ids_permitidos=ids)
    if usar_perfil and "sessao" in ss:  # filtros novos, mesmo gosto
        nova.herdar(ss.sessao)
    ss.sessao = nova
    ss.atual = nova.proximo()

if "sessao" not in ss:
    st.title("Que filme ver hoje?")
    st.markdown(
        "Responda às perguntas ao lado (nenhuma é obrigatória) e clique em Começar. "
        "O Crivo mostra um filme de cada vez: *Aceito* guarda o filme na sua lista e "
        "*Quero outro* passa para o próximo. Conforme você responde, os filmes parecidos "
        "com os que você aceitou vão subindo na fila."
    )
    st.caption("A ordem vem da nota ponderada pelos votos, a mesma conta do Top 250 do IMDb. "
               "Quem reordena a fila com as suas respostas é o Teorema de Bayes.")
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
    st.caption(f"{_milhar(len(s.candidatos))} filmes combinam com o que você pediu · "
               f"{len(s.vistos)}ª sugestão")
    f = ss.atual
    if f is None:
        st.warning("Acabaram os filmes com essas respostas. Mude as perguntas ao lado "
                   "ou clique em Limpar filtros e depois em Começar.")
    else:
        with st.container(border=True):
            st.subheader(f["titulo_exibicao"])  # já traz o ano (e o diretor se houver homônimo)
            if f["categoria"] == "obra-prima":
                st.badge("Obra-prima", color="orange")
            elif f["categoria"] == "entretenimento":
                st.badge("Entretenimento", color="blue")
            dur = f"{int(f['duracao_min'])} min" if pd.notna(f["duracao_min"]) else "duração n/d"
            st.write(f"{' · '.join(f['lista_generos'])}  |  {dur}  |  "
                     f"Direção: {f['diretor'] if pd.notna(f['diretor']) else 'n/d'}")
            if pd.notna(f["elenco"]):
                st.caption(f"Elenco: {f['elenco']}")
            m1, m2, m3 = st.columns(3)
            m1.metric("Nota IMDb", _fmt(f["nota_imdb"]),
                      help="Média das notas dadas pelos usuários do IMDb, de 0 a 10.")
            m2.metric("Votos", _milhar(f["votos"]),
                      help="Quantas pessoas deram nota. Quanto mais votos, mais confiável a nota.")
            m3.metric("Nota ponderada", _fmt(f["wr"], 2),
                      help="A nota do IMDb ajustada pelos votos: com poucos votos, ela fica "
                           f"perto da média geral ({_fmt(cortes['C'], 1)}). A fila é ordenada por ela.")
            if srv is not None:
                try:
                    onde = srv.provedores(f["id"])
                except streaming.ErroCredencial:
                    onde = None
                if onde is not None:
                    st.markdown("Onde assistir: " + (", ".join(onde) or
                                "não está em nenhum streaming por assinatura agora"))
            st.info(s.justificativa(f))
            st.markdown(f"[Ver no IMDb](https://www.imdb.com/title/{f['id']}/)")
        b1, b2 = st.columns(2)
        b1.button("✅ Aceito", on_click=responder, args=(True,),
                  width="stretch", type="primary")
        b2.button("🔄 Quero outro", on_click=responder, args=(False,),
                  width="stretch")

    if s.aceitos:
        st.markdown(f"#### Sua lista ({len(s.aceitos)})")
        lista = df.drop_duplicates("id").set_index("id").loc[s.aceitos]  # na ordem em que aceitou
        st.dataframe(lista[["titulo_exibicao", "ano", "nota_imdb"]].rename(
                         columns={"titulo_exibicao": "Filme", "ano": "Ano", "nota_imdb": "Nota IMDb"}),
                     hide_index=True, width="stretch",
                     column_config={"Ano": st.column_config.NumberColumn(format="%d"),
                                    "Nota IMDb": st.column_config.NumberColumn(format="%.1f")})

# ---------------------------------------------------------------------------
# Painel "o que o Crivo aprendeu" (bom para a apresentação)
# ---------------------------------------------------------------------------
with col_info:
    st.markdown("#### O que o Crivo aprendeu")
    n_a = sum(a for _, a in s.pref.historico)
    n_r = len(s.pref.historico) - n_a
    if not s.pref.historico:
        st.caption("Nenhuma resposta ainda. Por enquanto o gráfico mostra só a base; a barra "
                   "azul, com os seus aceites, aparece depois do primeiro Aceito ou Quero outro.")
    else:
        st.markdown(f"Você aceitou {n_a} e pulou {n_r}. Quando a barra azul é maior que a "
                    "cinza, você aceita aquilo mais do que a média, e esses filmes sobem na fila.")
    dim = st.radio("Ver por", ["genero", "decada", "categoria"], key="ver_por",
                   format_func={"genero": "Gênero", "decada": "Época",
                                "categoria": "Tipo"}.get, horizontal=True)
    t = s.pref.tabela(dim)
    t.index = [rotulo(dim, v).removeprefix("filmes de ").removeprefix("filmes dos ").capitalize()
               if dim != "genero" else str(v) for v in t.index]
    t = t.rename(columns={"priori": "Na base", "posteriori": "Nos seus aceites",
                          "P(aceite|v)": "Chance de aceitar", "lift": "Vezes a média"})
    # Antes da 1ª resposta a posteriori é igual à priori: a barra azul só repetiria a cinza
    colunas, cores = (["Na base", "Nos seus aceites"], [CINZA, AZUL]) if s.pref.historico \
        else (["Na base"], [CINZA])
    st.bar_chart(t[colunas], horizontal=True, height=26 * len(t) + 60,
                 color=cores, stack=False)
    with st.expander("Ver os números (Teorema de Bayes)"):
        st.dataframe(t.style.format("{:.2f}"), width="stretch", height=240)
        st.latex(r"P(\text{aceite}\mid \text{Terror})=\frac{\text{aceites de Terror}+1}{\text{sugestões de Terror}+2}")
        st.latex(r"P(\text{Terror}\mid \text{aceite})=\frac{P(\text{aceite}\mid \text{Terror})\,P(\text{Terror})}{P(\text{aceite})}")
        st.caption("Começamos com 1 aceite e 1 recusa fictícios. Pelo Teorema de Bayes, "
                   "comparamos a parte de cada gênero nos seus aceites com a parte dele na base: "
                   "o que você aceita mais do que o normal sobe na fila.")
