import datetime as dt, json, os, subprocess, sys, threading, webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import scraper

os.chdir(os.path.dirname(os.path.abspath(__file__)))
PUERTO = 8765
HOSTS = {f"127.0.0.1:{PUERTO}", f"localhost:{PUERTO}"}
estado = {"local": True, "corriendo": False, "mensaje": ""}
una_busqueda = threading.Lock()
una_actualizacion = threading.Lock()

def actualizar():
    try:
        subprocess.run(["git", "pull", "--rebase"], check=False)
        if subprocess.run([sys.executable, "-u", "scraper.py"]).returncode:
            estado["mensaje"] = "La búsqueda falló. Mira la Terminal."
            return
        for orden in (["git", "add", "data.json"], ["git", "commit", "-m", "precios"],
                      ["git", "pull", "--rebase"], ["git", "push"]):
            if subprocess.run(orden).returncode:
                estado["mensaje"] = "Precios nuevos aquí, pero no se subieron a la página pública."
                return
        estado["mensaje"] = "Listo. La página pública se actualiza en 1 o 2 minutos."
    finally:
        estado["corriendo"] = False
        una_actualizacion.release()

class Manejador(SimpleHTTPRequestHandler):
    def responder(self, codigo, datos):
        cuerpo = json.dumps(datos).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.headers.get("Host") not in HOSTS:
            return self.send_error(403)
        url = urlparse(self.path)
        if url.path == "/api/estado":
            return self.responder(200, estado)
        if url.path == "/api/buscar":
            if self.headers.get("X-Vuelos") != "1":
                return self.send_error(403)
            q = parse_qs(url.query)
            origen, fecha = q.get("origen", [""])[0], q.get("fecha", [""])[0]
            try:
                dias = (dt.date.fromisoformat(fecha) - dt.date.today()).days
                assert origen in scraper.ORIGENES and len(fecha) == 10 and 0 <= dias <= 360
            except (ValueError, AssertionError):
                return self.responder(400, {"error": "Elige una fecha futura, hasta 360 días."})
            with una_busqueda:
                scraper.seguidos = 0
                return self.responder(200, {"vuelos": scraper.buscar(origen, fecha)[:8]})
        if url.path in ("/", "/index.html", "/data.json"):
            return super().do_GET()
        self.send_error(404)

    def do_POST(self):
        if self.headers.get("Host") not in HOSTS or self.headers.get("X-Vuelos") != "1" or self.path != "/api/actualizar":
            return self.send_error(403)
        if una_actualizacion.acquire(blocking=False):
            estado.update(corriendo=True, mensaje="Buscando…")
            threading.Thread(target=actualizar, daemon=True).start()
        self.responder(202, estado)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

if __name__ == "__main__":
    servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
    print(f"Abre http://127.0.0.1:{PUERTO}  (Ctrl+C para cerrar)", flush=True)
    threading.Timer(1, webbrowser.open, [f"http://127.0.0.1:{PUERTO}"]).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
