import http.server, os, platform


def cpu_temp():
    try:
        return f"{int(open('/sys/class/thermal/thermal_zone0/temp').read()) / 1000:.1f} °C"
    except OSError:
        return "n/a"


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = f"""<!doctype html><meta charset="utf-8"><title>Raspberry Pi</title>
<body style="font-family:system-ui;max-width:40rem;margin:4rem auto">
<h1>Hello from the Raspberry Pi</h1>
<p>This page is served by the Pi, not by your PC.</p>
<ul><li>Architecture: {platform.machine()}</li><li>Python: {platform.python_version()}</li>
<li>CPU load: {os.getloadavg()[0]:.2f}</li><li>CPU temperature: {cpu_temp()}</li></ul>""".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)


# 0.0.0.0, not 127.0.0.1: the page must be reachable from other machines.
http.server.ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
