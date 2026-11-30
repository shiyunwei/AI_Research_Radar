# utils/network_graph.py
# 負責建構論文引用網絡與主題相關性網絡，並生成互動式 Plotly 關係圖
import math
import re
import networkx as nx
import numpy as np
import pandas as pd
import plotly.graph_objects as go

# 現代高對比度學術色盤
COLOR_PALETTE = [
    "#2563EB",  # 藍色
    "#059669",  # 綠色
    "#D97706",  # 琥珀橙
    "#7C3AED",  # 紫色
    "#DB2777",  # 洋紅
    "#0891B2",  # 青藍
    "#EA580C",  # 橘紅
    "#4F46E5",  # 靛青
    "#64748B",  # 藍灰
]


def normalize_openalex_id(oid):
    """將 OpenAlex ID 轉為標準統一字串（例如 'W12345'）。"""
    if not oid or not isinstance(oid, str):
        return ""
    return oid.strip().split("/")[-1].upper()


def _get_topics_set(val):
    """解析 topics 欄位字串為集合。"""
    if not val or not isinstance(val, str):
        return set()
    return {t.strip().lower() for t in val.split(";") if t.strip()}


def build_citation_graph(df, min_citations=0):
    """建立論文內部互相引用有向圖 (Directed Graph)。
    邊 A -> B 代表 Paper A 引用了 Paper B。
    回傳 (G, metrics)
    """
    G = nx.DiGraph()
    if df is None or df.empty:
        return G, {}

    df_filtered = df[df["cited_by_count"] >= min_citations].copy()
    if df_filtered.empty:
        df_filtered = df.copy()

    # 建立 ID 對應表
    id_map = {}
    for _, row in df_filtered.iterrows():
        raw_id = row.get("openalex_id", "")
        clean_id = normalize_openalex_id(raw_id)
        if clean_id:
            id_map[clean_id] = row

    # 加入節點
    for clean_id, row in id_map.items():
        title = str(row.get("title", "未命名論文"))
        short_title = title[:24] + "…" if len(title) > 24 else title
        cites = int(row.get("cited_by_count", 0))
        G.add_node(
            clean_id,
            raw_id=row.get("openalex_id", ""),
            title=title,
            short_title=short_title,
            year=row.get("year", "未知"),
            authors=str(row.get("authors", "未知")),
            category=str(row.get("category", "未分類")),
            cited_by_count=cites,
            primary_topic=str(row.get("primary_topic", "無")),
            openalex_url=str(row.get("openalex_url", "")),
            doi=str(row.get("doi", "")),
        )

    # 加入引用邊 (A 引用 B: B in A.referenced_works)
    citation_edges_count = 0
    for clean_id, row in id_map.items():
        refs = row.get("referenced_works")
        if isinstance(refs, list):
            for ref in refs:
                ref_clean = normalize_openalex_id(ref)
                if ref_clean in id_map and ref_clean != clean_id:
                    G.add_edge(clean_id, ref_clean, weight=1.0)
                    citation_edges_count += 1

    # 計算統計指標
    in_degrees = dict(G.in_degree())
    top_in_node = max(in_degrees, key=in_degrees.get) if in_degrees and max(in_degrees.values()) > 0 else None
    top_paper_title = G.nodes[top_in_node]["title"] if top_in_node else "尚無內部互引論文"
    top_in_count = in_degrees[top_in_node] if top_in_node else 0

    undirected_G = G.to_undirected()
    components = list(nx.connected_components(undirected_G))
    largest_component_size = max(len(c) for c in components) if components else 0

    metrics = {
        "mode": "citation",
        "total_nodes": G.number_of_nodes(),
        "total_edges": G.number_of_edges(),
        "top_paper_id": top_in_node,
        "top_paper_title": top_paper_title,
        "top_paper_cites": top_in_count,
        "connected_components_count": len(components),
        "largest_cluster_size": largest_component_size,
    }

    return G, metrics


def build_thematic_graph(df, min_score=1.5, min_citations=0):
    """建立論文間的主題與概念相關性無向網絡圖 (Undirected Weighted Graph)。
    相關性計分維度：
    - 相同 AI 分類：+1.5 分
    - 相同 OpenAlex 主要領域 (primary_topic)：+1.2 分
    - 共同次領域 (topics)：每個 +0.6 分
    - 直接互相引用：+2.0 分
    回傳 (G, metrics)
    """
    G = nx.Graph()
    if df is None or df.empty:
        return G, {}

    df_filtered = df[df["cited_by_count"] >= min_citations].copy()
    if df_filtered.empty:
        df_filtered = df.copy()

    records = df_filtered.to_dict("records")
    id_map = {}

    for row in records:
        raw_id = row.get("openalex_id", "")
        clean_id = normalize_openalex_id(raw_id)
        if not clean_id:
            continue
        id_map[clean_id] = row
        title = str(row.get("title", "未命名論文"))
        short_title = title[:24] + "…" if len(title) > 24 else title
        cites = int(row.get("cited_by_count", 0))

        G.add_node(
            clean_id,
            raw_id=raw_id,
            title=title,
            short_title=short_title,
            year=row.get("year", "未知"),
            authors=str(row.get("authors", "未知")),
            category=str(row.get("category", "未分類")),
            cited_by_count=cites,
            primary_topic=str(row.get("primary_topic", "無")),
            topics=str(row.get("topics", "")),
            openalex_url=str(row.get("openalex_url", "")),
            doi=str(row.get("doi", "")),
        )

    # 兩兩計算關聯分數
    n = len(records)
    for i in range(n):
        r1 = records[i]
        id1 = normalize_openalex_id(r1.get("openalex_id"))
        if id1 not in G:
            continue
        t1_primary = str(r1.get("primary_topic", "")).strip().lower()
        t1_topics = _get_topics_set(r1.get("topics"))
        c1 = str(r1.get("category", "")).strip()
        refs1 = {normalize_openalex_id(r) for r in r1.get("referenced_works", [])} if isinstance(r1.get("referenced_works"), list) else set()

        for j in range(i + 1, n):
            r2 = records[j]
            id2 = normalize_openalex_id(r2.get("openalex_id"))
            if id2 not in G:
                continue

            score = 0.0
            reasons = []

            # 1. 相同 AI 分類
            c2 = str(r2.get("category", "")).strip()
            if c1 and c2 and c1 == c2 and c1 != "未分類":
                score += 1.5
                reasons.append("相同分類")

            # 2. 相同主要領域
            t2_primary = str(r2.get("primary_topic", "")).strip().lower()
            if t1_primary and t2_primary and t1_primary == t2_primary:
                score += 1.2
                reasons.append("共同主要領域")

            # 3. 共同次領域
            t2_topics = _get_topics_set(r2.get("topics"))
            common_topics = t1_topics.intersection(t2_topics)
            if common_topics:
                score += len(common_topics) * 0.6
                reasons.append(f"共用 {len(common_topics)} 個學術主題")

            # 4. 引用關聯
            refs2 = {normalize_openalex_id(r) for r in r2.get("referenced_works", [])} if isinstance(r2.get("referenced_works"), list) else set()
            if id2 in refs1 or id1 in refs2:
                score += 2.0
                reasons.append("文獻直接引用")

            if score >= min_score:
                G.add_edge(id1, id2, weight=score, reason="、".join(reasons))

    # 指標統計
    degrees = dict(G.degree())
    top_deg_node = max(degrees, key=degrees.get) if degrees and max(degrees.values()) > 0 else None
    top_paper_title = G.nodes[top_deg_node]["title"] if top_deg_node else "無高度關聯論文"
    top_deg_count = degrees[top_deg_node] if top_deg_node else 0

    components = list(nx.connected_components(G))
    largest_component_size = max(len(c) for c in components) if components else 0

    metrics = {
        "mode": "thematic",
        "total_nodes": G.number_of_nodes(),
        "total_edges": G.number_of_edges(),
        "top_paper_id": top_deg_node,
        "top_paper_title": top_paper_title,
        "top_paper_cites": top_deg_count,
        "connected_components_count": len(components),
        "largest_cluster_size": largest_component_size,
    }

    return G, metrics


def create_network_figure(G, mode="citation", show_labels=False, height=650):
    """繪製美觀、具備互動選單與懸停提示的 Plotly 網絡關係圖。"""
    if G.number_of_nodes() == 0:
        fig = go.Figure()
        fig.update_layout(
            title="目前條件下無相應節點資料",
            template="plotly_white",
            height=height,
        )
        return fig

    # 1. 計算節點佈局 (Spring Layout / Fruchterman-Reingold)
    # k 值控制節點理想間距，依節點數自適應調整
    k_val = max(0.4, 2.5 / math.sqrt(max(1, G.number_of_nodes())))
    pos = nx.spring_layout(G, k=k_val, iterations=60, seed=42)

    # 2. 收集分類列表以分配色彩
    categories = sorted(list({G.nodes[n].get("category", "未分類") for n in G.nodes()}))
    cat_color_map = {}
    for idx, cat in enumerate(categories):
        cat_color_map[cat] = COLOR_PALETTE[idx % len(COLOR_PALETTE)]

    fig = go.Figure()

    # 3. 繪製連線 Trace (Edges)
    edge_x = []
    edge_y = []
    edge_hover_x = []
    edge_hover_y = []
    edge_hover_text = []

    for u, v, data in G.edges(data=True):
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])

        # 計算線段中點作為提示觸發
        mid_x = (x0 + x1) / 2
        mid_y = (y0 + y1) / 2
        edge_hover_x.append(mid_x)
        edge_hover_y.append(mid_y)

        t_u = G.nodes[u].get("short_title", u)
        t_v = G.nodes[v].get("short_title", v)
        if mode == "citation":
            edge_hover_text.append(f"<b>引用流向：</b><br>〔{t_u}〕<br>↳ 引用了 ➔<br>〔{t_v}〕")
        else:
            reason = data.get("reason", "主題高度相關")
            weight = data.get("weight", 1.0)
            edge_hover_text.append(f"<b>關聯分析：</b><br>〔{t_u}〕<br>⟷<br>〔{t_v}〕<br><b>關聯強度：</b>{weight:.1f}<br><b>原因：</b>{reason}")

    # 加入連線線段
    fig.add_trace(go.Scatter(
        x=edge_x,
        y=edge_y,
        line=dict(width=1.0 if mode == "citation" else 1.2, color="#94A3B8"),
        hoverinfo="none",
        mode="lines",
        name="關聯線",
        showlegend=False,
        opacity=0.45,
    ))

    # 加入連線中點懸停提示（僅在有連線時）
    if edge_hover_x:
        fig.add_trace(go.Scatter(
            x=edge_hover_x,
            y=edge_hover_y,
            mode="markers",
            marker=dict(size=4, color="#94A3B8", opacity=0.01),
            hoverinfo="text",
            hovertext=edge_hover_text,
            name="連線資訊",
            showlegend=False,
        ))

    # 4. 繪製節點 Traces (依分類分群，讓 Plotly Legend 具備分類開關功能)
    in_degrees = dict(G.in_degree()) if hasattr(G, "in_degree") else dict(G.degree())
    out_degrees = dict(G.out_degree()) if hasattr(G, "out_degree") else {}

    for cat in categories:
        nodes_in_cat = [n for n in G.nodes() if G.nodes[n].get("category") == cat]
        if not nodes_in_cat:
            continue

        node_x = [pos[n][0] for n in nodes_in_cat]
        node_y = [pos[n][1] for n in nodes_in_cat]

        # 節點大小：依全域引用次數開根號平滑縮放
        node_sizes = []
        hover_texts = []
        labels = []

        for n in nodes_in_cat:
            data = G.nodes[n]
            cites = data.get("cited_by_count", 0)
            size = max(11, min(36, int(math.sqrt(max(0, cites)) * 2.8 + 10)))
            node_sizes.append(size)

            t = data.get("title", "未命名論文")
            y = data.get("year", "未知")
            auth = data.get("authors", "未知")
            if len(auth) > 50:
                auth = auth[:50] + "…"

            in_d = in_degrees.get(n, 0)
            out_d = out_degrees.get(n, 0)

            if mode == "citation":
                deg_info = f"<b>群內被引：</b>{in_d} 次 ｜ <b>引用群內：</b>{out_d} 篇"
            else:
                deg_info = f"<b>關聯連線數：</b>{in_d} 條"

            ht = (
                f"<b>{t}</b><br>"
                f"年份：{y} ｜ 分類：{cat}<br>"
                f"作者：{auth}<br>"
                f"全域引用總數：{cites} 次<br>"
                f"{deg_info}"
            )
            hover_texts.append(ht)
            labels.append(data.get("short_title", ""))

        color = cat_color_map[cat]

        fig.add_trace(go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers+text" if show_labels else "markers",
            text=labels if show_labels else None,
            textposition="top center",
            textfont=dict(size=9, color="#1E293B"),
            hoverinfo="text",
            hovertext=hover_texts,
            name=f"{cat} ({len(nodes_in_cat)})",
            marker=dict(
                size=node_sizes,
                color=color,
                opacity=0.9,
                line=dict(width=1.2, color="#FFFFFF"),
            ),
        ))

    # 5. 排版佈局優化
    chart_title = (
        "論文內部引用網絡關係圖" if mode == "citation"
        else "主題與學術概念相關性網絡圖"
    )

    fig.update_layout(
        title=dict(text=chart_title, font=dict(size=16, color="#0F172A")),
        template="plotly_white",
        height=height,
        margin=dict(l=15, r=15, t=55, b=15),
        showlegend=True,
        legend=dict(
            title=dict(text="<b>研究主題分類（點擊可篩選）</b>", font=dict(size=11)),
            orientation="h",
            yanchor="bottom",
            y=-0.18,
            xanchor="center",
            x=0.5,
        ),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        hoverlabel=dict(
            bgcolor="#1E293B",
            font_size=11,
            font_color="#F8FAFC",
            font_family="sans-serif",
        ),
    )

    return fig
