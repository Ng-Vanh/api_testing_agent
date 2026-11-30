from starlette.responses import JSONResponse


class LocalBoundary:
    """Bound JSON uploads and reject browser writes from untrusted origins."""

    def __init__(self, app, origins):
        self.app = app
        self.origins = set(origins)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        method = scope["method"]
        if method in ("POST", "PUT", "PATCH", "DELETE"):
            if headers.get("origin") and headers["origin"] not in self.origins:
                return await JSONResponse({"detail": "Untrusted browser origin"}, 403)(
                    scope, receive, send
                )
            data = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                data.extend(message.get("body", b""))
                if len(data) > 6 * 1024 * 1024:
                    return await JSONResponse({"detail": "Request exceeds 6 MiB"}, 413)(
                        scope, receive, send
                    )
                if not message.get("more_body"):
                    break

            async def replay():
                return {"type": "http.request", "body": bytes(data), "more_body": False}

            return await self.app(scope, replay, send)
        return await self.app(scope, receive, send)
