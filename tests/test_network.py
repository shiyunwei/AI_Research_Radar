# tests/test_network.py
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from utils.network_graph import (
    normalize_openalex_id,
    build_citation_graph,
    build_thematic_graph,
    create_network_figure,
)


def test_network():
    # 測試 ID 正規化
    assert normalize_openalex_id("https://openalex.org/W12345") == "W12345"
    assert normalize_openalex_id("w99999") == "W99999"
    assert normalize_openalex_id("") == ""

    # 模擬 4 篇論文
    sample_data = [
        {
            "openalex_id": "https://openalex.org/W101",
            "title": "Generative AI in University Education: A Survey",
            "authors": "Alice Wang; Bob Chen",
            "year": 2024,
            "cited_by_count": 85,
            "category": "教學應用",
            "primary_topic": "Artificial Intelligence in Education",
            "topics": "Artificial Intelligence in Education; Higher Education",
            "referenced_works": ["https://openalex.org/W102", "https://openalex.org/W103"],
        },
        {
            "openalex_id": "https://openalex.org/W102",
            "title": "Students' Trust and Reliance on ChatGPT",
            "authors": "Charlie Lin",
            "year": 2024,
            "cited_by_count": 45,
            "category": "學生認知與心理",
            "primary_topic": "Technology Adoption and User Behaviour",
            "topics": "Technology Adoption and User Behaviour; Artificial Intelligence in Education",
            "referenced_works": ["https://openalex.org/W103"],
        },
        {
            "openalex_id": "https://openalex.org/W103",
            "title": "Foundational Survey on Large Language Models",
            "authors": "David Zhang",
            "year": 2023,
            "cited_by_count": 320,
            "category": "模型演進與技術",
            "primary_topic": "Natural Language Processing",
            "topics": "Natural Language Processing; Artificial Intelligence in Education",
            "referenced_works": [],
        },
        {
            "openalex_id": "https://openalex.org/W104",
            "title": "Independent Study on Digital Classrooms",
            "authors": "Eve Liu",
            "year": 2024,
            "cited_by_count": 5,
            "category": "教學應用",
            "primary_topic": "Classroom Dynamics",
            "topics": "Higher Education; E-learning",
            "referenced_works": [],
        },
    ]

    df = pd.DataFrame(sample_data)

    # 1. 測試引用圖建構
    G_cite, metrics_cite = build_citation_graph(df)
    assert G_cite.number_of_nodes() == 4
    # W101 -> W102, W101 -> W103, W102 -> W103: 共有 3 條邊
    assert G_cite.number_of_edges() == 3
    assert metrics_cite["top_paper_id"] == "W103"
    assert metrics_cite["top_paper_cites"] == 2  # W103 被 101 和 102 引用

    fig_cite = create_network_figure(G_cite, mode="citation", show_labels=True)
    assert fig_cite is not None
    assert len(fig_cite.data) >= 2  # 包含邊 trace 與節點 trace

    # 2. 測試主題關聯圖建構
    G_theme, metrics_theme = build_thematic_graph(df, min_score=1.0)
    assert G_theme.number_of_nodes() == 4
    assert G_theme.number_of_edges() > 0

    fig_theme = create_network_figure(G_theme, mode="thematic", show_labels=False)
    assert fig_theme is not None

    # 3. 邊界條件：空 DataFrame
    empty_G, empty_m = build_citation_graph(pd.DataFrame())
    assert empty_G.number_of_nodes() == 0
    fig_empty = create_network_figure(empty_G)
    assert fig_empty is not None

    print("test_network passed successfully!")


if __name__ == "__main__":
    test_network()
