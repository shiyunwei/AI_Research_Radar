# utils/selection_assistant.py
# 負責在非首頁動態注入反白選取文字 AI 即時對話框的前端元件
import time
import streamlit as st
import streamlit.components.v1 as components
from services.qa_server import ensure_qa_server_running, QA_SERVER_PORT


def render_selection_qa_assistant(topic: str = ""):
    """在當前頁面注入反白選取文字 AI 提問功能（全站非首頁生效）。"""
    if st.session_state.stage == "home":
        return

    # 確保本地背景問答伺服器已啟動
    ensure_qa_server_running()

    # 安全跳脫主題字串
    safe_topic = (topic or "").replace('"', '\\"').replace("\n", " ")
    ts = int(time.time() * 1000)

    html_code = f"""
    <!-- v_{ts} -->
    <script>
    (function() {{
        const parentDoc = window.parent.document;
        if (!parentDoc) return;

        const SCRIPT_VERSION = {ts};
        window.parent._aiRadarActiveVersion = SCRIPT_VERSION;

        // 若先前已有注入過，先執行清理，確保使用最新版本的事件與定位邏輯
        if (parentDoc._aiRadarCleanup) {{
            parentDoc._aiRadarCleanup();
        }}
        ['ai-radar-selection-styles', 'ai-selection-badge', 'ai-floating-dialog', 'ai-radar-selection-injected'].forEach(id => {{
            const el = parentDoc.getElementById(id);
            if (el) el.remove();
        }});

        let activeSelectedText = "";
        let chatHistory = [];
        const currentTopic = "{safe_topic}";

        // 1. 注入 CSS 樣式
        const style = parentDoc.createElement('style');
        style.id = 'ai-radar-selection-styles';
        style.innerHTML = `
            #ai-selection-badge {{
                position: absolute;
                z-index: 999999;
                display: none;
                align-items: center;
                justify-content: center;
                width: 32px;
                height: 32px;
                background: linear-gradient(135deg, #2563EB, #1D4ED8);
                color: #FFFFFF;
                border-radius: 50%;
                box-shadow: 0 4px 14px rgba(37, 99, 235, 0.45);
                cursor: pointer;
                transition: transform 0.15s cubic-bezier(0.4, 0, 0.2, 1), box-shadow 0.15s ease;
                user-select: none;
                font-size: 16px;
                border: 2px solid #FFFFFF;
            }}
            #ai-selection-badge:hover {{
                transform: scale(1.15) translateY(-2px);
                box-shadow: 0 6px 20px rgba(37, 99, 235, 0.6);
            }}

            #ai-floating-dialog {{
                position: absolute;
                z-index: 1000000;
                display: none;
                width: 390px;
                max-width: 90vw;
                background: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 16px;
                box-shadow: 0 20px 45px -10px rgba(15, 23, 42, 0.25), 0 0 0 1px rgba(0, 0, 0, 0.05);
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                color: #0F172A;
                overflow: hidden;
                flex-direction: column;
                transform-origin: top left;
                animation: aiDialogFadeIn 0.2s cubic-bezier(0.16, 1, 0.3, 1);
            }}
            @keyframes aiDialogFadeIn {{
                from {{ opacity: 0; transform: scale(0.95) translateY(6px); }}
                to {{ opacity: 1; transform: scale(1) translateY(0); }}
            }}

            .ai-dialog-header {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 12px 16px;
                background: #F8FAFC;
                border-bottom: 1px solid #E2E8F0;
            }}
            .ai-dialog-title {{
                display: flex;
                align-items: center;
                gap: 6px;
                font-weight: 700;
                font-size: 14px;
                color: #1E293B;
            }}
            .ai-dialog-close-btn {{
                background: transparent;
                border: none;
                color: #64748B;
                font-size: 16px;
                cursor: pointer;
                width: 26px;
                height: 26px;
                border-radius: 6px;
                display: flex;
                align-items: center;
                justify-content: center;
                transition: all 0.15s ease;
            }}
            .ai-dialog-close-btn:hover {{
                background: #FEE2E2;
                color: #EF4444;
            }}

            .ai-dialog-quote-box {{
                margin: 10px 14px 6px 14px;
                padding: 8px 12px;
                background: #F1F5F9;
                border-left: 3px solid #2563EB;
                border-radius: 4px;
                font-size: 12px;
                color: #475569;
                max-height: 52px;
                overflow: hidden;
                text-overflow: ellipsis;
                display: -webkit-box;
                -webkit-line-clamp: 2;
                -webkit-box-orient: vertical;
                line-height: 1.4;
            }}

            .ai-dialog-chips {{
                display: flex;
                gap: 6px;
                padding: 4px 14px 8px 14px;
                flex-wrap: wrap;
            }}
            .ai-chip {{
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 9999px;
                padding: 4px 10px;
                font-size: 11px;
                color: #334155;
                cursor: pointer;
                transition: all 0.15s ease;
                user-select: none;
            }}
            .ai-chip:hover {{
                background: #EFF6FF;
                border-color: #93C5FD;
                color: #1D4ED8;
            }}

            .ai-dialog-messages {{
                padding: 8px 14px;
                max-height: 230px;
                overflow-y: auto;
                display: flex;
                flex-direction: column;
                gap: 10px;
            }}
            .ai-msg-user {{
                align-self: flex-end;
                background: #EFF6FF;
                color: #1E3A8A;
                padding: 8px 12px;
                border-radius: 14px 14px 2px 14px;
                font-size: 13px;
                max-width: 85%;
                line-height: 1.4;
                word-break: break-word;
            }}
            .ai-msg-bot {{
                align-self: flex-start;
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                color: #0F172A;
                padding: 9px 13px;
                border-radius: 14px 14px 14px 2px;
                font-size: 13px;
                max-width: 92%;
                line-height: 1.5;
                word-break: break-word;
                position: relative;
            }}
            .ai-msg-bot .ai-copy-btn {{
                display: inline-block;
                margin-top: 6px;
                padding: 2px 6px;
                font-size: 10px;
                color: #64748B;
                background: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 4px;
                cursor: pointer;
                transition: all 0.15s ease;
            }}
            .ai-msg-bot .ai-copy-btn:hover {{
                color: #2563EB;
                border-color: #2563EB;
            }}
            .ai-msg-loading {{
                display: flex;
                align-items: center;
                gap: 6px;
                color: #64748B;
                font-size: 12px;
                font-style: italic;
            }}

            .ai-dialog-input-wrap {{
                padding: 10px 14px 12px 14px;
                background: #FFFFFF;
                border-top: 1px solid #F1F5F9;
                display: flex;
                align-items: center;
                gap: 8px;
            }}
            .ai-dialog-input-wrap input {{
                flex: 1;
                border: 1px solid #CBD5E1;
                border-radius: 9999px;
                padding: 8px 14px;
                font-size: 13px;
                outline: none;
                transition: border-color 0.15s ease;
            }}
            .ai-dialog-input-wrap input:focus {{
                border-color: #2563EB;
                box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.12);
            }}
            .ai-dialog-send-btn {{
                background: #2563EB;
                color: #FFFFFF;
                border: none;
                width: 34px;
                height: 34px;
                border-radius: 50%;
                display: flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                transition: background-color 0.15s ease;
                font-size: 14px;
                flex-shrink: 0;
            }}
            .ai-dialog-send-btn:hover {{
                background: #1D4ED8;
            }}
            .ai-dialog-send-btn:disabled {{
                background: #94A3B8;
                cursor: not-allowed;
            }}
        `;
        parentDoc.head.appendChild(style);

        // 2. 建立浮動 AI 圖示
        const badge = parentDoc.createElement('div');
        badge.id = 'ai-selection-badge';
        badge.innerHTML = '📡';
        badge.title = '向 AI 詢問此段選取文字';
        parentDoc.body.appendChild(badge);

        // 3. 建立浮動對話框
        const dialog = parentDoc.createElement('div');
        dialog.id = 'ai-floating-dialog';
        dialog.innerHTML = `
            <div class="ai-dialog-header">
                <div class="ai-dialog-title">
                    <span>📡</span>
                    <span>AI 學術隨選助手</span>
                </div>
                <button class="ai-dialog-close-btn" id="ai-btn-close" title="關閉視窗">✕</button>
            </div>
            <div class="ai-dialog-quote-box" id="ai-quote-text"></div>
            <div class="ai-dialog-chips">
                <button class="ai-chip" data-q="請用最直白的大白話，重點解釋這段文字的核心概念。">💡 白話重點</button>
                <button class="ai-chip" data-q="這段文字裡有哪些關鍵專有名詞？其學術意涵是什麼？">📖 解釋專有名詞</button>
                <button class="ai-chip" data-q="這段內容在大學生學期專題研究中，可以如何切入或應用？">🎯 研究如何應用</button>
            </div>
            <div class="ai-dialog-messages" id="ai-msg-list"></div>
            <div class="ai-dialog-input-wrap">
                <input type="text" id="ai-input-query" placeholder="輸入你想詢問的問題（按 Enter 送出）..." maxlength="200" autocomplete="off" />
                <button class="ai-dialog-send-btn" id="ai-btn-send" title="送出提問">➤</button>
            </div>
        `;
        parentDoc.body.appendChild(dialog);

        const quoteBox = dialog.querySelector('#ai-quote-text');
        const msgList = dialog.querySelector('#ai-msg-list');
        const inputQuery = dialog.querySelector('#ai-input-query');
        const btnSend = dialog.querySelector('#ai-btn-send');
        const btnClose = dialog.querySelector('#ai-btn-close');

        // 關閉視窗邏輯
        function closeDialog() {{
            dialog.style.display = 'none';
            badge.style.display = 'none';
        }}
        btnClose.addEventListener('click', closeDialog);

        function handleKeyDown(e) {{
            if (e.key === 'Escape' && dialog.style.display === 'flex') {{
                closeDialog();
            }}
        }}

        function handleMouseUp(e) {{
            if (window.parent._aiRadarActiveVersion !== SCRIPT_VERSION) return;
            // 如果點擊是在對話框或圖示內部，不做重置
            if (dialog.contains(e.target) || badge.contains(e.target)) return;

            setTimeout(() => {{
                if (window.parent._aiRadarActiveVersion !== SCRIPT_VERSION) return;
                const selection = parentDoc.getSelection();
                const text = selection ? selection.toString().trim() : '';

                if (text && text.length >= 3) {{
                    activeSelectedText = text;
                    const range = selection.getRangeAt(0);
                    const rect = range.getBoundingClientRect();

                    // 計算圖示出現位置（選取範圍右上角）
                    const top = window.parent.scrollY + rect.top - 38;
                    const left = window.parent.scrollX + rect.right + 6;

                    badge.style.top = Math.max(10, top) + 'px';
                    badge.style.left = Math.min(window.parent.innerWidth - 45, left) + 'px';
                    badge.style.display = 'flex';
                }} else {{
                    if (dialog.style.display !== 'flex') {{
                        badge.style.display = 'none';
                    }}
                }}
            }}, 120);
        }}

        parentDoc.addEventListener('keydown', handleKeyDown);
        parentDoc.addEventListener('mouseup', handleMouseUp);

        parentDoc._aiRadarCleanup = function() {{
            parentDoc.removeEventListener('keydown', handleKeyDown);
            parentDoc.removeEventListener('mouseup', handleMouseUp);
            ['ai-radar-selection-styles', 'ai-selection-badge', 'ai-floating-dialog'].forEach(id => {{
                const el = parentDoc.getElementById(id);
                if (el) el.remove();
            }});
        }};

        // 點擊圖示展開對話框（使用 onclick 保證單一處理常式）
        badge.onclick = (e) => {{
            if (window.parent._aiRadarActiveVersion !== SCRIPT_VERSION) return;
            e.stopPropagation();
            badge.style.display = 'none';

            // 填入選取文字預覽
            quoteBox.textContent = `選取：「${{activeSelectedText}}」`;
            msgList.innerHTML = '';
            chatHistory = [];

            // 定位對話框（預設向右展開：左側緊鄰圖示位置，並附帶螢幕右側防超出保護）
            const badgeTop = parseFloat(badge.style.top) || 100;
            const badgeLeft = parseFloat(badge.style.left) || 100;
            const dialogWidth = 380;

            let dLeft = badgeLeft;
            const winW = window.parent.innerWidth;
            if (dLeft + dialogWidth > winW - 20) {{
                dLeft = Math.max(20, winW - dialogWidth - 20);
            }}

            dialog.style.top = (badgeTop + 36) + 'px';
            dialog.style.left = dLeft + 'px';
            dialog.style.display = 'flex';

            // 自動聚焦輸入框
            setTimeout(() => inputQuery.focus(), 80);
        }};

        // 快捷標籤點擊
        dialog.querySelectorAll('.ai-chip').forEach(chip => {{
            chip.addEventListener('click', () => {{
                const q = chip.getAttribute('data-q');
                if (q) sendQuestion(q);
            }});
        }});

        // 發送訊息邏輯
        async function sendQuestion(questionText) {{
            const q = (questionText || inputQuery.value).trim();
            if (!q) return;

            inputQuery.value = '';
            inputQuery.disabled = true;
            btnSend.disabled = true;

            // 1. 新增使用者氣泡
            const userBubble = parentDoc.createElement('div');
            userBubble.className = 'ai-msg-user';
            userBubble.textContent = q;
            msgList.appendChild(userBubble);

            // 2. 新增載入中氣泡
            const loadingBubble = parentDoc.createElement('div');
            loadingBubble.className = 'ai-msg-bot';
            loadingBubble.innerHTML = '<span class="ai-msg-loading">📡 AI 思考解讀中...</span>';
            msgList.appendChild(loadingBubble);
            msgList.scrollTop = msgList.scrollHeight;

            try {{
                const resp = await fetch('http://127.0.0.1:{QA_SERVER_PORT}/ask', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{
                        selected: activeSelectedText,
                        question: q,
                        topic: currentTopic,
                        history: chatHistory
                    }})
                }});

                const resData = await resp.json();
                if (resData.success && resData.answer) {{
                    const answer = resData.answer;
                    chatHistory.push({{ question: q, answer: answer }});

                    // 渲染答案泡泡
                    loadingBubble.innerHTML = `
                        <div>${{answer}}</div>
                        <button class="ai-copy-btn">複製回答</button>
                    `;
                    const copyBtn = loadingBubble.querySelector('.ai-copy-btn');
                    copyBtn.addEventListener('click', () => {{
                        navigator.clipboard.writeText(answer).then(() => {{
                            copyBtn.textContent = '已複製！';
                            setTimeout(() => copyBtn.textContent = '複製回答', 1500);
                        }});
                    }});
                }} else {{
                    loadingBubble.innerHTML = `<span style="color: #DC2626;">⚠ ${{resData.error || 'AI 暫時無法回應，請稍後再試。'}}</span>`;
                }}
            }} catch (err) {{
                loadingBubble.innerHTML = `<span style="color: #DC2626;">⚠ 連線失敗：${{err.message}}</span>`;
            }} finally {{
                inputQuery.disabled = false;
                btnSend.disabled = false;
                inputQuery.focus();
                msgList.scrollTop = msgList.scrollHeight;
            }}
        }}

        // 送出按鈕與 Enter 鍵綁定
        btnSend.addEventListener('click', () => sendQuestion());
        inputQuery.addEventListener('keydown', (e) => {{
            if (e.key === 'Enter') {{
                e.preventDefault();
                sendQuestion();
            }}
        }});

    }})();
    </script>
    """

    components.html(html_code, height=0, width=0)
