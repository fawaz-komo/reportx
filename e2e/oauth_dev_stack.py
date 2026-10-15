"""DEVELOPMENT/TEST ONLY: run the API with Google sign-in pointed at a local fake provider.

This is how the browser flow is exercised without real Google credentials. It patches the provider URLs
in-process; the production code path has no setting for this on purpose.

    cd backend && DATABASE_URL=sqlite:///x.db python ../e2e/oauth_dev_stack.py
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

MOCK_PORT = int(os.environ.get("MOCK_PROVIDER_PORT", "9100"))
MOCK = f"http://127.0.0.1:{MOCK_PORT}"
IDENTITY = {"sub": "mock-sub-1", "email": "oauth.tester@example.com", "email_verified": True, "name": "OAuth Tester"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _json(self, body, status=200):
        data = json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == "/authorize":  # auto-approve and bounce back to the app
            if q.get("deny"):
                loc = f"{q['redirect_uri'][0]}?error=access_denied&state={q['state'][0]}"
            else:
                loc = f"{q['redirect_uri'][0]}?code=mock-code&state={q['state'][0]}"
            self.send_response(302); self.send_header("Location", loc); self.end_headers()
        elif u.path == "/userinfo":
            self._json(IDENTITY)
        else:
            self._json({}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); form = parse_qs(self.rfile.read(n).decode())
        ok = form.get("code") == ["mock-code"] and form.get("code_verifier")
        self._json({"access_token": "mock-token"} if ok else {"error": "invalid_grant"}, 200 if ok else 400)


if __name__ == "__main__":
    threading.Thread(target=HTTPServer(("127.0.0.1", MOCK_PORT), Handler).serve_forever, daemon=True).start()
    os.environ.setdefault("ENVIRONMENT", "development")
    os.environ.update(PUBLIC_API_URL="http://127.0.0.1:8000", FRONTEND_URL="http://127.0.0.1:5173",
                      OAUTH_GOOGLE_CLIENT_ID="mock-client", OAUTH_GOOGLE_CLIENT_SECRET="mock-secret",
                      CORS_ORIGINS="http://127.0.0.1:5173")
    from app.services import oauth
    oauth.PROVIDERS["google"].update(authorize=f"{MOCK}/authorize", token=f"{MOCK}/token", userinfo=f"{MOCK}/userinfo")
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)
