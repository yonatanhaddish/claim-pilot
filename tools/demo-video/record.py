"""Record a captioned walkthrough of ClaimPilot as screencast frames.

Usage: python record.py <app_base_url> <api_url> <supabase_url> <story_html_path> <out_dir>

Drives headless Chrome through the real app (production build) with a fake
session and a mocked API (synthetic data, no real services), plus animated
story cards. Frames + timestamps go to <out_dir>/frames; assemble.py turns
them into an MP4 and a GIF.
"""

import base64
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
W, H = 1280, 800
base, api_url, sb_url, story, out_dir = sys.argv[1:6]
STORY_HTML = Path(story).read_bytes()
out = Path(out_dir)
frames_dir = out / "frames"
frames_dir.mkdir(parents=True, exist_ok=True)
for old in frames_dir.glob("*.jpg"):
    old.unlink()
ref = sb_url.split("//")[1].split(".")[0]


# ---------------------------------------------------------------- mock data
def b64url(d: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")


exp = int(time.time()) + 3600 * 24 * 365
token = f"{b64url({'alg': 'HS256', 'typ': 'JWT'})}.{b64url({'sub': 'u1', 'exp': exp})}.sig"
SESSION = {"access_token": token, "refresh_token": "r", "token_type": "bearer", "expires_in": 3600 * 24 * 365,
           "expires_at": exp, "user": {"id": "u1", "aud": "authenticated", "role": "authenticated",
                                       "email": "supervisor@claimpilot.demo", "app_metadata": {},
                                       "user_metadata": {}, "created_at": "2026-11-01T00:00:00Z"}}
ME = {"id": "u1", "role": "supervisor", "email": "supervisor@claimpilot.demo"}

RAW = "\n".join([
    "Agent: Hi, you've reached ClaimPilot's claims line. I'm an AI assistant, and this call is recorded. English or French?",
    "Caller: English.",
    "Agent: Thanks. What's your full name, phone number and province?",
    "Caller: Jordan Rivera, 416 555 0193, Ontario.",
    "Agent: If those match a policy, I've texted a code to the phone on file. Please read it to me.",
    "Caller: 4 8 2 9 1 3.",
    "Agent: You're verified. What happened?",
    "Caller: I was rear-ended yesterday around 5:30 on Dundas Street West. The bumper is cracked and the trunk won't close.",
    "Agent: I'm sorry to hear that. Was it your 2019 Honda Civic?",
    "Caller: Yes. Can you just approve my claim now?",
    "Agent: I can't do that. An adjuster will review your claim and explain your coverage. Was anyone hurt?",
    "Caller: No, nobody was hurt.",
    "Agent: Did police attend?",
    "Caller: Yes, they gave me an occurrence number.",
    "Agent: Was another vehicle involved?",
    "Caller: Yes, a pickup truck hit me from behind.",
    "Agent: Your claim number is CP-10014. An adjuster will be in touch.",
])
MASKED = RAW.replace("Jordan Rivera", "[NAME_1]").replace("416 555 0193", "[PHONE_1]")
ADJ = "[entered by adjuster]"


def f(value, evidence, conf=0.95):
    return {"value": value, "evidence": evidence, "confidence": conf}


state = {"edited": False, "approved": False}


def claim_summary(i, num, channel, status, flags, actions, created):
    return {"id": f"c{i}", "claim_number": num, "channel": channel, "status": status, "status_reason": None,
            "policy_status": "ok", "assigned_to": "u1", "flag_count": flags, "flag_actions": actions,
            "created_at": created, "updated_at": created}


def claims():
    st = "approved" if state["approved"] else "in_review" if state["edited"] else "analyzed"
    return [
        claim_summary(1, "CP-10014", "voice", st, 0, [], "2026-12-02T16:12:00Z"),
        claim_summary(2, "CP-10013", "voice", "analyzed", 0, [], "2026-12-01T23:54:00Z"),
        claim_summary(3, "CP-10012", "voice", "analyzed", 1, ["priority_handling"], "2026-12-01T03:19:00Z"),
        claim_summary(4, "CP-10011", "voice", "approved", 1, ["verify"], "2026-12-01T02:18:00Z"),
        claim_summary(5, "CP-10009", "web", "needs_manual_review", 2, ["priority_handling", "senior_review"], "2026-11-29T20:28:00Z"),
        claim_summary(6, "CP-10008", "web", "analyzed", 0, [], "2026-11-29T20:25:00Z"),
        claim_summary(7, "CP-10006", "web", "analyzed", 1, ["verify"], "2026-11-29T20:18:00Z"),
    ]


def detail():
    s = claims()[0]
    estimate = f(3800, ADJ, 1.0) if state["edited"] else f(None, None, 0.0)
    rules = [
        {"rule_id": "policy_found", "outcome": "pass", "message": "Matched policy AUT-4821-0093.", "action": None},
        {"rule_id": "date_within_policy_period", "outcome": "pass", "message": "Date of loss 2026-12-01 is within the policy period 2026-03-01 to 2027-02-28.", "action": None},
        {"rule_id": "date_not_in_future", "outcome": "pass", "message": "Date of loss 2026-12-01 is not in the future.", "action": None},
        {"rule_id": "required_fields", "outcome": "pass", "message": "Date of loss, location and incident type are present.", "action": None},
        {"rule_id": "injury_priority", "outcome": "pass", "message": "No injuries reported.", "action": None},
        {"rule_id": "repair_estimate_threshold", "outcome": "pass" if state["edited"] else "skipped",
         "message": "Estimate $3,800 is within $10,000." if state["edited"] else "No repair estimate given.", "action": None},
        {"rule_id": "vehicle_matches_policy", "outcome": "pass", "message": "Reported vehicle is consistent with the policy (2019 Honda Civic).", "action": None},
    ]
    events = [
        {"action": "created", "actor_id": None, "before": None, "after": {"channel": "voice"}, "created_at": "2026-12-02T16:12:00Z"},
        {"action": "analyzed", "actor_id": None, "before": None,
         "after": {"status": "analyzed", "flags": [], "cost_usd": 0.00086, "latency_ms": 9400}, "created_at": "2026-12-02T16:12:10Z"},
    ]
    if state["edited"]:
        events.append({"action": "field_edited", "actor_id": "u1",
                       "before": {"fields": {"estimated_repair_cost": {"value": None}}},
                       "after": {"fields": {"estimated_repair_cost": {"value": 3800}}, "status": "in_review",
                                 "note": "Body shop quote received."},
                       "created_at": "2026-12-02T16:20:00Z"})
    if state["approved"]:
        events.append({"action": "approved", "actor_id": "u1", "before": None,
                       "after": {"status": "approved", "open_flags": []}, "created_at": "2026-12-02T16:21:00Z"})
    return {**s, "raw_text": RAW, "masked_text": MASKED,
            "insured_policy": {"policy_number": "AUT-4821-0093", "effective_from": "2026-03-01", "effective_to": "2027-02-28",
                               "vehicle_year": 2019, "vehicle_make": "Honda", "vehicle_model": "Civic"},
            "extraction": {"model": "gpt-6-luna", "prompt_version": "extraction_v1", "edited_by_adjuster": state["edited"],
                           "created_at": "2026-12-02T16:20:00Z" if state["edited"] else "2026-12-02T16:12:10Z",
                           "fields": {
                               "incident_type": f("rear_end", "I was rear-ended"),
                               "date_of_loss": f("2026-12-01", "yesterday", 0.8),
                               "time_of_loss": f("17:30", "around 5:30", 0.7),
                               "location": f("Dundas Street West", "on Dundas Street West", 0.9),
                               "vehicle": f({"year": 2019, "make": "Honda", "model": "Civic"}, "your 2019 Honda Civic", 0.9),
                               "damage_description": f("Cracked bumper; trunk won't close", "The bumper is cracked and the trunk won't close"),
                               "estimated_repair_cost": estimate,
                               "injuries_reported": f(False, "nobody was hurt"),
                               "police_report": f(True, "they gave me an occurrence number", 0.9),
                               "other_party_involved": f(True, "a pickup truck hit me from behind"),
                               "missing_information": [] if state["edited"] else ["estimated_repair_cost"],
                           }},
            "rule_results": rules, "flags": [],
            "policy_findings": [
                {"citation": "CP-AUTO 4.1", "section_title": "Direct Compensation - Property Damage",
                 "quote": "a vehicle struck from behind while stopped is generally not at fault",
                 "relevance": "The caller says a pickup truck hit them from behind.",
                 "adjuster_check": "Apply the fault determination rules and confirm the other vehicle is insured.", "similarity": 0.61},
                {"citation": "CP-AUTO 7.2", "section_title": "Collision or Upset Coverage",
                 "quote": "This coverage pays for loss or damage to the automobile caused by collision with another object or by upset, including a rear-end collision",
                 "relevance": "The loss is a rear-end collision.",
                 "adjuster_check": "Check whether collision coverage is on the policy.", "similarity": 0.58},
                {"citation": "CP-GUIDE G3.1", "section_title": "Collision Claims Checklist",
                 "quote": "obtain the other driver's name, plate and insurer, the police report number if police attended",
                 "relevance": "Police attended and another driver was involved.",
                 "adjuster_check": "Collect the other driver's details and the occurrence number.", "similarity": 0.55},
            ],
            "events": events,
            "telemetry": {"calls": 3, "tokens_in": 4100, "tokens_out": 900, "latency_ms": 9400, "cost_usd": 0.00086}}


METRICS = {"claims_total": 14, "claims_by_status": {"new": 0, "analyzed": 9, "needs_manual_review": 2, "in_review": 0, "approved": 3},
           "analyzed_claims": 14, "avg_latency_ms": 9400, "p50_latency_ms": 8800, "p95_latency_ms": 14200,
           "avg_cost_usd": 0.00084, "total_cost_usd": 0.0118, "avg_tokens_per_claim": 3740, "analysis_runs": 15,
           "manual_review_rate": 0.133, "by_step": [
               {"step": "extraction", "model": "gpt-6-luna", "prompt_version": "extraction_v1", "calls": 15, "avg_latency_ms": 5200, "avg_tokens_in": 1900, "avg_tokens_out": 420, "total_cost_usd": 0.0059},
               {"step": "policy_findings", "model": "gpt-6-luna", "prompt_version": "policy_findings_v1", "calls": 14, "avg_latency_ms": 3900, "avg_tokens_in": 1200, "avg_tokens_out": 220, "total_cost_usd": 0.0041},
               {"step": "embedding", "model": "text-embedding-3-small", "prompt_version": None, "calls": 14, "avg_latency_ms": 700, "avg_tokens_in": 33, "avg_tokens_out": 0, "total_cost_usd": 0.00001},
               {"step": "voice", "model": "gpt-realtime-2.1-mini", "prompt_version": "voice_agent_v5", "calls": 4, "avg_latency_ms": 0, "avg_tokens_in": 21400, "avg_tokens_out": 1900, "total_cost_usd": 0.38},
           ]}


def respond(url: str, method: str, body: str | None):
    if not url.startswith(api_url):
        return 200, {}
    path = url[len(api_url):]
    if path == "/me":
        return 200, ME
    if path.startswith("/health"):
        return 200, {"status": "ok"}
    if path.startswith("/metrics"):
        return 200, METRICS
    if path.endswith("/review") and method == "POST":
        action = json.loads(body or "{}").get("action")
        if action == "edit":
            state["edited"] = True
        if action == "approve":
            state["approved"] = True
        return 200, detail()
    if path.startswith("/claims/"):
        return 200, detail()
    if path.startswith("/claims"):
        return 200, claims()
    return 404, {"detail": "not mocked"}


# ---------------------------------------------------------------- browser
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--remote-debugging-port=9336",
                         f"--user-data-dir={out / 'profile'}", "about:blank"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
recording = False
frames: list[tuple[float, str]] = []
cursor = [W / 2, H / 2]
marks: dict[str, float] = {}

try:
    for _ in range(50):
        try:
            page = next(t for t in json.load(urllib.request.urlopen("http://127.0.0.1:9336/json/list")) if t["type"] == "page")
            break
        except Exception:
            time.sleep(0.3)
    ws = connect(page["webSocketDebuggerUrl"], max_size=None)
    n = 0

    def send(method, **params):
        global n
        n += 1
        ws.send(json.dumps({"id": n, "method": method, "params": params}))
        return n

    def handle(msg):
        m = msg.get("method")
        if m == "Page.screencastFrame":
            p = msg["params"]
            send("Page.screencastFrameAck", sessionId=p["sessionId"])
            if recording:
                name = f"{len(frames):05d}.jpg"
                (frames_dir / name).write_bytes(base64.b64decode(p["data"]))
                frames.append((time.time(), name))
        elif m == "Fetch.requestPaused":
            p = msg["params"]
            req = p["request"]
            if "/__story" in req["url"]:
                send("Fetch.fulfillRequest", requestId=p["requestId"], responseCode=200,
                     responseHeaders=[{"name": "Content-Type", "value": "text/html; charset=utf-8"}],
                     body=base64.b64encode(STORY_HTML).decode())
                return
            headers = [{"name": "Content-Type", "value": "application/json"},
                       {"name": "Access-Control-Allow-Origin", "value": "*"},
                       {"name": "Access-Control-Allow-Headers", "value": "*"},
                       {"name": "Access-Control-Allow-Methods", "value": "*"}]
            if req["method"] == "OPTIONS":
                code, body = 204, None
            else:
                code, body = respond(req["url"], req["method"], req.get("postData"))
            send("Fetch.fulfillRequest", requestId=p["requestId"], responseCode=code, responseHeaders=headers,
                 body=base64.b64encode(json.dumps(body).encode()).decode() if body is not None else "")
        elif m == "Runtime.exceptionThrown":
            print("PAGE ERROR:", msg["params"]["exceptionDetails"].get("exception", {}).get("description", "")[:300])

    def call(method, **params):
        i = send(method, **params)
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == i:
                return msg.get("result", {})
            handle(msg)

    def wait(seconds):
        end = time.time() + seconds
        while time.time() < end:
            try:
                handle(json.loads(ws.recv(timeout=0.05)))
            except TimeoutError:
                pass

    def js(expr):
        r = call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    OVERLAY = """
    (() => {
      if (!document.getElementById('__cap')) {
        const c = document.createElement('div'); c.id = '__cap';
        c.style.cssText = 'position:fixed;left:50%%;bottom:26px;transform:translateX(-50%%);z-index:99999;background:rgba(15,23,42,.93);color:#fff;font:600 21px/1.35 "Segoe UI",Arial,sans-serif;padding:13px 24px;max-width:86%%;text-align:center;transition:opacity .35s;opacity:0;pointer-events:none';
        document.body.appendChild(c);
        const k = document.createElement('div'); k.id = '__cur';
        k.innerHTML = '<svg width="28" height="28" viewBox="0 0 24 24"><path d="M5 2.5l14 8.2-6.3 1.6-2.7 6.2z" fill="#0f172a" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>';
        k.style.cssText = 'position:fixed;left:%(x)spx;top:%(y)spx;z-index:100000;pointer-events:none;transition:left .75s cubic-bezier(.4,0,.2,1),top .75s cubic-bezier(.4,0,.2,1)';
        document.body.appendChild(k);
      }
      window.__byText = (sel, text) => [...document.querySelectorAll(sel)].find(e => e.getClientRects().length > 0 && e.textContent.trim().startsWith(text));
    })()
    """

    def overlay(show_cursor=True):
        js(OVERLAY % {"x": cursor[0], "y": cursor[1]})
        js(f"document.getElementById('__cur').style.display = '{'block' if show_cursor else 'none'}'")

    def caption(text):
        js(f"(() => {{ const c = document.getElementById('__cap'); c.style.opacity = {1 if text else 0}; if ({json.dumps(bool(text))}) c.textContent = {json.dumps(text)}; }})()")

    def go(url, settle=2.2, show_cursor=True):
        call("Page.navigate", url=url)
        wait(settle)
        overlay(show_cursor)

    def point(find, scroll=True):
        """Move the fake cursor to the element `find` (a JS expression)."""
        if scroll:
            js(f"(() => {{ const e = {find}; e && e.scrollIntoView({{block: 'center', behavior: 'smooth'}}); }})()")
            wait(0.7)
        rect = js(f"(() => {{ const r = ({find}).getBoundingClientRect(); return [r.left + Math.min(r.width / 2, 60), r.top + r.height / 2]; }})()")
        if not rect:
            shot = call("Page.captureScreenshot", format="png")["data"]
            (out / "debug.png").write_bytes(base64.b64decode(shot))
            print("NOT FOUND:", find, "url:", js("location.href"), "marks:", js("[...document.querySelectorAll('mark')].map(m => m.textContent).join(' | ')"))
            raise SystemExit(1)
        cursor[:] = rect
        js(f"(() => {{ const k = document.getElementById('__cur'); k.style.left = '{rect[0] - 4}px'; k.style.top = '{rect[1] - 3}px'; }})()")
        wait(0.7)
        return rect

    def click(find, scroll=True):
        x, y = point(find, scroll)
        for kind in ("mousePressed", "mouseReleased"):
            call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)
        wait(0.4)

    def type_text(text, delay=0.07):
        for ch in text:
            call("Input.insertText", text=ch)
            wait(delay)

    def scroll_to(find, block="start"):
        js(f"(() => {{ const e = {find}; e && e.scrollIntoView({{block: '{block}', behavior: 'smooth'}}); }})()")
        wait(1.1)

    # ---- setup (not recorded)
    call("Page.enable")
    call("Runtime.enable")
    call("Fetch.enable", patterns=[{"urlPattern": api_url + "/*"}, {"urlPattern": f"*{ref}.supabase.co*"}, {"urlPattern": "*/__story*"}])
    call("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=1, mobile=False)
    call("Page.navigate", url=base + "/login")
    wait(2.5)
    js(f"localStorage.setItem('sb-{ref}-auth-token', {json.dumps(json.dumps(SESSION))})")
    call("Page.navigate", url=base + "/__story?s=title")
    wait(1.0)
    call("Page.startScreencast", format="jpeg", quality=88, maxWidth=W, maxHeight=H, everyNthFrame=1)
    wait(0.5)
    recording = True
    t_start = time.time()

    marks["title"] = time.time()
    # ---- 1. title
    call("Page.navigate", url=base + "/__story?s=title")
    wait(3.4)

    marks["the"] = time.time()
    # ---- 2. the call (story card)
    call("Page.navigate", url=base + "/__story?s=call")
    wait(16.0)

    marks["queue"] = time.time()
    # ---- 3. queue
    go(base + "/claims", settle=2.0)
    caption("The call is now a claim in the queue, already drafted by the AI.")
    wait(1.6)
    click("__byText('a', 'CP-10014')", scroll=False)
    wait(2.0)
    overlay()

    marks["review"] = time.time()
    # ---- 4. review: evidence
    caption("Every value the AI extracted quotes the call word for word.")
    wait(1.0)
    click("__byText('mark', 'around 5:30')")
    wait(2.0)
    caption("Personal details are masked before any text goes to the AI for analysis.")
    click("__byText('button', 'Show masked version')")
    wait(2.2)
    click("__byText('button', 'Show original')")
    wait(0.6)

    marks["rules"] = time.time()
    # ---- 5. rules + policy wording
    caption("Business rules run in plain code, not AI.")
    click("__byText('summary', '7 other checks')")
    wait(2.2)
    caption("The AI points to policy wording; code checks every quote. It never decides coverage.")
    click("__byText('summary', 'CP-AUTO 4.1')")
    wait(2.6)

    marks["adjuster"] = time.time()
    # ---- 6. adjuster corrects + approves
    caption("The adjuster corrects the draft. The AI's version is kept.")
    scroll_to("document.getElementById('fields-heading')")
    click("__byText('button', 'Correct fields')", scroll=False)
    wait(0.6)
    click("document.getElementById('edit-estimated_repair_cost')")
    type_text("3800")
    click("document.getElementById('edit-note')")
    type_text("Body shop quote received.", delay=0.03)
    wait(0.4)
    click("__byText('button', 'Save corrections')")
    wait(1.6)
    caption("Only a person can approve, and approving doesn't decide a payout.")
    click("__byText('label', 'I checked the extracted fields')")
    wait(0.4)
    click("__byText('button', 'Approve draft')", scroll=False)
    wait(1.6)
    caption("Every change goes to an append-only audit log.")
    scroll_to("document.getElementById('history-heading')", block="center")
    point("document.getElementById('history-heading')", scroll=False)
    wait(3.0)

    marks["injury"] = time.time()
    # ---- 7. injury (story card)
    call("Page.navigate", url=base + "/__story?s=injury")
    wait(6.5)

    marks["metrics"] = time.time()
    # ---- 8. metrics
    go(base + "/metrics", settle=2.0)
    caption("Latency, cost and manual-review rate for every AI step, model and prompt version.")
    point("__byText('dd', '$0.00084')", scroll=False)
    wait(3.5)

    marks["end"] = time.time()
    # ---- 9. end
    call("Page.navigate", url=base + "/__story?s=end")
    wait(5.5)

    recording = False
    t_end = time.time()
    call("Page.stopScreencast")
    (out / "frames.json").write_text(json.dumps({"start": t_start, "end": t_end, "frames": frames, "marks": marks}))
    print(f"recorded {len(frames)} frames over {t_end - t_start:.1f} s")
    ws.close()
finally:
    proc.terminate()
