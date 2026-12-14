"""API: справжні HTTP-запити до сервера з тимчасовою базою."""
import json
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import api


class ApiTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "test.db"
        self.start()

    def start(self):
        server = api.make_server(self.database, port=0)  # 0 — будь-який вільний порт
        server.RequestHandlerClass = type("Quiet", (api.Handler,), {"log_message": lambda *a: None})
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.server = server
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        try:
            with urlopen(Request(self.url + path, data)) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            with error:
                return error.code, json.load(error)

    def body(self, **changes):
        return {"residentId": 1, "name": "Олег Гість", "phone": "+380000000010",
                "documentNumber": "001234567",
                "visitDate": (date.today() + timedelta(days=1)).isoformat(), **changes}

    def test_pass_survives_a_restart(self):
        status, issued = self.call("/guest-passes", self.body())
        self.assertEqual((status, issued["status"]), (201, "Issued"))
        self.server.shutdown()
        self.start()
        self.assertEqual(self.call(f"/guest-passes/{issued['id']}"), (200, issued))

    def test_refusals(self):
        self.assertEqual(self.call("/guest-passes", self.body(phone="1"))[0], 400)
        self.assertEqual(self.call("/guest-passes", self.body(visitDate="2020-01-01"))[0], 400)
        self.assertEqual(self.call("/guest-passes", [])[0], 400)
        self.assertEqual(self.call("/guest-passes", self.body(residentId=3))[0], 403)
        self.assertEqual(self.call("/guest-passes/1")[0], 404)
        self.call("/guest-passes", self.body())
        self.call("/guest-passes", self.body())
        status, answer = self.call("/guest-passes", self.body())
        self.assertEqual((status, len(answer["activePasses"])), (409, 2))


if __name__ == "__main__":
    unittest.main()
