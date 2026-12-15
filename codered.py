"""
Operation Code Red — modul pravne krizne simulacije u okviru TableTop aplikacije.

Potpuno odvojen od Operation Black Grid logike:
  * svoje rute pod /codered
  * svoje stanje i svoja SQLite baza (codered.db pored blackgrid.db)
  * svoji kolačići (cr_cap, cr_mod)
Jedina zajednička stvar je moderatorska lozinka (MOD_PWD_HASH / MOD_PASSWORD).

Model vežbe (namerno jednostavan):
  * 4–6 timova, JEDAN kapiten po timu prijavljuje se telefonom i predaje odgovore
  * moderator vodi korake: prijava → faze 1–4 → saopštenje → bonus → kraj
  * pitanja sa ponuđenim odgovorima boduju se automatski (5 poena),
    otvorene odgovore boduje moderator (0/2/5/8/10, saopštenje 0–15, bonus 0/5)
  * jedna predaja po koraku, bez izmena posle predaje
  * klijenti osvežavaju stanje na 3 s (radi i preko mobilnih podataka)
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import secrets
import sqlite3
import threading
import time

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

import codered_data as D

router = APIRouter(prefix="/codered", tags=["Code Red"])

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory=os.path.join(_BASE_DIR, "templates"))

PUBLIC_URL = os.environ.get("CODERED_PUBLIC_URL", "tabletop.sajberpravo.rs/codered")

COOKIE_CAP = "cr_cap"
COOKIE_MOD = "cr_mod"
CAP_TTL = 8 * 3600
MOD_TTL = 12 * 3600
OPEN_MAX_CHARS = 1500
STATEMENT_MAX_CHARS = 1200
NAME_MAX = 40

# ─── MODERATOR AUTH (iste env promenljive kao Black Grid) ─────────────────────

def _check_mod(pw: str) -> bool:
    h = os.environ.get("MOD_PWD_HASH", "").strip()
    plain = os.environ.get("MOD_PASSWORD", "")
    if h and hmac.compare_digest(hashlib.sha256(str(pw).strip().encode()).hexdigest(), h):
        return True
    if plain and hmac.compare_digest(str(pw), plain):
        return True
    return False

# ─── RATE LIMIT ───────────────────────────────────────────────────────────────

_RATE: dict[str, list[float]] = {}
_RATE_LOCK = threading.Lock()

def _client_ip(req: Request) -> str:
    xff = req.headers.get("x-forwarded-for", "")
    if xff:
        ip = xff.split(",")[0].strip()
        if ip.count(":") == 1 and "." in ip:
            ip = ip.split(":")[0]
        if ip:
            return ip
    return req.client.host if req.client else "unknown"

def _rate_ok(req: Request, kind: str, limit: int, window: int = 60) -> bool:
    # Odvojeni brojači po vrsti zahteva. Limit je izdašan jer na fakultetskom
    # Wi-Fi-ju svi telefoni mogu izlaziti sa iste javne IP adrese.
    ip = kind + ":" + _client_ip(req)
    now = time.time()
    with _RATE_LOCK:
        ts = [t for t in _RATE.get(ip, []) if now - t < window]
        ok = len(ts) < limit
        if ok:
            ts.append(now)
        _RATE[ip] = ts
        if len(_RATE) > 5000:
            for k in list(_RATE)[:1000]:
                _RATE.pop(k, None)
        return ok

def _set_cookie(req: Request, resp: Response, name: str, value: str, max_age: int):
    secure = req.headers.get("x-forwarded-proto", req.url.scheme) == "https"
    resp.set_cookie(name, value, max_age=max_age, httponly=True, samesite="lax",
                    path="/codered", secure=secure)
    return resp

# ─── PERSISTENCE ──────────────────────────────────────────────────────────────

def _pick_db_path() -> str:
    env = os.environ.get("CODERED_DB")
    if env:
        os.makedirs(os.path.dirname(env) or ".", exist_ok=True)
        return env
    bg = os.environ.get("BLACKGRID_DB")
    if bg:
        d = os.path.dirname(bg) or "."
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "codered.db")
    if os.path.isdir("/home") and os.access("/home", os.W_OK):
        try:
            os.makedirs("/home/data", exist_ok=True)
            return "/home/data/codered.db"
        except OSError:
            pass
    return os.path.join("/tmp", "codered.db")

DB_PATH = _pick_db_path()
LOCK = threading.RLock()

def _new_code() -> str:
    return f"CR-{secrets.randbelow(9000) + 1000}"

def _fresh_state(max_teams: int = D.MAX_TEAMS) -> dict:
    return {
        "code": _new_code(),
        "max_teams": max(2, min(D.MAX_TEAMS, int(max_teams))),
        "seq": 0,                  # brojač za interne oznake timova (t1, t2…)
        "step": 0,
        "status": "open",          # open | closed | revealed
        "deadline": None,          # epoch s, samo informativno (tajmer na telefonu)
        "minutes": 7,
        "show_scores": False,
        "teams": {},               # tid -> {name, token, captain, joined}; token "" = oslobođen
        "subs": {},                # tid -> step_id -> {mc:[..], open:str, ts}
        "open_scores": {},         # tid -> step_id -> int
        "mods": {},                # token -> expires
        "created": time.time(),
    }

STATE: dict = {}

def _db():
    c = sqlite3.connect(DB_PATH, timeout=5)
    c.execute("CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL, ts REAL NOT NULL)")
    return c

def _save():
    try:
        with _db() as c:
            c.execute("INSERT OR REPLACE INTO kv(key,value,ts) VALUES('state',?,?)",
                      (json.dumps(STATE, ensure_ascii=False), time.time()))
    except Exception as e:  # pragma: no cover
        print(f"[CODERED] save error: {e}")

def _load():
    global STATE
    try:
        with _db() as c:
            row = c.execute("SELECT value FROM kv WHERE key='state'").fetchone()
        if row:
            data = json.loads(row[0])
            if "max_teams" not in data:      # stari format (fiksni timovi) — počni iz početka
                raise ValueError("stari format stanja")
            base = _fresh_state()
            base.update(data)
            STATE = base
            return
    except Exception as e:  # pragma: no cover
        print(f"[CODERED] load: {e} — novo stanje")
    STATE = _fresh_state()

_load()
print(f"[CODERED] modul učitan. DB={DB_PATH}")

# ─── HELPERS ──────────────────────────────────────────────────────────────────

def _teams() -> list[str]:
    """Interne oznake timova, redom prijave."""
    return sorted(STATE["teams"], key=lambda t: STATE["teams"][t]["joined"])

def _name(tid: str) -> str:
    return STATE["teams"].get(tid, {}).get("name", tid)

def _clean_name(raw: str, lo: int, hi: int) -> str | None:
    txt = " ".join("".join(ch for ch in str(raw) if ch.isprintable()).split())
    return txt if lo <= len(txt) <= hi else None

def _find_by_name(name: str) -> str | None:
    key = name.casefold()
    for tid, t in STATE["teams"].items():
        if t["name"].casefold() == key:
            return tid
    return None

def _step() -> dict:
    return D.STEPS[max(0, min(STATE["step"], len(D.STEPS) - 1))]

def _captain_team(token: str | None) -> str | None:
    if not token:
        return None
    for tid, t in STATE["teams"].items():
        if t.get("token") and hmac.compare_digest(t["token"], token):
            return tid
    return None

def _is_mod(token: str | None) -> bool:
    if not token:
        return False
    exp = STATE["mods"].get(token)
    if exp and exp > time.time():
        return True
    if exp:
        STATE["mods"].pop(token, None)
    return False

def _step_by_id(step_id: str) -> dict | None:
    for s in D.STEPS:
        if s["id"] == step_id:
            return s
    return None

def _mc_points(step: dict, sub: dict | None) -> int:
    if not sub:
        return 0
    pts = 0
    for i, q in enumerate(step.get("mc", [])):
        if i < len(sub.get("mc", [])) and sub["mc"][i] == q["correct"]:
            pts += D.MC_POINTS
    return pts

def _team_scores(team: str) -> dict:
    per = {}
    total = 0
    auto_total = 0
    for s in D.SCORED_STEPS:
        sub = STATE["subs"].get(team, {}).get(s["id"])
        auto = _mc_points(s, sub)
        opn = STATE["open_scores"].get(team, {}).get(s["id"])
        per[s["id"]] = {"auto": auto, "open": opn, "submitted": bool(sub)}
        total += auto + (opn or 0)
        auto_total += auto
    return {"per": per, "total": total, "auto_total": auto_total}

def _leaderboard() -> list[dict]:
    rows = []
    for team in _teams():
        sc = _team_scores(team)
        rows.append({"id": team, "team": _name(team), "total": sc["total"],
                     "joined": bool(STATE["teams"][team].get("token"))})
    order = {t: i for i, t in enumerate(_teams())}
    rows.sort(key=lambda r: (-r["total"], order[r["id"]]))
    return rows

def _public_step(step: dict, reveal: bool) -> dict:
    out = {
        "id": step["id"], "kind": step["kind"], "label": step["label"],
        "title": step["title"], "clock": step.get("clock", ""), "inject": step.get("inject", ""),
        "open": step.get("open", ""), "open_max": step.get("open_max", 0),
        "max_words": step.get("max_words"),
        "mc": [{"q": q["q"], "opts": q["opts"]} for q in step.get("mc", [])],
    }
    if reveal:
        out["correct"] = [q["correct"] for q in step.get("mc", [])]
        out["lesson"] = step.get("lesson", "")
        out["twist"] = step.get("twist", "")
    return out

def _deadline_left() -> int | None:
    dl = STATE.get("deadline")
    if not dl or STATE["status"] != "open":
        return None
    return max(0, int(dl - time.time()))

# ─── PAGES ────────────────────────────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def page_captain(request: Request):
    return templates.TemplateResponse("codered/play.html", {"request": request})

@router.get("/mod", response_class=HTMLResponse)
async def page_mod(request: Request):
    return templates.TemplateResponse("codered/mod.html", {"request": request})

@router.get("/board", response_class=HTMLResponse)
async def page_board(request: Request):
    return templates.TemplateResponse("codered/board.html", {"request": request, "public_url": PUBLIC_URL})

# ─── CAPTAIN API ──────────────────────────────────────────────────────────────

class JoinBody(BaseModel):
    code: str = Field(max_length=20)
    team: str = Field(max_length=60)
    name: str = Field(max_length=80)

class SubmitBody(BaseModel):
    step_id: str = Field(max_length=20)
    mc: list[str] = Field(default_factory=list, max_length=4)
    open: str = Field(default="", max_length=STATEMENT_MAX_CHARS + 200)

@router.post("/api/join")
async def api_join(request: Request, body: JoinBody):
    if not _rate_ok(request, "join", 60):
        return JSONResponse({"ok": False, "error": "Previše pokušaja. Sačekajte minut."}, 429)
    code = body.code.strip().upper().replace("–", "-").replace(" ", "")
    if code and not code.startswith("CR-") and code.isdigit():
        code = "CR-" + code
    team_name = _clean_name(body.team, D.TEAM_NAME_MIN, D.TEAM_NAME_MAX)
    name = _clean_name(body.name, 1, NAME_MAX)
    with LOCK:
        if not hmac.compare_digest(code, STATE["code"]):
            return JSONResponse({"ok": False, "error": "Pogrešan kod vežbe. Pogledajte projektor."})
        if not team_name:
            return JSONResponse({"ok": False, "error": f"Naziv tima mora imati {D.TEAM_NAME_MIN}–{D.TEAM_NAME_MAX} znakova."})
        if not name:
            return JSONResponse({"ok": False, "error": "Unesite ime kapitena."})
        cur = request.cookies.get(COOKIE_CAP)
        mine = _captain_team(cur)
        tid = _find_by_name(team_name)
        if mine and mine != tid:
            return JSONResponse({"ok": False, "error": f"Ovaj telefon je već kapiten tima „{_name(mine)}“."})
        if tid:
            t = STATE["teams"][tid]
            if t.get("token") and tid != mine:
                return JSONResponse({"ok": False, "error": f"Tim „{t['name']}“ već postoji i ima kapitena ({t['captain']}). "
                                                           "Izaberite drugi naziv ili zamolite moderatora da oslobodi tim."})
            token = t.get("token") or secrets.token_urlsafe(24)
            t.update({"token": token, "captain": name})
        else:
            if len(STATE["teams"]) >= STATE["max_teams"]:
                return JSONResponse({"ok": False, "error": f"Sva mesta su popunjena ({STATE['max_teams']} timova)."})
            STATE["seq"] += 1
            tid = f"t{STATE['seq']}"
            token = secrets.token_urlsafe(24)
            STATE["teams"][tid] = {"name": team_name, "token": token, "captain": name, "joined": time.time()}
        _save()
        team = STATE["teams"][tid]["name"]
    resp = JSONResponse({"ok": True, "team": team})
    return _set_cookie(request, resp, COOKIE_CAP, token, CAP_TTL)

@router.get("/api/me")
async def api_me(request: Request):
    with LOCK:
        team = _captain_team(request.cookies.get(COOKIE_CAP))
        if not team:
            return {"ok": True, "joined": False, "max_teams": STATE["max_teams"],
                    "count": len(STATE["teams"])}
        step = _step()
        reveal = STATE["status"] == "revealed"
        sub = STATE["subs"].get(team, {}).get(step["id"])
        sc = _team_scores(team)
        out = {
            "ok": True, "joined": True, "team": _name(team), "team_id": team,
            "captain": STATE["teams"][team]["captain"],
            "step_index": STATE["step"], "step_count": len(D.STEPS),
            "status": STATE["status"], "left": _deadline_left(),
            "step": _public_step(step, reveal),
            "submission": sub,
            "step_points": None,
            "show_scores": STATE["show_scores"],
        }
        if reveal and step["kind"] in ("phase", "statement", "bonus"):
            out["step_points"] = {"auto": _mc_points(step, sub),
                                  "open": STATE["open_scores"].get(team, {}).get(step["id"])}
        if STATE["show_scores"]:
            out["total"] = sc["total"]
            out["leaderboard"] = _leaderboard()
        return out

@router.post("/api/submit")
async def api_submit(request: Request, body: SubmitBody):
    with LOCK:
        team = _captain_team(request.cookies.get(COOKIE_CAP))
        if not team:
            return JSONResponse({"ok": False, "error": "Niste prijavljeni kao kapiten."}, 401)
        step = _step()
        if body.step_id != step["id"]:
            return JSONResponse({"ok": False, "error": "Moderator je prešao na drugi korak. Osvežite."})
        if step["kind"] not in ("phase", "statement", "bonus"):
            return JSONResponse({"ok": False, "error": "U ovom koraku nema predaje."})
        if STATE["status"] != "open":
            return JSONResponse({"ok": False, "error": "Predaja je zaključana."})
        if STATE["subs"].get(team, {}).get(step["id"]):
            return JSONResponse({"ok": False, "error": "Tim je već predao odgovor za ovaj korak."})
        mc = [str(x).strip().upper() for x in body.mc]
        need = len(step.get("mc", []))
        if len(mc) != need or any(x not in step["mc"][i]["opts"] for i, x in enumerate(mc)):
            return JSONResponse({"ok": False, "error": "Odgovorite na sva pitanja sa ponuđenim odgovorima."})
        text = body.open.strip()
        limit = STATEMENT_MAX_CHARS if step["kind"] == "statement" else OPEN_MAX_CHARS
        if not text:
            return JSONResponse({"ok": False, "error": "Unesite odgovor na otvoreno pitanje."})
        if len(text) > limit:
            return JSONResponse({"ok": False, "error": f"Odgovor je predugačak (najviše {limit} znakova)."})
        if step.get("max_words") and len(text.split()) > step["max_words"]:
            return JSONResponse({"ok": False, "error": f"Saopštenje ima više od {step['max_words']} reči."})
        STATE["subs"].setdefault(team, {})[step["id"]] = {"mc": mc, "open": text, "ts": time.time()}
        _save()
    return {"ok": True}

@router.post("/api/leave")
async def api_leave(request: Request):
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_CAP, path="/codered")
    return resp

# ─── BOARD (projektor, javno, bez odgovora) ──────────────────────────────────

@router.get("/api/board")
async def api_board():
    with LOCK:
        step = _step()
        teams = []
        for team in _teams():
            teams.append({
                "team": _name(team),
                "joined": bool(STATE["teams"][team].get("token")),
                "submitted": bool(STATE["subs"].get(team, {}).get(step["id"])),
            })
        return {
            "code": STATE["code"], "max_teams": STATE["max_teams"], "status": STATE["status"], "left": _deadline_left(),
            "step": {"label": step["label"], "title": step["title"], "kind": step["kind"],
                     "clock": step.get("clock", "")},
            "teams": teams,
            "leaderboard": _leaderboard() if STATE["show_scores"] else None,
        }

# ─── MODERATOR API ────────────────────────────────────────────────────────────

class LoginBody(BaseModel):
    password: str = Field(max_length=200)

class SetupBody(BaseModel):
    max_teams: int = Field(ge=2, le=D.MAX_TEAMS)

class GotoBody(BaseModel):
    step: int = Field(ge=0, le=len(D.STEPS) - 1)
    minutes: int = Field(default=7, ge=0, le=60)

class StatusBody(BaseModel):
    status: str = Field(pattern="^(open|closed|revealed)$")
    minutes: int | None = Field(default=None, ge=0, le=60)

class ScoreBody(BaseModel):
    team: str = Field(max_length=20)
    step_id: str = Field(max_length=20)
    points: int | None = Field(default=None, ge=0, le=15)

class TeamBody(BaseModel):
    team: str = Field(max_length=20)

class FlagBody(BaseModel):
    show: bool

def _mod_guard(request: Request):
    tok = request.cookies.get(COOKIE_MOD)
    if not _is_mod(tok):
        return JSONResponse({"ok": False, "error": "Moderator nije prijavljen."}, 401)
    return None

@router.post("/api/mod/login")
async def api_mod_login(request: Request, body: LoginBody):
    if not _rate_ok(request, "mod", 10):
        return JSONResponse({"ok": False, "error": "Previše pokušaja. Sačekajte minut."}, 429)
    if not _check_mod(body.password):
        return JSONResponse({"ok": False, "error": "Pogrešna lozinka."})
    tok = secrets.token_urlsafe(24)
    with LOCK:
        now = time.time()
        STATE["mods"] = {k: v for k, v in STATE["mods"].items() if v > now}
        STATE["mods"][tok] = now + MOD_TTL
        _save()
    return _set_cookie(request, JSONResponse({"ok": True}), COOKIE_MOD, tok, MOD_TTL)

@router.post("/api/mod/logout")
async def api_mod_logout(request: Request):
    with LOCK:
        STATE["mods"].pop(request.cookies.get(COOKIE_MOD, ""), None)
        _save()
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_MOD, path="/codered")
    return resp

@router.get("/api/mod/state")
async def api_mod_state(request: Request):
    if (g := _mod_guard(request)):
        return g
    with LOCK:
        step = _step()
        teams = []
        for team in _teams():
            t = STATE["teams"][team]
            sc = _team_scores(team)
            teams.append({
                "id": team, "team": t["name"],
                "captain": t["captain"], "active": bool(t.get("token")),
                "sub": STATE["subs"].get(team, {}).get(step["id"]),
                "scores": sc,
            })
        return {
            "ok": True, "code": STATE["code"], "max_teams": STATE["max_teams"],
            "step_index": STATE["step"], "status": STATE["status"], "left": _deadline_left(),
            "minutes": STATE.get("minutes", 7), "show_scores": STATE["show_scores"],
            "steps": [{"id": s["id"], "label": s["label"], "kind": s["kind"]} for s in D.STEPS],
            "step": _public_step(step, True),
            "scale": D.OPEN_SCALE.get(step.get("open_max", 0), []),
            "scored_steps": [{"id": s["id"], "label": s["label"], "max": len(s.get("mc", [])) * D.MC_POINTS + s.get("open_max", 0)}
                             for s in D.SCORED_STEPS],
            "teams": teams, "leaderboard": _leaderboard(), "max_total": D.MAX_TOTAL,
            "public_url": PUBLIC_URL,
        }

@router.post("/api/mod/setup")
async def api_mod_setup(request: Request, body: SetupBody):
    if (g := _mod_guard(request)):
        return g
    global STATE
    with LOCK:
        mods = STATE.get("mods", {})
        STATE = _fresh_state(body.max_teams)
        STATE["mods"] = mods
        _save()
    return {"ok": True, "code": STATE["code"]}

@router.post("/api/mod/goto")
async def api_mod_goto(request: Request, body: GotoBody):
    if (g := _mod_guard(request)):
        return g
    with LOCK:
        STATE["step"] = body.step
        STATE["status"] = "open"
        STATE["minutes"] = body.minutes
        kind = D.STEPS[body.step]["kind"]
        STATE["deadline"] = time.time() + body.minutes * 60 if body.minutes and kind in ("phase", "statement", "bonus") else None
        _save()
    return {"ok": True}

@router.post("/api/mod/status")
async def api_mod_status(request: Request, body: StatusBody):
    if (g := _mod_guard(request)):
        return g
    with LOCK:
        STATE["status"] = body.status
        if body.status == "open" and body.minutes:
            STATE["deadline"] = time.time() + body.minutes * 60
        _save()
    return {"ok": True}

@router.post("/api/mod/score")
async def api_mod_score(request: Request, body: ScoreBody):
    if (g := _mod_guard(request)):
        return g
    step = _step_by_id(body.step_id)
    if not step or body.team not in STATE["teams"] or step["kind"] not in ("phase", "statement", "bonus"):
        return JSONResponse({"ok": False, "error": "Nepoznat tim ili korak."})
    if body.points is not None and body.points not in D.OPEN_SCALE.get(step["open_max"], []):
        return JSONResponse({"ok": False, "error": "Nedozvoljen broj poena."})
    with LOCK:
        if body.points is None:
            STATE["open_scores"].get(body.team, {}).pop(body.step_id, None)
        else:
            STATE["open_scores"].setdefault(body.team, {})[body.step_id] = body.points
        _save()
    return {"ok": True}

@router.post("/api/mod/release_team")
async def api_mod_release(request: Request, body: TeamBody):
    """Oslobađa tim za novi telefon; naziv, odgovori i poeni ostaju."""
    if (g := _mod_guard(request)):
        return g
    with LOCK:
        t = STATE["teams"].get(body.team)
        if t:
            t["token"] = ""
            _save()
    return {"ok": True}

@router.post("/api/mod/remove_team")
async def api_mod_remove(request: Request, body: TeamBody):
    """Briše tim zajedno sa odgovorima i poenima (npr. pogrešno upisan naziv)."""
    if (g := _mod_guard(request)):
        return g
    with LOCK:
        STATE["teams"].pop(body.team, None)
        STATE["subs"].pop(body.team, None)
        STATE["open_scores"].pop(body.team, None)
        _save()
    return {"ok": True}

@router.post("/api/mod/show_scores")
async def api_mod_show_scores(request: Request, body: FlagBody):
    if (g := _mod_guard(request)):
        return g
    with LOCK:
        STATE["show_scores"] = body.show
        _save()
    return {"ok": True}

@router.get("/api/mod/export.csv")
async def api_mod_export(request: Request):
    if (g := _mod_guard(request)):
        return g
    buf = io.StringIO()
    w = csv.writer(buf)
    header = ["Tim", "Kapiten"]
    for s in D.SCORED_STEPS:
        if s.get("mc"):
            header += [f"{s['label']} odgovori", f"{s['label']} auto"]
        header += [f"{s['label']} otvoreno", f"{s['label']} ocena"]
    header.append("Ukupno")
    w.writerow(header)
    with LOCK:
        for team in _teams():
            t = STATE["teams"][team]
            row = [t["name"], t["captain"]]
            for s in D.SCORED_STEPS:
                sub = STATE["subs"].get(team, {}).get(s["id"]) or {}
                if s.get("mc"):
                    row += [" ".join(sub.get("mc", [])), _mc_points(s, sub or None)]
                row += [sub.get("open", ""), STATE["open_scores"].get(team, {}).get(s["id"], "")]
            row.append(_team_scores(team)["total"])
            w.writerow(row)
    data = "﻿" + buf.getvalue()   # BOM da Excel ispravno prikaže č/ć/š/ž/đ
    return Response(data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="code-red-rezultati.csv"'})
