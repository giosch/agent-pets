"""Serve the identical bundled browser application; no host-control bridge."""
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
from urllib.parse import unquote, urlsplit
import webbrowser

ASSETS=Path(__file__).with_name("web_setup_assets")


def verify_bundle(root=ASSETS):
    bundle=json.loads((root/"bundle.json").read_text())
    files=bundle["files"]
    if not {"index.html","app.mjs","protocol.mjs","sw.mjs","firmware/firmware.bin","firmware/release.json"} <= files.keys():
        raise ValueError("The bundled Web setup application is incomplete")
    for name,digest in files.items():
        path=(root/name).resolve()
        if not path.is_relative_to(root.resolve()) or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError("The bundled Web setup application failed its integrity check")
    return bundle


def serve(port=0, minutes=15):
    bundle=verify_bundle()
    allowed=set(bundle["files"])|{"bundle.json"}

    class Handler(SimpleHTTPRequestHandler):
        extensions_map={**SimpleHTTPRequestHandler.extensions_map,".mjs":"text/javascript; charset=utf-8"}

        def __init__(self,*args,**kwargs):
            super().__init__(*args,directory=str(ASSETS),**kwargs)

        def do_GET(self):
            name=unquote(urlsplit(self.path).path).lstrip("/") or "index.html"
            if name not in allowed:
                self.send_error(404)
                return
            super().do_GET()

        def do_HEAD(self):
            name=unquote(urlsplit(self.path).path).lstrip("/") or "index.html"
            if name not in allowed:
                self.send_error(404)
                return
            super().do_HEAD()

        def log_message(self,*args):
            pass

    with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
        server.daemon_threads=True
        address=f"http://127.0.0.1:{server.server_port}/"
        timer=threading.Timer(minutes*60,server.shutdown)
        timer.daemon=True
        timer.start()
        print(f"Bundled Web setup ({bundle['build']}): {address}",flush=True)
        print(f"This static server stops after {minutes} minutes; Ctrl-C stops it sooner.",flush=True)
        if sys.platform=="darwin":
            subprocess.run(["/usr/bin/open","-a","Google Chrome",address],check=True)
        else:
            webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            timer.cancel()
