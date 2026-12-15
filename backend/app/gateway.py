"""Optional Windows-side relay. Credentials remain in the user's environment."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import urllib.request


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= 60000:
            return self.send_error(413)
        messages = json.loads(self.rfile.read(size))["messages"]
        body = json.dumps(
            dict(
                model="qwen-flash",
                enable_thinking=False,
                temperature=0.1,
                max_tokens=900,
                messages=messages,
            )
        ).encode()
        request = urllib.request.Request(
            "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
            body,
            headers={
                "Authorization": "Bearer " + os.environ["DASHSCOPE_API_KEY"],
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=40) as r:
                response = r.read()
        except OSError:
            return self.send_error(502)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(response)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 11577), Handler).serve_forever()
