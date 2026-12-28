"""Local administration console (FR-50 to FR-58, SR-9).

A standard-library HTTP server bound to 127.0.0.1 that streams the analysis of
a trace (or of the live daemon) over Server-Sent Events: the decisions as they
come, the enrolment status, and the learning curves.

A local web server is reachable by any page in the browser, so (SR-9): it
validates Host and Origin (anti-DNS-rebinding), sends no cross-origin headers,
and keeps the session in an HttpOnly, SameSite=Strict cookie, never in the URL.
The only thing that ever travels in a URL is a one-time bootstrap link, consumed
on first use, so a leak into browser history is harmless. The daemon re-arms a
fresh link after each use and leaves it in a 0600 file in the runtime directory,
where the shell indicator reads it. State-changing requests are POSTs that must
carry a loopback Origin as well as the session cookie.

The pure pieces (SSE framing, the host check, the state snapshot) are unit
tested; a smoke test binds an ephemeral port and fetches a page.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

from .analyze import SegmentReport
from .audit import MESSAGES

ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
COOKIE_NAME = "fidus_session"


def sse(event: str, data: dict) -> bytes:
    """Format one Server-Sent Event."""
    payload = json.dumps(data, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n".encode()


def host_is_local(host_header: str | None) -> bool:
    """True if the Host header names the loopback (SR-9, anti-rebinding)."""
    if not host_header:
        return False
    host = host_header.rsplit(":", 1)[0].strip("[]")
    return host in ALLOWED_HOSTS


def segment_snapshot(r: SegmentReport, extra: dict | None = None) -> dict:
    return (extra or {}) | {
        "index": r.index,
        "events": r.n_events,
        "actor": r.attribution.label.value,
        "actor_reason": r.attribution.reason,
        "p_impostor": round(r.identity_p_impostor, 3),
        "alarmed": r.identity_alarmed,
        "outcome": r.outcome.value,
        "explanation": r.explanation.as_text(),
    }


@dataclass
class ConsoleState:
    """What the console shows, updated as segments are analysed."""

    segments: list[dict] = field(default_factory=list)
    max_p_impostor: float = 0.0
    outcomes: dict[str, int] = field(default_factory=dict)
    profile_count: int = 0
    # Live daemon only: enrolment status, learning curve, guest sessions.
    status: dict = field(default_factory=dict)
    learning: dict | None = None
    guests: list = field(default_factory=list)
    # The daemon's history over the retention period, and the hour in progress.
    history: list = field(default_factory=list)
    live_hour: dict | None = None
    # Actions the console may trigger, registered by the daemon.
    actions: dict[str, Callable[[dict], dict]] = field(default_factory=dict)
    max_segments: int = 600
    _subscribers: list["_Queue"] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def publish(self, report: SegmentReport, extra: dict | None = None) -> None:
        snap = segment_snapshot(report, extra)
        with self._lock:
            self.segments.append(snap)
            del self.segments[:-self.max_segments]
            self.max_p_impostor = max(self.max_p_impostor, snap["p_impostor"])
            self.outcomes[snap["outcome"]] = self.outcomes.get(snap["outcome"], 0) + 1
            subs = list(self._subscribers)
        for q in subs:
            q.put(sse("segment", snap))

    def set_profiles(self, n: int) -> None:
        with self._lock:
            self.profile_count = n
            subs = list(self._subscribers)
        for q in subs:
            q.put(sse("profiles", {"count": n}))

    def _broadcast(self, event: str, data: dict) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            q.put(sse(event, data))

    def set_status(self, status: dict) -> None:
        with self._lock:
            self.status = dict(status)
        self._broadcast("status", status)

    def set_learning(self, learning: dict | None) -> None:
        with self._lock:
            self.learning = learning
        self._broadcast("learning", learning or {})

    def set_guests(self, guests: list) -> None:
        with self._lock:
            self.guests = list(guests)
        self._broadcast("guests", {"guests": guests})

    def set_history(self, lines: list) -> None:
        with self._lock:
            self.history = list(lines)
        self._broadcast("history", {"lines": lines})

    def add_history(self, line: dict) -> None:
        with self._lock:
            self.history.append(line)
        self._broadcast("history_line", line)

    def set_live_hour(self, line: dict | None) -> None:
        with self._lock:
            self.live_hour = line
        self._broadcast("live_hour", line or {})

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "segments": list(self.segments),
                "max_p_impostor": self.max_p_impostor,
                "outcomes": dict(self.outcomes),
                "profile_count": self.profile_count,
                "status": dict(self.status),
                "learning": self.learning,
                "guests": list(self.guests),
                "history": list(self.history),
                "live_hour": self.live_hour,
            }

    def subscribe(self) -> "_Queue":
        q = _Queue()
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: "_Queue") -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)


class _Queue:
    def __init__(self) -> None:
        self._items: list[bytes] = []
        self._cv = threading.Condition()

    def put(self, item: bytes) -> None:
        with self._cv:
            self._items.append(item)
            self._cv.notify()

    def get(self, timeout: float) -> bytes | None:
        with self._cv:
            if not self._items:
                self._cv.wait(timeout)
            return self._items.pop(0) if self._items else None


def render_page(initial: dict | None = None) -> str:
    """The page, with the current state inlined so it paints at once instead
    of waiting for the event stream. `</` is escaped so no value can close the
    script element."""
    blob = json.dumps(initial or {}).replace("</", "<\\/")
    return (_PAGE.replace("/*AUDIT_MESSAGES*/{}", json.dumps(MESSAGES))
            .replace("/*INITIAL*/{}", blob))


def make_handler(bootstrap: "Bootstrap", session: str, state: ConsoleState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):  # quiet
            pass

        def _reject(self, code: int, msg: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(msg.encode())

        def _local_and_same_origin(self) -> bool:
            if not host_is_local(self.headers.get("Host")):
                return False
            origin = self.headers.get("Origin")
            if origin and not host_is_local(urlparse(origin).hostname):
                return False
            return True

        def _has_session(self) -> bool:
            cookie = self.headers.get("Cookie", "")
            for part in cookie.split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE_NAME and secrets.compare_digest(v, session):
                    return True
            return False

        def do_GET(self):
            url = urlparse(self.path)
            route = url.path
            if not self._local_and_same_origin():
                return self._reject(403, "forbidden")

            # One-time bootstrap: consumes the link, sets the cookie, redirects.
            if route == "/login":
                t = parse_qs(url.query).get("t", [""])[0]
                if not bootstrap.consume(t):
                    return self._reject(403, "invalid or already used link")
                self.send_response(302)
                self.send_header(
                    "Set-Cookie",
                    f"{COOKIE_NAME}={session}; HttpOnly; SameSite=Strict; Path=/",
                )
                self.send_header("Location", "/")
                self.end_headers()
                return

            if not self._has_session():
                return self._reject(403, "no session")

            if route == "/":
                body = render_page(state.snapshot()).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)
            elif route == "/api/state":
                body = json.dumps(state.snapshot()).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
            elif route == "/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                q = state.subscribe()
                try:
                    self.wfile.write(sse("hello", state.snapshot()))
                    self.wfile.flush()
                    while True:
                        item = q.get(timeout=15)
                        self.wfile.write(item if item else b": keepalive\n\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                finally:
                    state.unsubscribe(q)
            else:
                self._reject(404, "not found")

        def do_POST(self):
            # A state change needs all three: loopback Host, a loopback Origin
            # (a browser always sends one on a POST, so a missing one is not a
            # browser we trust), and the session cookie.
            if not self._local_and_same_origin() or not self.headers.get("Origin"):
                return self._reject(403, "forbidden")
            if not self._has_session():
                return self._reject(403, "no session")
            route = urlparse(self.path).path
            name = route.removeprefix("/api/action/")
            action = state.actions.get(name) if route.startswith("/api/action/") else None
            if action is None:
                return self._reject(404, "not found")
            try:
                length = min(int(self.headers.get("Content-Length") or 0), 4096)
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("body must be an object")
                result = action(body)
            except (ValueError, KeyError, OSError) as e:
                return self._reject(400, str(e))
            out = json.dumps(result or {}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out)

    return Handler


class Bootstrap:
    """A one-time login token. Valid until consumed exactly once. With
    `rearm`, a fresh token replaces it on use and `on_new` is told, so the
    indicator always has a link to open and no link ever works twice."""

    def __init__(self, rearm: bool = False,
                 on_new: Callable[[str], None] | None = None) -> None:
        self._token: str | None = secrets.token_urlsafe(24)
        self._lock = threading.Lock()
        self._rearm = rearm
        self.on_new = on_new

    @property
    def token(self) -> str | None:
        return self._token

    def consume(self, presented: str) -> bool:
        with self._lock:
            if self._token is None or not presented:
                return False
            ok = secrets.compare_digest(presented, self._token)
            if ok:
                self._token = secrets.token_urlsafe(24) if self._rearm else None
                if self._token and self.on_new:
                    self.on_new(self._token)
            return ok


@dataclass
class Console:
    state: ConsoleState
    server: ThreadingHTTPServer
    bootstrap: Bootstrap
    session: str

    @property
    def url(self) -> str:
        """The one-time login link. Open it once; it then stops working."""
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}/login?t={self.bootstrap.token}"

    def serve_forever(self) -> None:
        self.server.serve_forever()

    def shutdown(self) -> None:
        self.server.shutdown()


def start(host: str = "127.0.0.1", port: int = 0, rearm: bool = False) -> Console:
    """Start the console on the loopback. Port 0 picks a free port."""
    bootstrap = Bootstrap(rearm=rearm)
    session = secrets.token_urlsafe(32)
    state = ConsoleState()
    server = ThreadingHTTPServer((host, port), make_handler(bootstrap, session, state))
    return Console(state=state, server=server, bootstrap=bootstrap, session=session)


def link_file() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "fidusachates" / "console-link"


def publish_link(console: Console, path: Path | None = None) -> Path:
    """Write the current one-time link where the shell indicator reads it,
    readable by me only, and keep it current as links are used."""
    path = path or link_file()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    def write(_token: str | None = None) -> None:
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(console.url + "\n")
        os.replace(tmp, path)

    console.bootstrap.on_new = write
    write()
    return path


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FidusAchates console</title>
<style>
 :root{color-scheme:dark;
  --surface-0:#111110;--surface-1:#1a1a19;--border:#2e2e2c;
  --text-primary:#f0efec;--text-secondary:#c3c2b7;--text-muted:#8d8c83;
  --grid:#2a2a28;--series-1:#3987e5;--series-2:#d95926;--series-3:#199e70;
  --good:#3fb950;--critical:#e5534b;--warning:#d29922;--neutral:#8d8c83}
 *{box-sizing:border-box}
 body{font:14px/1.5 system-ui,sans-serif;margin:0;background:var(--surface-0);color:var(--text-primary)}
 header{padding:12px 20px;background:var(--surface-1);border-bottom:1px solid var(--border);
  display:flex;gap:20px;align-items:center;flex-wrap:wrap}
 h1{font-size:16px;margin:0}
 h2{font-size:14px;margin:0 0 4px}
 nav button{background:none;border:0;color:var(--text-secondary);font:inherit;padding:6px 10px;
  border-radius:6px;cursor:pointer}
 nav button.on{background:var(--border);color:var(--text-primary)}
 main{padding:20px;max-width:1200px;margin:0 auto}
 .grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(340px,1fr))}
 .card{background:var(--surface-1);border:1px solid var(--border);border-radius:8px;padding:16px;min-width:0}
 .sub{color:var(--text-muted);font-size:12px;margin:0 0 8px}
 .hero{font-size:32px;font-weight:600;margin:4px 0}
 .pill{display:inline-flex;gap:6px;align-items:center;padding:2px 10px;border-radius:999px;
  border:1px solid var(--border);font-size:12px;color:var(--text-secondary)}
 .dot{width:8px;height:8px;border-radius:50%;display:inline-block}
 .bar{height:6px;background:var(--border);border-radius:3px;overflow:hidden;margin:4px 0 10px}
 .bar > i{display:block;height:100%;background:var(--series-1);border-radius:3px}
 table{width:100%;border-collapse:collapse;font-size:13px}
 td,th{padding:4px 8px;border-bottom:1px solid var(--border);text-align:left;white-space:nowrap}
 th{color:var(--text-muted);font-weight:500}
 .scroll{overflow-x:auto}
 .note{color:var(--warning);font-size:13px}
 .muted{color:var(--text-muted)}
 svg text{fill:var(--text-muted);font-size:11px}
 .tip{position:fixed;pointer-events:none;background:#000d;border:1px solid var(--border);
  padding:6px 8px;border-radius:6px;font-size:12px;display:none;z-index:9;white-space:pre}
 .legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--text-secondary);margin-top:6px}
 .legend span{display:inline-flex;align-items:center;gap:6px}
 .legend i{width:14px;height:2px;display:inline-block}
 button.act{background:var(--series-1);color:#fff;border:0;border-radius:6px;padding:6px 12px;
  font:inherit;cursor:pointer}
 button.act.stop{background:var(--critical)}
 button.link{background:none;border:0;color:var(--text-muted);cursor:pointer;font:inherit;text-decoration:underline}
 input{background:var(--surface-0);border:1px solid var(--border);color:var(--text-primary);
  border-radius:6px;padding:6px 8px;font:inherit}
 .hidden{display:none}
 .pick{display:block;margin:8px 0}
 code{background:var(--surface-0);border:1px solid var(--border);border-radius:6px;padding:4px 8px;
  font-size:14px;display:inline-block;max-width:100%;overflow-wrap:anywhere;user-select:all}
 button:disabled{opacity:.4;cursor:default}
 .legend i.box{width:12px;height:12px;border-radius:2px}
 td.reasons{white-space:normal;min-width:280px}
 #q-rows td.reasons{min-width:140px}
 .out-alert{color:var(--critical);font-weight:600}.out-tag{color:var(--warning)}
</style></head><body>
<header><h1>FidusAchates</h1>
 <nav><button data-tab="now" class="on">Now</button><button data-tab="timeline">Timeline</button>
 <button data-tab="questions">Questions</button><button data-tab="learning">Learning</button><button data-tab="guests">Guests</button>
 <button data-tab="protection">Protection</button></nav>
 <span id="state-pill" class="pill"><i class="dot" style="background:var(--neutral)"></i>waiting</span>
</header>
<main>
<section id="tab-now">
 <div id="pause-banner" class="card hidden" style="border-color:var(--critical);margin-bottom:16px">
  Someone else is at the keyboard, says the last answer. Nothing is recorded or judged until the next
  unlock. Answered by mistake? Correct it in Questions.</div>
 <div id="guest-banner" class="card hidden" style="border-color:var(--warning);margin-bottom:16px">
  Guest session running: <b id="guest-name"></b>. This activity is recorded as someone else and never
  enrols. <button class="act stop" onclick="act('guest_stop')">Stop guest session</button></div>
 <div class="grid">
  <div class="card"><h2>Status</h2><p class="sub" id="phase-line">waiting for the first fit</p>
   <div class="hero" id="hero-state">-</div>
   <p class="sub" id="opening-line"></p>
   <div id="criteria"></div></div>
  <div class="card"><h2>Someone else? This session</h2>
   <p class="sub">Probability that the person at the keyboard is not me, per window, over active time</p>
   <div id="ch-p"></div></div>
  <div class="card"><h2>Recognition, this session</h2>
   <p class="sub">Evidence summed since the session started; below -20 dB counts as recognised</p>
   <div id="ch-e"></div></div>
 </div>
 <div class="card" style="margin-top:16px"><h2>Recent windows</h2>
  <div class="scroll"><table><thead><tr><th>time</th><th>events</th><th>actor</th>
  <th>P(someone else)</th><th>evidence</th><th>outcome</th><th>main reasons</th></tr></thead>
  <tbody id="rows"></tbody></table></div></div>
</section>
<section id="tab-questions" class="hidden">
 <div class="grid">
  <div class="card"><h2>Was it me?</h2><div class="hero" id="q-rate">-</div>
   <p class="sub" id="q-rate-sub"></p><p id="q-counts"></p><p class="sub" id="q-misled"></p></div>
  <div class="card"><h2>Last questions</h2>
   <p class="sub">Asked when an alarm is raised. "Me" gives the moment back to learning, "not me" keeps it out.
   A wrong answer can be corrected here.</p>
   <div class="scroll"><table><thead><tr><th>when</th><th>what looked unusual</th><th>answer</th><th></th></tr></thead>
   <tbody id="q-rows"></tbody></table></div></div>
 </div>
</section>
<section id="tab-timeline" class="hidden">
 <div style="margin-bottom:12px"><span class="muted">Range </span><nav style="display:inline">
  <button class="range" data-range="1">24 h</button><button class="range" data-range="7">7 days</button>
  <button class="range on" data-range="30">30 days</button></nav>
  <span class="muted" id="tl-note"></span></div>
 <div class="card" style="margin-bottom:16px"><h2>Day by day</h2>
  <p class="sub">Each line is a day, from midnight to midnight. Green: hours of use, stronger when I was well
  recognised. The marks are the alarms I was asked about, with my answer</p><div id="tl-map"></div></div>
 <div class="card" style="margin-bottom:16px"><h2>Audit journal</h2><p class="sub" id="audit-line"></p>
  <button class="act hidden" id="audit-open" onclick="openAudit()">Open the journal</button>
  <p class="note" id="audit-error"></p>
  <div id="audit-view" class="hidden"><p id="audit-state"></p><div id="audit-map"></div>
   <form id="audit-form" style="margin:14px 0"><b>Extract</b> <input id="audit-reason" placeholder="reason (required)" required>
    <input type="date" id="audit-since" aria-label="from"> <input type="date" id="audit-until" aria-label="to">
    <button class="act">Download</button> <span class="muted" id="audit-done"></span>
    <p class="sub" style="margin-top:6px">A zip with the timeline (readable by Timesketch) and a manifest saying
    whether the journal is intact. No date: everything. The zip is not encrypted.</p></form>
   <div class="scroll" style="max-height:360px;overflow-y:auto"><table><thead><tr><th>when</th><th>what</th>
    <th>confidence it is me</th><th>what weighed</th></tr></thead><tbody id="audit-rows"></tbody></table></div></div></div>
 <div class="grid">
  <div class="card"><h2>Learning</h2>
   <p class="sub">Overall progress and each enrolment criterion, after every refit</p><div id="tl-learn"></div></div>
  <div class="card"><h2>Is it me? Hour by hour</h2>
   <p class="sub">Mean recognition confidence, and the highest probability of someone else, per hour of activity</p>
   <div id="tl-conf"></div></div>
  <div class="card"><h2>Alarms</h2>
   <p class="sub">Windows the engine alarmed on, per day (on me, these are false alarms)</p><div id="tl-alarms"></div></div>
  <div class="card"><h2>Drift of my model</h2>
   <p class="sub">How far the current model is from itself a day ago, a week ago, and the oldest day kept
   (Jensen-Shannon, 0 = same). Measured only, no alert yet: my own drift sets the future threshold</p>
   <div id="tl-drift"></div></div>
  <div class="card"><h2>Keystrokes enrolled</h2>
   <p class="sub">Keystrokes in the templates at each refit, within the retention period</p><div id="tl-keys"></div></div>
  <div class="card"><h2>Measured performance</h2>
   <p class="sub">From each learning curve: false alarms per hour on me, and the share of someone else caught</p>
   <div id="tl-perf"></div></div>
  <div class="card"><h2>Time to recognise me</h2>
   <p class="sub">From each learning curve: median seconds of my activity before -20 dB</p><div id="tl-ttr"></div></div>
 </div>
</section>
<section id="tab-learning" class="hidden">
 <div class="grid">
  <div class="card"><h2>When does it know me?</h2><div class="hero" id="ready-hero">-</div>
   <p class="sub" id="ready-sub"></p><p class="note" id="curve-note"></p>
   <p class="note" id="programmed-line"></p>
   <button class="act" onclick="act('recompute')">Recompute now</button>
   <span class="muted" id="curve-time"></span></div>
  <div class="card"><h2>Enrolment criteria</h2>
   <p class="sub">Progress of each criterion against the active time enrolled (log scale)</p>
   <div id="ch-crit"></div></div>
 </div>
 <div class="grid" style="margin-top:16px">
  <div class="card"><h2>Someone else caught</h2>
   <p class="sub">Share of the other person's sessions detected, by minutes of my activity enrolled</p>
   <div id="ch-det"></div></div>
  <div class="card"><h2>Time to catch someone else</h2>
   <p class="sub">Median seconds of their activity before the alarm</p><div id="ch-ttd"></div></div>
  <div class="card"><h2>Time to recognise me</h2>
   <p class="sub">Median seconds of my activity before -20 dB, in a fresh session</p><div id="ch-ttr"></div></div>
  <div class="card"><h2>False alarms on me</h2>
   <p class="sub">Alarms per hour of my own held-out activity</p><div id="ch-fa"></div></div>
 </div>
 <div class="card" style="margin-top:16px"><h2>Table</h2><div class="scroll"><table>
  <thead><tr><th>enrolled (min)</th><th>tested on me (min)</th><th>recognised</th><th>time to recognise</th>
  <th>false alarms / h</th><th>impostors</th><th>caught</th><th>time to catch</th><th>ready</th></tr></thead>
  <tbody id="curve-rows"></tbody></table></div></div>
</section>
<section id="tab-guests" class="hidden">
 <div class="grid">
  <div class="card"><h2>Record someone else</h2>
   <p class="sub">Hand the computer to someone for 10 to 15 minutes of ordinary use. Their activity is kept
   apart, never enrols as me, and becomes the impostor population: it gives the real detection numbers and
   a reference that sharpens the model. Ask them first: it is behavioural data about them. Their session is
   deleted after the retention period like mine; a statistical summary pooled with the other guests, which
   names no one, is kept so detection keeps working, until they ask, or I delete it.</p>
   <input id="guest-label" placeholder="label, e.g. a first name" maxlength="40">
   <label style="display:block;margin:8px 0"><input type="checkbox" id="guest-consent">
    They have agreed, knowing what is recorded, why, for how long (30 days for their session, until deleted
    for the pooled summary), and that they can have both deleted.</label>
   <label id="guest-fine-line" class="hidden"><input type="checkbox" id="guest-fine">
    They also agree to the fine observations: which ninth of the screen they click in, and a fingerprint of the
    applications they use. Deleted with their session.<br></label>
   <button class="act" onclick="startGuest()">Start guest session</button>
   <button class="act stop" onclick="act('guest_stop')">Stop</button></div>
  <div class="card"><h2>Recorded guests</h2><table><thead><tr><th>label</th><th>day</th><th>size</th><th></th></tr></thead>
   <tbody id="guest-rows"></tbody></table>
   <h2 style="margin-top:16px">Pooled guest reference</h2><p class="sub" id="pop-line"></p>
   <button class="link" id="pop-forget" onclick="if (confirm('Forget the pooled guest reference?')) act('population_forget')">forget it</button></div>
 </div>
</section>
<section id="tab-protection" class="hidden">
 <div class="grid">
  <div class="card"><h2>My key</h2><div class="hero" id="key-hero">-</div><p class="sub" id="key-sub"></p>
   <form id="key-form" class="hidden"><input type="password" id="key-secret" class="secret" autocomplete="off" size="30"
     placeholder="passphrase or recovery key" aria-label="passphrase or recovery key">
     <button class="act">Unlock</button></form>
   <button class="act hidden" id="key-lock" onclick="act('protect_lock')">Lock</button>
   <div id="setup-1" class="hidden"><p><b>Step 1 of 3.</b> What to turn on:</p>
    <label class="pick"><input type="checkbox" id="setup-audit" checked> <b>Audit journal</b>: a sealed record of
     doubts and alarms, to check afterwards what happened</label>
    <label class="pick"><input type="checkbox" id="setup-fine" checked> <b>Fine mode</b>: also learn where on the
     screen I click and which application I use</label>
    <button class="act" onclick="setupBegin()">Generate my passphrase</button></div>
   <div id="setup-2" class="hidden"><p><b>Step 2 of 3.</b> Save these two now. They are not kept anywhere and cannot
     be shown again.</p>
    <p class="sub">Passphrase, for every day: in a password manager</p>
    <p><code id="setup-pass"></code> <button class="link" onclick="copy('setup-pass')">copy</button></p>
    <p class="sub">Recovery key, if the passphrase is lost: on paper, away from this computer</p>
    <p><code id="setup-rec"></code> <button class="link" onclick="copy('setup-rec')">copy</button></p>
    <label class="pick"><input type="checkbox" id="setup-saved" onchange="$('setup-next').disabled = !this.checked">
     I have saved both</label>
    <button class="act" id="setup-next" onclick="setupStep(3)" disabled>Next</button></div>
   <form id="setup-3" class="hidden"><p><b>Step 3 of 3.</b> Give them back, from where you saved them.</p>
    <p><input type="password" id="setup-pass2" class="secret" autocomplete="off" size="36" placeholder="passphrase" aria-label="passphrase"></p>
    <p><input id="setup-rec2" class="secret" autocomplete="off" maxlength="4" size="26" placeholder="last 4 characters of the recovery key" aria-label="last 4 characters of the recovery key"></p>
    <button type="button" class="link" onclick="setupStep(2)">back</button> <button class="act">Finish</button></form>
   <p class="note" id="key-error"></p></div>
  <div class="card"><h2>Audit journal</h2><p class="sub" id="prot-audit"></p>
   <button class="act hidden" id="audit-on" onclick="protect('protect_enable', {what: 'audit'})">Turn on</button>
   <button class="link hidden" id="audit-off" onclick="forget('audit', 'Turn the audit journal off and delete every entry?')">turn off and delete</button></div>
  <div class="card"><h2>Fine mode</h2><p class="sub" id="fine-sub"></p><p class="sub" id="fine-proof"></p>
   <button class="act hidden" id="fine-on" onclick="protect('protect_enable', {what: 'fine'})">Turn on</button>
   <button class="link hidden" id="fine-off" onclick="forget('fine', 'Turn the fine mode off and delete all it recorded?')">turn off and delete</button>
   <p class="sub" style="margin-top:10px">Records which ninth of the screen I click in, and a keyed fingerprint of
   the application, whose name never leaves the shell. Never a position, a title or a content.</p></div>
 </div>
</section>
</main>
<div class="tip" id="tip"></div>
<script>
const $ = id => document.getElementById(id);
const S = {segments: [], status: {}, learning: null, guests: [], history: [], live_hour: null};
const TABS = ['now', 'timeline', 'questions', 'learning', 'guests', 'protection'];
let rangeDays = 30;
function showTab(name) {
  document.querySelectorAll('nav button[data-tab]').forEach(x => x.classList.toggle('on', x.dataset.tab === name));
  for (const t of TABS) $('tab-' + t).classList.toggle('hidden', t !== name);
  render();
}
document.querySelectorAll('nav button[data-tab]').forEach(b => b.onclick = () => {
  history.replaceState(null, '', '#' + b.dataset.tab); showTab(b.dataset.tab); });
document.querySelectorAll('button.range').forEach(b => b.onclick = () => {
  rangeDays = +b.dataset.range;
  document.querySelectorAll('button.range').forEach(x => x.classList.toggle('on', x === b)); render(); });
async function act(name, body) {
  await fetch('/api/action/' + name, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body || {})});
}
function startGuest() {
  if (!$('guest-consent').checked) { alert('Their agreement comes first.'); return; }
  act('guest_start', {label: $('guest-label').value, consent: true, fine: $('guest-fine').checked});
  $('guest-consent').checked = $('guest-fine').checked = false;
}
function td(text, cls) { const c = document.createElement('td'); c.textContent = text;
  if (cls) c.className = cls; return c; }
const fmtS = s => s == null ? '-' : s < 90 ? Math.round(s) + ' s' : (s / 60).toFixed(1) + ' min';
const fmtMin = m => m == null ? '-' : m < 90 ? (+m).toFixed(m < 10 ? 1 : 0) + ' min' : (m / 60).toFixed(1) + ' h';
const pct = v => v == null ? '-' : Math.round(v * 100) + ' %';

// One line chart: one axis, thin lines, markers with a hover tooltip, optional
// dashed reference lines and a vertical marker.
function chart(el, o) {
  const W = el.clientWidth || 340, H = 170, L = 44, R = 10, T = 10, B = 26;
  const pts = o.series.flatMap(s => s.ys.map((y, i) => [o.xs[i], y])).filter(p => p[1] != null);
  if (!pts.length) { el.innerHTML = '<p class="muted">No data yet.</p>'; return; }
  const fx = o.logX ? Math.log10 : (v => v);
  const xs = o.xs.map(fx), x0 = Math.min(...xs), x1 = Math.max(...xs) === x0 ? x0 + 1 : Math.max(...xs);
  let y0 = o.yMin ?? 0, y1 = o.yMax ?? Math.max(...pts.map(p => p[1]), ...(o.refs || []).map(r => r.y));
  if (y1 === y0) y1 = y0 + 1;
  const X = v => L + (fx(v) - x0) / (x1 - x0) * (W - L - R);
  const Y = v => T + (1 - (v - y0) / (y1 - y0)) * (H - T - B);
  let g = '';
  for (let i = 0; i <= 4; i++) { const v = y0 + (y1 - y0) * i / 4;
    g += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/>` +
         `<text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${o.yFmt(v)}</text>`; }
  const ticks = o.logX ? [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].filter(t => fx(t) >= x0 && fx(t) <= x1)
                       : [0, 1, 2, 3, 4].map(i => (x0 + (x1 - x0) * i / 4));
  for (const t of ticks) g += `<text x="${X(t)}" y="${H - 6}" text-anchor="middle">${o.xFmt(t)}</text>`;
  for (const r of (o.refs || [])) g += `<line x1="${L}" x2="${W - R}" y1="${Y(r.y)}" y2="${Y(r.y)}" ` +
    `stroke="var(--text-muted)" stroke-dasharray="4 4"/><text x="${W - R}" y="${Y(r.y) - 4}" text-anchor="end">${r.label}</text>`;
  if (o.vline != null) g += `<line x1="${X(o.vline)}" x2="${X(o.vline)}" y1="${T}" y2="${H - B}" ` +
    `stroke="var(--good)" stroke-dasharray="3 3"/><text x="${X(o.vline) + 4}" y="${T + 10}">ready</text>`;
  let marks = '';
  o.series.forEach((s, si) => {
    let d = '', on = false, prev = null;
    s.ys.forEach((y, i) => { if (y == null) { on = false; return; }
      if (o.gap && prev != null && o.xs[i] - prev > o.gap) on = false;
      d += (on ? 'L' : 'M') + X(o.xs[i]).toFixed(1) + ' ' + Y(y).toFixed(1); on = true; prev = o.xs[i]; });
    g += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2"/>`;
    s.ys.forEach((y, i) => { if (y == null) return;
      const tip = `${s.name}: ${o.yFmt(y)}\\n${o.xLabel}: ${o.xFmt(o.xs[i])}`;
      marks += `<circle cx="${X(o.xs[i])}" cy="${Y(y)}" r="${o.xs.length > 60 ? 2 : 4}" fill="${s.color}" ` +
        `stroke="var(--surface-1)" stroke-width="2"/><circle cx="${X(o.xs[i])}" cy="${Y(y)}" r="10" ` +
        `fill="transparent" data-tip="${tip.replace(/"/g, '')}"/>`; });
  });
  el.innerHTML = `<svg width="100%" viewBox="0 0 ${W} ${H}" role="img" aria-label="${o.aria}">${g}${marks}</svg>` +
    (o.series.length > 1 ? '<div class="legend">' + o.series.map(s =>
      `<span><i style="background:${s.color}"></i>${s.name}</span>`).join('') + '</div>' : '');
}
document.addEventListener('mousemove', e => {
  const t = e.target.dataset && e.target.dataset.tip, tip = $('tip');
  if (!t) { tip.style.display = 'none'; return; }
  tip.textContent = t; tip.style.display = 'block';
  tip.style.left = (e.clientX + 12) + 'px'; tip.style.top = (e.clientY + 12) + 'px';
});

const STATE_TEXT = {learning: 'Learning', recognized: 'Recognised', alert: 'Someone else?'};
function openingText(o) {
  if (!o) return '';
  if (o.state === 'learning') return `Opening: learning, ${o.learned} of ${o.needed}`;
  if (o.state === 'empty') return 'Opening: nothing to judge';
  const text = {checking: 'checking', usual: 'usual', unusual: 'unusual'}[o.state] || '';
  const why = (o.reasons || []).length ? ` (${o.reasons.join('; ')})` : '';
  return `Opening: ${text}${why}` +
    (o.counts ? '' : '. Shown only: my routine does not stand out enough yet to count');
}
function renderStatus() {
  const st = S.status || {}, last = S.segments[S.segments.length - 1];
  const p = last ? last.p_impostor : null;
  let state = st.ready ? (p != null && p > 0.5 ? 'alert' : 'recognized') : 'learning';
  if (!st.phase || st.phase === 'starting') state = 'waiting';
  if (st.paused) state = 'alert';
  const color = {learning: 'var(--neutral)', recognized: 'var(--good)', alert: 'var(--critical)'}[state] || 'var(--neutral)';
  const label = state === 'learning' ? `Learning ${Math.round((st.progress || 0) * 100)} %` :
                st.paused ? 'Someone else: paused' :
                state === 'alert' ? `Someone else? ${Math.round(p * 100)} %` : (STATE_TEXT[state] || 'waiting');
  $('state-pill').innerHTML = `<i class="dot" style="background:${color}"></i>`;
  $('state-pill').append(label);
  $('hero-state').textContent = label;
  $('opening-line').textContent = openingText(st.opening);
  $('phase-line').textContent = st.phase ? `phase ${st.phase}, ${st.days || 0} day(s), ` +
    `${(st.owner_keystrokes || 0).toLocaleString()} keystrokes, model fitted ${st.fitted_at || '-'}` +
    (st.population_reference ? ', guest population in use' : '') +
    (st.restored_from ? ', restored model: the stored days no longer support a fresh one' : '')
    : 'waiting for the first fit';
  const c = st.criteria || {}, names = {volume: 'C1 volume', stability: 'C2 stability',
    coverage: 'C4 days covered', performance: 'C3 measured performance'};
  $('criteria').innerHTML = '';
  for (const k of Object.keys(names)) {
    const row = document.createElement('div');
    row.innerHTML = `<div class="muted" style="font-size:12px">${names[k]}: ${Math.round((c[k] || 0) * 100)} %</div>` +
      `<div class="bar"><i style="width:${Math.round((c[k] || 0) * 100)}%"></i></div>`;
    $('criteria').append(row);
  }
  const g = st.guest;
  $('guest-banner').classList.toggle('hidden', !g);
  if (g) $('guest-name').textContent = g.label;
  $('pause-banner').classList.toggle('hidden', !st.paused);
}
function renderNow() {
  const segs = S.segments.slice(-300);
  const xs = segs.map(s => s.t ?? s.index);
  chart($('ch-p'), {xs, series: [{name: 'P(someone else)', ys: segs.map(s => s.p_impostor), color: 'var(--series-1)'}],
    yMin: 0, yMax: 1, yFmt: v => Math.round(v * 100) + '%', xFmt: v => fmtS(v), xLabel: 'active time',
    refs: [{y: 0.5, label: 'alert above 50 %'}], aria: 'probability of someone else over the session'});
  const ev = segs.map(s => s.session_db == null ? null : Math.max(-60, Math.min(60, s.session_db)));
  chart($('ch-e'), {xs, series: [{name: 'summed evidence', ys: ev, color: 'var(--series-3)'}],
    yMin: -60, yMax: 60, yFmt: v => Math.round(v) + ' dB', xFmt: v => fmtS(v), xLabel: 'active time',
    refs: [{y: -20, label: 'recognised'}], aria: 'summed evidence over the session'});
  const rows = $('rows'); rows.innerHTML = '';
  for (const s of S.segments.slice(-40).reverse()) {
    const tr = document.createElement('tr');
    tr.append(td(s.at || s.index), td(s.events), td(s.actor + (s.guest ? ' (guest)' : '')),
      td(pct(s.p_impostor)), td(s.evidence_db == null ? '-' : s.evidence_db + ' dB'),
      td(s.outcome, 'out-' + s.outcome));
    const reasons = (s.explanation || '').split('\\n').slice(1).filter(l => l.includes('- ')).slice(0, 2)
      .map(l => l.replace(/^\\s*- /, '')).join('; ');
    const acted = s.sensitivity && s.sensitivity !== 'low'
      ? s.sensitivity + ' sensitivity (' + (s.actions || []).join(', ') + ')' : '';
    tr.append(td([acted, reasons].filter(Boolean).join('; '), 'muted reasons'));
    rows.append(tr);
  }
}
const HOUR = 3600e3, DAY = 24 * HOUR;
const two = n => String(n).padStart(2, '0');
const fmtWhen = v => { const d = new Date(v);
  return `${two(d.getDate())}/${two(d.getMonth() + 1)} ${two(d.getHours())}:${two(d.getMinutes())}`; };
const fmtDay = v => { const d = new Date(v); return `${two(d.getDate())}/${two(d.getMonth() + 1)}`; };
function renderTimeline() {
  const from = Date.now() - rangeDays * DAY;
  const lines = S.history.concat(S.live_hour && S.live_hour.w ? [S.live_hour] : [])
    .map(l => ({...l, x: new Date(l.w).getTime()})).filter(l => l.x >= from);
  const of = k => lines.filter(l => l.k === k);
  const fits = of('fit'), hours = of('hour'), curves = of('curve');
  const first = S.history.length ? fmtWhen(new Date(S.history[0].w).getTime()) : null;
  $('tl-note').textContent = first ? ` history kept since ${first}` : ' no history yet: it fills after the first refit';
  renderMoments(hours, from);
  const xf = rangeDays > 1 ? fmtDay : fmtWhen;
  const base = xs => ({xs, xFmt: xf, xLabel: 'when', gap: rangeDays > 1 ? 6 * HOUR : 2 * HOUR});
  const fx = fits.map(l => l.x), c = l => l.criteria || {};
  chart($('tl-learn'), {...base(fx), yMin: 0, yMax: 1, yFmt: v => Math.round(v * 100) + '%', aria: 'learning over time',
    series: [{name: 'overall', ys: fits.map(l => l.progress), color: 'var(--text-primary)'},
             {name: 'C1 volume', ys: fits.map(l => c(l).volume), color: 'var(--series-1)'},
             {name: 'C2 stability', ys: fits.map(l => c(l).stability), color: 'var(--series-2)'},
             {name: 'C4 days', ys: fits.map(l => c(l).coverage), color: 'var(--series-3)'},
             {name: 'C3 performance', ys: fits.map(l => c(l).performance), color: 'var(--warning)'}]});
  chart($('tl-conf'), {...base(hours.map(l => l.x)), yMin: 0, yMax: 1, yFmt: v => Math.round(v * 100) + '%',
    aria: 'recognition per hour', refs: [{y: 0.5, label: 'alert above 50 %'}],
    series: [{name: 'confidence it is me', ys: hours.map(l => l.conf), color: 'var(--series-3)'},
             {name: 'highest P(someone else)', ys: hours.map(l => l.p_max), color: 'var(--series-2)'}]});
  const perDay = {};
  for (const l of hours) { const d = new Date(l.x); d.setHours(12, 0, 0, 0);
    perDay[d.getTime()] = (perDay[d.getTime()] || 0) + (l.alarms || 0); }
  const days = Object.keys(perDay).map(Number).sort((a, b) => a - b);
  chart($('tl-alarms'), {xs: days, xFmt: fmtDay, xLabel: 'day', yFmt: v => Math.round(v), aria: 'alarms per day',
    series: [{name: 'alarms', ys: days.map(d => perDay[d]), color: 'var(--critical)'}]});
  const dr = (l, k) => l.drift && l.drift[k] ? l.drift[k].overall : null;
  chart($('tl-drift'), {...base(fx), yMin: 0, yFmt: v => v.toFixed(3), aria: 'model drift over time',
    series: [{name: 'vs 1 day before', ys: fits.map(l => dr(l, '1d')), color: 'var(--series-1)'},
             {name: 'vs 7 days before', ys: fits.map(l => dr(l, '7d')), color: 'var(--series-2)'},
             {name: 'vs oldest kept', ys: fits.map(l => dr(l, 'oldest')), color: 'var(--series-3)'}]});
  chart($('tl-keys'), {...base(fx), yFmt: v => Math.round(v).toLocaleString(), aria: 'keystrokes enrolled',
    series: [{name: 'keystrokes', ys: fits.map(l => l.keystrokes), color: 'var(--series-1)'}]});
  const cx = curves.map(l => l.x);
  chart($('tl-perf'), {...base(cx), yMin: 0, yFmt: v => v.toFixed(1), aria: 'measured performance',
    refs: [{y: 0.2, label: 'false alarm target'}],
    series: [{name: 'false alarms / h', ys: curves.map(l => l.false_alarms_per_hour), color: 'var(--series-2)'},
             {name: 'share caught', ys: curves.map(l => l.detected_share), color: 'var(--series-1)'}]});
  chart($('tl-ttr'), {...base(cx), yFmt: v => fmtS(v), aria: 'time to recognise over time',
    series: [{name: 'time to recognise', ys: curves.map(l => l.time_to_recognise_s), color: 'var(--series-3)'}]});
}
function programmedText(p) {
  if (!p || !p.presses) return '';
  const known = p.buttons.filter(b => b.known).length;
  return `Programmed buttons, observed and not counted: ${p.presses} presses on ${p.days_used} of ${p.days} days (` +
    p.buttons.map(b => `${b.sends}: ${b.presses}`).join(', ') + '). ' +
    (!known ? 'Not enough days yet to know them.' :
     `A known one is used in ${p.my_sessions_with_a_known_button} of ${p.my_sessions} of my later sessions` +
     (p.guest_sessions ? `, and in ${p.guest_sessions_with_a_known_button} of ${p.guest_sessions} guest sessions.` :
      '. Guests are needed to tell whether it helps.'));
}
function renderLearning() {
  const L = S.learning || {}, pts = L.points || [];
  const ready = L.ready_at_minutes;
  $('ready-hero').textContent = ready != null ? `after ${fmtMin(ready)} of use` :
    pts.length ? 'not yet' : 'not enough data yet';
  $('ready-sub').textContent = `${fmtMin(L.owner_minutes || 0)} of my active use collected. Ready means at most ` +
    `0.2 false alarm per hour on me, at least 80 % of my sessions recognised` +
    (L.impostor_kind === 'guest' ? `, and at least 90 % of the other person's sessions caught.` : '.');
  $('curve-note').textContent = L.note || (L.impostor_kind === 'guest' ?
    `Impostors: ${pts.length ? pts[0].impostor_sessions : 0} real guest session(s)` +
    (L.population_reference ? ', tested one out against the others.' : '.') : '');
  $('programmed-line').textContent = programmedText(L.programmed);
  $('curve-time').textContent = L.computed_at ? ' last computed ' + L.computed_at : '';
  const xs = pts.map(p => Math.max(p.enrol_minutes, 0.1));
  const base = {xs, logX: true, xFmt: v => fmtMin(v), xLabel: 'enrolled', vline: ready};
  chart($('ch-crit'), {...base, yMin: 0, yMax: 1, yFmt: v => Math.round(v * 100) + '%', aria: 'enrolment criteria',
    series: [{name: 'C1 volume', ys: pts.map(p => p.volume), color: 'var(--series-1)'},
             {name: 'C2 stability', ys: pts.map(p => p.stability), color: 'var(--series-2)'},
             {name: 'C4 days', ys: pts.map(p => p.coverage), color: 'var(--series-3)'}]});
  chart($('ch-det'), {...base, yMin: 0, yMax: 1, yFmt: v => Math.round(v * 100) + '%', aria: 'share caught',
    refs: [{y: 0.9, label: 'target'}], series: [{name: 'caught', ys: pts.map(p => p.detected_share), color: 'var(--series-1)'}]});
  chart($('ch-ttd'), {...base, yFmt: v => fmtS(v), aria: 'time to catch',
    series: [{name: 'time to catch', ys: pts.map(p => p.median_time_to_detect_s), color: 'var(--series-1)'}]});
  chart($('ch-ttr'), {...base, yFmt: v => fmtS(v), aria: 'time to recognise',
    series: [{name: 'time to recognise', ys: pts.map(p => p.median_time_to_recognise_s), color: 'var(--series-1)'}]});
  chart($('ch-fa'), {...base, yFmt: v => v.toFixed(1), aria: 'false alarms per hour',
    refs: [{y: 0.2, label: 'target'}],
    series: [{name: 'false alarms / h', ys: pts.map(p => p.false_alarms_per_hour), color: 'var(--series-1)'}]});
  const rows = $('curve-rows'); rows.innerHTML = '';
  for (const p of pts) { const tr = document.createElement('tr');
    tr.append(td(p.enrol_minutes), td(p.genuine_minutes_tested), td(pct(p.recognised_share)),
      td(fmtS(p.median_time_to_recognise_s)),
      td(p.false_alarms_per_hour == null ? '-' : p.false_alarms_per_hour.toFixed(2)),
      td(`${p.impostor_sessions} ${p.impostor_kind}`), td(pct(p.detected_share)),
      td(fmtS(p.median_time_to_detect_s)), td(p.ready ? 'yes' : 'no'));
    rows.append(tr); }
}
function renderGuests() {
  const rows = $('guest-rows'); rows.innerHTML = '';
  for (const g of S.guests) { const tr = document.createElement('tr');
    const del = document.createElement('button'); del.className = 'link'; del.textContent = 'delete';
    del.onclick = () => { if (confirm('Delete this guest session?')) act('guest_delete', {id: g.id}); };
    const c = document.createElement('td'); c.append(del);
    tr.append(td(g.label), td(g.day), td(Math.round((g.bytes || 0) / 1024) + ' KB'), c);
    rows.append(tr); }
  if (!S.guests.length) rows.innerHTML = '<tr><td class="muted" colspan="4">none yet</td></tr>';
  $('guest-fine-line').classList.toggle('hidden', !(S.status || {}).fine);
  const pop = (S.status || {}).population;
  $('pop-line').textContent = !pop ? 'None: without guests, someone else is judged against a wide default, ' +
    'which only catches very different typists.' : `From ${pop.sessions} guest session(s), fitted ${pop.fitted_at}` +
    (pop.kept ? ', kept after their sessions were deleted.' : '.') +
    ((S.status || {}).population_reference ? '' : ' Not used yet: one person is not a population, it takes two different people.');
  $('pop-forget').classList.toggle('hidden', !pop);
}
// --- my key, the fine mode and the audit journal
async function post(name, body) {
  const r = await fetch('/api/action/' + name, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body || {})});
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
async function protect(name, body, busy) {
  $('key-error').textContent = busy || '';
  try { const r = await post(name, body); $('key-error').textContent = ''; return r; }
  catch (e) { $('key-error').textContent = e.message; return null; }
}
function forget(what, question) {
  if (!confirm(question + ' This cannot be undone.')) return;
  if (what === 'audit') closeAudit();
  protect('protect_forget', {what});
}
// Keys typed in these fields stay out of the recording.
document.querySelectorAll('input.secret').forEach(x => x.onfocus = () => act('secret_typed'));
$('key-form').onsubmit = e => { e.preventDefault();
  const secret = $('key-secret').value; $('key-secret').value = '';
  protect('protect_unlock', {secret}, 'Checking...'); };
let step = 1;
function setupStep(n) { step = n; $('key-error').textContent = ''; render();
  if (n === 3) $('setup-pass2').focus(); }
async function setupBegin() {
  if (!$('setup-fine').checked && !$('setup-audit').checked) {
    $('key-error').textContent = 'Choose at least one.'; return; }
  const r = await protect('protect_begin'); if (!r) return;
  $('setup-pass').textContent = r.passphrase; $('setup-rec').textContent = r.recovery;
  $('setup-saved').checked = false; $('setup-next').disabled = true; setupStep(2);
}
async function copy(id) {
  const r = document.createRange(); r.selectNodeContents($(id));
  getSelection().removeAllRanges(); getSelection().addRange(r);
  try { await navigator.clipboard.writeText($(id).textContent); } catch { document.execCommand('copy'); }
}
$('setup-3').onsubmit = async e => { e.preventDefault();
  const r = await protect('protect_finish', {passphrase: $('setup-pass2').value, recovery: $('setup-rec2').value,
    fine: $('setup-fine').checked, audit: $('setup-audit').checked}, 'Checking...');
  if (!r) return;
  for (const id of ['setup-pass', 'setup-rec']) $(id).textContent = '';
  for (const id of ['setup-pass2', 'setup-rec2']) $(id).value = '';
  setupStep(1); };
function renderProtection() {
  const st = S.status || {}, k = st.protection, f = st.fine, p = f && f.proof;
  const show = (id, on) => $(id).classList.toggle('hidden', !on);
  $('key-hero').textContent = !k ? '-' : !k.key ? 'Not set up' : k.unlocked ? 'Unlocked' : 'Locked';
  $('key-sub').textContent = !k ? 'Only with the live detector.' : !k.key ?
    'Two options, off by default. What they record is sealed: this computer writes it and only my passphrase opens it.' :
    k.unlocked ? 'The detector may read what is sealed, until I lock it or it restarts.' :
    'Recording goes on, but nothing sealed can be read: the fine mode does not learn and the journal stays closed. ' +
    'Give the passphrase once after each start of the detector.';
  for (const n of [1, 2, 3]) show('setup-' + n, k && !k.key && step === n);
  show('key-form', k && k.key && !k.unlocked); show('key-lock', k && k.unlocked);
  const audit = k && k.audit;
  $('prot-audit').textContent = audit === 'elsewhere' ? 'On, sealed to an auditor who opens it on their own computer.' :
    audit ? 'On. To read it or take an extract: Timeline tab.' :
    'Off. A sealed record of doubts and alarms; changing or removing an entry shows.';
  show('audit-on', k && k.key && !audit); show('audit-off', audit);
  show('fine-on', k && k.key && !f); show('fine-off', f);
  $('fine-sub').textContent = !f ? 'Off.' :
    (f.answers === false ? 'The shell extension does not answer: log out and in again to load its new version. ' : '') +
    (f.unlocked ? `On: ${f.clicks} clicks and ${f.apps} applications learned, over ${f.days} day(s).` :
     `On: ${f.days} day(s) recorded, learned from once unlocked.`);
  $('fine-proof').textContent = !f ? '' :
    !p ? 'What it is worth: not measured yet, so it has no say.' : !p.stretches ?
    `What it is worth: not measurable yet, ${p.days} of 5 days and ${p.guests} of 2 guests who agreed to it. Until then it has no say.` :
    `Guests caught: ${p.caught_strict} of ${p.stretches} without it, ${p.caught_fine} with it. False alarms on me: ` +
    `${p.alarms_strict} without, ${p.alarms_fine} with. ` + (p.stands ? 'It counts.' : 'Not enough: it has no say.');
}

// --- one line per day: hours of use, and the moments that looked like someone else
const esc = t => String(t).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const MARKS = {other: ['not me', 'var(--critical)'], unsure: ['alarm, no answer', 'var(--warning)'],
  me: ['alarm, it was me', 'var(--text-muted)'], doubt: ['doubt, lifted', 'var(--series-2)'],
  guest: ['declared guest', 'var(--series-1)']};
const markOf = m => m.kind !== 'alarm' ? m.kind : m.guest ? 'guest' : MARKS[m.answer] ? m.answer : 'unsure';
function dayMap(el, hours, moments, from) {
  const L = 60, R = 8, T = 18, ROW = 20, W = Math.max(el.clientWidth || 800, 320), X = h => L + h / 24 * (W - L - R);
  const start = t => { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); };
  const next = d => { const n = new Date(d); n.setDate(n.getDate() + 1); return n.getTime(); };
  const at = t => { const d = new Date(t); return d.getHours() + d.getMinutes() / 60; };
  hours = hours.filter(h => h.x >= from);
  moments = moments.map(m => ({...m, a: new Date(m.from).getTime(), b: new Date(m.to).getTime()})).filter(m => m.b >= from);
  const all = hours.map(h => h.x).concat(moments.map(m => m.a));
  if (!all.length) { el.innerHTML = '<p class="muted">Nothing over this period.</p>'; return; }
  const days = []; for (let d = start(Math.min(...all)); d <= Date.now(); d = next(d)) days.push(d);
  days.reverse();
  const y = new Map(days.map((d, i) => [d, T + i * ROW])), H = T + days.length * ROW + 4;
  let g = '';
  for (let h = 0; h <= 24; h += 3) g += `<line x1="${X(h)}" x2="${X(h)}" y1="${T}" y2="${H - 4}" stroke="var(--grid)"/>` +
    `<text x="${X(h)}" y="12" text-anchor="${h === 24 ? 'end' : 'middle'}">${h} h</text>`;
  for (const d of days) g += `<text x="${L - 8}" y="${y.get(d) + 14}" text-anchor="end">${esc(fmtDay(d))}</text>`;
  for (const h of hours) { const top = y.get(start(h.x)); if (top == null) continue;
    const tip = `${fmtWhen(h.x)}\\nconfidence it is me: ${pct(h.conf)}` + (h.alarms ? `\\nalarms: ${h.alarms}` : '');
    g += `<rect x="${X(new Date(h.x).getHours())}" y="${top + 3}" width="${(W - L - R) / 24 - 1}" height="${ROW - 6}" rx="2" ` +
      `fill="var(--series-3)" fill-opacity="${(0.15 + 0.6 * Math.max(0, h.conf ?? 0)).toFixed(2)}" data-tip="${esc(tip)}"/>`; }
  const seen = new Set();
  for (const m of moments) { const k = markOf(m), [name, color] = MARKS[k]; seen.add(k);
    const tip = `${name}\\n${fmtWhen(m.a)}` + (m.b > m.a ? ` to ${fmtWhen(m.b)}` : '') + (m.why && m.why.length ? '\\n' + m.why.join(', ') : '');
    for (let d = start(m.a); d <= m.b; d = next(d)) { const top = y.get(d); if (top == null) continue;
      const x0 = X(m.a > d ? at(m.a) : 0), x1 = X(m.b < next(d) ? at(m.b) : 24), w = Math.max(5, x1 - x0);
      g += `<rect x="${Math.min(x0, W - R - w)}" y="${top + 1}" width="${w}" height="${ROW - 2}" rx="2" fill="${color}" ` +
        `stroke="var(--surface-1)" data-tip="${esc(tip)}"/>`; } }
  el.innerHTML = `<svg width="100%" viewBox="0 0 ${W} ${H}" role="img" aria-label="one line per day">${g}</svg><div class="legend">` +
    `<span><i class="box" style="background:var(--series-3)"></i>in use</span>` + [...seen].map(k =>
    `<span><i class="box" style="background:${MARKS[k][1]}"></i>${MARKS[k][0]}</span>`).join('') + '</div>';
}
let audit = null;
const KIND_TEXT = /*AUDIT_MESSAGES*/{};
const weighedText = w => Object.entries(w || {}).map(([k, v]) => `${k} ${v} dB`);
function closeAudit() { audit = null; $('audit-view').classList.add('hidden'); }
async function openAudit() {
  $('audit-error').textContent = 'Opening...';
  try { audit = await post('audit_open'); $('audit-error').textContent = ''; }
  catch (e) { $('audit-error').textContent = e.message; return; }
  const rows = $('audit-rows'); rows.innerHTML = '';
  for (const e of [...audit.entries].reverse()) { if (e.k === 'hour') continue;
    const tr = document.createElement('tr');
    tr.append(td(new Date(e.t).toLocaleString([], {dateStyle: 'short', timeStyle: 'short'})),
      td((KIND_TEXT[e.k] || e.k) + (e.answer ? ': ' + (ANSWER[e.answer] || e.answer) : '') + (e.reason ? ': ' + e.reason : '') +
        (e.guest ? ' (guest)' : ''), 'reasons'),
      td(e.confidence == null ? '' : e.confidence + ' %'), td(weighedText(e.weighed).join(', '), 'muted reasons'));
    rows.append(tr); }
  render();
}
$('audit-form').onsubmit = async e => { e.preventDefault(); $('audit-done').textContent = '';
  try { const r = await post('audit_extract', {reason: $('audit-reason').value, since: $('audit-since').value, until: $('audit-until').value});
    const a = document.createElement('a'); a.download = r.name; a.href = 'data:application/zip;base64,' + r.zip; a.click();
    $('audit-done').textContent = `${r.entries} entries, journal ${r.intact ? 'intact' : 'NOT intact'}`;
  } catch (err) { $('audit-done').textContent = err.message; } };
function renderMoments(hours, from) {
  const k = (S.status || {}).protection || {}, q = (S.status || {}).doubts || {};
  dayMap($('tl-map'), hours, q.moments || [], from);
  if (audit && !k.unlocked) closeAudit();
  const mine = k.audit === 'mine';
  $('audit-line').textContent = !k.audit ? 'Off. To keep a sealed record of doubts and alarms: Protection tab.' :
    !mine ? 'On, sealed to an auditor who opens it on their own computer.' :
    k.unlocked ? 'The sealed record: more complete than the map above, and it shows if someone changed it.' :
    'On and locked. Unlock it in the Protection tab to read it.';
  $('audit-open').classList.toggle('hidden', !(mine && k.unlocked));
  $('audit-open').textContent = audit ? 'Read it again' : 'Open the journal';
  $('audit-view').classList.toggle('hidden', !audit);
  if (!audit) return;
  $('audit-state').textContent = audit.problems.length ? 'NOT intact: ' + audit.problems.join('; ') :
    `Intact. ${audit.entries.length} entries.`;
  $('audit-state').className = audit.problems.length ? 'out-alert' : '';
  dayMap($('audit-map'), audit.entries.filter(e => e.k === 'hour').map(e => ({x: new Date(e.hour).getTime(), conf: e.confidence / 100})),
    audit.moments.map(m => ({...m, why: weighedText(m.weighed)})), from);
}
const ANSWER = {me: 'me', other: 'not me', none: 'no answer'};
function renderQuestions() {
  const q = (S.status || {}).doubts, rows = $('q-rows'); rows.innerHTML = '';
  if (!q) return;
  $('q-rate').textContent = q.rate.per_8h == null ? '-' : q.rate.per_8h;
  $('q-rate-sub').textContent = `false alarms per 8 hours of use, over ${q.rate.hours} hours with activity. ` +
    'Unanswered alarms count as false. The goal is less than 1, and nothing may lock the screen before that.';
  $('q-counts').textContent = `${q.asked} asked: ${q.answers.me} me, ${q.answers.other} not me, ${q.answers.none} unanswered`;
  $('q-misled').textContent = q.misleading.length ? 'Most often wrong about me: ' + q.misleading.join(', ') : '';
  for (const d of q.last) { const tr = document.createElement('tr'), c = document.createElement('td');
    for (const a of ['me', 'other']) if (d.answer !== a) { const b = document.createElement('button');
      b.className = 'link'; b.textContent = ANSWER[a];
      b.onclick = () => act('doubt_answer', {id: d.id, answer: a}); c.append(b, ' '); }
    tr.append(td(d.at.replace('T', ' ')), td(d.why.join(', '), 'muted reasons'), td(ANSWER[d.answer] || 'waiting'), c);
    rows.append(tr); }
  if (!q.last.length) rows.innerHTML = '<tr><td class="muted" colspan="4">none yet</td></tr>';
}
let pending = false;
function render() { if (pending) return; pending = true; requestAnimationFrame(() => { pending = false;
  renderStatus();
  if (!$('tab-now').classList.contains('hidden')) renderNow();
  if (!$('tab-timeline').classList.contains('hidden')) renderTimeline();
  if (!$('tab-questions').classList.contains('hidden')) renderQuestions();
  if (!$('tab-learning').classList.contains('hidden')) renderLearning();
  if (!$('tab-protection').classList.contains('hidden')) renderProtection();
  if (!$('tab-guests').classList.contains('hidden')) renderGuests(); }); }
Object.assign(S, /*INITIAL*/{}); S.status = S.status || {}; S.guests = S.guests || [];
S.segments = S.segments || []; S.history = S.history || []; render();
const es = new EventSource('/events');
es.addEventListener('hello', e => { Object.assign(S, JSON.parse(e.data)); S.status = S.status || {};
  S.guests = S.guests || []; render(); });
es.addEventListener('segment', e => { S.segments.push(JSON.parse(e.data));
  if (S.segments.length > 600) S.segments.shift(); render(); });
es.addEventListener('status', e => { S.status = JSON.parse(e.data); render(); });
es.addEventListener('learning', e => { S.learning = JSON.parse(e.data); render(); });
es.addEventListener('guests', e => { S.guests = JSON.parse(e.data).guests; render(); });
es.addEventListener('history', e => { S.history = JSON.parse(e.data).lines; render(); });
es.addEventListener('history_line', e => { const l = JSON.parse(e.data); S.history.push(l);
  if (l.k === 'hour') S.live_hour = null; render(); });
es.addEventListener('live_hour', e => { const l = JSON.parse(e.data); S.live_hour = l.w ? l : null; render(); });
window.addEventListener('resize', render);
// A link ending in #learning opens that tab (the fragment survives the login redirect).
if (TABS.includes(location.hash.slice(1))) showTab(location.hash.slice(1));
</script></body></html>"""
