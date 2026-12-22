from functools import wraps
import os
import threading
import time
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request
from instagrapi import Client

load_dotenv()

app = Flask(__name__)

PORT = int(os.environ.get("SERVER_PORT") or os.environ.get("PORT") or 3000)
PANEL_PASS = os.environ.get("PANEL_PASS", "")
DEFAULT_DELAY_MS = max(500, int(os.environ.get("DEFAULT_DELAY_MS", "3000")))

lock = threading.Lock()
stop_event = threading.Event()
stop_event.set()

state = {
    "client": None,
    "session_id": "",
    "user": "",
    "groups": [],
    "running": False,
    "delay_ms": DEFAULT_DELAY_MS,
    "thread_ids": [],
    "message": "",
    "sent_count": 0,
    "logs": [],
}


def add_log(msg: str) -> None:
    stamp = time.strftime("%H:%M:%S")
    line = f"[{stamp}] {msg}"
    with lock:
        state["logs"].insert(0, line)
        state["logs"] = state["logs"][:150]
    print(line, flush=True)


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not PANEL_PASS:
            return fn(*args, **kwargs)
        auth = request.authorization
        if not auth or auth.password != PANEL_PASS:
            return Response(
                "Unauthorized",
                401,
                {"WWW-Authenticate": 'Basic realm="IG Bot Panel"'},
            )
        return fn(*args, **kwargs)

    return wrapper


def build_ig_client(session_id: str):
    cl = Client()
    cl.delay_range = [0, 0]
    cl.login_by_sessionid(session_id)
    info = cl.account_info()
    username = getattr(info, "username", "") or str(cl.user_id)
    return cl, username


def sender_worker() -> None:
    while True:
        stop_event.wait(timeout=0.25)
        with lock:
            running = state["running"]
            cl = state["client"]
            targets = list(state["thread_ids"])
            msg = state["message"].strip()
            delay_s = max(0.5, state["delay_ms"] / 1000.0)

        if not running or cl is None:
            continue

        if not targets or not msg:
            add_log("Oprit: selecteaza cel putin un grup si scrie un mesaj.")
            with lock:
                state["running"] = False
            stop_event.set()
            continue

        for tid in targets:
            with lock:
                if not state["running"]:
                    break
            try:
                cl.direct_send(msg, thread_ids=[tid])
                with lock:
                    state["sent_count"] += 1
                    cnt = state["sent_count"]
                add_log(f"Trimis #{cnt} -> thread {tid}")
            except Exception as exc:
                add_log(f"ERR thread {tid}: {exc}")

        deadline = time.monotonic() + delay_s
        while time.monotonic() < deadline:
            with lock:
                if not state["running"]:
                    break
            time.sleep(0.1)


threading.Thread(target=sender_worker, daemon=True).start()


HTML_PAGE = """<!doctype html>
<html lang="ro">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>IG Pulse Studio</title>
  <style>
    :root {
      --bg: #07090f;
      --panel: rgba(16, 20, 34, 0.78);
      --border: rgba(148, 163, 184, 0.18);
      --text: #eef2ff;
      --muted: #94a3b8;
      --accent: #6366f1;
      --accent2: #22d3ee;
      --danger: #ef4444;
      --ok: #10b981;
    }
    * { box-sizing: border-box; }
    html, body { margin: 0; min-height: 100%; background: var(--bg); color: var(--text); font-family: Inter, system-ui, -apple-system, sans-serif; }
    #particles { position: fixed; inset: 0; width: 100%; height: 100%; z-index: 0; pointer-events: none; }
    .glow {
      position: fixed; width: 420px; height: 420px; border-radius: 50%; filter: blur(110px);
      opacity: 0.22; pointer-events: none; z-index: 0;
    }
    .glow.a { top: -120px; left: -100px; background: var(--accent); }
    .glow.b { bottom: -140px; right: -100px; background: var(--accent2); }
    .wrap { position: relative; z-index: 1; max-width: 960px; margin: 0 auto; padding: 28px 18px 56px; }
    .hero {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 14px;
      margin-bottom: 20px;
    }
    .brand h1 { margin: 0; font-size: 26px; letter-spacing: -0.02em; }
    .brand p { margin: 4px 0 0; color: var(--muted); font-size: 14px; }
    .pill {
      display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px; border-radius: 999px;
      background: rgba(15, 23, 42, 0.8); border: 1px solid var(--border); font-size: 13px; font-weight: 600;
    }
    .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--muted); }
    .pill.live .dot { background: var(--ok); box-shadow: 0 0 12px var(--ok); }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    @media (max-width: 780px) { .grid { grid-template-columns: 1fr; } }
    .card {
      background: var(--panel); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
      border: 1px solid var(--border); border-radius: 18px; padding: 18px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.35);
    }
    .card.full { grid-column: 1 / -1; }
    h2 { margin: 0 0 12px; font-size: 16px; display: flex; justify-content: space-between; align-items: center; }
    label { display: block; color: var(--muted); font-size: 12px; margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.05em; }
    input, textarea {
      width: 100%; border-radius: 12px; border: 1px solid var(--border);
      background: rgba(7, 10, 18, 0.75); color: var(--text); padding: 11px 13px; font: inherit; margin-bottom: 12px;
      outline: none; transition: border-color 0.2s, box-shadow 0.2s;
    }
    input:focus, textarea:focus { border-color: var(--accent2); box-shadow: 0 0 0 3px rgba(34, 211, 238, 0.14); }
    .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    button {
      border: 0; border-radius: 12px; padding: 11px 16px; font: inherit; font-weight: 600; cursor: pointer;
      color: #fff; background: linear-gradient(135deg, var(--accent), #4f46e5);
      transition: transform 0.12s, filter 0.15s;
    }
    button:hover { filter: brightness(1.08); }
    button:active { transform: scale(0.98); }
    button.ghost { background: rgba(148, 163, 184, 0.14); border: 1px solid var(--border); color: var(--text); }
    button.danger { background: linear-gradient(135deg, #ef4444, #b91c1c); }
    button.sm { padding: 6px 11px; font-size: 12px; border-radius: 9px; }
    .groups {
      max-height: 290px; overflow: auto; border-radius: 12px; border: 1px solid var(--border);
      background: rgba(6, 9, 16, 0.65); padding: 6px;
    }
    .grp {
      display: flex; align-items: center; gap: 10px; padding: 9px 10px; border-radius: 10px;
      cursor: pointer; transition: background 0.15s;
    }
    .grp:hover { background: rgba(99, 102, 241, 0.12); }
    .grp input { width: auto; margin: 0; accent-color: var(--accent2); }
    .grp small { color: var(--muted); margin-left: auto; }
    .stats { display: flex; gap: 18px; flex-wrap: wrap; color: var(--muted); font-size: 13px; margin-left: auto; }
    .stats strong { color: var(--text); }
    pre {
      margin: 0; padding: 14px; border-radius: 12px; border: 1px solid var(--border);
      background: rgba(5, 7, 13, 0.85); color: #cbd5e1; font-size: 12px; line-height: 1.5;
      max-height: 250px; overflow: auto;
    }
  </style>
</head>
<body>
  <div class="glow a"></div>
  <div class="glow b"></div>
  <canvas id="particles"></canvas>

  <div class="wrap">
    <div class="hero">
      <div class="brand">
        <h1>IG Pulse Studio</h1>
        <p>Session login, grupuri live și broadcast controlat</p>
      </div>
      <div id="statusPill" class="pill"><span class="dot"></span><span id="statusText">STOPPED</span></div>
    </div>

    <div class="grid">
      <div class="card">
        <h2>1. Sesiune Instagram</h2>
        <label for="sessionId">Cookie sessionid</label>
        <input id="sessionId" type="password" placeholder="Lipește sessionid..." />
        <div class="row">
          <button onclick="saveSession()">Conectează</button>
          <button class="ghost" onclick="loadGroups()">Load Groups</button>
        </div>
        <p id="userBadge" style="margin:12px 0 0; color:var(--accent2); font-size:13px;"></p>
      </div>

      <div class="card">
        <h2>2. Mesaj &amp; Loop</h2>
        <label for="message">Mesaj</label>
        <textarea id="message" rows="2" placeholder="Scrie mesajul..."></textarea>
        <label for="delayMs">Delay între runde (ms, min 500)</label>
        <input id="delayMs" type="number" value="3000" min="500" step="250" />
        <div class="row">
          <button onclick="startSending()">Start</button>
          <button class="danger" onclick="stopSending()">Stop</button>
          <div class="stats">
            <span>Trimise: <strong id="sentCount">0</strong></span>
            <span>Selectate: <strong id="selectedCount">0</strong></span>
          </div>
        </div>
      </div>

      <div class="card full">
        <h2>
          <span>3. Grupuri</span>
          <span class="row" style="gap:6px;">
            <button class="ghost sm" onclick="toggleAll(true)">Select All</button>
            <button class="ghost sm" onclick="toggleAll(false)">Clear</button>
          </span>
        </h2>
        <input id="searchGroup" type="text" placeholder="Filtrează după numele grupului..." oninput="filterGroups()" />
        <div class="groups" id="groupsBox">Apasă <strong>Load Groups</strong> după conectare.</div>
      </div>

      <div class="card full">
        <h2>Logs</h2>
        <pre id="logs"></pre>
      </div>
    </div>
  </div>

  <script>
    let allGroups = [];

    async function api(url, body) {
      const res = await fetch(url, {
        method: body ? "POST" : "GET",
        headers: body ? { "Content-Type": "application/json" } : {},
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || res.statusText);
      return data;
    }

    function escapeHtml(s) {
      return String(s).replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
    }

    function updateSelectedCount() {
      document.getElementById("selectedCount").textContent = selectedIds().length;
    }

    function renderGroups(list) {
      const box = document.getElementById("groupsBox");
      if (!list.length) {
        box.innerHTML = '<div style="padding:10px;color:var(--muted);">Niciun grup găsit.</div>';
        updateSelectedCount();
        return;
      }
      box.innerHTML = list.map(g =>
        '<label class="grp"><input type="checkbox" class="grpCheck" value="' + escapeHtml(g.id) + '" onchange="updateSelectedCount()" />' +
        '<span>' + escapeHtml(g.title) + '</span><small>' + g.usersCount + ' membri</small></label>'
      ).join("");
      updateSelectedCount();
    }

    function filterGroups() {
      const q = document.getElementById("searchGroup").value.trim().toLowerCase();
      if (!q) return renderGroups(allGroups);
      renderGroups(allGroups.filter(g => g.title.toLowerCase().includes(q)));
    }

    function toggleAll(checked) {
      document.querySelectorAll(".grpCheck").forEach(el => { el.checked = checked; });
      updateSelectedCount();
    }

    function selectedIds() {
      return [...document.querySelectorAll(".grpCheck:checked")].map(el => el.value);
    }

    async function saveSession() {
      try {
        const d = await api("/api/session", {
          sessionId: document.getElementById("sessionId").value.trim(),
        });
        document.getElementById("userBadge").textContent = "Conectat ca @" + (d.user || "OK");
      } catch (e) { alert(e.message); }
    }

    async function loadGroups() {
      try {
        const d = await api("/api/groups", {});
        allGroups = d.groups || [];
        renderGroups(allGroups);
      } catch (e) { alert(e.message); }
    }

    async function startSending() {
      try {
        await api("/api/start", {
          threadIds: selectedIds(),
          message: document.getElementById("message").value,
          delayMs: Number(document.getElementById("delayMs").value || 3000),
        });
      } catch (e) { alert(e.message); }
    }

    async function stopSending() {
      try { await api("/api/stop", {}); } catch (e) { alert(e.message); }
    }

    async function refreshStatus() {
      try {
        const d = await api("/api/status");
        const pill = document.getElementById("statusPill");
        pill.classList.toggle("live", !!d.running);
        document.getElementById("statusText").textContent = d.running ? "RUNNING" : "STOPPED";
        document.getElementById("sentCount").textContent = d.sentCount;
        document.getElementById("logs").textContent = (d.logs || []).join("\\n");
      } catch (_) {}
    }

    setInterval(refreshStatus, 1500);
    refreshStatus();

    const canvas = document.getElementById("particles");
    const ctx = canvas.getContext("2d");
    let pts = [];
    function resize() {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
      if (!pts.length) {
        pts = Array.from({ length: 55 }, () => ({
          x: Math.random() * canvas.width,
          y: Math.random() * canvas.height,
          vx: (Math.random() - 0.5) * 0.45,
          vy: (Math.random() - 0.5) * 0.45,
          r: Math.random() * 2 + 0.8,
        }));
      }
    }
    window.addEventListener("resize", resize);
    resize();

    function drawParticles() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (let i = 0; i < pts.length; i++) {
        const p = pts[i];
        p.x += p.vx; p.y += p.vy;
        if (p.x < 0 || p.x > canvas.width) p.vx *= -1;
        if (p.y < 0 || p.y > canvas.height) p.vy *= -1;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(165, 180, 252, 0.55)";
        ctx.fill();
        for (let j = i + 1; j < pts.length; j++) {
          const q = pts[j];
          const dx = p.x - q.x, dy = p.y - q.y;
          const dist = Math.hypot(dx, dy);
          if (dist < 115) {
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(q.x, q.y);
            ctx.strokeStyle = "rgba(99, 102, 241, " + (0.14 * (1 - dist / 115)) + ")";
            ctx.stroke();
          }
        }
      }
      requestAnimationFrame(drawParticles);
    }
    drawParticles();
  </script>
</body>
</html>
"""


@app.get("/")
@require_auth
def index():
    return Response(HTML_PAGE, mimetype="text/html; charset=utf-8")


@app.post("/api/session")
@require_auth
def api_session():
    payload = request.get_json(silent=True) or {}
    session_id = (payload.get("sessionId") or "").strip()
    if not session_id:
        return jsonify({"error": "Lipseste sessionId"}), 400
    try:
        cl, username = build_ig_client(session_id)
        with lock:
            state["client"] = cl
            state["session_id"] = session_id
            state["user"] = username
        add_log(f"Sesiune conectata: {username}")
        return jsonify({"ok": True, "user": username})
    except Exception as exc:
        add_log(f"Login ERR: {exc}")
        return jsonify({"error": str(exc)}), 400


@app.post("/api/groups")
@require_auth
def api_groups():
    with lock:
        cl = state["client"]
    if cl is None:
        return jsonify({"error": "Seteaza sessionId intai"}), 400
    try:
        threads = cl.direct_threads(amount=30)
        groups = []
        for th in threads:
            users = getattr(th, "users", None) or []
            title = (
                getattr(th, "thread_title", None)
                or ", ".join(getattr(u, "username", "") for u in users if getattr(u, "username", ""))
                or str(th.id)
            )
            groups.append({
                "id": str(th.id),
                "title": title,
                "usersCount": len(users) + 1,
            })
        with lock:
            state["groups"] = groups
        add_log(f"Incarcate {len(groups)} conversatii/grupuri.")
        return jsonify({"ok": True, "groups": groups})
    except Exception as exc:
        add_log(f"Load groups ERR: {exc}")
        return jsonify({"error": str(exc)}), 400


@app.post("/api/start")
@require_auth
def api_start():
    payload = request.get_json(silent=True) or {}
    thread_ids = [str(x) for x in (payload.get("threadIds") or [])]
    message = str(payload.get("message") or "")
    delay_ms = max(500, int(payload.get("delayMs") or DEFAULT_DELAY_MS))

    with lock:
        cl = state["client"]
    if cl is None:
        return jsonify({"error": "Lipseste sessionId"}), 400
    if not thread_ids:
        return jsonify({"error": "Selecteaza cel putin un grup"}), 400
    if not message.strip():
        return jsonify({"error": "Scrie un mesaj"}), 400

    with lock:
        state["thread_ids"] = thread_ids
        state["message"] = message
        state["delay_ms"] = delay_ms
        state["running"] = True
    stop_event.set()
    add_log(f"Pornit pe {len(thread_ids)} grupuri ({delay_ms}ms).")
    return jsonify({"ok": True})


@app.post("/api/stop")
@require_auth
def api_stop():
    with lock:
        state["running"] = False
    add_log("Oprit manual.")
    return jsonify({"ok": True})


@app.get("/api/status")
@require_auth
def api_status():
    with lock:
        return jsonify({
            "running": state["running"],
            "sentCount": state["sent_count"],
            "logs": list(state["logs"]),
        })


if __name__ == "__main__":
    add_log(f"Server Python pornit pe 0.0.0.0:{PORT}")
    app.run(host="0.0.0.0", port=PORT, threaded=True)
