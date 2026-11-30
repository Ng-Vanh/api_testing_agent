import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.config import TargetProfile
from app.engine.spec import analyze


@pytest.fixture
def inventory(tmp_path):
    state = {"items": {}, "posts": 0, "remaining": 10, "deletes": 0}

    class Handler(BaseHTTPRequestHandler):
        def send(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", state.get("content_type", "application/json"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/state":
                self.send(200, {"remaining": state["remaining"]})
            elif self.path[7:] in state["items"]:
                self.send(200, state["items"][self.path[7:]])
            else:
                self.send(404, {"message": "missing"})

        def do_POST(self):
            state["posts"] += 1
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            key = str(state["posts"])
            state["items"][key] = {"id": key, **data}
            state["remaining"] -= data["count"]
            self.send(201, state["items"][key])

        def do_DELETE(self):
            state["deletes"] += 1
            item = state["items"].pop(self.path[7:], None)
            if item:
                state["remaining"] += item["count"]
            self.send(200 if item else 404, {"deleted": bool(item)})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    profile = TargetProfile(
        base_url=url,
        allowed_origins=[url],
        allowed_ips=["127.0.0.1"],
        allow_writes=True,
        probe_path="/state",
    )

    def response(code):
        return {
            str(code): {
                "description": "ok",
                "content": {"application/json": {"schema": {"type": "object"}}},
            }
        }

    doc = {
        "openapi": "3.0.0",
        "info": {"title": "Inventory", "version": "1"},
        "paths": {
            "/state": {"get": {"operationId": "state", "responses": response(200)}},
            "/items": {
                "post": {
                    "operationId": "createItem",
                    "x-id-path": "$.id",
                    "responses": response(201),
                }
            },
            "/items/{id}": {
                "parameters": [
                    {"in": "path", "name": "id", "required": True, "schema": {"type": "string"}}
                ],
                "get": {"operationId": "readItem", "responses": response(200)},
                "delete": {"operationId": "deleteItem", "responses": response(200)},
            },
        },
    }
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(doc))
    yield profile, analyze(path), state
    server.shutdown()
    server.server_close()
    thread.join()
