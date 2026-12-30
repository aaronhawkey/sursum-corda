#!/usr/bin/env python3
"""A stand-in for the download page. usage: server.py DIR [--tls CERT KEY]   Prints its port.
Answers /latest/X with a redirect to /files/X, as GitHub does; knows Range; cuts the first answer for each pack half-way."""
import http.server, os, re, ssl, sys
root, cut, tls = sys.argv[1], set(), sys.argv[2:3] == ["--tls"]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        name = os.path.basename(s.path); path = f"{root}/{name}"
        s.log_message("%s %s", s.path, s.headers.get("Range", "-"))
        if not re.fullmatch(r"[\w.-]+", name) or not os.path.isfile(path): return s.send_error(404)
        if s.path.startswith("/latest/"):
            s.send_response(302); s.send_header("Location", f"{'https' if tls else 'http'}://{s.headers['Host']}/files/{name}"); s.send_header("Content-Length", "0"); return s.end_headers()
        data = open(path, "rb").read(); start = 0
        m = re.fullmatch(r"bytes=(\d+)-", s.headers.get("Range", ""))
        if m: start = int(m[1])
        s.send_response(206 if m else 200); s.send_header("Content-Length", str(len(data) - start))
        if m: s.send_header("Content-Range", f"bytes {start}-{len(data)-1}/{len(data)}")
        s.end_headers(); body = data[start:]
        if name.endswith(".zip") and name not in cut: cut.add(name); body = body[:len(body) // 2]; s.close_connection = True
        s.wfile.write(body)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
if tls:
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(sys.argv[3], sys.argv[4]); srv.socket = c.wrap_socket(srv.socket, server_side=True)
print(srv.server_port, flush=True); srv.serve_forever()
