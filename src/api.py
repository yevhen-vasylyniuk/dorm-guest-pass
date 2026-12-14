"""API: перетворює HTTP-запит на виклик бізнес-правил, а результат — на відповідь."""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import db
import guest_passes

ROOT = Path(__file__).resolve().parent
DATABASE = ROOT.parent / "dorm_guest_pass.db"
WEB_APP = ROOT / "web" / "index.html"
PORT = 8000

STATUS_OF_REFUSAL = {
    guest_passes.InvalidData: 400,  # розширення 1a і 2a
    guest_passes.NotResident: 403,  # передумова UC1
    guest_passes.NotAllowed: 409,   # розширення 3a
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/guest-passes":
            return self.answer(404, {"error": "Такої адреси немає."})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except ValueError:
            body = None
        if not isinstance(body, dict) or type(body.get("residentId")) is not int:
            return self.answer(400, {"error": "Надішліть JSON із числовим полем residentId."})

        connection = db.connect(self.server.database)
        try:
            self.answer(201, guest_passes.request_guest_pass(
                connection, body["residentId"], body.get("name"), body.get("phone"),
                body.get("documentNumber"), body.get("visitDate")))
        except guest_passes.Refused as refusal:
            self.answer(STATUS_OF_REFUSAL[type(refusal)], {"error": str(refusal), **refusal.details})
        finally:
            connection.close()

    def do_GET(self):
        if self.path == "/":
            return self.send(200, "text/html", WEB_APP.read_bytes())
        match = re.fullmatch(r"/guest-passes/([0-9]{1,9})", self.path)
        if match is None:
            return self.answer(404, {"error": "Такої адреси немає."})
        connection = db.connect(self.server.database)
        try:
            found = guest_passes.get_guest_pass(connection, int(match[1]))
        finally:
            connection.close()
        if found is None:
            return self.answer(404, {"error": "Такої перепустки немає."})
        self.answer(200, found)

    def answer(self, status, data):
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        self.send(status, "application/json", text.encode("utf-8"))

    def send(self, status, content_type, content):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def make_server(database=DATABASE, port=PORT):
    db.create(database)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.database = database
    return server


if __name__ == "__main__":
    print(f"Dorm Guest Pass: http://localhost:{PORT}  (зупинити: Ctrl+C)")
    try:
        make_server().serve_forever()
    except KeyboardInterrupt:
        pass
