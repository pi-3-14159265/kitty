"""Play a Scratch .sb3 file in the browser.

    kitty run game.sb3
    kitty run game.sb3 --verbose

Build a Kitty project into an .sb3 first, with `kitty build`. The player page
runs Scratch's own engine, which is bundled in vendor/, so the browser is the
only thing it needs: no Node.js, no git, and no internet connection. The file
is served from this computer only, at 127.0.0.1.
"""

from __future__ import annotations

import argparse
import io
import json
import mimetypes
import re
import secrets
import sys
import threading
import time
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor"
PLAYER = HERE / "player.html"
_LOG_LIMIT = 64 * 1024
# What scratch.mit.edu keeps in a cloud variable: a number of up to 256 characters.
_CLOUD_NUMBER = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_CLOUD_LOG = 500


class Cloud:
    """Cloud variables shared by every page playing the project, as scratch.mit.edu shares them."""

    def __init__(self):
        self.values = {}
        self.log = []  # (number, name, value, client) for the latest changes
        self.number = 0
        self.changed = threading.Condition()
        self.closed = False

    def set(self, name, value, client):
        with self.changed:
            self.values[name] = value
            self.number += 1
            self.log.append((self.number, name, value, client))
            del self.log[:-_CLOUD_LOG]
            self.changed.notify_all()

    def since(self, after, timeout):
        """Wait up to timeout seconds for changes after number `after`.

        Returns (number, changes, snapshot). snapshot is every value, given instead of
        changes when some changes are no longer in the log.
        """
        with self.changed:
            self.changed.wait_for(lambda: self.number > after or self.closed, timeout)
            if self.log and self.log[0][0] > after + 1:
                return self.number, [], dict(self.values)
            return self.number, [entry for entry in self.log if entry[0] > after], None

    def close(self):
        with self.changed:
            self.closed = True
            self.changed.notify_all()


def cloud_problem(name, value):
    """Why scratch.mit.edu would not keep this cloud change, or None."""
    if not isinstance(name, str) or not name.startswith("\u2601 ") or len(name) > 128:
        return "a cloud variable's name starts with a cloud"
    if not isinstance(value, str) or len(value) > 256 or not _CLOUD_NUMBER.fullmatch(value):
        return "Scratch's cloud keeps numbers of up to 256 characters"
    return None


class Project:
    """The .sb3 being played. load() reads it again; the page plays whichever version is newest."""

    def __init__(self, path, watch=False, verbose=False):
        self.path = Path(path)
        self.title = self.path.name
        self.watch = watch
        self.verbose = verbose
        self.token = secrets.token_urlsafe(16)
        self.lock = threading.Lock()
        self.version = 0
        self.data = None
        self.error = None
        self.summary = []
        self.stamp = None
        # A page opened with ?test=<token> runs the green flag by itself and reports here.
        self.result = None
        self.finished = threading.Event()
        self.cloud = Cloud()

    def load(self):
        """Read the .sb3. Returns True when it is a Scratch project."""
        self.stamp = self._stamp()
        try:
            data = self.path.read_bytes()
            summary = describe(data)
        except FileNotFoundError:
            error = f"not found: {self.path}"
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            error = f"{self.path.name} is not a Scratch .sb3 file ({exc})"
        else:
            with self.lock:
                self.data = data
                self.error = None
                self.summary = summary
                self.version += 1
            return True
        with self.lock:
            self.error = error
        return False

    def changed(self):
        return self._stamp() != self.stamp

    def _stamp(self):
        try:
            stat = self.path.stat()
        except OSError:
            return None
        return stat.st_mtime_ns, stat.st_size

    def status(self):
        with self.lock:
            return {
                "title": self.title,
                "version": self.version,
                "ready": self.data is not None,
                "error": self.error,
                "watch": self.watch,
                "verbose": self.verbose,
                "token": self.token,
            }


def describe(data):
    """Lines that sum up an .sb3: each sprite's costumes, sounds, scripts, and blocks."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        try:
            project = json.loads(archive.read("project.json").decode("utf-8"))
        except KeyError as exc:
            raise ValueError("it has no project.json") from exc
    lines = []
    for target in project.get("targets") or []:
        blocks = [block for block in (target.get("blocks") or {}).values() if isinstance(block, dict)]
        scripts = sum(1 for block in blocks if block.get("topLevel"))
        name = "Stage" if target.get("isStage") else f"sprite {target.get('name')}"
        lines.append(
            f"{name}: {len(target.get('costumes') or [])} costumes, {len(target.get('sounds') or [])} sounds, "
            f"{scripts} scripts, {len(blocks)} blocks, {len(target.get('variables') or {})} variables, "
            f"{len(target.get('lists') or {})} lists"
        )
    extensions = project.get("extensions") or []
    if extensions:
        lines.append("extensions: " + ", ".join(str(item) for item in extensions))
    shown = [monitor for monitor in project.get("monitors") or [] if isinstance(monitor, dict) and monitor.get("visible")]
    if shown:
        lines.append(f"monitors shown: {len(shown)}")
    return lines


def _size(count):
    if count < 1024:
        return f"{count} bytes"
    if count < 1024 * 1024:
        return f"{count / 1024:.1f} KB"
    return f"{count / 1024 / 1024:.1f} MB"


_PRINT = threading.Lock()


def _say(text):
    # The server answers requests on several threads; one write per line keeps lines whole.
    with _PRINT:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()


def _handler(project):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self._send(PLAYER.read_bytes(), "text/html; charset=utf-8")
            elif path == "/status":
                self._send(json.dumps(project.status()).encode("utf-8"), "application/json")
            elif path == "/project.sb3":
                with project.lock:
                    data = project.data
                if data is None:
                    self._error(404)
                else:
                    self._send(data, "application/octet-stream")
            elif path.startswith("/vendor/"):
                self._send_vendor(path[len("/vendor/"):])
            elif path.startswith("/chunks/"):
                # scratch-storage asks for its worker next to the page, not next to itself.
                self._send_vendor(path[1:])
            elif path == "/cloud":
                self._stream_cloud()
            elif path == "/favicon.ico":
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self._error(404)

        def _query(self):
            _path, _, query = self.path.partition("?")
            return {key: values[0] for key, values in parse_qs(query).items()}

        def do_POST(self):
            # /log: what happens in the project, for --verbose.
            # /result: what a test run ended with, from a page opened with ?test=<token>.
            # /cloud: a cloud variable a page changed, for every other page.
            path = self.path.split("?", 1)[0]
            query = self._query()
            allowed = path in ("/result", "/cloud") or (path == "/log" and project.verbose)
            if not allowed or query.get("token") != project.token:
                self._error(403)
                return
            size = int(self.headers.get("Content-Length") or 0)
            if size > _LOG_LIMIT * 16:
                self._error(413)
                return
            try:
                body = json.loads(self.rfile.read(size).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                self._error(400)
                return
            if path == "/cloud":
                name = body.get("name") if isinstance(body, dict) else None
                value = body.get("value") if isinstance(body, dict) else None
                if cloud_problem(name, value):
                    self._error(400)
                    return
                project.cloud.set(name, value, query.get("client", ""))
                if project.verbose:
                    player = "".join(char for char in query.get("user", "?")[:30] if char.isprintable())
                    _say(f"[cloud] {name} = {value} (from {player})")
            elif path == "/result":
                project.result = body
                project.finished.set()
            else:
                for line in body if isinstance(body, list) else []:
                    _say(f"[player] {str(line)[:500]}")
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _stream_cloud(self):
            """Send every cloud change made by other pages, as server-sent events, until the page leaves."""
            query = self._query()
            if query.get("token") != project.token:
                self._error(403)
                return
            client = query.get("client", "")
            # Take the values before answering, so a page that has the answer gets every later change.
            cloud = project.cloud
            with cloud.changed:
                after = cloud.number
                snapshot = dict(cloud.values)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self._note(200, 0)
            try:
                for name, value in snapshot.items():
                    self._cloud_event(name, value)
                while not cloud.closed:
                    after, changes, snapshot = cloud.since(after, 15)
                    if snapshot is not None:
                        for name, value in snapshot.items():
                            self._cloud_event(name, value)
                    elif changes:
                        for _number, name, value, sender in changes:
                            if sender != client:
                                self._cloud_event(name, value)
                    else:
                        self.wfile.write(b": still here\n\n")
            except OSError:
                pass  # the page closed

        def _cloud_event(self, name, value):
            self.wfile.write(f"data: {json.dumps({'name': name, 'value': value})}\n\n".encode("utf-8"))

        def _send_vendor(self, relative):
            target = (VENDOR / relative).resolve()
            if not target.is_relative_to(VENDOR) or not target.is_file():
                self._error(404)
                return
            kind = "text/javascript; charset=utf-8" if target.suffix == ".js" else (
                mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            self._send(target.read_bytes(), kind, cache=True)

        def _send(self, data, kind, cache=False):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)
            self._note(200, len(data))

        def _error(self, code):
            self.send_error(code)
            self._note(code, 0)

        def _note(self, code, size):
            if project.verbose and not self.path.startswith("/status"):
                _say(f"[server] {self.command} {self.path.split('?', 1)[0]} {code} {_size(size)}")

        def log_message(self, format, *args):
            pass

    return Handler


def serve(project, port=0):
    """Start serving project on 127.0.0.1 in a background thread. Returns the server."""
    server = ThreadingHTTPServer(("127.0.0.1", port), _handler(project))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kitty run", description="Play a Scratch .sb3 file in your browser")
    parser.add_argument("source", help="the .sb3 file to play")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="print what the project and the player do while it plays")
    parser.add_argument("--watch", action="store_true", help="reload the page's project when the .sb3 file changes")
    parser.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default: any free port)")
    parser.add_argument("--no-browser", action="store_true", help="print the address without opening a browser")
    args = parser.parse_args(argv)

    source = Path(args.source)
    if source.suffix.lower() != ".sb3":
        hint = f" Build it first: kitty build {args.source}" if source.suffix.lower() == ".py" or source.is_dir() else ""
        print(f"error: kitty run plays an .sb3 file.{hint}", file=sys.stderr)
        return 1
    project = Project(source, watch=args.watch, verbose=args.verbose)
    if not project.load():
        print(f"error: {project.error}", file=sys.stderr)
        return 1
    if args.verbose:
        _say(f"{project.title}: {_size(len(project.data))}")
        for line in project.summary:
            _say(f"  {line}")
    try:
        server = serve(project, args.port)
    except OSError as exc:
        print(f"error: could not use port {args.port}: {exc}", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_port}/"
    _say(f"Playing {project.title} at {url}")
    _say(("Watching it for changes. " if args.watch else "") + "Press Ctrl+C to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(0.5)
            if args.watch and project.changed():
                if project.load():
                    _say(f"Reloaded {project.title} at {time.strftime('%H:%M:%S')}")
                else:
                    _say(f"error: {project.error}")
    except KeyboardInterrupt:
        pass
    finally:
        project.cloud.close()
        server.shutdown()
        server.server_close()
    return 0
