#!/usr/bin/env python3
"""Local-only Owner License Administrator Web Panel (http://127.0.0.1:8090)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from urllib.parse import parse_qs

from license_admin import DURATION_DAYS, _load_registry, issue_license

HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>SMART GESTION — Owner License Admin</title>
<style>body{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem}
input,select,button{padding:.5rem;margin:.25rem 0}table{width:100%;border-collapse:collapse;margin-top:1rem}
th,td{border:1px solid #cbd5e1;padding:.5rem;text-align:left;font-size:.9rem}</style></head>
<body><h1>SMART GESTION — Owner License Administrator</h1>
<form method="post" action="/issue">
  <input name="customer" placeholder="Customer Name" required>
  <input name="business" placeholder="Business Name" required>
  <select name="type">""" + "".join(f'<option value="{k}">{k}</option>' for k in DURATION_DAYS) + """</select>
  <input name="max_devices" type="number" value="3" min="1" max="10">
  <button type="submit">Generate Signed .sglic</button>
</form>
<pre id="reg"></pre>
<script>fetch('/api/registry').then(r=>r.json()).then(d=>{document.getElementById('reg').textContent=JSON.stringify(d,null,2);});</script>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/api/registry":
            data = json.dumps(_load_registry(), indent=2, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML.encode("utf-8"))

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = parse_qs(self.rfile.read(length).decode("utf-8"))
        env = issue_license(
            customer_name=body["customer"][0],
            business_name=body["business"][0],
            license_type=body["type"][0],
            max_devices=int(body.get("max_devices", ["3"])[0]),
        )
        raw = json.dumps(env, indent=2, ensure_ascii=False).encode("utf-8")
        serial = env["payload"]["serial_number"]
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{serial}.sglic"')
        self.end_headers()
        self.wfile.write(raw)


if __name__ == "__main__":
    print("Owner License Admin Panel running on http://127.0.0.1:8090")
    HTTPServer(("127.0.0.1", 8090), Handler).serve_forever()
