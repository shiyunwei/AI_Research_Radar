# services/qa_server.py
# 負責在本地啟動輕量級守護程序 HTTP 服務，讓前端反白彈出對話框可免刷新即時向 Gemini 提問
import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
import importlib
import services.gemini_service
if not hasattr(services.gemini_service, "ask_about_selection"):
    importlib.reload(services.gemini_service)
from services.gemini_service import ask_about_selection

QA_SERVER_PORT = 8555
_server_started = False
_lock = threading.Lock()


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """支援多執行緒處理請求的 HTTP 伺服器"""
    daemon_threads = True


class QAHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # 靜音標準請求輸出，保持主終端日誌簡潔
        pass

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        if self.path == "/ask":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            try:
                data = json.loads(body)
                selected = data.get("selected", "")
                question = data.get("question", "")
                topic = data.get("topic", "")
                history = data.get("history", [])

                answer = ask_about_selection(selected, question, topic, history)
                resp = json.dumps({"success": True, "answer": answer}, ensure_ascii=False).encode("utf-8")

                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(resp)
            except Exception as e:
                resp = json.dumps({"success": False, "error": str(e)}, ensure_ascii=False).encode("utf-8")
                self.send_response(200)  # 回傳 200 讓前端容易解析 error 物件
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(resp)
        else:
            self.send_response(404)
            self.end_headers()


def _run_server():
    try:
        server = ThreadedHTTPServer(("127.0.0.1", QA_SERVER_PORT), QAHandler)
        server.serve_forever()
    except OSError:
        # 連接埠已被綁定（例如已有同個背景進程在執行），視為已成功運行
        pass


def ensure_qa_server_running():
    """確保 QA 背景服務已啟動（若尚未啟動則在獨立 daemon 執行緒中開啟）"""
    global _server_started
    with _lock:
        if not _server_started:
            t = threading.Thread(target=_run_server, daemon=True)
            t.start()
            _server_started = True
            return True
    return False
