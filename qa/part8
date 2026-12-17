from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from pathlib import Path

if __name__ == "__main__":
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).parent / "public"))
    print("Open http://127.0.0.1:8090", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8090), handler).serve_forever()
