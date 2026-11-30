# app.py  — AI Research Radar 網站主程式（Phase 7b）
from datetime import datetime
import pandas as pd
import streamlit as st

from config import get_missing_keys
from services.gemini_service import (
    expand_keywords, classify_papers, interpret_trends,
    explore_research_directions, generate_research_plan,
    GeminiError,
)
from services.openalex_service import search_multi, fetch_year_counts, OpenAlexError
from utils.data_processor import (
    yearly_counts, category_distribution, category_by_year,
    build_trend_facts, make_fact_statements, recommend_reading,
)
from utils.network_graph import (
    build_citation_graph, build_thematic_graph, create_network_figure,
)
from utils.report import build_markdown_report
from utils.pdf_generator import build_pdf_report
from utils.visualization import yearly_bar, category_bar, category_year_chart
import importlib
import utils.selection_assistant
importlib.reload(utils.selection_assistant)
from utils.selection_assistant import render_selection_qa_assistant
from utils.storage import (
    save_history, load_history_list, get_history_item, delete_history_item,
    get_bookmarks, is_paper_bookmarked, toggle_paper_bookmark, remove_paper_bookmark,
    is_direction_bookmarked, toggle_direction_bookmark, remove_direction_bookmark,
    export_bookmarks_markdown,
)

st.set_page_config(page_title="AI Research Radar", page_icon="📡", layout="wide")

EXAMPLES = [
    "生成式 AI 對大學生學習的影響",
    "社群媒體使用與青少年心理健康",
    "遠距工作對員工生產力的影響",
    "電動車普及對都市交通的影響",
]
NOW_YEAR = datetime.now().year
ANALYSIS_STEPS = ("categories", "facts", "interp", "explore")

# ---------- 狀態 ----------
for key, default in {"stage": "home", "topic": "", "kw": None, "df": None, "stats": None,
                     "topic_input": "", "analysis": {}, "queries": [],
                     "year_from": 2020, "year_to": NOW_YEAR}.items():
    st.session_state.setdefault(key, default)


# ---------- 快取（相同輸入不重複呼叫 API）----------
@st.cache_data(ttl=86400, show_spinner=False)
def cached_keywords(topic):
    return expand_keywords(topic)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_search(queries, year_from, year_to, max_results):
    return search_multi(list(queries), year_from, year_to, max_results)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_year_counts(query, year_from, year_to):
    return fetch_year_counts(query, year_from, year_to)


@st.cache_data(ttl=86400, show_spinner=False)
def cached_classify(df, topic):
    return classify_papers(df, topic)


@st.cache_data(ttl=86400, show_spinner=False)
def cached_trends(facts, categories, topic):
    return interpret_trends(facts, categories, topic)


@st.cache_data(ttl=86400, show_spinner=False)
def cached_explore(df, categories, topic):
    return explore_research_directions(df, categories, topic)


# ---------- 導覽與小工具 ----------
def set_example(text):
    st.session_state["topic_input"] = text


def nav(stage):
    """給按鈕的 on_click 使用：先切換頁面，再重新執行程式。"""
    st.session_state.stage = stage


def go(stage):
    st.session_state.stage = stage
    st.rerun()


def reset_analysis():
    st.session_state.analysis = {}
    cached_classify.clear()
    cached_trends.clear()
    cached_explore.clear()
    for k in list(st.session_state.keys()):
        if k.startswith("pdf_") or k.startswith("plan_"):
            del st.session_state[k]


def bullets(items):
    return "\n".join(f"- {x}" for x in items)


def show_flags(flags):
    for f in flags or []:
        st.caption(f"⚠ {f}")


def render_refs(ids, index, label="對應論文"):
    """顯示對應論文清單（可展開），每篇附 OpenAlex 原始連結。"""
    if not ids:
        st.caption("沒有有效對應的論文")
        return
    with st.expander(f"{label}（{len(ids)} 篇）"):
        for oid in ids:
            row = index.get(oid)
            if row is None:
                continue
            title = str(row["title"]).replace("[", "(").replace("]", ")")
            note = "" if row["has_abstract"] else "（無摘要，僅依標題判斷）"
            st.markdown(f"- ({row['year']}) [{title}]({row['openalex_url']}){note}")


def render_paper_table(df, with_category=False):
    cols = ["year", "title", "authors", "cited_by_count", "has_abstract", "is_oa", "openalex_url", "doi"]
    names = {"year": "年份", "title": "標題", "authors": "作者", "cited_by_count": "引用次數",
             "has_abstract": "有摘要", "is_oa": "開放取用", "openalex_url": "OpenAlex", "doi": "DOI"}
    if with_category and "category" in df.columns:
        cols.insert(1, "category")
        names["category"] = "分類"
    st.dataframe(
        df[cols].rename(columns=names), hide_index=True,
        column_config={
            "OpenAlex": st.column_config.LinkColumn("OpenAlex", display_text="開啟"),
            "DOI": st.column_config.LinkColumn("DOI", display_text="開啟"),
        },
    )


# ---------- 頂部主標題導覽 ----------
def render_top_header():
    st.markdown(
        """
        <style>
        .st-key-top_brand_home_link {
            display: inline-block !important;
            margin: 0 !important;
            padding: 0 !important;
        }
        .st-key-top_brand_home_link button {
            background: transparent !important;
            background-color: transparent !important;
            border: none !important;
            border-color: transparent !important;
            box-shadow: none !important;
            outline: none !important;
            padding: 0 !important;
            margin: 0 !important;
            cursor: pointer !important;
            text-align: left !important;
            display: inline-block !important;
            min-height: 0 !important;
            height: auto !important;
        }
        .st-key-top_brand_home_link button:hover {
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
        }
        .st-key-top_brand_home_link button:focus,
        .st-key-top_brand_home_link button:active {
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
            outline: none !important;
        }
        .st-key-top_brand_home_link button p,
        .st-key-top_brand_home_link button span,
        .st-key-top_brand_home_link button div {
            font-size: 2.3rem !important;
            font-weight: 750 !important;
            color: var(--text-color, #0F172A) !important;
            line-height: 1.25 !important;
            margin: 0 !important;
            padding: 0 !important;
            transition: color 0.15s ease !important;
        }
        .st-key-top_brand_home_link button:hover p,
        .st-key-top_brand_home_link button:hover span {
            color: var(--primary-color, #2563EB) !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if st.button("📡 AI Research Radar", key="top_brand_home_link", help="點擊主標題返回搜尋首頁"):
        go("home")

    if st.session_state.stage == "home":
        st.caption("Academic Research Exploration & Intelligence Platform")
    else:
        st.caption("學術研究雷達助手 ｜ 點擊上方主標題隨時回到搜尋頁")
        st.divider()


# ---------- 首頁 ----------
def render_home():
    st.write("輸入你感興趣的研究主題，系統會從 OpenAlex 搜尋真實的學術論文，"
             "協助你整理研究主題、了解趨勢，並探索值得進一步研究的問題。")

    st.text_input("研究主題", key="topic_input", max_chars=200,
                  placeholder="例如：生成式 AI 對大學生學習的影響")

    st.write("或試試這些範例：")
    cols = st.columns(len(EXAMPLES))
    for col, text in zip(cols, EXAMPLES):
        col.button(text, on_click=set_example, args=(text,), key=f"ex_{text}")

    if st.button("開始探索", type="primary"):
        topic = st.session_state.topic_input.strip()
        if not topic:
            st.warning("請先輸入研究主題。")
            return
        try:
            with st.spinner("AI 正在理解主題並擴展關鍵字…"):
                kw = cached_keywords(topic)
        except GeminiError as e:
            st.error(str(e))
            return
        for k in list(st.session_state.keys()):
            if k.startswith("pdf_") or k.startswith("plan_"):
                del st.session_state[k]
        st.session_state.update(topic=topic, kw=kw, df=None, stats=None, analysis={})
        st.session_state.pop("queries_text", None)  # 換主題時重設搜尋詞輸入框
        go("keywords")

    st.divider()
    st.subheader("使用流程")
    c1, c2, c3 = st.columns(3)
    c1.markdown("**① 輸入主題**\n\nAI 轉成英文學術關鍵字，你可以調整")
    c2.markdown("**② 搜尋文獻**\n\n從 OpenAlex 取得真實論文並附原始連結")
    c3.markdown("**③ 探索方向**\n\n分類、趨勢與研究問題，每項都能追溯到論文")


# ---------- ① 關鍵字確認 ----------
def render_keywords():
    kw = st.session_state.kw
    st.title("① 確認搜尋關鍵字")
    st.write(f"**研究主題**：{st.session_state.topic}")
    st.write(f"**英文表達**：{kw.topic_en}")
    st.write(f"**AI 的理解**：{kw.topic_summary_zh}")

    c1, c2, c3 = st.columns(3)
    c1.markdown("**核心關鍵字**\n\n" + bullets(kw.keywords))
    c2.markdown("**同義詞**\n\n" + bullets(kw.synonyms))
    c3.markdown("**相關概念**\n\n" + bullets(kw.related_concepts))

    st.divider()
    st.text_area("搜尋詞（每行一組，最多使用前 5 組，可自行修改）",
                 value="\n".join(kw.search_queries), height=150, key="queries_text")
    year_from, year_to = st.slider("出版年份範圍", 2000, NOW_YEAR, (2020, NOW_YEAR))
    max_results = st.selectbox("論文數量上限", [30, 40, 60], index=1,
                               help="AI 分析最多一次處理 60 篇，數量越多等待越久。")

    b1, b2 = st.columns([1, 5])
    if b1.button("← 返回"):
        go("home")
    if b2.button("搜尋文獻", type="primary"):
        queries = tuple(q.strip() for q in st.session_state.queries_text.splitlines() if q.strip())[:5]
        if not queries:
            st.warning("請至少保留一組搜尋詞。")
            return
        try:
            with st.spinner("正在從 OpenAlex 搜尋論文…"):
                df, stats = cached_search(queries, year_from, year_to, max_results)
        except OpenAlexError as e:
            st.error(str(e))
            return
        if df.empty:
            st.warning("沒有找到符合條件的論文，請放寬年份範圍或修改搜尋詞。")
            return
        st.session_state.update(df=df, stats=stats, analysis={}, queries=list(queries),
                                year_from=year_from, year_to=year_to)
        go("results")


# ---------- ② 搜尋結果 ----------
def render_results():
    df, stats = st.session_state.df, st.session_state.stats
    st.title("② 搜尋到的學術論文")
    st.write(f"**研究主題**：{st.session_state.topic}")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("論文數", stats["final_count"])
    m2.metric("有摘要", stats["with_abstract"])
    m3.metric("無摘要", stats["without_abstract"])
    m4.metric("移除重複", stats["duplicates_removed"])

    hits = "；".join(f"「{q}」{n:,} 篇" for q, n in stats["per_query_total"].items())
    st.info("這裡只列出依相關度取得的部分論文，不代表整個領域的全部文獻。"
            f"各搜尋詞在 OpenAlex 中符合的論文數：{hits}。")
    if stats["without_abstract"]:
        st.caption("沒有摘要的論文，後續 AI 分析只會依標題判斷，不會假裝讀過內容。")

    render_paper_table(df)

    b1, b2, b3 = st.columns([1, 1, 4])
    if b1.button("← 修改搜尋"):
        go("keywords")
    if b2.button("重新開始"):
        go("home")
    if len(df) < 5:
        b3.caption("論文數量少於 5 篇，無法進行 AI 分析，請放寬年份範圍或修改搜尋詞。")
    elif b3.button("開始 AI 分析", type="primary"):
        go("analysis")


# ---------- ③ AI 分析 ----------
def run_analysis():
    """依序執行分析步驟；已完成的步驟會跳過，所以失敗後重試不會從頭來過。"""
    a = st.session_state.analysis
    topic, df = st.session_state.topic, st.session_state.df
    with st.status("AI 分析進行中，請稍候…", expanded=True) as status:
        try:
            if "categories" not in a:
                st.write("① 正在歸納研究主題分類…")
                df_cat, categories, cls_stats = cached_classify(df, topic)
                a.update(df=df_cat, categories=categories, cls_stats=cls_stats)
            if "facts" not in a:
                st.write("② 正在統計年度趨勢…")
                full_counts = None
                try:
                    full_counts = cached_year_counts(
                        st.session_state.queries[0], st.session_state.year_from, st.session_state.year_to)
                except OpenAlexError:
                    pass  # 取不到資料庫整體統計時，只顯示樣本統計
                a["full_counts"] = full_counts
                a["facts"] = build_trend_facts(a["df"], full_counts)
            if "interp" not in a:
                st.write("③ 正在解讀研究趨勢…")
                a["interp"] = cached_trends(a["facts"], a["categories"], topic)
            if "explore" not in a:
                st.write("④ 正在探索研究問題與方向…")
                a["explore"], a["explore_stats"] = cached_explore(a["df"], a["categories"], topic)
        except (GeminiError, OpenAlexError) as e:
            status.update(label="分析中斷", state="error")
            st.error(f"{e}\n\n已完成的步驟會保留，按下方「重試」會從中斷處繼續。")
            return False
        status.update(label="分析完成", state="complete", expanded=False)
        try:
            save_history(
                topic, st.session_state.kw, st.session_state.queries,
                st.session_state.year_from, st.session_state.year_to,
                st.session_state.stats, a["df"], a
            )
        except Exception as e:
            st.warning(f"儲存歷史紀錄時發生異常：{e}")
    return True


def render_categories_tab(a, index):
    st.caption("分類由 AI 依據論文標題與摘要歸納，每篇論文只歸入一個分類。"
               "同樣的資料重新分析，分類名稱與歸屬可能略有不同。")
    for c in a["categories"]:
        with st.container(border=True):
            st.subheader(c["name"])
            st.caption(f"{c['n_papers']} 篇論文（其中 {c['n_title_only']} 篇僅依標題判斷）")
            st.write(c["description"])
            if c["research_questions"]:
                st.markdown("**此分類主要探討的研究問題（AI 整理）**\n\n" + bullets(c["research_questions"]))
            render_refs(c["paper_ids"], index)


def render_trend_tab(a):
    facts = a["facts"]
    cy = facts["current_year"]
    st.info(
        "統計數字全部由程式依 OpenAlex 實際資料計算，AI 只負責解讀。"
        f"樣本圖只涵蓋本次分析的 {facts['sample_size']} 篇論文（依相關度取得，不是隨機樣本）；"
        "資料庫圖是 OpenAlex 中符合搜尋詞的論文年度數量，仍受搜尋詞與資料庫收錄範圍影響，"
        f"不等於整個領域的完整發表量。{cy} 年尚未結束，圖中以 * 標示。")

    c1, c2 = st.columns(2)
    fig1 = yearly_bar(yearly_counts(a["df"]), "樣本年度論文數", cy)
    if fig1 is not None:
        c1.plotly_chart(fig1, key="chart_sample")
    fig2 = yearly_bar(a.get("full_counts"), "資料庫年度論文數", cy)
    if fig2 is not None:
        c2.plotly_chart(fig2, key="chart_full")
        c2.caption(f"依第一組搜尋詞「{st.session_state.queries[0]}」統計")
    else:
        c2.caption("這次無法取得資料庫整體年度統計。")

    c3, c4 = st.columns(2)
    fig3 = category_bar(category_distribution(a["df"]))
    if fig3 is not None:
        c3.plotly_chart(fig3, key="chart_cat")
    fig4 = category_year_chart(category_by_year(a["df"]), cy)
    if fig4 is not None:
        c4.plotly_chart(fig4, key="chart_cat_year")
    else:
        c4.caption("樣本涵蓋的年份少於兩年，無法呈現各分類的年度變化。")

    st.subheader("數據事實（由程式計算）")
    for s in make_fact_statements(facts):
        st.markdown(f"- {s}")

    st.subheader("AI 推論（不是數據事實）")
    st.caption("以下是 AI 根據上方統計數字所做的推測，僅供參考，請勿當作確定的結論。")
    for item in a["interp"]["inferences"]:
        st.markdown(f"- {item['text']}")
        if item["unverified_numbers"]:
            st.caption("⚠ 這則推論提到的數字（" + "、".join(item["unverified_numbers"])
                       + "）不在程式提供的統計中，請勿直接採信。")

    st.subheader("分析限制")
    for lim in a["interp"]["limitations"]:
        st.markdown(f"- {lim}")


def render_network_tab(df, categories):
    st.subheader("論文引用與關聯網絡分析")
    st.caption("視覺化呈現本次檢索論文間的直接引用脈絡與學術主題相關性，協助識別關鍵文獻與跨領域聚類。")

    if df is None or df.empty:
        st.info("目前無論文資料可供繪製網絡圖。")
        return

    # 視圖模式選擇與篩選設定
    col_mode, col_filter1, col_filter2 = st.columns([2, 1.2, 1.2])
    with col_mode:
        mode_choice = st.radio(
            "網絡視圖模式",
            options=["論文引用網絡 (Citation Network)", "主題與學術相關性 (Thematic Network)"],
            horizontal=True,
            key="network_mode_radio",
        )
    is_citation = "引用" in mode_choice
    mode_key = "citation" if is_citation else "thematic"

    max_c = int(df["cited_by_count"].max()) if not df.empty and pd.notna(df["cited_by_count"].max()) else 0

    with col_filter1:
        show_labels = st.checkbox("顯示論文簡短標題", value=False, key="net_show_labels")

    with col_filter2:
        if max_c > 0:
            min_cites = st.slider(
                "過濾最低被引次數",
                min_value=0,
                max_value=min(max_c, 50),
                value=0,
                step=1,
                help="過濾掉全域引用次數較低的論文，專注核心代表著作",
                key="net_min_cites",
            )
        else:
            min_cites = 0

    # 主題相關性模式下可額外調節關聯門檻
    min_score = 1.5
    if not is_citation:
        with st.expander("進階網絡參數設定", expanded=False):
            min_score = st.slider(
                "主題關聯強度門檻",
                min_value=1.0,
                max_value=3.5,
                value=1.5,
                step=0.5,
                help="數值越高，僅保留同時具備相同分類、共同學術概念或引用關係的緊密連線",
                key="net_min_score",
            )

    # 建構圖表
    with st.spinner("正在計算網絡拓撲與佈局..."):
        if is_citation:
            G, metrics = build_citation_graph(df, min_citations=min_cites)
        else:
            G, metrics = build_thematic_graph(df, min_score=min_score, min_citations=min_cites)

    # 呈現關鍵指標卡片
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("網絡論文節點", f"{metrics.get('total_nodes', 0)} 篇")
    if is_citation:
        m2.metric("內部互引連線", f"{metrics.get('total_edges', 0)} 條")
        top_cites = metrics.get("top_paper_cites", 0)
        m3.metric("群內最高被引", f"{top_cites} 次" if top_cites > 0 else "0 次")
        m4.metric("學術聚類子群", f"{metrics.get('connected_components_count', 0)} 個")
    else:
        m2.metric("主題關聯連線", f"{metrics.get('total_edges', 0)} 條")
        top_conns = metrics.get("top_paper_cites", 0)
        m3.metric("最多關聯連線數", f"{top_conns} 條" if top_conns > 0 else "0 條")
        m4.metric("主題聚類子群", f"{metrics.get('connected_components_count', 0)} 個")

    # 繪製圖表
    fig = create_network_figure(G, mode=mode_key, show_labels=show_labels, height=650)
    st.plotly_chart(fig, use_container_width=True, key=f"plotly_net_{mode_key}_{min_cites}_{show_labels}")

    # 互動提示與說明
    if is_citation and metrics.get("total_edges", 0) == 0:
        st.info("提示：本次檢索的論文可能年份較近或分屬不同研究視角，文獻間無直接引用關係。建議切換至「**主題與學術相關性**」視圖，可根據分類與學術主題檢視各篇文獻的群聚關係。")

    with st.expander("網絡圖互動指南與關鍵文獻發現", expanded=False):
        st.markdown(
            """
            **網絡圖判讀指南：**
            - **節點大小（Node Size）**：反映論文在整體學術界的引用總數（Cited By Count），節點愈大代表該論文在學界被引次數愈高。
            - **節點色彩（Node Color）**：依據 AI 分類的主題群組著色。可直接點擊右方／下方**圖例分類**，即時切換顯示或過濾該分類的論文。
            - **連線意涵（Edges）**：
              - **引用網絡模式**：連線帶有引用方向（A 引用 B），反映領域內知識傳承與基礎論文（Hub Paper）。
              - **主題關聯模式**：連線權重綜合了共同 AI 分類、主要領域、次領域關鍵詞與直接引用，反映論文間的學術概念親疏度。
            - **互動操作**：滑鼠懸停於節點可檢視標題、作者、年份與分類；支援滑鼠滾輪縮放與拖曳移動。
            """
        )

        # 核心文獻排行榜
        if G.number_of_nodes() > 0:
            st.markdown("#### 本次網絡核心樞紐論文")
            in_degrees = dict(G.in_degree()) if hasattr(G, "in_degree") else dict(G.degree())
            sorted_nodes = sorted(
                G.nodes(),
                key=lambda n: (in_degrees.get(n, 0), G.nodes[n].get("cited_by_count", 0)),
                reverse=True,
            )[:5]

            for idx, n in enumerate(sorted_nodes, start=1):
                node_data = G.nodes[n]
                deg = in_degrees.get(n, 0)
                t = node_data.get("title", "未命名論文")
                url = node_data.get("openalex_url", "")
                link_text = f"[{t}]({url})" if url else t
                deg_label = "群內被引" if is_citation else "關聯連線"
                st.markdown(
                    f"{idx}. **{link_text}** ({node_data.get('year', '')}) — "
                    f"*{node_data.get('category', '')}* ｜ "
                    f"**{deg_label}**：{deg} 次 ｜ 全域被引：{node_data.get('cited_by_count', 0)} 次"
                )


def render_item(item, index):
    with st.container(border=True):
        st.write(item["text"])
        show_flags(item["flags"])
        render_refs(item["paper_ids"], index)


# ---------- 彈出視窗：學期專案研究計畫 ----------
def show_research_plan_dialog(d, topic, index=None):
    dir_name = d.get("name", "未命名方向")
    effective_topic = topic or d.get("topic") or st.session_state.get("topic") or dir_name
    cache_key = f"plan_{effective_topic}_{dir_name}"

    # 動態賦予每個方向唯一的對話框標題與元素 ID，徹底防止 Streamlit 重複使用前一個對話框的 DOM 殘留
    @st.dialog(f"學期專案研究計畫草案 — {dir_name}", width="large")
    def _render_dialog():
        if cache_key not in st.session_state:
            paper_titles = []
            if d.get("related_paper_titles"):
                paper_titles = list(d["related_paper_titles"])
            elif index and isinstance(index, dict):
                for oid in d.get("paper_ids", []):
                    if oid in index and isinstance(index[oid], dict) and "title" in index[oid]:
                        paper_titles.append(index[oid]["title"])

            with st.spinner(f"AI 正在為此方向量身打造學期研究計畫，請稍候…"):
                try:
                    plan = generate_research_plan(d, effective_topic, paper_titles)
                    st.session_state[cache_key] = plan
                except GeminiError as e:
                    st.error(f"生成計畫失敗：{e}")
                    return

        plan = st.session_state.get(cache_key)
        if not plan:
            return

        st.markdown(f"### {plan.title}")
        st.info(f"**【研究背景與問題意識】**\n\n{plan.problem_statement}")

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**核心研究假說 / 細化問題**")
            for h in plan.hypotheses:
                st.markdown(f"- {h}")
        with c2:
            st.markdown("**資料蒐集與樣本規劃**")
            st.write(plan.data_collection)

        st.markdown("**具體研究設計與實施步驟**")
        for m in plan.methodology:
            st.markdown(f"- {m}")

        st.markdown("**預期困難與因應對策**")
        for c in plan.challenges_and_solutions:
            st.markdown(f"- {c}")

        st.markdown("**16 週專題進度規劃**")
        for s in plan.semester_schedule:
            st.markdown(f"- {s}")

    _render_dialog()


def render_direction(d, index):
    with st.container(border=True):
        st.markdown(f"#### {d['name']}")
        st.caption("適合大學生一學期內完成" if d["undergrad_suitable"] else "較難在一學期內完成")
        st.write(d["description"])
        if d["research_questions"]:
            st.markdown("**可能的研究問題**\n\n" + bullets(d["research_questions"]))
        if d["methods"]:
            st.markdown("**研究方法建議**：" + "、".join(d["methods"]))
        st.markdown("**可行性與限制**：" + d["feasibility"])
        show_flags(d["flags"])
        render_refs(d["paper_ids"], index, "相關論文")
        c_left, c_right = st.columns([1, 1])
        with c_left:
            is_bm = is_direction_bookmarked(d["name"])
            bm_lbl = "★ 已收藏此方向" if is_bm else "☆ 收藏此方向"
            if st.button(bm_lbl, key=f"bm_dir_{d['name']}", use_container_width=True):
                paper_titles = [index[oid]["title"] for oid in d.get("paper_ids", []) if oid in index] if index else []
                toggle_direction_bookmark(d, st.session_state.topic, related_paper_titles=paper_titles)
                st.rerun()
        with c_right:
            if st.button("深入這個方向：生成學期研究計畫", key=f"btn_plan_{d['name']}", use_container_width=True):
                show_research_plan_dialog(d, st.session_state.topic, index)


def render_directions_tab(a, index):
    ex = a["explore"]
    st.info("以下內容由 AI 根據這批論文的標題與摘要整理。A 與 B 是對文獻的整理與推論，"
            "C 是 AI 提出的研究構想，不是已發表的研究成果。請點開對應論文自行查證。")

    st.subheader("A. 文獻已支持的發現")
    st.caption("AI 對論文內容的整理，措辭可能比原文肯定，請以論文原文為準。")
    for it in ex["supported"]:
        render_item(it, index)
    if not ex["supported"]:
        st.caption("這次沒有產生可對應論文的發現。")

    st.subheader("B. 根據文獻整理出的合理推論")
    st.caption("綜合多篇論文後的推測，不是論文直接寫出的結論。")
    for it in ex["inferences"]:
        render_item(it, index)

    st.subheader("尚待釐清的問題")
    st.caption("「在這批論文中較少看到」不等於學術界沒有人研究，請另行檢索確認。")
    for it in ex["open_questions"]:
        render_item(it, index)

    st.subheader("C. AI 提出的待驗證研究構想")
    for d in ex["directions"]:
        render_direction(d, index)


def render_sources_and_reading_tab(a, reading):
    st.subheader("推薦延伸閱讀")
    st.caption("以下由程式依 OpenAlex 的引用次數與出版年份挑選，不經過 AI。"
               "引用次數會隨時間累積，近期論文引用較少不代表品質較低。")
    for title, key in (("高引用論文", "most_cited"), ("近期論文", "latest")):
        st.markdown(f"#### {title}")
        for p in reading[key]:
            t = str(p["title"]).replace("[", "(").replace("]", ")")
            col_info, col_act = st.columns([5, 1])
            with col_info:
                line = f"- ({p['year']}) [{t}]({p['openalex_url']})，引用 {p['cited_by_count']} 次"
                if p["is_oa"] and isinstance(p.get("oa_url"), str):
                    line += f"，[開放取用全文]({p['oa_url']})"
                st.markdown(line)
            with col_act:
                oid = p.get("openalex_id", "")
                is_bm = is_paper_bookmarked(oid)
                lbl = "★ 已收藏" if is_bm else "☆ 收藏"
                if st.button(lbl, key=f"bm_read_{key}_{oid}", use_container_width=True):
                    toggle_paper_bookmark(p)
                    st.rerun()

    st.divider()
    st.subheader("本次檢索論文清單")
    st.caption("以下是本次分析使用的全部論文，每篇都可以開啟 OpenAlex 或 DOI 連結查證。")
    render_paper_table(a["df"], with_category=True)

    with st.expander("快速收藏論文至收藏庫"):
        st.caption("可從本次分析的所有論文中選取並收藏：")
        df_papers = a["df"]
        paper_options = {
            row["openalex_id"]: f"({row['year']}) {row['title']}"
            for _, row in df_papers.iterrows()
        }
        sel_paper_id = st.selectbox(
            "選擇要收藏／取消收藏的論文",
            options=list(paper_options.keys()),
            format_func=lambda x: paper_options[x],
            key="quick_bm_select",
        )
        if sel_paper_id:
            is_bm = is_paper_bookmarked(sel_paper_id)
            btn_lbl = "★ 取消收藏此篇論文" if is_bm else "☆ 收藏此篇論文"
            if st.button(btn_lbl, key=f"quick_bm_btn_{sel_paper_id}"):
                row_match = df_papers[df_papers["openalex_id"] == sel_paper_id]
                if not row_match.empty:
                    toggle_paper_bookmark(row_match.iloc[0].to_dict())
                    st.rerun()

    with st.expander("AI 輸出驗證紀錄"):
        c, e = a["cls_stats"], a["explore_stats"]
        st.markdown(
            f"- 分類：送出 {c['papers_sent']} 篇，丟棄不存在的論文代號 {c['invalid_ids_dropped']} 個，"
            f"重複歸類 {c['duplicate_assignments_dropped']} 個，未分類 {c['unassigned']} 篇。\n"
            f"- 研究方向：丟棄不存在的論文代號 {e['invalid_ids_dropped']} 個，"
            f"「已支持」降級為推論 {e['downgraded_to_inference']} 則。")


def render_bookmarks_tab(index=None):
    st.subheader("★ 個人學術收藏庫")
    b = get_bookmarks()
    papers = b.get("papers", [])
    directions = b.get("directions", [])

    m1, m2 = st.columns(2)
    m1.metric("★ 已收藏論文數", len(papers))
    m2.metric("★ 已收藏方向數", len(directions))

    if papers or directions:
        st.download_button(
            "下載個人收藏清單 (Markdown)",
            data=export_bookmarks_markdown(),
            file_name=f"research_bookmarks_{datetime.now():%Y%m%d_%H%M}.md",
            mime="text/markdown",
            key="dl_bookmarks_tab_btn",
        )

    st.markdown("---")
    st.markdown("### ★ 已收藏之學術論文")
    if not papers:
        st.caption("尚未收藏任何論文。可在「推薦延伸閱讀」或「論文清單」中點擊收藏。")
    else:
        for p in papers:
            with st.container(border=True):
                col_info, col_del = st.columns([6, 1])
                with col_info:
                    t = str(p.get("title", "")).replace("[", "(").replace("]", ")")
                    st.markdown(f"**({p.get('year')}) [{t}]({p.get('openalex_url')})**")
                    oa_tag = " [開放全文]" if p.get("is_oa") else ""
                    st.caption(f"作者：{p.get('authors', '未知')} ｜ 被引次數：{p.get('cited_by_count', 0)} 次{oa_tag} ｜ 收藏於 {p.get('saved_at', '')}")
                with col_del:
                    if st.button("移除", key=f"del_bm_paper_{p.get('openalex_id')}", use_container_width=True):
                        remove_paper_bookmark(p.get("openalex_id"))
                        st.rerun()

    st.markdown("---")
    st.markdown("### ★ 已收藏之研究構想與方向")
    if not directions:
        st.caption("尚未收藏任何研究方向。可在「研究問題與方向」中點選收藏。")
    else:
        for d in directions:
            with st.container(border=True):
                st.markdown(f"#### {d.get('name')}")
                if d.get("topic"):
                    st.caption(f"來源主題：{d.get('topic')} ｜ 收藏於 {d.get('saved_at', '')}")
                st.write(d.get("description", ""))
                if d.get("methods"):
                    st.markdown("**建議研究方法**：" + "、".join(d.get("methods", [])))
                if d.get("feasibility"):
                    st.markdown("**可行性與限制**：" + d.get("feasibility", ""))

                c_del, c_plan = st.columns([1, 2])
                with c_del:
                    if st.button("移除收藏", key=f"del_bm_dir_{d.get('name')}", use_container_width=True):
                        remove_direction_bookmark(d.get("name"))
                        st.rerun()
                with c_plan:
                    if st.button("深入這個方向：生成學期研究計畫", key=f"btn_bm_plan_{d.get('name')}", use_container_width=True):
                        topic_eff = d.get("topic", st.session_state.topic)
                        show_research_plan_dialog(d, topic_eff, index or {})


def render_bookmarks_page():
    st.title("★ 個人學術收藏專頁")
    if st.button("← 回到上一頁"):
        if st.session_state.df is not None and st.session_state.analysis:
            go("analysis")
        elif st.session_state.df is not None:
            go("results")
        else:
            go("home")
    render_bookmarks_tab()


def render_sidebar():
    with st.sidebar:
        st.title("📡 AI Research Radar")
        st.caption("學術研究雷達助手")
        st.divider()

        # 歷史搜尋紀錄
        st.subheader("歷史研究紀錄")
        history_items = load_history_list()
        if history_items:
            options = {item["id"]: item["label"] for item in history_items}
            if "sidebar_history_select" in st.session_state and st.session_state.sidebar_history_select not in options:
                del st.session_state["sidebar_history_select"]
            selected_id = st.selectbox(
                "選擇歷史專案",
                options=list(options.keys()),
                format_func=lambda x: options[x],
                key="sidebar_history_select",
            )
            c_load, c_del = st.columns([1, 1])
            with c_load:
                if st.button("載入紀錄", use_container_width=True):
                    data = get_history_item(selected_id)
                    if data:
                        for k in list(st.session_state.keys()):
                            if k.startswith("pdf_") or k.startswith("plan_"):
                                del st.session_state[k]
                        st.session_state.update(
                            topic=data["topic"],
                            kw=data["kw"],
                            queries=data["queries"],
                            year_from=data["year_from"],
                            year_to=data["year_to"],
                            stats=data["stats"],
                            df=data["df"],
                            analysis=data["analysis"],
                            stage="analysis" if data["analysis"] else "results",
                        )
                        st.success(f"已載入：{data['topic']}")
                        st.rerun()
            with c_del:
                if st.button("刪除", use_container_width=True):
                    delete_history_item(selected_id)
                    if "sidebar_history_select" in st.session_state:
                        del st.session_state["sidebar_history_select"]
                    st.rerun()
        else:
            st.caption("目前尚無搜尋歷史。完成一次研究分析後將自動儲存。")

        st.divider()

        # 我的收藏庫概覽
        st.subheader("★ 我的收藏庫")
        b = get_bookmarks()
        n_papers = len(b.get("papers", []))
        n_dirs = len(b.get("directions", []))
        st.write(f"- ★ 已收藏論文：**{n_papers}** 篇")
        st.write(f"- ★ 已收藏方向：**{n_dirs}** 個")

        if st.button("★ 開啟收藏庫專頁", use_container_width=True, key="sidebar_goto_bookmarks"):
            st.session_state.stage = "bookmarks"
            st.rerun()

        if n_papers > 0 or n_dirs > 0:
            st.download_button(
                "下載收藏清單 (.md)",
                data=export_bookmarks_markdown(),
                file_name=f"academic_bookmarks_{datetime.now():%Y%m%d}.md",
                mime="text/markdown",
                use_container_width=True,
                key="sidebar_dl_bookmarks",
            )

        st.divider()
        if st.session_state.stage != "home":
            if st.button("回到探索首頁", use_container_width=True, key="sidebar_goto_home"):
                st.session_state.stage = "home"
                st.rerun()


def render_analysis():
    st.title("③ AI 研究分析")
    st.write(f"**研究主題**：{st.session_state.topic}")

    a = st.session_state.analysis
    if not all(k in a for k in ANALYSIS_STEPS):
        ok = run_analysis()
        if not ok:
            b1, b2 = st.columns([1, 5])
            b1.button("← 回到搜尋結果", on_click=nav, args=("results",))
            b2.button("重試", type="primary")  # 點擊後頁面重新執行，會從中斷處繼續
            return
        st.rerun()

    index = a["df"].set_index("openalex_id")[["year", "title", "openalex_url", "has_abstract"]].to_dict("index")
    reading = recommend_reading(a["df"])
    report = build_markdown_report(
        st.session_state.topic, st.session_state.kw, st.session_state.queries,
        st.session_state.year_from, st.session_state.year_to,
        st.session_state.stats, a, reading)

    b1, b2, b3, b4 = st.columns([1, 1, 1, 2])
    b1.button("← 回到搜尋結果", on_click=nav, args=("results",), use_container_width=True)
    b2.button("重新分析", on_click=reset_analysis, help="重新呼叫 AI，分類與內容可能略有不同", use_container_width=True)
    b3.button("重新開始", on_click=nav, args=("home",), use_container_width=True)
    with b4:
        with st.popover("下載分析報告", use_container_width=True):
            st.markdown("##### 選擇報告匯出格式")
            st.caption("請選擇您希望下載的檔案格式：")

            st.download_button(
                "下載 Markdown 報告 (.md)",
                data=report,
                file_name=f"research_radar_{datetime.now():%Y%m%d_%H%M}.md",
                mime="text/markdown",
                use_container_width=True,
            )
            st.caption("適合匯入 Notion、Obsidian 或進行筆記二次編輯。")

            st.divider()

            pdf_key = f"pdf_{st.session_state.topic}_{len(a['df'])}"
            if pdf_key not in st.session_state:
                st.session_state[pdf_key] = build_pdf_report(
                    st.session_state.topic, st.session_state.kw, st.session_state.queries,
                    st.session_state.year_from, st.session_state.year_to,
                    st.session_state.stats, a, reading
                )
            st.download_button(
                "下載 PDF 報告 (.pdf)",
                data=st.session_state[pdf_key],
                file_name=f"research_radar_{datetime.now():%Y%m%d_%H%M}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
            st.caption("專業學術排版、分類卡片、趨勢表與可點擊論文超連結。")

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        ["研究主題分類", "研究趨勢", "研究問題與方向", "論文引用與網絡", "論文清單與延伸閱讀"])
    with tab1:
        render_categories_tab(a, index)
    with tab2:
        render_trend_tab(a)
    with tab3:
        render_directions_tab(a, index)
    with tab4:
        render_network_tab(a["df"], a["categories"])
    with tab5:
        render_sources_and_reading_tab(a, reading)

    st.divider()
    st.caption("本頁的分類、推論與研究構想由生成式 AI 產生，可能有誤；論文資料來自 OpenAlex。"
               "請點開對應論文自行查證，再引用或據以決定研究方向。")


# ---------- 主流程 ----------
render_sidebar()

missing = get_missing_keys()
if missing:
    st.error("缺少設定：" + "、".join(missing) + "。請檢查 .env 檔案。")
    st.stop()

render_top_header()
render_selection_qa_assistant(st.session_state.get("topic", ""))

stage = st.session_state.stage
if stage == "keywords" and st.session_state.kw is not None:
    render_keywords()
elif stage == "results" and st.session_state.df is not None:
    render_results()
elif stage == "analysis" and st.session_state.df is not None:
    render_analysis()
elif stage == "bookmarks":
    render_bookmarks_page()
else:
    render_home()
