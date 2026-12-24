"""Ollama de mentira: responde ao agente com um roteiro fixo (cria um arquivo, anota, termina). Só para testar a LunderCode sem modelo real."""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROTEIRO = [
    ("anotar", {"texto": "plano: criar index.html"}),
    ("arquivo_escrever", {"caminho": "index.html", "conteudo": "<h1>ola do PC virtual</h1>"}),
    ("terminar", {"resumo": "Criei index.html. PROJETO COMPLETO"}),
]
passo = [0]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _j(self, o):
        b = json.dumps(o).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/api/tags"):
            return self._j({"models": [{"name": "falso:1b", "size": 1000, "details": {}}]})
        if self.path.startswith("/api/version"):
            return self._j({"version": "0.0-falso"})
        return self._j({"models": []})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(n) or b"{}")
        if self.path.startswith("/api/show"):
            return self._j({"capabilities": ["tools"], "model_info": {}})
        if self.path.startswith("/api/chat"):
            if not corpo.get("tools"):
                return self._j({"message": {"role": "assistant", "content": "oi, sou o Ollama falso"}, "done": True})
            nome, args = ROTEIRO[min(passo[0], len(ROTEIRO) - 1)]
            passo[0] += 1
            return self._j({"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": nome, "arguments": args}}]}, "done": True})
        return self._j({})


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 11999), H).serve_forever()
