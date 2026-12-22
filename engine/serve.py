#!/usr/bin/env python3
"""The kit's own engine: the Google Maps scraper's HTTP API and web UI, on this machine only.

    python3 engine/serve.py               # port from SCRAPER_PORT (environment, then .env), default 8080
    python3 engine/serve.py --port 8190

Normally started by `python3 scripts/engine.py start`, or by `docker compose up -d` (the Dockerfile). It speaks the API of the engine the kit used
before (POST/GET/DELETE /api/v1/jobs, /api/v1/jobs/{id}/download, the same job body and "Status"
values), so scripts/scrape.py, the skill and the slash commands work unchanged; jobs also carry Error
and Progress, resume after a restart, and download as CSV or JSON. It listens on
127.0.0.1 (and ::1) only, or on 0.0.0.0 inside the Docker image, where Docker publishes the port on
the host's 127.0.0.1 only. Either way it refuses a foreign Host (DNS rebinding, 421) or Origin (cross-site
posts, 403); with SCRAPER_API_KEY set it also wants that X-API-Key (401). No telemetry: it talks to
Google Maps, for email or socials jobs to the businesses' own websites, and for verify_emails jobs
to Google's public DNS (dns.google), nothing else.
Standard library only.
"""
import argparse, csv, gzip, hashlib, hmac, html, io, json, os, re, secrets, signal, socket, socketserver, sqlite3, sys, threading, time, unicodedata, zlib
from http.cookies import SimpleCookie
import urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.dirname(_ENGINE_DIR)
for _p in (_ENGINE_DIR, _BACKEND_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import ai_agent, auth, browser, campaign_worker, database, email_campaign_worker, evolution, jobs, resend_email, ui, users  # noqa: E402

for _stream in (sys.stdout, sys.stderr):  # ✓ and accented names on a Windows cp1252 console
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

VERSION = "2.5.2"
MARK = f"gmskit-engine/{VERSION}"  # X-Engine header: tells scripts/engine.py this engine from others
REPO = "https://github.com/Mahanaicoach/google-maps-scraper-kit"
# The web UI's sponsor box: the browser reads this static file from GitHub (cached a day, no
# tracking), so the sponsors it lists change without anyone updating their copy of the kit.
SPONSORS = "https://raw.githubusercontent.com/Mahanaicoach/google-maps-scraper-kit/master/assets/sponsors/sponsors.json"
# The web UI's update notice: the browser asks GitHub for the kit's latest release once a day (a
# public JSON endpoint, nothing about the user in the request) and shows a line when it is newer
# than this copy. Nothing updates itself: the line says to run scripts/update.sh.
RELEASES = "https://api.github.com/repos/Mahanaicoach/google-maps-scraper-kit/releases/latest"
# The web UI's What and Where boxes offer only these, so nobody searches for a business type or a
# place that does not exist: presets/business-types.json (hand-picked; add a niche there) and
# presets/cities.tsv.gz (GeoNames cities1000, CC BY 4.0: name, region, country code, lat, lon, biggest first).
# What also offers Google Business Profile's category names (4,053, US English) from
# lobstrio/google-business-categories, pinned to one commit. The browser loads that list from GitHub,
# like the sponsor box; the kit ships no copy, because that repository has no licence file.
CATEGORIES = ("https://raw.githubusercontent.com/lobstrio/google-business-categories/"
              "4ee1c4788d07c812a32986177c2a51c28957062f/data/google-business-categories.txt")
PRESETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")


def load_types(folder=None):
    """The What list; [] with one warning when the file is missing or broken, so the API and the scripts
    still work (only the web UI's What box is empty)."""
    try:
        with open(os.path.join(folder or PRESETS, "business-types.json"), encoding="utf-8") as f:
            types = json.load(f)
        if not isinstance(types, list) or not all(isinstance(t, str) for t in types):
            raise ValueError("not a list of names")
        return types
    except (OSError, ValueError) as e:
        print(f"presets/business-types.json unusable ({e.__class__.__name__}): the What box will be empty", file=sys.stderr)
        return []


TYPES = load_types()
TYPES_JS = json.dumps(TYPES).replace("</", "<\\/")  # the What list, inlined in the page script
_cities, _cities_lock = None, threading.Lock()
ENV_KEYS = (
    "IS_PRODUCTION", "FRONTEND_URL_LOCAL", "FRONTEND_URL_PROD", "BACKEND_URL_LOCAL", "BACKEND_URL_PROD",
    "PORT", "SCRAPER_PORT", "SCRAPER_HOST", "SCRAPER_API_KEY", "SCRAPER_HEADLESS",
    "SCRAPER_WEB_MODE", "ALLOWED_HOSTS", "SCRAPER_DATA_DIR", "USER_ADMIN", "PASSWORD_ADMIN",
    "JWT_SECRET_KEY", "JWT_ALGORITHM", "JWT_EXPIRE_DAYS",
    "CORS_ORIGINS", "CORS_ALLOW_CREDENTIALS", "SESSION_COOKIE_NAME", "SESSION_COOKIE_SECURE",
    "DATABASE_URL", "PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE",
    "EVOLUTION_API_URL", "EVOLUTION_API_KEY", "EVOLUTION_INSTANCE_PREFIX",
    "OPENROUTER_API_KEY", "OPENROUTER_MODEL",
    "RESEND_API_KEY", "RESEND_FROM",
)


def _as_bool(v, default=False):
    s = str(v if v is not None else "").strip().lower()
    if not s:
        return default
    return s in ("1", "true", "yes", "on", "sim")
SESSION_COOKIE = "web_screpar_session"
SESSION_TTL = 180 * 86400  # 6 meses (180 dias)
_login_attempts, _login_lock = {}, threading.Lock()
_webhook_registered, _webhook_lock = set(), threading.Lock()
USER_PATH = re.compile(r"^/api/v1/users/([0-9a-f-]{36})(/toggle)?$")
CAMP_CANCEL_PATH = re.compile(r"^/api/v1/whatsapp/campaigns/([0-9a-f-]{36})/cancel$")
EMAIL_CAMP_CANCEL_PATH = re.compile(r"^/api/v1/email/campaigns/([0-9a-f-]{36})/cancel$")
MAX_BODY = 12 << 20  # 12 MB (suporta envio de PDFs/imagens em base64 no chat WhatsApp)
LOCAL = r"(localhost|127\.0\.0\.1|\[::1\])"
HOST_OK = re.compile(rf"^{LOCAL}(:\d{{1,5}})?$", re.I)
ORIGIN_OK = re.compile(rf"^https?://{LOCAL}(:\d{{1,5}})?$", re.I)
JOB_PATH = re.compile(r"^/api/v1/jobs/([0-9a-f-]{36})(/(?:download|leads))?$")
JOB_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_log_lock = threading.Lock()
_REPLIED = object()  # body() answered the request itself (a bad body)


def file_name(job, jid):
    """"bakery-in-portland-or-c063a815": the job's search, then the start of its id; the web UI names
    its downloads the same way (fileName in PAGE)."""
    s = unicodedata.normalize("NFKD", (job or {}).get("Name") or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return (re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "results") + "-" + jid[:8]


FOLD = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ı": "i", "ß": "ss", "æ": "ae", "œ": "oe", "þ": "th"})


def fold(s):
    """"sao paulo sp br" for "São Paulo, SP, BR": accents dropped (also ł, ø, ı...), lower case, punctuation
    as single spaces."""
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower().translate(FOLD)) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[\W_]+", " ", s).split())


def cities():
    """Every city as one "folded label<TAB>label<TAB>lat<TAB>lon<TAB>country" line, biggest first. Read on the
    first lookup, then kept (about 35 MB)."""
    global _cities
    with _cities_lock:
        if _cities is None:
            rows = []
            try:
                with gzip.open(os.path.join(PRESETS, "cities.tsv.gz"), "rt", encoding="utf-8") as f:
                    for line in f:
                        name, admin, cc, lat, lon = line.rstrip("\n").split("\t")
                        label = ", ".join([name] + ([admin] if admin and admin != name else []) + [cc])
                        rows.append("\t".join((fold(label), label, lat, lon, cc)))
            except (OSError, EOFError, ValueError, zlib.error) as e:  # missing, truncated, corrupt or odd file: what was read, once
                log(f"presets/cities.tsv.gz unusable after {len(rows)} cities ({e.__class__.__name__})")
            _cities = rows
    return _cities


_geocode_cache, _geocode_lock = {}, threading.Lock()


def geocode_address(q, limit=6):
    """Busca gratuita de ruas, avenidas, bairros e CEPs via Nominatim (OpenStreetMap)."""
    raw = (q or "").strip()[:160]
    if len(raw) < 3:
        return []
    cache_key = raw.lower()
    with _geocode_lock:
        hit = _geocode_cache.get(cache_key)
        if hit is not None:
            return hit
    params = urllib.parse.urlencode({
        "q": raw,
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": limit,
        "accept-language": "pt-BR",
    })
    url = f"https://nominatim.openstreetmap.org/search?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "MapsLeadsB2B/2.5 (local-geocoder)",
            "Accept": "application/json",
        },
    )
    out = []
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            items = json.loads(resp.read().decode("utf-8", "replace"))
        if isinstance(items, list):
            for it in items:
                lat, lon = str(it.get("lat") or ""), str(it.get("lon") or "")
                if not (lat and lon):
                    continue
                addr = it.get("address") or {}
                road = addr.get("road") or addr.get("pedestrian") or addr.get("neighbourhood") or addr.get("suburb") or ""
                house = addr.get("house_number") or ""
                suburb = addr.get("suburb") or addr.get("neighbourhood") or ""
                city = addr.get("city") or addr.get("town") or addr.get("municipality") or addr.get("village") or ""
                state = addr.get("state") or ""
                cc = (addr.get("country_code") or "br").upper()
                parts = []
                if road:
                    parts.append(f"{road}, {house}" if house else road)
                if suburb and suburb != road:
                    parts.append(suburb)
                if city:
                    parts.append(city)
                if state and state != city:
                    parts.append(state)
                label = ", ".join(parts) if parts else str(it.get("display_name") or raw)[:120]
                out.append({
                    "label": label,
                    "lat": lat,
                    "lon": lon,
                    "country": cc,
                    "kind": "address",
                })
    except Exception:
        return []
    with _geocode_lock:
        if len(_geocode_cache) > 512:
            _geocode_cache.clear()
        _geocode_cache[cache_key] = out
    return out


def find_cities(q, limit=20):
    """The biggest cities whose "name, region, country" starts with q; with no q, the biggest in the US."""
    raw, q, out = q.strip(), fold(q), []
    if raw and not q:  # punctuation only: nothing can start with it
        return out
    for row in cities():  # ponytail: a linear scan, about 30 ms; a prefix index if lookups ever lag
        if row.startswith(q) if q else row.endswith("\tBR"):
            _, label, lat, lon, cc = row.split("\t")
            out.append({"label": label, "lat": lat, "lon": lon, "country": cc})
            if len(out) == limit:
                break
    return out


def log(msg):
    """One line on stderr with a UTC timestamp and its offset. Counts only, never scraped values.
    A log that cannot be written (full disk, closed stderr) is dropped, never raised."""
    with _log_lock:
        try:
            print(f"{jobs.utc_now()} {msg}", file=sys.stderr, flush=True)
        except (OSError, ValueError):
            pass


def env_value(v):
    """A .env value: quotes stripped, a trailing " # comment" dropped unless it sits inside the quotes
    (then docker compose keeps it too). Same rule as scripts/scrape.py."""
    v = v.strip()
    if v[:1] in ("\"", "'") and v[0] in v[1:]:
        return v[1:v.index(v[0], 1)]
    return v.split(" #", 1)[0].strip()


def read_env():
    """SCRAPER_PORT, SCRAPER_API_KEY and SCRAPER_HEADLESS: the environment wins, then the kit's .env (last line wins,
    as in docker compose and scripts/scrape.py)."""
    found = {}
    try:
        with open(os.path.join(browser.KIT, ".env"), encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                k, sep, v = line.strip().removeprefix("export ").partition("=")
                if sep and k.strip() in ENV_KEYS:
                    found[k.strip()] = env_value(v)
    except OSError:
        pass
    return {k: os.environ.get(k, found.get(k, "")) for k in ENV_KEYS}


JOB_PROPS = {
    "name": {"type": "string", "description": "any label"},
    "keywords": {"type": "array", "items": {"type": "string"}, "description": "searches, run one after another"},
    "lang": {"type": "string", "description": "2-letter interface language, e.g. en (category names, hours text)"},
    "country": {"type": "string", "description": "2-letter country Google ranks and formats results for, e.g. us "
                                                 "(default: the country of this machine's IP)"},
    "lat": {"type": "string", "description": "the map's centre, e.g. \"30.2672\"; send lat and lon both, or neither "
                                             "(then Google places the search by the keyword, e.g. \"cafes in Austin TX\")"},
    "lon": {"type": "string", "description": "e.g. \"-97.7431\""},
    "max_time": {"type": "integer", "description": "seconds"},
    "depth": {"type": "integer", "description": "result batches per keyword, about 20 places each (default 1)"},
    "zoom": {"type": "integer", "description": "map zoom 1-21 (default 15)"},
    "email": {"type": "boolean", "description": "visit each website's homepage for emails"},
    "verify_emails": {"type": "boolean", "description": "with email: check each address's domain over DNS (dns.google), "
                                                       "drop domains that do not exist, add email_host"},
    "browser_sites": {"type": "boolean", "description": "optional Playwright retry when HTTP finds no email or social links; adds website_fetch_status"},
    "socials": {"type": "boolean", "description": "visit each website's homepage for Instagram, Facebook, LinkedIn, "
                                                 "TikTok, YouTube and X links"},
    "reviews_max": {"type": "integer", "description": "0-5 reviews per place from its panel, one page load per place (headless supported)"},
    "proxies": {"type": "array", "items": {"type": "string"},
                "description": "http(s)://[user:pass@]host:port or socks5://host:port; one per keyword in turn, "
                               "and the next one when Google refuses a keyword"},
    "radius": {"type": "integer", "description": "accepted, not used"},
    "fast_mode": {"type": "boolean", "description": "accepted, not used"},
}
OPENAPI = {
    "openapi": "3.0.3",
    "info": {"title": "Google Maps Scraper Kit engine", "version": VERSION,
             "description": "Local only. Create a job, poll its Status until ok or failed (Progress says how far "
                            "it is), download the CSV or JSON. A job the engine was stopped in the middle of "
                            f"resumes from its last finished keyword on the next start. Source and docs: {REPO}"},
    "paths": {
        "/api/v1/jobs": {
            "get": {"summary": "List jobs, newest first (null when there are none)"},
            "post": {"summary": "Create a job; returns 201 {\"id\": \"<uuid>\"}, or 422 {\"code\", \"message\"}",
                     "requestBody": {"content": {"application/json": {"schema": {
                         "type": "object", "required": ["name", "keywords", "lang", "max_time"],
                         "properties": JOB_PROPS}}}}}},
        "/api/v1/jobs/{id}": {
            "get": {"summary": "One job: ID, Name, Date, Status (pending, working, ok, failed), Data (proxy "
                               "passwords masked), Error, Progress (keywords_done, keywords_total, places, percent, "
                               "stage: queued, search, reviews, websites or done)"},
            "delete": {"summary": "Delete a job and its results (stops it if it is running)"}},
        "/api/v1/jobs/{id}/download": {"get": {"summary": "The job's CSV, the rows so far while it works; "
                                                          "?format=leads for the 8 lead fields and socials with junk "
                                                          "emails dropped, as scripts/scrape.py writes them; "
                                                          "?format=json for a JSON array of the same rows"}},
        "/api/v1/cities": {"get": {"summary": "Up to 20 cities for the web UI's Where box, each {label, lat, lon, "
                                              "country}: ?q=aus gives the biggest whose \"name, region, country\" "
                                              "starts with it, no q the biggest US cities (GeoNames, CC BY 4.0)"}},
        "/api/openapi.json": {"get": {"summary": "This description as OpenAPI JSON (the page at /api/docs shows it)"}},
    },
}


def docs_page(nonce):
    """/api/docs: OPENAPI as a plain HTML page (no scripts, nothing loaded from elsewhere)."""
    e = html.escape
    out = [f"<!doctype html><html lang=\"pt-BR\"><head><meta charset=\"utf-8\">"
           "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>Docs da API — Maps Leads</title>"
           f"<style nonce=\"{nonce}\">:root {{ color-scheme: light dark; --bg:#f8fafc; --sf:#fff; --ink:#0f172a; --mut:#64748b; --bd:#e2e8f0; --ac:#059669; }}"
           "@media (prefers-color-scheme: dark) {{ :root {{ --bg:#090d12; --sf:#111720; --ink:#f1f5f9; --mut:#94a3b8; --bd:#1e293b; --ac:#10b981; }} }}"
           "body {{ margin: 0 auto; max-width: 960px; padding: 32px 24px 64px; background: var(--bg); color: var(--ink); "
           "font: 15px/1.55 Inter, system-ui, -apple-system, Segoe UI, sans-serif; }} "
           "a {{ color: var(--ac); text-decoration: none; font-weight: 600; }} a:hover {{ text-decoration: underline; }} "
           "h1 {{ margin: 0 0 8px; font-size: 1.5rem; letter-spacing: -.02em; }} "
           "h2 {{ margin: 28px 0 8px; font-size: 1.05rem; display: flex; align-items: center; gap: 8px; }} "
           ".m {{ padding: 2px 8px; border-radius: 6px; background: color-mix(in srgb, var(--ac) 14%, transparent); color: var(--ac); font: 700 .78rem/1.4 ui-monospace, monospace; }} "
           "code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .9em; background: var(--sf); padding: 2px 6px; border: 1px solid var(--bd); border-radius: 6px; }} "
           "table {{ width: 100%; border-collapse: collapse; background: var(--sf); border: 1px solid var(--bd); border-radius: 10px; overflow: hidden; margin-top: 10px; }} "
           "th, td {{ text-align: left; vertical-align: top; padding: 10px 12px; border-bottom: 1px solid var(--bd); }} "
           "th {{ font-size: .74rem; text-transform: uppercase; letter-spacing: .05em; color: var(--mut); background: color-mix(in srgb, var(--bd) 35%, var(--sf)); }}"
           "</style></head><body>",
           f"<h1>{e(OPENAPI['info']['title'])} {e(VERSION)}</h1><p style=\"color:var(--mut)\">{e(OPENAPI['info']['description'])}</p>",
           "<p><a href=\"/\">← Voltar para o painel</a> &nbsp;·&nbsp; <a href=\"/api/openapi.json\">OpenAPI JSON</a> &nbsp;·&nbsp; "
           "Se <code>SCRAPER_API_KEY</code> estiver configurada, envie no cabeçalho <code>X-API-Key</code>.</p>"]
    for path, ops in OPENAPI["paths"].items():
        for method, op in ops.items():
            out.append(f"<h2><span class=\"m\">{e(method.upper())}</span> <code>{e(path)}</code></h2><p>{e(op['summary'])}</p>")
            schema = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
            if schema:
                out.append("<table><tr><th>Campo</th><th>Tipo</th><th>Obrigatório</th><th>Descrição</th></tr>")
                for name, prop in schema["properties"].items():
                    out.append(f"<tr><td><code>{e(name)}</code></td><td>{e(prop['type'])}</td>"
                               f"<td>{'sim' if name in schema['required'] else ''}</td>"
                               f"<td>{e(prop.get('description', ''))}</td></tr>")
                out.append("</table>")
    out.append("</body></html>")
    return "".join(out)


PAGE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Google Maps Scraper Web</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 24 24%27%3E%3Cpath fill=%27%230b7a5b%27 d=%27M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7zm0 9.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5z%27/%3E%3C/svg%3E">
<style nonce="{nonce}">
:root {{ color-scheme: light dark; --paper: #f5f3ee; --sheet: #fffdf8; --ink: #17191c; --soft: #5b5f66; --rule: #dcd8ce;
  --go: #0b7a5b; --go-ink: #fff; --ring: #2f8f73; --bad: #b42318; --tag: #8a5a00; --alt: #3d5a80; --star: #f1c21b; --heart: #ea4aaa;
  --serif: ui-serif, "New York", Charter, "Iowan Old Style", Georgia, serif;
  --sans: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace; }}
@media (prefers-color-scheme: dark) {{ :root {{ --paper: #111312; --sheet: #181b19; --ink: #ebe8e1; --soft: #a3a69f;
  --rule: #2c312d; --go: #46c49a; --go-ink: #0b1410; --ring: #7fdcbc; --bad: #ff8a7a; --tag: #e7b45a; --alt: #8fb3de; --star: #9a6700; --heart: #bf3989; }} }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--paper); color: var(--ink); font: 16px/1.5 var(--sans); }}
main {{ max-width: 860px; margin: 0 auto; padding: 0 20px 64px; }}
a {{ color: inherit; text-underline-offset: 3px; }} a:hover {{ color: var(--go); }}
.top {{ display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px 16px;
  padding: 28px 0 14px; border-bottom: 2px solid var(--ink); }}
h1 {{ margin: 0; font: 600 1.6rem/1.2 var(--serif); letter-spacing: -.01em; }}
.top nav {{ display: flex; gap: 16px; font-size: .9rem; color: var(--soft); }}
.mono {{ font-family: var(--mono); font-size: .85em; }} .soft {{ color: var(--soft); font-size: .875rem; }}
.update {{ margin-top: 14px; padding: 10px 14px; border: 1px solid var(--rule); border-radius: 10px; background: var(--sheet); font-size: .9rem; }}
.update code {{ font-size: .85rem; }}
.stars {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; padding-top: 16px; color: var(--soft); font-size: .9rem; }}
.gh {{ display: inline-flex; align-items: center; gap: 8px; min-height: 40px; padding: 8px 14px; border-radius: 8px;
  color: var(--paper); background: var(--ink); font-size: .9rem; font-weight: 600; text-decoration: none; transition: filter .15s; }}
.gh:hover {{ color: var(--paper); filter: brightness(1.3); }} .gh .star {{ color: var(--star); }} .gh .heart {{ color: var(--heart); }}
.sponsors {{ position: relative; margin-top: 16px; padding: 16px 16px 14px; background: var(--sheet);
  border: 1px solid var(--rule); border-radius: 12px; }}
.sp-close {{ position: absolute; top: 6px; right: 6px; min-height: 36px; width: 36px; padding: 0; border: 0;
  background: transparent; color: var(--soft); font-size: 1.3rem; line-height: 1; }}
.sp-close:hover {{ color: var(--ink); }}
.sp-head {{ margin: 0 40px 4px 0; color: var(--soft); font-size: .85rem; }}
.sp-ask {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; margin: 12px 0 0; padding-top: 12px;
  border-top: 1px solid var(--rule); color: var(--soft); font-size: .9rem; }}
.sp-grid[hidden] + .sp-ask {{ margin: 0; padding: 0 40px 0 0; border: 0; }}  /* no paid sponsor loaded: the ask alone */
.sp-grid {{ display: grid; gap: 4px 16px; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); }}
.sp {{ display: flex; align-items: center; gap: 14px; min-height: 64px; padding: 10px; margin: 0 -10px; color: var(--ink);
  text-decoration: none; border-radius: 10px; transition: background-color .15s; }}
.sp:hover {{ color: var(--ink); background: var(--paper); }}
.sp-mark {{ flex: none; display: grid; place-items: center; width: 42px; height: 42px; border-radius: 10px;
  color: var(--sheet); background: var(--brand, var(--go)); font: 700 1.15rem/1 var(--serif); }}
.sp:nth-child(2) .sp-mark {{ background: var(--brand, var(--ink)); }} .sp:nth-child(3) .sp-mark {{ background: var(--brand, var(--tag)); }}
.sp:nth-child(4) .sp-mark {{ background: var(--brand, var(--alt)); }}  /* neutral per tile, never a guessed brand colour */
.sp-body {{ display: grid; gap: 2px; min-width: 0; }} .sp-body b {{ font: 600 1.02rem/1.25 var(--serif); }}
.sp-line {{ display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; overflow: hidden;
  color: var(--soft); font-size: .85rem; line-height: 1.4; }}
.sp-go {{ flex: none; margin-left: auto; color: var(--soft); transition: transform .15s, color .15s; }}
.sp:hover .sp-go {{ color: var(--go); transform: translate(2px, -2px); }}
h2 {{ margin: 0 0 12px; font: 600 1.15rem/1.3 var(--serif); }}
section {{ padding: 28px 0 0; }}
form {{ display: grid; gap: 14px; }}
.sr {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }}
.ww {{ display: grid; gap: 14px; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }}
.pick {{ display: grid; gap: 6px; align-content: start; }}
.search {{ display: flex; align-items: center; gap: 10px; padding: 6px 14px; background: var(--sheet);
  border: 1.5px solid var(--ink); border-radius: 14px; box-shadow: 0 1px 0 var(--rule); }}
.search:focus-within {{ outline: 3px solid var(--ring); outline-offset: 2px; }}
.search svg {{ flex: none; color: var(--go); }}
.search input {{ flex: 1; padding: 0; border: 0; outline: 0; background: transparent; font-size: 1.05rem; }}
.box {{ position: relative; }}
.opts {{ position: absolute; z-index: 5; left: 0; right: 0; top: calc(100% + 4px); max-height: 280px; overflow-y: auto;
  margin: 0; padding: 4px; list-style: none; background: var(--sheet); border: 1px solid var(--rule); border-radius: 10px;
  box-shadow: 0 8px 24px rgb(0 0 0 / .14); }}
.opts li {{ padding: 9px 10px; border-radius: 6px; cursor: pointer; }}
.opts li:hover, .opts li[aria-selected=true] {{ background: color-mix(in srgb, var(--go) 12%, var(--sheet)); }}
.tags:empty {{ display: none; }}
.tag {{ min-height: 36px; padding: 6px 12px; border-color: var(--go); border-radius: 999px;
  background: color-mix(in srgb, var(--go) 10%, var(--sheet)); }}
.hint {{ margin: -6px 2px 0; }}
label {{ display: grid; gap: 6px; font-size: .9rem; font-weight: 600; }}
input {{ font: inherit; font-weight: 400; min-height: 44px; width: 100%; padding: 9px 12px; color: var(--ink);
  background: var(--sheet); border: 1px solid var(--rule); border-radius: 8px; }}
input:hover {{ border-color: var(--soft); }}
input[type=number] {{ font-family: var(--mono); font-size: .95rem; }}
textarea {{ font: inherit; }}
.collect {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 0; padding: 0; border: 0; }}
.collect legend {{ float: left; margin-right: 6px; padding: 12px 0; font-size: .9rem; color: var(--soft); }}
.chip {{ display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 8px 14px; font-weight: 500;
  border: 1px solid var(--rule); border-radius: 999px; background: var(--sheet); cursor: pointer; transition: border-color .15s, background-color .15s; }}
.chip:hover {{ border-color: var(--soft); }}
.chip:has(input:checked) {{ border-color: var(--go); background: color-mix(in srgb, var(--go) 10%, var(--sheet)); }}
.chip input {{ width: 18px; height: 18px; min-height: 0; margin: 0; accent-color: var(--go); cursor: pointer; }}
details {{ border-top: 1px solid var(--rule); }} details:last-of-type {{ border-bottom: 1px solid var(--rule); }}
summary {{ list-style: none; display: flex; align-items: center; justify-content: space-between; min-height: 48px;
  font-weight: 600; cursor: pointer; }}
summary::-webkit-details-marker {{ display: none; }}
summary::after {{ content: "+"; font: 400 1.4rem/1 var(--mono); color: var(--soft); }}
details[open] summary::after {{ content: "\\2212"; }}
summary:hover {{ color: var(--go); }}
.body {{ display: grid; gap: 12px; align-items: start; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); padding: 2px 0 18px; }}
.body .soft {{ font-weight: 400; }} .wide {{ grid-column: 1 / -1; }}
.body .chip {{ border-radius: 10px; font-weight: 400; }}
.body textarea {{ min-height: 84px; padding: 9px 12px; color: var(--ink); background: var(--sheet); border: 1px solid var(--rule);
  border-radius: 8px; font: .9rem/1.5 var(--mono); resize: vertical; }}
.go {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px; padding-top: 4px; }}
button {{ font: inherit; min-height: 40px; padding: 8px 14px; color: var(--ink); background: var(--sheet);
  border: 1px solid var(--rule); border-radius: 8px; cursor: pointer; transition: border-color .15s, filter .15s; }}
button:hover {{ border-color: var(--ink); }}
.collect-choice {{ display: flex; align-items: center; gap: 6px; }}
button.info-button {{ width: 40px; min-height: 40px; padding: 0; border-radius: 50%; font-weight: 700;
  color: var(--soft); }}
.info-note[popover] {{ width: min(360px, calc(100vw - 40px)); padding: 20px; border: 1px solid var(--rule);
  border-radius: 12px; background: var(--sheet); color: var(--ink); line-height: 1.6;
  box-shadow: 0 12px 40px #0003; }}
.info-note p {{ margin: 8px 0 0; }}

button.primary {{ min-height: 48px; padding: 10px 26px; color: var(--go-ink); background: var(--go); border-color: var(--go);
  font-weight: 650; letter-spacing: .01em; }}
button.primary:hover {{ filter: brightness(1.08); }} button:disabled {{ opacity: .6; cursor: progress; }}
:focus-visible {{ outline: 3px solid var(--ring); outline-offset: 2px; }}
#msg {{ margin: 0; min-height: 1.5em; font-size: .95rem; }} #msg.ok {{ color: var(--go); }} #msg.bad {{ color: var(--bad); }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ padding: 12px 8px 12px 0; text-align: left; vertical-align: top; border-bottom: 1px solid var(--rule); }}
th {{ padding-top: 0; color: var(--soft); font: 600 .7rem/1.4 var(--mono); letter-spacing: .1em; text-transform: uppercase;
  border-bottom: 1.5px solid var(--ink); }}
td.when {{ font-family: var(--mono); font-size: .85rem; color: var(--soft); white-space: nowrap; }}
.state {{ display: flex; align-items: center; gap: 8px; font-weight: 600; }}
.state::before {{ content: ""; flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--soft); }}
.state.ok::before {{ background: var(--go); }} .state.failed {{ color: var(--bad); }} .state.failed::before {{ background: var(--bad); }}
.state.working::before {{ background: var(--tag); }}
.count {{ font-family: var(--mono); font-size: .85rem; font-weight: 400; color: var(--soft); }}
progress {{ display: block; width: 100%; max-width: 200px; height: 6px; margin-top: 8px; accent-color: var(--go); }}
.note {{ margin-top: 4px; color: var(--soft); font-size: .85rem; }}
.row {{ display: flex; flex-wrap: wrap; gap: 6px; }} .scroll {{ overflow-x: auto; }} [hidden] {{ display: none !important; }}
.tabs {{ display: flex; gap: 6px; margin-top: 18px; border-bottom: 1px solid var(--rule); }}
.tab {{ display: inline-flex; align-items: center; gap: 8px; min-height: 44px; padding: 10px 18px; border: 0;
  border-bottom: 2.5px solid transparent; border-radius: 8px 8px 0 0; background: transparent; color: var(--soft);
  font-weight: 600; margin-bottom: -1px; transition: color .15s, border-color .15s, background-color .15s; }}
.tab:hover {{ color: var(--ink); background: color-mix(in srgb, var(--ink) 4%, transparent); border-color: transparent; }}
.tab[aria-selected=true] {{ color: var(--go); border-bottom-color: var(--go); background: color-mix(in srgb, var(--go) 7%, transparent); }}
.tab-badge {{ display: inline-flex; align-items: center; justify-content: center; min-width: 22px; height: 22px;
  padding: 0 7px; border-radius: 999px; font: 600 .75rem/1 var(--mono); background: var(--rule); color: var(--ink); }}
.tab[aria-selected=true] .tab-badge {{ background: var(--go); color: var(--go-ink); }}
.an-bar {{ display: flex; flex-wrap: wrap; align-items: end; justify-content: space-between; gap: 12px 16px;
  padding: 16px; background: var(--sheet); border: 1px solid var(--rule); border-radius: 12px; }}
.an-select {{ flex: 1 1 280px; display: grid; gap: 6px; font-size: .85rem; font-weight: 600; color: var(--soft); }}
.an-select select {{ font: inherit; font-weight: 500; font-size: .95rem; min-height: 44px; width: 100%; padding: 8px 12px;
  color: var(--ink); background: var(--paper); border: 1px solid var(--rule); border-radius: 8px; cursor: pointer; }}
.an-select select:hover {{ border-color: var(--soft); }}
.an-actions {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.kpi-strip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 1px;
  margin-top: 18px; background: var(--rule); border: 1px solid var(--rule); border-radius: 12px; overflow: hidden; }}
.kpi {{ padding: 16px; background: var(--sheet); display: grid; gap: 4px; align-content: start; }}
.kpi-label {{ font-size: .78rem; font-weight: 600; color: var(--soft); letter-spacing: .02em; }}
.kpi-val {{ font: 700 1.55rem/1.15 var(--serif); font-variant-numeric: tabular-nums; color: var(--ink); }}
.kpi-sub {{ font: 400 .8rem/1.3 var(--mono); font-variant-numeric: tabular-nums; color: var(--soft); }}
.kpi-val.accent {{ color: var(--go); }}
.an-grid {{ display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); margin-top: 18px; }}
.an-panel {{ padding: 20px; background: var(--sheet); border: 1px solid var(--rule); border-radius: 12px; display: grid; gap: 14px; align-content: start; }}
.an-panel.wide {{ grid-column: 1 / -1; }}
.an-panel-head {{ display: flex; align-items: baseline; justify-content: space-between; gap: 8px; border-bottom: 1px solid var(--rule); padding-bottom: 10px; }}
.an-panel h3 {{ margin: 0; font: 600 1.05rem/1.25 var(--serif); }}
.an-panel .an-meta {{ font: 400 .8rem/1 var(--mono); color: var(--soft); }}
.bars {{ display: grid; gap: 11px; }}
.bar-row {{ display: grid; gap: 5px; }}
.bar-row.clickable {{ cursor: pointer; padding: 6px 8px; margin: -6px -8px; border-radius: 8px; transition: background-color .15s; }}
.bar-row.clickable:hover {{ background: var(--paper); }}
.bar-top {{ display: flex; align-items: baseline; justify-content: space-between; gap: 12px; font-size: .88rem; }}
.bar-name {{ font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.bar-num {{ flex: none; font: 500 .82rem/1 var(--mono); font-variant-numeric: tabular-nums; color: var(--soft); }}
.bar-track {{ height: 9px; background: var(--paper); border-radius: 999px; overflow: hidden; }}
.bar-fill {{ height: 100%; border-radius: 999px; background: var(--go); transition: width .35s cubic-bezier(.16, 1, .3, 1); }}
.bar-fill.alt {{ background: var(--alt); }}
.bar-fill.tag {{ background: var(--tag); }}
.bar-fill.bad {{ background: var(--bad); }}
.bar-fill.soft {{ background: var(--soft); }}
.an-empty {{ margin-top: 18px; padding: 40px 24px; text-align: center; background: var(--sheet);
  border: 1px dashed var(--rule); border-radius: 12px; display: grid; gap: 10px; justify-items: center; }}
.an-empty p {{ margin: 0; max-width: 44ch; color: var(--soft); }}
button.analyze-btn {{ border-color: color-mix(in srgb, var(--go) 45%, var(--rule)); color: var(--go); font-weight: 600; }}
button.analyze-btn:hover {{ background: color-mix(in srgb, var(--go) 10%, var(--sheet)); border-color: var(--go); }}
@media (max-width: 560px) {{ h1 {{ font-size: 1.35rem; }} button.primary {{ width: 100%; }}
  .an-grid {{ grid-template-columns: 1fr; }}
  thead {{ display: none; }} tr, td {{ display: block; }} tr {{ padding: 12px 0; border-bottom: 1px solid var(--rule); }}
  td {{ padding: 2px 0; border: 0; }} td.when {{ font-size: .8rem; }} td .row {{ margin-top: 8px; }} }}
@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; }} }}
</style></head><body><main>
<header class="top"><h1>Google Maps Scraper Web</h1>
<nav><span class="mono">v{version}</span><a href="/api/docs">Docs da API</a></nav></header>
<div class="tabs" role="tablist" aria-label="Seções do painel">
  <button type="button" class="tab" id="tab-main" role="tab" aria-selected="true" aria-controls="panel-main">Busca e Jobs</button>
  <button type="button" class="tab" id="tab-analytics" role="tab" aria-selected="false" aria-controls="panel-analytics">Análises <span class="tab-badge" id="an-count">0</span></button>
</div>
<div id="panel-main" role="tabpanel" aria-labelledby="tab-main">
<div class="update" id="update" role="status" hidden><b>Kit v<span id="up-v"></span> disponível</b> (esta cópia é v{version}).
  <a id="up-link" href="{repo}/releases/latest" target="_blank" rel="noopener">O que mudou</a> &middot;
  atualize com <code>bash scripts/update.sh</code> ou <code>docker compose up -d --build</code> no Docker.</div>
<div class="stars"><a class="gh" href="{repo}" target="_blank" rel="noopener"><span class="star"><svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2.5l2.9 6 6.6.8-4.9 4.6 1.3 6.6L12 17.2l-5.9 3.3 1.3-6.6L2.5 9.3l6.6-.8z"/></svg></span>Dar estrela no GitHub</a>
  <span>Achou útil? Uma estrela ajuda outras pessoas a encontrarem este kit gratuito.</span></div>
<aside class="sponsors" id="sponsors" aria-label="Patrocinadores"><button type="button" class="sp-close" id="sp-close"
  aria-label="Ocultar patrocinadores">&times;</button>
  <div class="sp-head" id="sp-head" hidden>Apoiado por</div><div class="sp-grid" id="sp-grid" hidden></div>
  <p class="sp-ask"><span>Apoie a manutenção deste kit gratuito e open-source.</span>
    <a class="gh" href="https://github.com/sponsors/Mahanaicoach" target="_blank" rel="noopener"><span class="heart"><svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 21s-7.5-4.6-9.6-9.2C1 8.6 2.9 5 6.6 5c2.1 0 3.5 1.2 5.4 3.2C13.9 6.2 15.3 5 17.4 5 21.1 5 23 8.6 21.6 11.8 19.5 16.4 12 21 12 21z"/></svg></span>Patrocinar no GitHub</a></p>
</aside>
<section aria-labelledby="h-new"><h2 id="h-new">Nova busca</h2>
<form id="f">
  <div class="ww">
    <div class="pick"><label for="what">O quê</label><div class="box">
      <div class="search"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
        stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
        <input id="what" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="what-opts"
          autocomplete="off" placeholder="ex.: Dentists, Cafe"></div>
      <ul class="opts" id="what-opts" role="listbox" aria-label="Tipos de negócio" hidden></ul></div>
      <div class="row tags" id="whats"></div></div>
    <div class="pick"><label for="where">Onde</label><div class="box">
      <div class="search"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
        stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/>
        <circle cx="12" cy="9.5" r="2.5"/></svg>
        <input id="where" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="where-opts"
          autocomplete="off" placeholder="ex.: São Paulo"></div>
      <ul class="opts" id="where-opts" role="listbox" aria-label="Cidades" hidden></ul></div>
      <div class="row tags" id="wheres"></div></div>
  </div>
  <p class="hint soft">Escolha nas listas; adicione quantos quiser. Cada tipo de negócio é buscado em cada cidade, um job por cidade.</p>
  <fieldset class="collect"><legend>Coletar</legend>
    <label class="chip"><input type="checkbox" id="email" checked> E-mails</label>
    <div class="collect-choice">
      <label class="chip"><input type="checkbox" id="socials" checked> Redes sociais</label>
      <button type="button" class="info-button" popovertarget="socials-help"
        aria-label="Sobre redes sociais e velocidade da coleta"
        title="Busca links de redes sociais nos sites das empresas. Verificar sites pode deixar a coleta mais lenta."><span aria-hidden="true">!</span></button>
    </div>
    <div class="collect-choice">
      <label class="chip"><input type="checkbox" id="browser-sites"> Renderizar sites (Playwright)</label>
      <button type="button" class="info-button" popovertarget="browser-help"
        aria-label="Sobre renderização de sites e velocidade da coleta"
        title="Tenta novamente os sites com um navegador. Pode deixar a coleta mais lenta; ative só quando necessário."><span aria-hidden="true">!</span></button>
    </div>
    <div id="socials-help" class="info-note" popover role="note" aria-label="Coleta de redes sociais">
      <strong>Redes sociais</strong>
      <p>Encontra links de perfis do Instagram, Facebook, LinkedIn, TikTok, YouTube e X no site de cada empresa.</p>
      <p>Verificar sites pode deixar a coleta mais lenta em comparação com coletar apenas os dados do Maps. Páginas já baixadas para e-mails são reaproveitadas.</p>
      <p>Desative esta opção quando não precisar de redes sociais.</p>
    </div>
    <div id="browser-help" class="info-note" popover role="note" aria-label="Velocidade da renderização de sites">
      <strong>Renderizar sites</strong>
      <p>Tenta abrir os sites novamente quando a verificação rápida não encontra e-mails nem links de redes sociais.</p>
      <p>Isso pode deixar a coleta mais lenta. As tentativas com navegador compartilham um limite de 30 segundos por job, mais o tempo de encerramento. Deixe desativado para a execução mais rápida.</p>
    </div>
  </fieldset>
  <details><summary>Localização e idioma</summary><div class="body">
    <p class="wide soft">Cada job centraliza o mapa na sua cidade.</p>
    <label for="zoom">Zoom<input id="zoom" type="number" min="1" max="21" value="15"></label>
    <label for="lang">Idioma<input id="lang" value="pt" maxlength="2" pattern="[A-Za-z]{{2}}"></label>
    <label for="country"><span>País <span class="soft">opcional</span></span><input id="country" maxlength="2" pattern="[A-Za-z]{{2}}" placeholder="o da cidade"></label>
  </div></details>
  <details><summary>Opções avançadas</summary><div class="body">
    <label for="depth">Profundidade<input id="depth" type="number" min="1" max="1000" value="5">
      <span class="soft">Cerca de 20 lugares por nível.</span></label>
    <label for="max_time">Tempo limite, em segundos<input id="max_time" type="number" min="1" max="86400" value="600"></label>
    <label for="reviews">Avaliações por lugar<input id="reviews" type="number" min="0" max="5" value="0">
      <span class="soft">0 a 5; cerca de 2–4 s extras por lugar.</span></label>
    <label class="chip wide"><input type="checkbox" id="verify"> Verificar o domínio de cada e-mail (registro MX) e descartar os que não existem</label>
  </div></details>
  <details><summary>Proxies</summary><div class="body">
    <label class="wide" for="proxies">Um por linha
      <textarea id="proxies" rows="3" autocomplete="off" placeholder="ex.: http://usuario:senha@proxy.exemplo.com:8000"></textarea>
      <span class="soft">http:// ou https://, com ou sem usuario:senha; socks5:// sem login. As buscas alternam entre eles,
      e se o Google recusar uma, ela tenta o próximo. Senhas aparecem como ***.</span></label>
  </div></details>
  <div class="go"><button class="primary" id="go">Iniciar busca</button><p id="msg" role="status" aria-live="polite"></p></div>
  <label id="keybox" for="key" hidden>Chave da API (SCRAPER_API_KEY)<input id="key" type="password" autocomplete="off"></label>
</form></section>
<section aria-labelledby="h-jobs"><h2 id="h-jobs">Jobs</h2>
<div class="scroll"><table><thead><tr><th>Busca</th><th>Criado em</th><th>Status</th><th>Resultados</th></tr></thead>
<tbody id="jobs"></tbody></table></div></section>
</div>
<div id="panel-analytics" role="tabpanel" aria-labelledby="tab-analytics" hidden>
<section aria-labelledby="h-an">
  <h2 id="h-an">Análise de Leads</h2>
  <div class="an-bar">
    <label class="an-select" for="an-job">Escopo da análise
      <select id="an-job"><option value="__all__">Todos os jobs (visão geral)</option></select>
    </label>
    <div class="an-actions">
      <button type="button" id="an-refresh">Atualizar dados</button>
      <button type="button" id="an-export" hidden>Baixar Leads CSV</button>
    </div>
  </div>
  <div id="an-status" class="soft" style="margin-top:12px" role="status" aria-live="polite"></div>
  <div id="an-content"></div>
</section>
</div>
</main>
<script nonce="{nonce}">
const $ = id => document.getElementById(id);
let key = ''; try {{ key = localStorage.getItem('gmskit-key') || ''; }} catch (e) {{}}
$('key').value = key;
$('key').addEventListener('change', () => {{ key = $('key').value; try {{ localStorage.setItem('gmskit-key', key); }} catch (e) {{}} load(); }});
function api(method, path, body) {{
  const h = {{}}; if (key) h['X-API-Key'] = key; if (body) h['Content-Type'] = 'application/json';
  return fetch(path, {{method, headers: h, body: body ? JSON.stringify(body) : undefined}}).then(r => {{
    if (r.status === 401) {{ $('keybox').hidden = false; throw new Error('Este engine exige uma chave de API: informe abaixo.'); }}
    return r;
  }});
}}
function say(t, kind) {{ $('msg').textContent = t; $('msg').className = kind || ''; }}
function cell(tr, text, cls) {{ const td = document.createElement('td'); td.textContent = text; if (cls) td.className = cls; tr.appendChild(td); return td; }}
function button(td, label, fn) {{ const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.addEventListener('click', fn); td.appendChild(b); }}
async function download(j, fmt) {{
  const r = await api('GET', '/api/v1/jobs/' + j.ID + '/download' + (fmt === 'csv' ? '' : '?format=' + fmt));
  if (!r.ok) return say('Ainda não há resultados para este job.', 'bad');
  const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob());
  a.download = fileName(j) + (fmt === 'leads' ? '-leads.csv' : '.' + fmt); document.body.appendChild(a); a.click(); a.remove();
}}
function fileName(j) {{  // "bakery-in-portland-or-c063a815": after the search, plus the job id's start
  const s = (j.Name || '').normalize('NFKD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);
  return (s || 'results') + '-' + j.ID.slice(0, 8);
}}
const LABEL = {{pending: 'aguardando', working: 'em andamento', ok: 'concluído', failed: 'falhou'}};
function progress(j) {{
  const p = j.Progress || {{}}, name = LABEL[j.Status] || j.Status;
  if (j.Status === 'pending') return p.keywords_done ? name + ' (retoma na busca ' + (p.keywords_done + 1) + ')' : name;
  if (j.Status !== 'working') return name + (p.places ? ' · ' + p.places + ' lugares' : '');
  const stage = {{search: 'busca ' + Math.min(p.keywords_done + 1, p.keywords_total) + ' de ' + p.keywords_total,
    reviews: 'lendo avaliações' + (p.reviews_total ? ' ' + p.reviews_done + ' de ' + p.reviews_total : ''),
    websites: 'verificando sites'}}[p.stage] || p.stage || '';
  return name + ' · ' + stage + ' · ' + (p.places || 0) + ' lugares';
}}
async function remove(j) {{
  if (!confirm('Excluir este job e seus resultados?')) return;
  const r = await api('DELETE', '/api/v1/jobs/' + j.ID); say(r.ok ? 'Excluído.' : 'Não foi possível excluir.', r.ok ? 'ok' : 'bad'); load();
}}
async function load() {{
  try {{
    const list = await (await api('GET', '/api/v1/jobs')).json() || [];
    const tb = $('jobs'); tb.replaceChildren();
    for (const j of list) {{
      const tr = document.createElement('tr');
      const name = cell(tr, j.Name); if (j.Error) {{ const s = document.createElement('div'); s.className = 'note'; s.textContent = j.Error; name.appendChild(s); }}
      const when = new Date(j.Date);  // shown in this computer's time zone
      cell(tr, isNaN(when) ? j.Date : when.toLocaleString('pt-BR', {{dateStyle: 'medium', timeStyle: 'short'}}), 'when');
      const st = cell(tr, ''), s = document.createElement('div');
      const [word, ...more] = progress(j).split(' · ');
      s.className = 'state ' + j.Status; s.textContent = word; st.appendChild(s);
      if (more.length) {{ const c = document.createElement('div'); c.className = 'count'; c.textContent = more.join(' · '); st.appendChild(c); }}
      if (j.Status === 'working') {{
        const bar = document.createElement('progress'); bar.max = 100; bar.value = (j.Progress || {{}}).percent || 0;
        bar.setAttribute('aria-label', 'Progresso de ' + j.Name); st.appendChild(bar);
      }}
      const act = cell(tr, ''), row = document.createElement('div'); row.className = 'row'; act.appendChild(row);
      if (j.Status !== 'pending' || (j.Progress || {{}}).places) {{
        const anBtn = document.createElement('button'); anBtn.type = 'button'; anBtn.className = 'analyze-btn';
        anBtn.textContent = 'Analisar'; anBtn.addEventListener('click', () => openAnalytics(j.ID)); row.appendChild(anBtn);
        button(row, 'Leads CSV', () => download(j, 'leads')); button(row, 'CSV Completo', () => download(j, 'csv')); button(row, 'JSON', () => download(j, 'json'));
      }}
      button(row, 'Excluir', () => remove(j));
      tb.appendChild(tr);
    }}
    if (!list.length) {{ const tr = document.createElement('tr'); cell(tr, 'Nenhum job ainda. Inicie uma busca acima.', 'soft').colSpan = 4; tb.appendChild(tr); }}
    syncAnalyticsJobs(list);
  }} catch (e) {{ say(e.message, 'bad'); }}
}}
let allJobs = [], selectedJobId = '__all__', activeTab = 'main', analyticsCache = new Map();
function switchTab(tab) {{
  activeTab = tab === 'analytics' ? 'analytics' : 'main';
  $('tab-main').setAttribute('aria-selected', String(activeTab === 'main'));
  $('tab-analytics').setAttribute('aria-selected', String(activeTab === 'analytics'));
  $('panel-main').hidden = activeTab !== 'main';
  $('panel-analytics').hidden = activeTab !== 'analytics';
  try {{ history.replaceState(null, '', activeTab === 'analytics' ? '#analises' : '#busca'); }} catch (e) {{}}
  if (activeTab === 'analytics') renderAnalytics(false);
}}
function openAnalytics(jobId) {{
  selectedJobId = jobId || '__all__';
  if ($('an-job')) $('an-job').value = selectedJobId;
  switchTab('analytics');
}}
$('tab-main').addEventListener('click', () => switchTab('main'));
$('tab-analytics').addEventListener('click', () => switchTab('analytics'));
$('an-job').addEventListener('change', () => {{ selectedJobId = $('an-job').value; renderAnalytics(false); }});
$('an-refresh').addEventListener('click', () => {{ analyticsCache.clear(); renderAnalytics(true); }});
$('an-export').addEventListener('click', () => {{
  const j = allJobs.find(x => x.ID === selectedJobId);
  if (j) download(j, 'leads');
}});
function syncAnalyticsJobs(list) {{
  allJobs = list || [];
  const withData = allJobs.filter(j => j.Status !== 'pending' || (j.Progress || {{}}).places);
  $('an-count').textContent = String(withData.length);
  const sel = $('an-job'), prev = selectedJobId;
  sel.replaceChildren();
  const optAll = document.createElement('option'); optAll.value = '__all__';
  optAll.textContent = 'Todos os jobs — visão geral (' + allJobs.length + ')'; sel.appendChild(optAll);
  for (const j of withData) {{
    const o = document.createElement('option'); o.value = j.ID;
    const p = (j.Progress || {{}}).places || 0;
    o.textContent = j.Name + (p ? ' (' + p + ' lugares)' : '');
    sel.appendChild(o);
  }}
  if (prev !== '__all__' && withData.some(j => j.ID === prev)) sel.value = prev;
  else {{ selectedJobId = '__all__'; sel.value = '__all__'; }}
  $('an-export').hidden = selectedJobId === '__all__';
  if (activeTab === 'analytics' && selectedJobId === '__all__') renderOverview();
}}
function pct(part, total) {{ return total ? Math.round((part / total) * 100) : 0; }}
function makeEl(tag, cls, text) {{
  const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e;
}}
function makeKpiStrip(items) {{
  const strip = makeEl('div', 'kpi-strip');
  for (const it of items) {{
    const box = makeEl('div', 'kpi');
    box.append(makeEl('span', 'kpi-label', it.label), makeEl('span', 'kpi-val' + (it.accent ? ' accent' : ''), it.val), makeEl('span', 'kpi-sub', it.sub));
    strip.appendChild(box);
  }}
  return strip;
}}
function makeBarPanel(title, meta, rows, opts) {{
  const panel = makeEl('div', 'an-panel' + (opts && opts.wide ? ' wide' : ''));
  const head = makeEl('div', 'an-panel-head');
  head.append(makeEl('h3', '', title), makeEl('span', 'an-meta', meta || ''));
  panel.appendChild(head);
  const list = makeEl('div', 'bars');
  if (!rows.length) {{
    list.appendChild(makeEl('p', 'soft', 'Sem dados disponíveis para esta métrica.'));
  }} else {{
    for (const r of rows) {{
      const row = makeEl('div', 'bar-row' + (r.onClick ? ' clickable' : ''));
      if (r.onClick) row.addEventListener('click', r.onClick);
      const top = makeEl('div', 'bar-top');
      top.append(makeEl('span', 'bar-name', r.label), makeEl('span', 'bar-num', r.display));
      const track = makeEl('div', 'bar-track'), fill = makeEl('div', 'bar-fill' + (r.tone ? ' ' + r.tone : ''));
      fill.style.width = Math.max(0, Math.min(100, r.pct || 0)) + '%';
      track.appendChild(fill);
      row.append(top, track);
      list.appendChild(row);
    }}
  }}
  panel.appendChild(list);
  return panel;
}}
function renderEmptyAnalytics(title, desc) {{
  const box = makeEl('div', 'an-empty');
  box.append(makeEl('h3', '', title), makeEl('p', '', desc));
  const btn = makeEl('button', 'primary', 'Ir para Nova busca');
  btn.type = 'button'; btn.addEventListener('click', () => switchTab('main'));
  box.appendChild(btn);
  $('an-content').replaceChildren(box);
}}
function renderOverview() {{
  $('an-status').textContent = '';
  $('an-export').hidden = true;
  if (!allJobs.length) return renderEmptyAnalytics('Nenhuma busca realizada ainda', 'Inicie sua primeira busca na aba principal para visualizar gráficos de cobertura, notas e categorias aqui.');
  const totalPlaces = allJobs.reduce((acc, j) => acc + ((j.Progress || {{}}).places || 0), 0);
  const doneCount = allJobs.filter(j => j.Status === 'ok').length;
  const workingCount = allJobs.filter(j => j.Status === 'working').length;
  const failedCount = allJobs.filter(j => j.Status === 'failed').length;
  const avgPlaces = allJobs.length ? Math.round(totalPlaces / allJobs.length) : 0;
  const wrap = document.createDocumentFragment();
  wrap.appendChild(makeKpiStrip([
    {{label: 'Total de Jobs', val: String(allJobs.length), sub: doneCount + ' concluídos', accent: true}},
    {{label: 'Lugares coletados', val: totalPlaces.toLocaleString('pt-BR'), sub: 'média de ' + avgPlaces + '/job'}},
    {{label: 'Taxa de sucesso', val: pct(doneCount, allJobs.length) + '%', sub: failedCount + ' com falha'}},
    {{label: 'Em andamento', val: String(workingCount), sub: allJobs.filter(j => j.Status === 'pending').length + ' aguardando'}}
  ]));
  const grid = makeEl('div', 'an-grid');
  const maxPlaces = Math.max(1, ...allJobs.map(j => (j.Progress || {{}}).places || 0));
  const jobRows = allJobs.slice(0, 12).map(j => {{
    const p = (j.Progress || {{}}).places || 0;
    return {{label: j.Name, display: p.toLocaleString('pt-BR') + ' lugares · ' + (LABEL[j.Status] || j.Status),
      pct: Math.round((p / maxPlaces) * 100), tone: j.Status === 'failed' ? 'bad' : (j.Status === 'working' ? 'tag' : ''),
      onClick: (j.Status !== 'pending' || p) ? () => openAnalytics(j.ID) : null}};
  }});
  grid.appendChild(makeBarPanel('Lugares coletados por job', 'clique em um job para detalhar', jobRows, {{wide: true}}));
  const statusRows = [
    {{label: 'Concluídos', display: doneCount + ' (' + pct(doneCount, allJobs.length) + '%)', pct: pct(doneCount, allJobs.length), tone: ''}},
    {{label: 'Em andamento', display: workingCount + ' (' + pct(workingCount, allJobs.length) + '%)', pct: pct(workingCount, allJobs.length), tone: 'tag'}},
    {{label: 'Aguardando', display: allJobs.filter(j => j.Status === 'pending').length + ' (' + pct(allJobs.filter(j => j.Status === 'pending').length, allJobs.length) + '%)', pct: pct(allJobs.filter(j => j.Status === 'pending').length, allJobs.length), tone: 'soft'}},
    {{label: 'Com falha', display: failedCount + ' (' + pct(failedCount, allJobs.length) + '%)', pct: pct(failedCount, allJobs.length), tone: 'bad'}}
  ];
  grid.appendChild(makeBarPanel('Status dos jobs', allJobs.length + ' no total', statusRows));
  wrap.appendChild(grid);
  $('an-content').replaceChildren(wrap);
}}
async function renderAnalytics(force) {{
  if (selectedJobId === '__all__') return renderOverview();
  const job = allJobs.find(j => j.ID === selectedJobId);
  if (!job) return renderOverview();
  $('an-export').hidden = false;
  $('an-status').textContent = 'Carregando dados de "' + job.Name + '"…';
  try {{
    let rows = !force && analyticsCache.get(selectedJobId);
    if (!rows) {{
      const r = await api('GET', '/api/v1/jobs/' + selectedJobId + '/download?format=json');
      if (!r.ok) {{
        $('an-status').textContent = '';
        return renderEmptyAnalytics('Sem resultados ainda', 'Este job ainda não gerou registros. Aguarde a coleta avançar e clique em Atualizar dados.');
      }}
      rows = await r.json();
      if (job.Status === 'ok' || job.Status === 'failed') analyticsCache.set(selectedJobId, rows);
    }}
    $('an-status').textContent = '';
    if (!Array.isArray(rows) || !rows.length) return renderEmptyAnalytics('Nenhum lugar encontrado', 'Esta busca terminou sem registros para analisar.');
    const n = rows.length;
    const has = f => rows.filter(r => (r[f] || '').trim()).length;
    const withPhone = has('phone'), withEmail = has('emails'), withSite = has('website'), noSite = n - withSite;
    const socialsKeys = [['instagram', 'Instagram'], ['facebook', 'Facebook'], ['linkedin', 'LinkedIn'], ['tiktok', 'TikTok'], ['youtube', 'YouTube'], ['x', 'X (Twitter)']];
    const withAnySocial = rows.filter(r => socialsKeys.some(([k]) => (r[k] || '').trim())).length;
    const ratings = rows.map(r => parseFloat(String(r.review_rating || '').replace(',', '.'))).filter(v => !isNaN(v) && v > 0);
    const avgRating = ratings.length ? (ratings.reduce((a, b) => a + b, 0) / ratings.length).toFixed(2).replace('.', ',') : '—';
    const totalReviews = rows.reduce((a, r) => a + (parseInt(String(r.review_count || '').replace(/\\D+/g, ''), 10) || 0), 0);
    const wrap = document.createDocumentFragment();
    wrap.appendChild(makeKpiStrip([
      {{label: 'Total de lugares', val: n.toLocaleString('pt-BR'), sub: job.Name.slice(0, 28), accent: true}},
      {{label: 'Com telefone', val: pct(withPhone, n) + '%', sub: withPhone + ' de ' + n}},
      {{label: 'Com e-mail', val: pct(withEmail, n) + '%', sub: withEmail + ' de ' + n}},
      {{label: 'Sem site (oportunidade)', val: pct(noSite, n) + '%', sub: noSite + ' empresas'}},
      {{label: 'Nota média', val: avgRating, sub: totalReviews.toLocaleString('pt-BR') + ' avaliações'}}
    ]));
    const grid = makeEl('div', 'an-grid');
    grid.appendChild(makeBarPanel('Completude de contato', n + ' empresas', [
      {{label: 'Telefone', display: withPhone + ' (' + pct(withPhone, n) + '%)', pct: pct(withPhone, n), tone: ''}},
      {{label: 'Website', display: withSite + ' (' + pct(withSite, n) + '%)', pct: pct(withSite, n), tone: 'alt'}},
      {{label: 'Redes sociais (ao menos 1)', display: withAnySocial + ' (' + pct(withAnySocial, n) + '%)', pct: pct(withAnySocial, n), tone: 'alt'}},
      {{label: 'E-mail', display: withEmail + ' (' + pct(withEmail, n) + '%)', pct: pct(withEmail, n), tone: ''}},
      {{label: 'Sem site (potencial venda)', display: noSite + ' (' + pct(noSite, n) + '%)', pct: pct(noSite, n), tone: 'tag'}}
    ]));
    const b45 = ratings.filter(v => v >= 4.5).length, b40 = ratings.filter(v => v >= 4.0 && v < 4.5).length,
      b35 = ratings.filter(v => v >= 3.5 && v < 4.0).length, bLow = ratings.filter(v => v < 3.5).length, bNone = n - ratings.length;
    grid.appendChild(makeBarPanel('Distribuição de avaliações', ratings.length + ' com nota', [
      {{label: '4,5 a 5,0 estrelas', display: b45 + ' (' + pct(b45, n) + '%)', pct: pct(b45, n), tone: ''}},
      {{label: '4,0 a 4,4 estrelas', display: b40 + ' (' + pct(b40, n) + '%)', pct: pct(b40, n), tone: 'alt'}},
      {{label: '3,5 a 3,9 estrelas', display: b35 + ' (' + pct(b35, n) + '%)', pct: pct(b35, n), tone: 'tag'}},
      {{label: 'Abaixo de 3,5', display: bLow + ' (' + pct(bLow, n) + '%)', pct: pct(bLow, n), tone: 'bad'}},
      {{label: 'Sem avaliação', display: bNone + ' (' + pct(bNone, n) + '%)', pct: pct(bNone, n), tone: 'soft'}}
    ]));
    const catMap = new Map();
    for (const r of rows) {{
      const c = (r.category || '').trim() || 'Sem categoria';
      catMap.set(c, (catMap.get(c) || 0) + 1);
    }}
    const topCats = [...catMap.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8);
    const maxCat = topCats.length ? topCats[0][1] : 1;
    grid.appendChild(makeBarPanel('Principais categorias', catMap.size + ' únicas', topCats.map(([c, cnt]) => ({{
      label: c, display: cnt + ' (' + pct(cnt, n) + '%)', pct: Math.round((cnt / maxCat) * 100), tone: ''
    }}))));
    const socialRows = socialsKeys.map(([k, lbl]) => {{
      const cnt = has(k);
      return {{label: lbl, display: cnt + ' (' + pct(cnt, n) + '%)', pct: pct(cnt, n), tone: 'alt'}};
    }});
    grid.appendChild(makeBarPanel('Presença em redes sociais', withAnySocial + ' com perfil', socialRows));
    wrap.appendChild(grid);
    $('an-content').replaceChildren(wrap);
  }} catch (e) {{
    $('an-status').textContent = '';
    say(e.message, 'bad');
  }}
}}
if (location.hash === '#analises') switchTab('analytics');
const TYPES = {types};
const whats = [], wheres = [];  // picked business types, picked cities {{label, lat, lon, country}}
function tags(box, list) {{  // each pick is a button; pressing it removes the pick
  box.replaceChildren();
  list.forEach((v, i) => {{
    const b = document.createElement('button'), text = v.label || v; b.type = 'button'; b.className = 'tag';
    b.textContent = text + ' ×'; b.setAttribute('aria-label', 'Remover ' + text);
    b.addEventListener('click', () => {{ list.splice(i, 1); tags(box, list); }}); box.appendChild(b);
  }});
}}
function combo(input, box, source, choose) {{  // a box that takes only picks from its own list: arrows move, Enter or a click picks
  let items = [], active = -1, stale = false;
  function show(list) {{
    items = list; active = list.length ? 0 : -1; stale = false; box.replaceChildren();
    list.forEach((it, i) => {{
      const li = document.createElement('li'); li.id = box.id + '-' + i; li.setAttribute('role', 'option'); li.textContent = it.label;
      li.addEventListener('mousedown', ev => {{ ev.preventDefault(); pick(i); }}); box.appendChild(li);
    }});
    mark(); box.hidden = !list.length; input.setAttribute('aria-expanded', String(!box.hidden));
  }}
  function mark() {{
    [...box.children].forEach((li, i) => li.setAttribute('aria-selected', String(i === active)));
    if (active < 0) return input.removeAttribute('aria-activedescendant');
    input.setAttribute('aria-activedescendant', box.id + '-' + active); box.children[active].scrollIntoView({{block: 'nearest'}});
  }}
  function pick(i) {{ choose(items[i]); input.value = ''; say('', ''); source('', show); }}
  input.addEventListener('input', () => {{  // the list shown belongs to the old text until the source answers
    items = []; active = -1; stale = true; mark(); if ($('msg').className === 'bad') say('', ''); source(input.value.trim(), show); }});
  input.addEventListener('focus', () => source(input.value.trim(), show));
  input.addEventListener('blur', () => show([]));
  input.addEventListener('keydown', ev => {{
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {{
      ev.preventDefault(); if (!items.length) return;
      active = (active + (ev.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length; mark();
    }} else if (ev.key === 'Enter') {{  // never submits the form
      ev.preventDefault();
      if (active >= 0) pick(active);
      else if (input.value.trim() && !stale) say('"' + input.value.trim() + '" não está na lista. Digite algumas letras e selecione uma opção.', 'bad');
    }} else if (ev.key === 'Escape') show([]);
  }});
}}
combo($('what'), $('what-opts'), (q, show) => {{  // names that start with q first, then the rest; 50 at most
  q = q.toLowerCase();
  const hit = TYPES.filter(t => t.toLowerCase().includes(q)), first = hit.filter(t => t.toLowerCase().startsWith(q));
  show(first.concat(hit.filter(t => !first.includes(t))).slice(0, 50).map(t => ({{label: t}})));
}}, t => {{ if (!whats.includes(t.label)) whats.push(t.label); tags($('whats'), whats); }});
(function () {{  // What also offers Google's own category names, cached for 30 days, as text only
  const key = 'gmskit-categories', month = 30 * 86400000, base = s => s.toLowerCase().replace(/s$/, '');
  function add(names) {{  // after the kit's own list; "Dentist" is dropped when "Dentists" is there
    const have = new Set(TYPES.map(base));
    for (const n of names) if (!have.has(base(n))) {{ have.add(base(n)); TYPES.push(n); }}
  }}
  try {{
    const c = JSON.parse(localStorage.getItem(key) || 'null');
    if (c && Date.now() - c.t < month && Array.isArray(c.names)) return add(c.names);
  }} catch (e) {{}}
  fetch('{categories}', {{credentials: 'omit'}}).then(r => r.ok ? r.text() : '').then(t => {{
    const names = t.split('\\n').map(s => s.trim()).filter(s => s && s.length <= 80).slice(0, 5000);
    if (!names.length) return;
    add(names);
    try {{ localStorage.setItem(key, JSON.stringify({{t: Date.now(), names}})); }} catch (e) {{}}
  }}).catch(() => {{}});
}})();
let timer = 0;
combo($('where'), $('where-opts'), (q, show) => {{  // the biggest cities that start with q; nothing typed, the biggest US ones
  clearTimeout(timer);
  timer = setTimeout(async () => {{
    try {{
      const r = await api('GET', '/api/v1/cities?q=' + encodeURIComponent(q)); if (!r.ok) return;
      const found = await r.json();
      if (q === $('where').value.trim() && document.activeElement === $('where')) show(found);  // else a newer lookup is coming
    }} catch (e) {{ say(e.message, 'bad'); }}
  }}, 120);
}}, c => {{ if (!wheres.some(w => w.label === c.label)) wheres.push(c); tags($('wheres'), wheres); }});
$('f').addEventListener('submit', async ev => {{
  ev.preventDefault();
  for (const box of [$('what'), $('where')]) if (box.value.trim()) {{ box.focus();
    return say('"' + box.value.trim() + '" ainda não foi selecionado. Selecione na lista ou limpe o campo.', 'bad'); }}
  if (!whats.length || !wheres.length) {{ (whats.length ? $('where') : $('what')).focus();
    return say('Selecione pelo menos um tipo de negócio e uma cidade nas listas.', 'bad'); }}
  const proxies = $('proxies').value.split('\\n').map(s => s.trim()).filter(Boolean);
  const go = $('go'); go.disabled = true; go.textContent = 'Iniciando…';
  let started = 0;
  try {{
    for (const c of wheres) {{  // one job per city, its map centred on that city
      const keywords = whats.map(w => w + ' in ' + c.label);
      const body = {{name: Array.from(keywords[0] + (keywords.length > 1 ? ' +' + (keywords.length - 1) + ' mais' : '')).slice(0, 200).join(''),
        keywords, lang: $('lang').value.trim().toLowerCase(), country: $('country').value.trim().toLowerCase() || c.country.toLowerCase(),
        lat: c.lat, lon: c.lon, zoom: +$('zoom').value || 15, depth: +$('depth').value, max_time: +$('max_time').value,
        email: $('email').checked, socials: $('socials').checked, browser_sites: $('browser-sites').checked, verify_emails: $('verify').checked,
        reviews_max: +$('reviews').value || 0}};
      if (proxies.length) body.proxies = proxies;
      const r = await api('POST', '/api/v1/jobs', body), d = await r.json();
      if (!r.ok) return say('Não iniciado' + (started ? ' após ' + started + ' job(s)' : '') + ': ' + d.message, 'bad');
      started++;
    }}
    say(started === 1 ? 'Iniciado! A busca roda em segundo plano e a lista abaixo atualiza automaticamente.'
      : 'Iniciados ' + started + ' jobs, um por cidade. Eles rodam em sequência e a lista abaixo atualiza automaticamente.', 'ok');
  }} catch (e) {{ say(e.message, 'bad'); }}
  finally {{ go.disabled = false; go.textContent = 'Iniciar busca'; load(); }}
}});
load(); setInterval(load, 3000);
(function () {{  // update notice: GitHub's latest release once a day, shown only when it is newer than this copy
  const key = 'gmskit-update', day = 86400000, mine = '{version}';
  const num = v => (String(v).replace(/^v/, '').split('.').slice(0, 3).map(x => parseInt(x, 10) || 0));
  const newer = (a, b) => {{ const x = num(a), y = num(b); for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i]; return false; }};
  function show(tag) {{
    if (!/^v?\d+\.\d+\.\d+/.test(tag || '') || !newer(tag, mine)) return;
    $('up-v').textContent = String(tag).replace(/^v/, '').slice(0, 20);
    $('up-link').href = '{repo}/releases/tag/' + encodeURIComponent(tag);
    $('update').hidden = false;
  }}
  try {{
    const c = JSON.parse(localStorage.getItem(key) || 'null');
    if (c && Date.now() - c.t < day) return show(c.tag);
  }} catch (e) {{}}
  fetch('{releases}', {{cache: 'no-store', credentials: 'omit', headers: {{Accept: 'application/vnd.github+json'}}}})
    .then(r => r.ok ? r.json() : null).then(d => {{
      if (!d || typeof d.tag_name !== 'string') return;
      show(d.tag_name);
      try {{ localStorage.setItem(key, JSON.stringify({{t: Date.now(), tag: d.tag_name}})); }} catch (e) {{}}
    }}).catch(() => {{}});
}})();
(function () {{  // sponsor tiles: only the entries Mahan marks "ui": true in sponsors.json, as text, https links only
  const box = $('sponsors'), grid = $('sp-grid'), key = 'gmskit-sponsors', day = 86400000;
  $('sp-close').addEventListener('click', () => {{ box.hidden = true; }});  // as gosom: hidden until the page reloads
  const svg = (tag, attrs) => {{ const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]); return e; }};
  function render(list) {{
    const shown = Array.isArray(list) ? list.filter(s => s && s.ui === true && typeof s.name === 'string' && s.name.trim()
      && typeof s.url === 'string' && s.url.startsWith('https://')).slice(0, 4) : [];
    if (!shown.length) return;
    grid.replaceChildren();
    for (const s of shown) {{
      const a = document.createElement('a'), mark = document.createElement('span'), body = document.createElement('span');
      a.className = 'sp'; a.href = s.url; a.target = '_blank'; a.rel = 'noopener noreferrer sponsored';
      mark.className = 'sp-mark'; mark.setAttribute('aria-hidden', 'true'); mark.textContent = s.name.trim()[0].toUpperCase();
      if (/^#[0-9a-f]{{6}}$/i.test(s.color || '')) {{  // the sponsor's own colour, with ink or white for contrast
        const n = parseInt(s.color.slice(1), 16), lum = (0.299 * (n >> 16) + 0.587 * (n >> 8 & 255) + 0.114 * (n & 255)) / 255;
        mark.style.setProperty('--brand', s.color); mark.style.color = lum > .6 ? '#17191c' : '#fff';
      }}
      const b = document.createElement('b'); b.textContent = s.name.slice(0, 40);
      body.className = 'sp-body'; body.appendChild(b);
      if (typeof s.tagline === 'string' && s.tagline.trim()) {{
        const t = s.tagline.trim().slice(0, 120), line = document.createElement('span');
        line.className = 'sp-line'; line.textContent = t[0].toUpperCase() + t.slice(1); body.appendChild(line);
      }}
      const go = svg('svg', {{width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
        'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', class: 'sp-go', 'aria-hidden': 'true'}});
      go.appendChild(svg('path', {{d: 'M7 17L17 7M8 7h9v9'}}));
      a.append(mark, body, go); grid.appendChild(a);
    }}
    grid.hidden = $('sp-head').hidden = false;
  }}
  try {{
    const c = JSON.parse(localStorage.getItem(key) || 'null');
    if (c && Date.now() - c.t < day) return render(c.list);
  }} catch (e) {{}}
  fetch('{sponsors}', {{cache: 'no-store', credentials: 'omit'}}).then(r => r.ok ? r.json() : null).then(d => {{
    if (!d || !Array.isArray(d.sponsors)) return;
    render(d.sponsors);
    try {{ localStorage.setItem(key, JSON.stringify({{t: Date.now(), list: d.sponsors}})); }} catch (e) {{}}
  }}).catch(() => {{}});
}})();
</script></body></html>"""

PAGE = ui.PAGE


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "gmskit-engine"
    sys_version = ""
    timeout = 30  # a client that stalls mid-body or idles on keep-alive would otherwise pin a thread for good

    def log_message(self, fmt, *args):  # errors are logged by reply(); polls would flood the log
        pass

    def cors_headers(self):
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if not origin:
            return []
        cors = getattr(self.server, "cors_origins", set())
        if "*" in cors or origin.lower() in cors:
            h = [
                ("Access-Control-Allow-Origin", origin),
                ("Vary", "Origin"),
                ("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS"),
                ("Access-Control-Allow-Headers", "Authorization, Content-Type, X-API-Key"),
            ]
            if getattr(self.server, "cors_credentials", True):
                h.append(("Access-Control-Allow-Credentials", "true"))
            return h
        return []

    def reply(self, code, body=b"", ctype="application/json", headers=()):
        if ctype == "application/json":
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Engine", MARK)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for k, v in self.cors_headers():
            self.send_header(k, v)
        for k, v in headers:
            self.send_header(k, v)
        if self.close_connection:  # tell the client too, so it never reuses the socket
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        if code >= 400:
            log(f"{self.command} {self.path.split('?')[0]!r} -> {code}")  # repr: no control characters in the log

    def do_OPTIONS(self):
        if self.cors_headers():
            return self.reply(204, b"", "text/plain; charset=utf-8")
        return self.fail(403, "origem não permitida pelo CORS")

    def fail(self, code, message):
        if self.command != "GET":  # a refused POST or DELETE may leave its body unread on the socket
            self.close_connection = True
        self.reply(code, {"code": code, "message": message})

    def extract_jwt(self):
        auth_hdr = (self.headers.get("Authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer "):
            return auth_hdr[7:].strip()
        raw = self.headers.get("Cookie", "")
        if not raw:
            return ""
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return ""
        morsel = jar.get(getattr(self.server, "cookie_name", SESSION_COOKIE))
        return morsel.value if morsel else ""

    def current_session(self):
        admin_user = getattr(self.server, "admin_user", "")
        admin_pass = getattr(self.server, "admin_pass", "")
        if not (admin_user and admin_pass):
            return {"username": "local", "name": "Administrador Local", "role": "admin", "exp": 0}
        token = self.extract_jwt()
        if not token:
            return None
        payload = auth.verify_jwt(getattr(self.server, "jwt_secret", ""), token)
        if not payload:
            return None
        uname, role, exp = payload["sub"], payload["role"], int(payload.get("exp") or 0)
        if role == "admin":
            if hmac.compare_digest(uname, admin_user):
                return {"username": admin_user, "name": "Administrador", "role": "admin", "exp": exp}
            return None
        ustore = getattr(self.server, "user_store", None)
        if ustore:
            u = ustore.is_active_user(uname)
            if u:
                return {"username": u["username"], "name": u["name"], "role": u["role"], "id": u["id"], "plan": u["plan"], "exp": exp}
        return None

    def is_authenticated(self):
        return self.current_session() is not None

    def require_admin(self):
        sess = self.current_session()
        if sess and sess.get("role") == "admin":
            return True
        if self.has_valid_api_key():
            return True
        self.fail(403, "Apenas o administrador pode gerenciar usuários.")
        return False

    def has_valid_api_key(self):
        key = self.server.api_key
        if not key:
            return False
        return hmac.compare_digest(self.headers.get("X-API-Key", "").encode("latin-1", "replace"), key.encode())

    def guard(self):
        """Host (DNS rebinding) and Origin (cross-site posts) checks, plus session login and optional API key."""
        path = self.path.split("?")[0]
        if path in ("/healthz", "/api/v1/whatsapp/webhook"):
            return True
        host = self.headers.get("Host", "")
        web_mode = getattr(self.server, "web_mode", False)
        allowed_hosts = getattr(self.server, "allowed_hosts", None)
        host_bare = host.split(":", 1)[0].lower() if not host.startswith("[") else host.split("]", 1)[0].lower() + "]"
        if web_mode:
            if allowed_hosts and "*" not in allowed_hosts:
                if not HOST_OK.match(host) and host_bare not in allowed_hosts and host.lower() not in allowed_hosts:
                    self.close_connection = True
                    self.fail(421, "host não autorizado neste servidor")
                    return False
        else:
            if not HOST_OK.match(host):
                self.close_connection = True
                self.fail(421, "this engine answers to localhost only")
                return False
        origin = self.headers.get("Origin")  # same-host or explicitly allowed CORS origin
        if origin is not None:
            origin_clean = origin.rstrip("/").lower()
            origin_host = origin_clean.split("://", 1)[1] if "://" in origin_clean else ""
            cors = getattr(self.server, "cors_origins", set())
            cors_ok = ("*" in cors) or (origin_clean in cors)
            if web_mode:
                if not cors_ok and (not origin_host or origin_host != host.lower()):
                    self.close_connection = True
                    self.fail(403, "requisições de outras origens não são permitidas")
                    return False
            elif not cors_ok and not (ORIGIN_OK.match(origin) and origin_host == host.lower()):
                self.close_connection = True
                self.fail(403, "requests from other websites are refused")
                return False
        if path in ("/login", "/api/auth/login", "/api/auth/logout"):
            return True
        admin_on = bool(getattr(self.server, "admin_user", "") and getattr(self.server, "admin_pass", ""))
        if admin_on:
            if self.is_authenticated() or self.has_valid_api_key():
                return True
            if self.command in ("GET", "HEAD") and path == "/":
                self.reply(302, b"", "text/plain; charset=utf-8", [("Location", "/login")])
                return False
            self.fail(401, "autenticação necessária")
            return False
        key = self.server.api_key
        if key and path not in ("/", "/healthz") and not self.has_valid_api_key():
            self.fail(401, "missing or wrong X-API-Key")
            return False
        return True

    def body(self):
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            self.close_connection = True
            self.fail(411, "send a Content-Length")
            return _REPLIED
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= MAX_BODY:
            self.close_connection = True
            self.fail(413 if n > MAX_BODY else 400, "the body must be 1 MB or less")
            return _REPLIED
        try:
            return json.loads(self.rfile.read(n) or b"null")
        except (ValueError, RecursionError):  # bad JSON, bad UTF-8, or nested too deep to parse
            self.fail(400, "the body is not valid JSON")
            return _REPLIED

    def evo_webhook_url(self):
        burl = (getattr(self.server, "backend_url", "") or "").strip().rstrip("/")
        if burl.startswith("https://"):
            return f"{burl}/api/v1/whatsapp/webhook"
        return ""

    def ensure_evo_webhook(self, url, key, inst):
        wh = self.evo_webhook_url()
        if not (url and key and inst and wh):
            return
        cache_k = f"{inst}|{wh}"
        with _webhook_lock:
            if cache_k in _webhook_registered:
                return
        if evolution.set_webhook(url, key, inst, wh):
            with _webhook_lock:
                _webhook_registered.add(cache_k)
            log(f"Webhook Evolution API ativado para {inst} -> {wh}")

    def evo_config(self, body=None, create_if_missing=False):
        sess = self.current_session() or {"username": "local"}
        owner = sess["username"]
        b = body if isinstance(body, dict) else {}
        url = str(b.get("api_url") or getattr(self.server, "evo_url", "") or "").strip()
        key = str(b.get("api_key") or getattr(self.server, "evo_key", "") or "").strip()
        prefix = getattr(self.server, "evo_prefix", "mapsleads") or "mapsleads"
        manual = str(b.get("instance") or "").strip()
        if manual:
            inst = manual
        else:
            inst = self.server.store.get_whatsapp_instance(owner)
            if not inst and create_if_missing:
                inst = self.server.store.set_whatsapp_instance(owner, evolution.generate_instance_name(prefix))
        return url, key, inst

    def can_access_job(self, job):
        if not job:
            return False
        if self.has_valid_api_key():
            return True
        sess = self.current_session()
        if not sess:
            return False
        if sess.get("role") == "admin":
            return True
        return (job.get("Owner") or "").lower() == (sess.get("username") or "").lower()

    def download(self, jid, query=""):
        job = self.server.store.get(jid) if JOB_ID.match(jid or "") else None
        if job and not self.can_access_job(job):
            return self.fail(404, "job not found")
        data = self.server.store.read_csv(jid) if job else None
        name = file_name(job if data is not None else None, jid or "")
        if data is None:
            return self.fail(404, "no results for this job (yet)")
        fmt = urllib.parse.parse_qs(query).get("format", ["csv"])[0]
        if fmt == "json":  # the same rows, every value a string, as in the CSV
            rows = list(csv.DictReader(io.StringIO(data.decode("utf-8", "replace"))))
            return self.reply(200, json.dumps(rows, ensure_ascii=False).encode(), "application/json; charset=utf-8",
                              [("Content-Disposition", f'attachment; filename="{name}.json"')])
        if fmt == "leads":
            return self.reply(200, jobs.leads_csv(data), "text/csv; charset=utf-8",
                              [("Content-Disposition", f'attachment; filename="{name}-leads.csv"')])
        if fmt != "csv":
            return self.fail(400, "format must be csv, leads or json")
        self.reply(200, jobs.guard_csv(data), "text/csv; charset=utf-8",  # a spreadsheet opens it: no formulas
                   [("Content-Disposition", f'attachment; filename="{name}.csv"')])

    def do_GET(self):
        if not self.guard():
            return
        path, _, query = self.path.partition("?")
        if path == "/healthz":
            is_prod = bool(getattr(self.server, "is_production", False))
            return self.reply(200, {
                "status": "ok",
                "version": VERSION,
                "is_production": is_prod,
                "environment": "production" if is_prod else "local",
                "frontend_url": getattr(self.server, "frontend_url", ""),
                "backend_url": getattr(self.server, "backend_url", ""),
                "web_mode": getattr(self.server, "web_mode", False),
                "auth_enabled": bool(getattr(self.server, "admin_user", "") and getattr(self.server, "admin_pass", "")),
                "database": getattr(self.server, "db_info", {"configured": False, "name": "web_screpar"}),
            })
        if path == "/api/auth/me":
            admin_on = bool(getattr(self.server, "admin_user", "") and getattr(self.server, "admin_pass", ""))
            sess = self.current_session() or {"username": "local", "name": "Administrador", "role": "admin", "exp": 0}
            exp_ts = int(sess.get("exp") or 0)
            days_left = max(0, int((exp_ts - time.time()) // 86400)) if exp_ts else getattr(self.server, "jwt_expire_days", 180)
            exp_iso = jobs.datetime.fromtimestamp(exp_ts, jobs.timezone.utc).isoformat(timespec="seconds") if exp_ts else ""
            if sess.get("role") != "admin":
                ustore = getattr(self.server, "user_store", None)
                if ustore:
                    ustore.touch_last_login(sess["username"])
            return self.reply(200, {
                "authenticated": True,
                "auth_enabled": admin_on,
                "user": sess["username"],
                "name": sess.get("name", sess["username"]),
                "role": sess.get("role", "cliente"),
                "plan": sess.get("plan", "Admin" if sess.get("role") == "admin" else "Starter"),
                "token_type": "JWT (HS256)",
                "token_expires_at": exp_iso,
                "token_days_left": days_left,
            })
        if path == "/api/v1/users":
            if not self.require_admin():
                return
            ustore = getattr(self.server, "user_store", None)
            return self.reply(200, ustore.list_all() if ustore else [])
        if path == "/api/v1/whatsapp/status":
            qs = urllib.parse.parse_qs(query)
            url, key, inst = self.evo_config({
                "api_url": (qs.get("api_url") or [""])[0],
                "api_key": (qs.get("api_key") or [""])[0],
                "instance": (qs.get("instance") or [""])[0],
            })
            return self.reply(200, evolution.get_status(url, key, inst))
        if path == "/api/v1/whatsapp/sent":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            sent_today = self.server.store.count_whatsapp_sent_today(owner)
            limit = self.server.store.DAILY_DISPATCH_LIMIT
            return self.reply(200, {
                "sent": self.server.store.list_whatsapp_sent(owner),
                "sent_today": sent_today,
                "daily_limit": limit,
                "remaining_today": max(0, limit - sent_today),
            })
        if path == "/api/v1/whatsapp/chats":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            url, key, inst = self.evo_config()
            st = evolution.get_status(url, key, inst) if (url and key and inst) else {"conectado": False}
            if st.get("conectado"):
                threading.Thread(target=self.ensure_evo_webhook, args=(url, key, inst), daemon=True).start()
            sent_map = self.server.store.list_whatsapp_sent(owner)
            db_summaries = self.server.store.list_whatsapp_message_summaries(owner)
            evo_chats = evolution.find_chats(url, key, inst) if st.get("conectado") else []
            contacts_map = evolution.find_contacts(url, key, inst) if st.get("conectado") else {}
            owner_profile = (st.get("perfil") or "").strip().lower()
            owner_ckey = evolution.canonical_phone_key(st.get("numero") or "")
            merged = {}

            def _clean_name(raw_name, digits):
                nm = (raw_name or "").strip()
                if not nm:
                    return ""
                # Nunca deixa o nome do próprio dono da conta WhatsApp vazar para outro contato
                if owner_profile and nm.lower() == owner_profile and evolution.canonical_phone_key(digits) != owner_ckey:
                    return ""
                return nm

            def _get_or_init(digits, default_name="", is_lead=False, job_id="", avatar=""):
                ckey = evolution.canonical_phone_key(digits)
                cinfo = contacts_map.get(ckey) or {}
                contact_name = _clean_name(cinfo.get("name") or "", digits)
                clean_def = _clean_name(default_name, digits)
                # Prioridade: nome oficial do lead (Google Maps) > nome na agenda WhatsApp > pushName recebido > telefone
                eff_name = (clean_def if is_lead else "") or contact_name or clean_def
                eff_avatar = (avatar or "").strip() or cinfo.get("avatar") or ""
                if ckey not in merged:
                    merged[ckey] = {
                        "phone_digits": digits,
                        "phone_display": evolution.format_phone_br(digits),
                        "name": eff_name or evolution.format_phone_br(digits),
                        "avatar": eff_avatar,
                        "is_lead": is_lead,
                        "job_id": job_id,
                        "last_message": "",
                        "last_from_me": True,
                        "timestamp": 0,
                        "unread_count": 0,
                    }
                else:
                    if is_lead:
                        merged[ckey]["is_lead"] = True
                        if job_id:
                            merged[ckey]["job_id"] = job_id
                    if eff_name and (
                        not merged[ckey]["name"]
                        or merged[ckey]["name"] == merged[ckey]["phone_display"]
                        or (owner_profile and merged[ckey]["name"].lower() == owner_profile and ckey != owner_ckey)
                    ):
                        merged[ckey]["name"] = eff_name
                    if eff_avatar and not merged[ckey]["avatar"]:
                        merged[ckey]["avatar"] = eff_avatar
                return merged[ckey]

            for digits, rec in sent_map.items():
                if not evolution.is_individual_phone(digits):
                    continue
                ts = 0
                try:
                    if rec.get("sent_at"):
                        ts = int(jobs.datetime.fromisoformat(rec["sent_at"].replace("Z", "+00:00")).timestamp())
                except Exception:
                    ts = 0
                item = _get_or_init(digits, rec.get("lead_title") or "", is_lead=True, job_id=rec.get("job_id") or "")
                if ts >= item["timestamp"] and rec.get("message"):
                    item["last_message"] = rec["message"]
                    item["last_from_me"] = True
                    item["timestamp"] = ts

            # Inclui todos os contatos individuais (leads disparados + clientes que chamaram direto), sem grupos/canais
            for digits, sm in db_summaries.items():
                if not evolution.is_individual_phone(digits):
                    continue
                item = _get_or_init(digits, sm.get("push_name") or "")
                if sm.get("timestamp", 0) >= item["timestamp"] and sm.get("last_message"):
                    item["last_message"] = sm["last_message"]
                    item["last_from_me"] = bool(sm.get("last_from_me"))
                    item["timestamp"] = int(sm["timestamp"])

            for c in evo_chats:
                d = c["phone_digits"]
                if not evolution.is_individual_phone(d):
                    continue
                item = _get_or_init(d, c.get("name") or "", avatar=c.get("avatar") or "")
                if c.get("timestamp", 0) >= item["timestamp"] and c.get("last_message"):
                    item["last_message"] = c["last_message"]
                    item["last_from_me"] = bool(c.get("last_from_me"))
                    item["timestamp"] = int(c["timestamp"])
                elif c.get("timestamp", 0) > item["timestamp"]:
                    item["timestamp"] = int(c["timestamp"])
                item["unread_count"] = max(item["unread_count"], int(c.get("unread_count") or 0))

            chat_list = sorted(merged.values(), key=lambda x: x["timestamp"], reverse=True)
            tags_map = self.server.store.list_contact_tags(owner)
            tags_by_ckey = {}
            for tp, tlist in tags_map.items():
                tags_by_ckey.setdefault(evolution.canonical_phone_key(tp), []).extend(tlist)
            bl_keys = {evolution.canonical_phone_key(b["phone_digits"]) for b in self.server.store.list_blacklist(owner)}
            for item in chat_list:
                ck = evolution.canonical_phone_key(item["phone_digits"])
                item["tags"] = sorted(set(tags_by_ckey.get(ck, [])))
                item["blacklisted"] = ck in bl_keys
            if st.get("conectado"):
                for item in chat_list[:15]:
                    if not item.get("avatar"):
                        item["avatar"] = evolution.fetch_profile_pic(url, key, inst, item["phone_digits"])
            return self.reply(200, {
                "connected": bool(st.get("conectado")),
                "instance": inst,
                "webhook_url": self.evo_webhook_url(),
                "chats": chat_list,
            })
        if path == "/api/v1/whatsapp/messages":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            qs = urllib.parse.parse_qs(query)
            raw_phone = (qs.get("phone") or [""])[0]
            digits = evolution.normalize_whatsapp_number(raw_phone)
            if not digits:
                return self.fail(400, "Informe o telefone para carregar as mensagens.")
            variants = evolution.phone_variants_br(digits)
            url, key, inst = self.evo_config()
            db_msgs = self.server.store.list_whatsapp_messages(owner, variants)
            evo_msgs = []
            if url and key and inst:
                for v in variants:
                    evo_msgs.extend(evolution.find_messages(url, key, inst, v, limit=80))
            by_id = {}
            for m in db_msgs + evo_msgs:
                mid = str(m.get("id") or "")
                if not mid:
                    continue
                by_id[mid] = m
            msgs = sorted(by_id.values(), key=lambda m: int(m.get("timestamp") or 0))
            if not msgs:
                sent_map = self.server.store.list_whatsapp_sent(owner)
                sent_rec = next((sent_map[v] for v in variants if v in sent_map), None)
                if sent_rec and sent_rec.get("message"):
                    ts = 0
                    try:
                        ts = int(jobs.datetime.fromisoformat(sent_rec["sent_at"].replace("Z", "+00:00")).timestamp())
                    except Exception:
                        ts = int(time.time())
                    msgs = [{
                        "id": f"dispatch-{digits}",
                        "from_me": True,
                        "text": sent_rec["message"],
                        "timestamp": ts,
                        "push_name": "",
                    }]
            return self.reply(200, {"phone_digits": digits, "messages": msgs})
        if path == "/api/v1/whatsapp/media":
            qs = urllib.parse.parse_qs(query)
            msg_id = (qs.get("msg_id") or [""])[0].strip()
            raw_phone = (qs.get("phone") or [""])[0].strip()
            from_me = (qs.get("from_me") or ["0"])[0].strip() in ("1", "true", "True")
            if not msg_id:
                return self.fail(400, "Informe msg_id para carregar a mídia.")
            url, key, inst = self.evo_config()
            if not (url and key and inst):
                return self.fail(400, "WhatsApp não conectado.")
            res = evolution.get_media_base64(url, key, inst, msg_id, phone=raw_phone, from_me=from_me)
            return self.reply(200 if res.get("ok") else 404, res)
        if path == "/api/v1/whatsapp/unread":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            summaries = self.server.store.list_whatsapp_message_summaries(owner)
            replied = [
                s for s in summaries.values()
                if evolution.is_individual_phone(s["phone_digits"])
                and not s.get("last_from_me")
                and s.get("last_message")
            ]
            return self.reply(200, {"count": len(replied), "phones": [s["phone_digits"] for s in replied]})
        if path == "/api/v1/whatsapp/campaigns":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            return self.reply(200, {"campaigns": self.server.store.list_campaigns(owner)})
        if path == "/api/v1/crm/deals":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            sent_map = self.server.store.list_whatsapp_sent(owner)
            # Exibe leads disparados + contatos individuais que chamaram direto (nunca grupos/canais)
            deals = [
                d for d in self.server.store.list_crm_deals(owner)
                if evolution.is_individual_phone(d["phone_digits"])
            ]
            # Garante que leads já disparados apareçam no funil automaticamente
            existing_keys = {evolution.canonical_phone_key(d["phone_digits"]) for d in deals}
            for digits, rec in sent_map.items():
                if not evolution.is_individual_phone(digits):
                    continue
                if evolution.canonical_phone_key(digits) not in existing_keys:
                    created = self.server.store.upsert_crm_deal(
                        owner, digits, company_name=rec.get("lead_title") or "", stage="abordado"
                    )
                    if created:
                        deals.append(created)
                        existing_keys.add(evolution.canonical_phone_key(digits))
            now_ts = time.time()
            tags_map = self.server.store.list_contact_tags(owner)
            tags_by_ckey = {}
            for tp, tlist in tags_map.items():
                tags_by_ckey.setdefault(evolution.canonical_phone_key(tp), []).extend(tlist)
            bl_keys = {evolution.canonical_phone_key(b["phone_digits"]) for b in self.server.store.list_blacklist(owner)}
            for d in deals:
                d["phone_display"] = evolution.format_phone_br(d["phone_digits"])
                ck = evolution.canonical_phone_key(d["phone_digits"])
                d["tags"] = sorted(set(tags_by_ckey.get(ck, [])))
                d["blacklisted"] = ck in bl_keys
                hours_since = 0.0
                try:
                    if d.get("last_contact_at"):
                        dt = jobs.datetime.fromisoformat(d["last_contact_at"].replace("Z", "+00:00"))
                        hours_since = max(0.0, (now_ts - dt.timestamp()) / 3600.0)
                except Exception:
                    hours_since = 0.0
                d["hours_since_contact"] = round(hours_since, 1)
                d["needs_followup"] = d["stage"] == "abordado" and hours_since >= 24.0
            return self.reply(200, {"deals": deals})
        if path == "/api/v1/crm/tasks":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            tasks = self.server.store.list_crm_tasks(owner)
            today_str = jobs.datetime.now().strftime("%Y-%m-%d")
            now_str = jobs.datetime.now().strftime("%Y-%m-%dT%H:%M")
            due_today = 0
            overdue = 0
            for t in tasks:
                t["phone_display"] = evolution.format_phone_br(t["phone_digits"]) if t.get("phone_digits") else ""
                due = str(t.get("due_at") or "")
                is_over = (not t["done"]) and bool(due) and due < now_str
                is_tod = (not t["done"]) and due.startswith(today_str)
                t["is_overdue"] = is_over
                t["is_today"] = is_tod
                if is_over:
                    overdue += 1
                elif is_tod:
                    due_today += 1
            return self.reply(200, {"tasks": tasks, "due_today": due_today, "overdue": overdue, "pending_alert": due_today + overdue})
        if path == "/api/v1/crm/tags":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            return self.reply(200, {"tags": self.server.store.list_contact_tags(owner)})
        if path == "/api/v1/whatsapp/blacklist":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            items = self.server.store.list_blacklist(owner)
            for it in items:
                it["phone_display"] = evolution.format_phone_br(it["phone_digits"])
            return self.reply(200, {"items": items, "phones": [it["phone_digits"] for it in items]})
        if path == "/api/v1/quick-replies":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            return self.reply(200, {"items": self.server.store.list_quick_replies(owner)})
        if path == "/api/v1/ai/status":
            cur_env = read_env()
            key = cur_env.get("OPENROUTER_API_KEY", "").strip() or getattr(self.server, "openrouter_key", "")
            saved_model = self.server.store.get_setting("ai_model", "")
            model = saved_model or cur_env.get("OPENROUTER_MODEL", "").strip() or getattr(self.server, "openrouter_model", ai_agent.DEFAULT_MODEL)
            return self.reply(200, {
                "configured": bool(key),
                "model": model,
                "provider": "OpenRouter",
            })
        if path == "/api/v1/ai/profile":
            sess = self.current_session()
            owner = (sess["username"] if sess else "local").strip().lower()
            raw_prof = self.server.store.get_setting(f"ai_profile:{owner}", "")
            prof = {}
            if raw_prof:
                try:
                    parsed = json.loads(raw_prof)
                    if isinstance(parsed, dict):
                        prof = parsed
                except ValueError:
                    prof = {}
            return self.reply(200, {"profile": prof})
        if path == "/api/v1/admin/ai-dashboard":
            if not self.require_admin():
                return
            cur_env = read_env()
            key = cur_env.get("OPENROUTER_API_KEY", "").strip() or getattr(self.server, "openrouter_key", "")
            saved_model = self.server.store.get_setting("ai_model", "")
            model = saved_model or cur_env.get("OPENROUTER_MODEL", "").strip() or getattr(self.server, "openrouter_model", ai_agent.DEFAULT_MODEL)
            credits = ai_agent.get_account_credits(key) if key else {"ok": False, "error": "OPENROUTER_API_KEY não configurada."}
            all_prices = ai_agent.get_models_pricing(key)
            usage = self.server.store.get_ai_usage_summary(days=14, model_prices=all_prices)
            fx = ai_agent.get_usd_brl_rate()
            return self.reply(200, {
                "configured": bool(key),
                "active_model": model,
                "credits": credits,
                "usage": usage,
                "model_prices": all_prices,
                "usd_brl_rate": fx["rate"],
                "usd_brl_source": fx["source"],
            })
        if path == "/api/v1/email/status":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            cur_env = read_env()
            rkey = cur_env.get("RESEND_API_KEY", "").strip() or getattr(self.server, "resend_api_key", "")
            saved_from = self.server.store.get_setting("resend_from_email", "")
            rfrom = saved_from or cur_env.get("RESEND_FROM", "").strip() or getattr(self.server, "resend_from", "") or resend_email.DEFAULT_FROM_EMAIL
            daily_limit = self.server.store.get_email_daily_limit()
            sent_today = self.server.store.count_email_sent_today(owner)
            return self.reply(200, {
                "configured": bool(rkey),
                "from_email": rfrom,
                "daily_limit": daily_limit,
                "sent_today": sent_today,
                "remaining_today": max(0, daily_limit - sent_today),
            })
        if path == "/api/v1/email/sent":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            daily_limit = self.server.store.get_email_daily_limit()
            sent_today = self.server.store.count_email_sent_today(owner)
            return self.reply(200, {
                "items": self.server.store.list_email_sent(owner),
                "daily_limit": daily_limit,
                "sent_today": sent_today,
                "remaining_today": max(0, daily_limit - sent_today),
            })
        if path == "/api/v1/email/campaigns":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            return self.reply(200, {"campaigns": self.server.store.list_email_campaigns(owner)})
        if path == "/api/v1/admin/email-settings":
            if not self.require_admin():
                return
            cur_env = read_env()
            rkey = cur_env.get("RESEND_API_KEY", "").strip() or getattr(self.server, "resend_api_key", "")
            saved_from = self.server.store.get_setting("resend_from_email", "")
            rfrom = saved_from or cur_env.get("RESEND_FROM", "").strip() or getattr(self.server, "resend_from", "") or resend_email.DEFAULT_FROM_EMAIL
            return self.reply(200, {
                "configured": bool(rkey),
                "daily_limit": self.server.store.get_email_daily_limit(),
                "from_email": rfrom,
                "sent_today_total": self.server.store.count_email_sent_today(""),
            })
        if path == "/api/v1/types":
            return self.reply(200, TYPES)
        if path == "/login":
            admin_on = bool(getattr(self.server, "admin_user", "") and getattr(self.server, "admin_pass", ""))
            if not admin_on or self.is_authenticated():
                return self.reply(302, b"", "text/plain; charset=utf-8", [("Location", "/")])
            nonce = secrets.token_urlsafe(16)
            csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
                   "connect-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
            page = ui.LOGIN_PAGE.format(nonce=nonce, version=VERSION).encode()
            return self.reply(200, page, "text/html; charset=utf-8", [("Content-Security-Policy", csp)])
        store = self.server.store
        if path == "/api/v1/jobs":  # null when empty, as before: the docs' health check
            sess = self.current_session()
            owner_filter = None if (self.has_valid_api_key() or (sess and sess.get("role") == "admin")) else (sess["username"] if sess else "")
            return self.reply(200, [jobs.public(j) for j in store.all(owner_user=owner_filter)] or None)
        m = JOB_PATH.match(path)
        if m:
            if m.group(2) == "/download":
                return self.download(m.group(1), query)
            job = store.get(m.group(1))
            if not job or not self.can_access_job(job):
                return self.fail(404, "job not found")
            if m.group(2) == "/leads":
                return self.reply(200, store.get_leads(m.group(1)))
            return self.reply(200, jobs.public(job))
        if path == "/download":  # the old web UI's download link
            return self.download(urllib.parse.parse_qs(query).get("id", [""])[0], query)
        if path == "/api/v1/cities":
            return self.reply(200, find_cities(urllib.parse.parse_qs(query).get("q", [""])[0][:100]))
        if path == "/api/v1/geocode":
            return self.reply(200, geocode_address(urllib.parse.parse_qs(query).get("q", [""])[0][:160]))
        if path == "/":
            nonce = secrets.token_urlsafe(16)
            csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
                   "connect-src 'self' https://raw.githubusercontent.com https://api.github.com; img-src 'self' data:; "
                   "form-action 'self'; base-uri 'none'; "
                   "frame-ancestors 'none'")
            admin_on = bool(getattr(self.server, "admin_user", "") and getattr(self.server, "admin_pass", ""))
            page = PAGE.format(nonce=nonce, version=VERSION, repo=REPO, sponsors=SPONSORS, releases=RELEASES, types=TYPES_JS,
                               categories=CATEGORIES, auth_enabled="true" if admin_on else "false",
                               logout_hidden="" if admin_on else "hidden").encode()
            return self.reply(200, page, "text/html; charset=utf-8", [("Content-Security-Policy", csp)])
        self.fail(404, "not found")

    do_HEAD = do_GET  # the same headers (X-Engine included), no body

    def do_POST(self):
        if not self.guard():
            return
        path = self.path.split("?")[0]
        if path == "/api/auth/logout":
            cname = getattr(self.server, "cookie_name", SESSION_COOKIE)
            return self.reply(200, {"ok": True}, headers=[
                ("Set-Cookie", f"{cname}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0")
            ])
        if path == "/api/auth/login":
            admin_user = getattr(self.server, "admin_user", "")
            admin_pass = getattr(self.server, "admin_pass", "")
            if not (admin_user and admin_pass):
                return self.reply(200, {"ok": True})
            client_ip = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or self.client_address[0]
            now = time.time()
            with _login_lock:
                fails = [t for t in _login_attempts.get(client_ip, []) if now - t < 300]
                _login_attempts[client_ip] = fails
                if len(fails) >= 10:
                    return self.fail(429, "Muitas tentativas. Aguarde 5 minutos e tente novamente.")
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo inválido.")
            u = str(body.get("username") or "").strip()
            p = str(body.get("password") or "")
            ok_admin_u = hmac.compare_digest(u.encode("utf-8"), admin_user.encode("utf-8"))
            ok_admin_p = hmac.compare_digest(p.encode("utf-8"), admin_pass.encode("utf-8"))
            logged_user, logged_role, logged_name = None, None, None
            if ok_admin_u and ok_admin_p:
                logged_user, logged_role, logged_name = admin_user, "admin", "Administrador"
            else:
                ustore = getattr(self.server, "user_store", None)
                if ustore:
                    found, err_msg = ustore.authenticate(u, p)
                    if found:
                        logged_user, logged_role, logged_name = found["username"], found["role"], found["name"]
                    elif err_msg and "desativada" in err_msg:
                        return self.fail(403, err_msg)
            if not logged_user:
                with _login_lock:
                    _login_attempts.setdefault(client_ip, []).append(now)
                return self.fail(401, "Usuário ou senha inválidos.")
            with _login_lock:
                _login_attempts.pop(client_ip, None)
            expire_days = getattr(self.server, "jwt_expire_days", auth.DEFAULT_EXPIRE_DAYS)
            tok, ttl, exp_iso = auth.create_jwt(self.server.jwt_secret, logged_user, logged_role, logged_name, expire_days=expire_days)
            cname = getattr(self.server, "cookie_name", SESSION_COOKIE)
            is_https = getattr(self.server, "cookie_secure", False) or (self.headers.get("X-Forwarded-Proto") or "").lower() == "https"
            samesite = "None; Secure" if is_https else "Lax"
            cookie = f"{cname}={tok}; HttpOnly; SameSite={samesite}; Path=/; Max-Age={ttl}"
            return self.reply(200, {
                "ok": True,
                "access_token": tok,
                "token_type": "bearer",
                "expires_in": ttl,
                "expires_at": exp_iso,
                "expire_days": expire_days,
                "user": logged_user,
                "name": logged_name,
                "role": logged_role,
            }, headers=[("Set-Cookie", cookie)])
        if path == "/api/v1/users":
            if not self.require_admin():
                return
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            ustore = getattr(self.server, "user_store", None)
            if not ustore:
                return self.fail(500, "Armazenamento de usuários indisponível.")
            try:
                created = ustore.create(
                    username=str(body.get("username") or ""),
                    name=str(body.get("name") or ""),
                    password=str(body.get("password") or ""),
                    email=str(body.get("email") or ""),
                    plan=str(body.get("plan") or "Starter"),
                    reserved_admin=getattr(self.server, "admin_user", ""),
                )
            except ValueError as e:
                return self.fail(422, str(e))
            log(f"usuário criado: {created['username']}")
            return self.reply(201, created)
        um = USER_PATH.match(path)
        if um and um.group(2) == "/toggle":
            if not self.require_admin():
                return
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict) or not isinstance(body.get("active"), bool):
                return self.fail(422, "Informe active como true ou false.")
            ustore = getattr(self.server, "user_store", None)
            updated = ustore.set_active(um.group(1), body["active"]) if ustore else None
            if not updated:
                return self.fail(404, "Usuário não encontrado.")
            log(f"usuário {updated['username']} -> {'ativo' if updated['active'] else 'inativo'}")
            return self.reply(200, updated)
        if path == "/api/v1/whatsapp/webhook":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.reply(200, {"ok": True})
            event = str(body.get("event") or "").strip().lower()
            inst = str(body.get("instance") or "").strip()
            owner = self.server.store.find_owner_by_instance(inst) or getattr(self.server, "admin_user", "") or "local"
            if event in ("messages.upsert", "messages_upsert", "send.message", "send_message"):
                raw_data = body.get("data")
                items = raw_data if isinstance(raw_data, list) else ([raw_data] if isinstance(raw_data, dict) else [])
                sent_map = self.server.store.list_whatsapp_sent(owner)
                sent_by_ckey = {evolution.canonical_phone_key(d): rec for d, rec in sent_map.items()}
                saved = 0
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    k = item.get("key") if isinstance(item.get("key"), dict) else {}
                    digits = evolution.extract_phone_from_key(k, item)
                    # Aceita apenas números individuais reais (bloqueia grupos, canais @newsletter e broadcasts)
                    if not digits or not evolution.is_individual_phone(digits):
                        continue
                    ckey = evolution.canonical_phone_key(digits)
                    lead_rec = sent_by_ckey.get(ckey) or {}
                    target_digits = lead_rec.get("phone_digits") or digits
                    text = evolution._extract_message_text(item.get("message"))
                    if not text:
                        continue
                    msg_id = str(k.get("id") or f"wh-{target_digits}-{int(time.time() * 1000)}")
                    from_me = bool(k.get("fromMe"))
                    # Mensagens enviadas por você trazem o SEU pushName; nunca gravar como nome do contato
                    push_name = "" if from_me else str(item.get("pushName") or "").strip()
                    ts = int(item.get("messageTimestamp") or time.time())
                    self.server.store.save_whatsapp_message(owner, inst, target_digits, msg_id, from_me, push_name, text, ts)
                    if not from_me:
                        # Lead disparado ou cliente que chamou direto -> entra/sobe para "respondeu" no Funil CRM!
                        self.server.store.auto_advance_crm_stage(
                            owner,
                            target_digits,
                            "respondeu",
                            company_name=lead_rec.get("lead_title") or push_name,
                        )
                    saved += 1
                if saved:
                    log(f"Webhook WhatsApp ({inst}): {saved} mensagem(ns) sincronizada(s)")
            return self.reply(200, {"ok": True})
        if path == "/api/v1/whatsapp/connect":
            body = self.body()
            if body is _REPLIED:
                return
            url, key, inst = self.evo_config(body, create_if_missing=True)
            return self.reply(200, evolution.connect_qrcode(url, key, inst, webhook_url=self.evo_webhook_url()))
        if path == "/api/v1/whatsapp/disconnect":
            body = self.body()
            if body is _REPLIED:
                return
            sess = self.current_session() or {"username": "local"}
            url, key, inst = self.evo_config(body)
            res = evolution.disconnect(url, key, inst) if inst else {"sucesso": True, "conectado": False, "mensagem": "Desconectado."}
            if not (isinstance(body, dict) and str(body.get("instance") or "").strip()):
                self.server.store.clear_whatsapp_instance(sess["username"])
            return self.reply(200, res)
        if path == "/api/v1/whatsapp/send":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            raw_phone = str(body.get("phone") or "")
            phone_digits = evolution.normalize_whatsapp_number(raw_phone)
            force = bool(body.get("force"))
            sent_today = self.server.store.count_whatsapp_sent_today(owner)
            if sent_today >= self.server.store.DAILY_DISPATCH_LIMIT:
                return self.reply(429, {
                    "ok": False,
                    "daily_limit_reached": True,
                    "sent_today": sent_today,
                    "daily_limit": self.server.store.DAILY_DISPATCH_LIMIT,
                    "message": f"Limite diário de segurança atingido ({self.server.store.DAILY_DISPATCH_LIMIT} novos contatos por dia). Aguarde até amanhã para proteger sua conta WhatsApp.",
                })
            if phone_digits:
                bl = self.server.store.is_blacklisted(owner, phone_digits)
                if bl:
                    return self.reply(403, {
                        "ok": False,
                        "blacklisted": True,
                        "message": f"Número bloqueado na Lista de Opt-out ({bl.get('reason') or 'Sem interesse'}). Remova da lista de bloqueio para enviar.",
                    })
            if phone_digits and not force:
                existing = self.server.store.is_whatsapp_sent(owner, phone_digits)
                if existing:
                    return self.reply(409, {
                        "ok": False,
                        "already_sent": True,
                        "sent_at": existing["sent_at"],
                        "message": "Mensagem já enviada anteriormente para este número.",
                    })
            url, key, inst = self.evo_config(body)
            text = str(body.get("text") or "")
            res = evolution.send_text(url, key, inst, raw_phone, text)
            if res.get("ok") and phone_digits:
                rec = self.server.store.mark_whatsapp_sent(
                    owner,
                    phone_digits,
                    job_id=str(body.get("job_id") or ""),
                    lead_title=str(body.get("lead_title") or ""),
                    message=text,
                )
                self.server.store.save_whatsapp_message(
                    owner, inst, phone_digits,
                    str(res.get("msg_id") or f"sent-{phone_digits}-{int(time.time() * 1000)}"),
                    True, "", text, int(time.time()),
                )
                self.server.store.auto_advance_crm_stage(
                    owner, phone_digits, "abordado",
                    company_name=str(body.get("lead_title") or ""),
                    category=str(body.get("lead_category") or ""),
                )
                res["dispatch"] = rec
            return self.reply(200 if res.get("ok") else 400, res)
        if path == "/api/v1/whatsapp/check-numbers":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict) or not isinstance(body.get("phones"), list):
                return self.fail(422, "Informe a lista de telefones (phones).")
            url, key, inst = self.evo_config(body)
            res = evolution.check_whatsapp_numbers(url, key, inst, body["phones"])
            return self.reply(200 if res.get("ok") else 400, res)
        if path == "/api/v1/whatsapp/send-media":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            url, key, inst = self.evo_config(body)
            raw_phone = str(body.get("phone") or "")
            phone_digits = evolution.normalize_whatsapp_number(raw_phone)
            mtype = str(body.get("mediatype") or "image")
            fname = str(body.get("filename") or "arquivo")
            caption = str(body.get("caption") or "").strip()
            res = evolution.send_media(
                url, key, inst, raw_phone,
                media_base64=str(body.get("media_base64") or ""),
                mediatype=mtype,
                mimetype=str(body.get("mimetype") or "application/octet-stream"),
                filename=fname,
                caption=caption,
            )
            if res.get("ok") and phone_digits:
                tag = "[Imagem]" if mtype == "image" else f"[Arquivo: {fname}]"
                saved_txt = f"{tag} {caption}".strip() if caption else tag
                self.server.store.save_whatsapp_message(
                    owner, inst, phone_digits,
                    str(res.get("msg_id") or f"media-{phone_digits}-{int(time.time() * 1000)}"),
                    True, "", saved_txt, int(time.time()),
                )
            return self.reply(200 if res.get("ok") else 400, res)
        if path == "/api/v1/whatsapp/campaigns":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict) or not isinstance(body.get("targets"), list) or not body["targets"]:
                return self.fail(422, "Informe a lista de empresas (targets) para a campanha.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            url, key, inst = self.evo_config(body)
            st = evolution.get_status(url, key, inst) if (url and key and inst) else {"conectado": False}
            if not st.get("conectado"):
                return self.fail(400, "Conecte seu WhatsApp via QR Code antes de iniciar a campanha em segundo plano.")
            sent_today = self.server.store.count_whatsapp_sent_today(owner)
            remaining_today = max(0, self.server.store.DAILY_DISPATCH_LIMIT - sent_today)
            if remaining_today <= 0:
                return self.reply(429, {
                    "ok": False,
                    "daily_limit_reached": True,
                    "message": f"Limite diário de segurança atingido ({self.server.store.DAILY_DISPATCH_LIMIT} novos contatos por dia). Aguarde até amanhã para proteger sua conta WhatsApp.",
                })
            capped_targets = body["targets"][:remaining_today]
            cur_env = read_env()
            or_key = cur_env.get("OPENROUTER_API_KEY", "").strip() or getattr(self.server, "openrouter_key", "")
            saved_model = self.server.store.get_setting("ai_model", "")
            or_model = saved_model or cur_env.get("OPENROUTER_MODEL", "").strip() or getattr(self.server, "openrouter_model", ai_agent.DEFAULT_MODEL)
            camp = self.server.store.create_campaign(
                owner,
                str(body.get("name") or "Campanha WhatsApp"),
                body.get("config") if isinstance(body.get("config"), dict) else {},
                capped_targets,
            )
            self.server.campaign_runner.start_campaign(
                camp["id"], url, key, inst,
                openrouter_key=or_key, openrouter_model=or_model,
                referer=getattr(self.server, "frontend_url", "") or "http://localhost:3000",
            )
            return self.reply(201, {"ok": True, "campaign": camp})
        cm = CAMP_CANCEL_PATH.match(path)
        if cm:
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            cid = cm.group(1)
            self.server.campaign_runner.cancel(cid)
            self.server.store.cancel_campaign(owner, cid)
            return self.reply(200, {"ok": True})
        if path == "/api/v1/crm/deals":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            digits = evolution.normalize_whatsapp_number(str(body.get("phone_digits") or body.get("phone") or ""))
            if not digits:
                return self.fail(422, "Telefone inválido.")
            deal = self.server.store.upsert_crm_deal(
                owner, digits,
                company_name=str(body.get("company_name") or ""),
                category=str(body.get("category") or ""),
                stage=str(body.get("stage") or "abordado"),
                deal_value=body.get("deal_value"),
                notes=body.get("notes"),
                touch_contact=bool(body.get("touch_contact")),
            )
            return self.reply(200, {"ok": True, "deal": deal})
        if path == "/api/v1/crm/tasks":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            digits = evolution.normalize_whatsapp_number(str(body.get("phone_digits") or body.get("phone") or ""))
            try:
                task = self.server.store.create_crm_task(
                    owner,
                    title=str(body.get("title") or ""),
                    due_at=str(body.get("due_at") or ""),
                    phone_digits=digits,
                    lead_name=str(body.get("lead_name") or ""),
                    notes=str(body.get("notes") or ""),
                )
            except ValueError as e:
                return self.fail(422, str(e))
            return self.reply(201, {"ok": True, "task": task})
        if path == "/api/v1/crm/tasks/toggle":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict) or not body.get("id"):
                return self.fail(422, "Informe id da tarefa.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            updated = self.server.store.toggle_crm_task(owner, str(body["id"]), bool(body.get("done")))
            if not updated:
                return self.fail(404, "Tarefa não encontrada.")
            return self.reply(200, {"ok": True, "task": updated})
        if path == "/api/v1/crm/tags":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            digits = evolution.normalize_whatsapp_number(str(body.get("phone_digits") or body.get("phone") or ""))
            tag = str(body.get("tag") or "").strip()
            action = str(body.get("action") or "add").strip().lower()
            if not digits or not tag:
                return self.fail(422, "Informe phone e tag.")
            if action == "remove":
                tags = self.server.store.remove_contact_tag(owner, digits, tag)
            else:
                tags = self.server.store.add_contact_tag(owner, digits, tag)
            return self.reply(200, {"ok": True, "phone_digits": digits, "tags": tags})
        if path == "/api/v1/whatsapp/blacklist":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            digits = evolution.normalize_whatsapp_number(str(body.get("phone_digits") or body.get("phone") or ""))
            if not digits:
                return self.fail(422, "Telefone inválido.")
            cname = str(body.get("contact_name") or "").strip()
            reason = str(body.get("reason") or "Opt-out / Sem interesse").strip()
            item = self.server.store.add_blacklist(owner, digits, contact_name=cname, reason=reason)
            # Marca automaticamente como "perdido" no CRM se existir
            try:
                self.server.store.upsert_crm_deal(owner, digits, company_name=cname, stage="perdido")
            except Exception:
                pass
            return self.reply(201, {"ok": True, "item": item})
        if path == "/api/v1/quick-replies":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            try:
                item = self.server.store.upsert_quick_reply(
                    owner,
                    str(body.get("shortcut") or ""),
                    str(body.get("title") or ""),
                    str(body.get("content") or ""),
                )
            except ValueError as e:
                return self.fail(422, str(e))
            return self.reply(201, {"ok": True, "item": item})
        if path == "/api/v1/whatsapp/reply":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            url, key, inst = self.evo_config(body)
            raw_phone = str(body.get("phone") or "")
            phone_digits = evolution.normalize_whatsapp_number(raw_phone)
            text = str(body.get("text") or "").strip()
            res = evolution.send_text(url, key, inst, raw_phone, text)
            if res.get("ok") and phone_digits:
                self.server.store.save_whatsapp_message(
                    owner, inst, phone_digits,
                    str(res.get("msg_id") or f"reply-{phone_digits}-{int(time.time() * 1000)}"),
                    True, "", text, int(time.time()),
                )
            return self.reply(200 if res.get("ok") else 400, res)
        if path == "/api/v1/admin/ai-model":
            if not self.require_admin():
                return
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            new_model = str(body.get("model") or "").strip()[:160]
            if not new_model or "/" not in new_model:
                return self.fail(422, "Informe um ID de modelo OpenRouter válido (ex.: qwen/qwen4-35b-a3b).")
            self.server.store.set_setting("ai_model", new_model)
            self.server.openrouter_model = new_model
            log(f"Modelo OpenRouter atualizado pelo admin: {new_model}")
            return self.reply(200, {"ok": True, "model": new_model})
        if path == "/api/v1/admin/email-settings":
            if not self.require_admin():
                return
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            out = {"ok": True}
            if "daily_limit" in body:
                try:
                    lim = int(body["daily_limit"])
                    if lim < 1 or lim > 5000:
                        return self.fail(422, "O limite diário de e-mails deve estar entre 1 e 5000.")
                    out["daily_limit"] = self.server.store.set_email_daily_limit(lim)
                except (ValueError, TypeError):
                    return self.fail(422, "Informe um número inteiro válido para daily_limit.")
            else:
                out["daily_limit"] = self.server.store.get_email_daily_limit()
            if "from_email" in body:
                fe = str(body.get("from_email") or "").strip()[:200]
                self.server.store.set_setting("resend_from_email", fe)
                out["from_email"] = fe or resend_email.DEFAULT_FROM_EMAIL
            else:
                out["from_email"] = self.server.store.get_setting("resend_from_email", "") or resend_email.DEFAULT_FROM_EMAIL
            log(f"Configurações de E-mail atualizadas pelo admin: limite={out['daily_limit']}/dia")
            return self.reply(200, out)
        if path == "/api/v1/ai/generate-email":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            lead = body.get("lead")
            if not isinstance(lead, dict) or not str(lead.get("title") or "").strip():
                return self.fail(422, "Informe os dados da empresa (lead.title) para gerar o e-mail.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            cur_env = read_env()
            api_key = cur_env.get("OPENROUTER_API_KEY", "").strip() or getattr(self.server, "openrouter_key", "")
            saved_model = self.server.store.get_setting("ai_model", "")
            default_model = saved_model or cur_env.get("OPENROUTER_MODEL", "").strip() or getattr(self.server, "openrouter_model", ai_agent.DEFAULT_MODEL)
            model = str(body.get("model") or default_model).strip()
            referer = getattr(self.server, "frontend_url", "") or "http://localhost:3000"
            res = ai_agent.generate_lead_email(
                api_key,
                model,
                lead,
                offer=str(body.get("offer") or "").strip(),
                tone=str(body.get("tone") or "consultivo").strip(),
                sender_name=str(body.get("sender_name") or "").strip(),
                brand_color=str(body.get("brand_color") or "#2563eb").strip(),
                custom_instructions=str(body.get("custom_instructions") or "").strip(),
                referer=referer,
            )
            if res.get("ok"):
                try:
                    self.server.store.record_ai_usage(owner, "generate_email", res.get("model") or model, res.get("usage"))
                except Exception:
                    pass
            else:
                err_txt = res.get("error") or "Falha ao gerar e-mail HTML com a IA."
                log(f"OpenRouter generate-email erro: {err_txt}")
                res["message"] = err_txt
            return self.reply(200 if res.get("ok") else 400, res)
        if path == "/api/v1/email/send":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            daily_limit = self.server.store.get_email_daily_limit()
            sent_today = self.server.store.count_email_sent_today(owner)
            if sent_today >= daily_limit:
                return self.reply(429, {
                    "ok": False,
                    "daily_limit_reached": True,
                    "message": f"Limite diário de e-mails atingido ({daily_limit}/dia definido pelo administrador).",
                })
            to_email = resend_email.extract_primary_email(str(body.get("email") or body.get("to") or ""))
            if not to_email:
                return self.fail(422, "E-mail de destino inválido.")
            if not body.get("force") and self.server.store.is_email_sent(owner, to_email):
                return self.reply(409, {"ok": False, "already_sent": True, "message": "Já foi enviado e-mail para este endereço."})
            cur_env = read_env()
            rkey = cur_env.get("RESEND_API_KEY", "").strip() or getattr(self.server, "resend_api_key", "")
            saved_from = self.server.store.get_setting("resend_from_email", "")
            rfrom = saved_from or cur_env.get("RESEND_FROM", "").strip() or getattr(self.server, "resend_from", "") or resend_email.DEFAULT_FROM_EMAIL
            subject = str(body.get("subject") or "").strip()
            html_body = str(body.get("html") or "").strip()
            text_body = str(body.get("text") or "").strip()
            if not html_body and text_body:
                html_body = resend_email.wrap_plain_text_as_html(
                    subject=subject,
                    body_text=text_body,
                    lead_title=str(body.get("lead_title") or ""),
                    sender_name=str(body.get("sender_name") or ""),
                    brand_color=str(body.get("brand_color") or "#2563eb"),
                )
            res = resend_email.send_email(
                api_key=rkey,
                to_email=to_email,
                subject=subject,
                html_body=html_body,
                from_email=rfrom,
                reply_to=str(body.get("reply_to") or ""),
                text_body=text_body,
            )
            if res.get("ok"):
                phone_digits = evolution.normalize_whatsapp_number(str(body.get("phone") or "")) if body.get("phone") else ""
                rec = self.server.store.mark_email_sent(
                    owner,
                    to_email,
                    phone_digits=phone_digits,
                    job_id=str(body.get("job_id") or ""),
                    lead_title=str(body.get("lead_title") or ""),
                    subject=subject,
                    html_body=html_body,
                    resend_id=str(res.get("id") or ""),
                )
                if phone_digits:
                    self.server.store.auto_advance_crm_stage(
                        owner, phone_digits, "abordado",
                        company_name=str(body.get("lead_title") or ""),
                        category=str(body.get("lead_category") or ""),
                    )
                res["dispatch"] = rec
            else:
                res["message"] = res.get("error") or "Erro ao enviar e-mail."
            return self.reply(200 if res.get("ok") else 400, res)
        if path == "/api/v1/email/campaigns":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict) or not isinstance(body.get("targets"), list) or not body["targets"]:
                return self.fail(422, "Informe a lista de empresas (targets) para a campanha de e-mail.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            cur_env = read_env()
            rkey = cur_env.get("RESEND_API_KEY", "").strip() or getattr(self.server, "resend_api_key", "")
            if not rkey:
                return self.fail(400, "RESEND_API_KEY não configurada no backend/.env.")
            daily_limit = self.server.store.get_email_daily_limit()
            sent_today = self.server.store.count_email_sent_today(owner)
            remaining_today = max(0, daily_limit - sent_today)
            if remaining_today <= 0:
                return self.reply(429, {
                    "ok": False,
                    "daily_limit_reached": True,
                    "message": f"Limite diário de e-mails atingido ({daily_limit}/dia definido pelo administrador).",
                })
            capped_targets = body["targets"][:remaining_today]
            saved_from = self.server.store.get_setting("resend_from_email", "")
            rfrom = saved_from or cur_env.get("RESEND_FROM", "").strip() or getattr(self.server, "resend_from", "") or resend_email.DEFAULT_FROM_EMAIL
            or_key = cur_env.get("OPENROUTER_API_KEY", "").strip() or getattr(self.server, "openrouter_key", "")
            saved_model = self.server.store.get_setting("ai_model", "")
            or_model = saved_model or cur_env.get("OPENROUTER_MODEL", "").strip() or getattr(self.server, "openrouter_model", ai_agent.DEFAULT_MODEL)
            camp = self.server.store.create_email_campaign(
                owner,
                str(body.get("name") or "Campanha de E-mail"),
                body.get("config") if isinstance(body.get("config"), dict) else {},
                capped_targets,
            )
            self.server.email_campaign_runner.start_campaign(
                camp["id"],
                resend_api_key=rkey,
                from_email=rfrom,
                openrouter_key=or_key,
                openrouter_model=or_model,
                referer=getattr(self.server, "frontend_url", "") or "http://localhost:3000",
            )
            return self.reply(201, {"ok": True, "campaign": camp})
        ecm = EMAIL_CAMP_CANCEL_PATH.match(path)
        if ecm:
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            cid = ecm.group(1)
            self.server.email_campaign_runner.cancel(cid)
            self.server.store.cancel_email_campaign(owner, cid)
            return self.reply(200, {"ok": True})
        if path == "/api/v1/ai/profile":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = (sess["username"] if sess else "local").strip().lower()
            prof = {
                "senderType": "freelancer" if body.get("senderType") == "freelancer" else "company",
                "companyName": str(body.get("companyName") or "").strip()[:160],
                "businessArea": str(body.get("businessArea") or "").strip()[:160],
                "differential": str(body.get("differential") or "").strip()[:400],
                "presetId": str(body.get("presetId") or "").strip()[:60],
                "offerRaw": str(body.get("offerRaw") or "").strip()[:1500],
                "offer": str(body.get("offer") or "").strip()[:2200],
                "tone": str(body.get("tone") or "consultivo").strip()[:32],
            }
            self.server.store.set_setting(f"ai_profile:{owner}", json.dumps(prof, ensure_ascii=False))
            return self.reply(200, {"ok": True, "profile": prof})
        if path == "/api/v1/ai/analyze-lead":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            lead = body.get("lead")
            if not isinstance(lead, dict) or not str(lead.get("title") or "").strip():
                return self.fail(422, "Informe os dados da empresa (lead.title) para análise.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            cur_env = read_env()
            api_key = cur_env.get("OPENROUTER_API_KEY", "").strip() or getattr(self.server, "openrouter_key", "")
            saved_model = self.server.store.get_setting("ai_model", "")
            default_model = saved_model or cur_env.get("OPENROUTER_MODEL", "").strip() or getattr(self.server, "openrouter_model", ai_agent.DEFAULT_MODEL)
            model = str(body.get("model") or default_model).strip()
            offer = str(body.get("offer") or "").strip()
            tone = str(body.get("tone") or "consultivo").strip()
            referer = getattr(self.server, "frontend_url", "") or "http://localhost:3000"
            res = ai_agent.analyze_lead(api_key, model, lead, offer=offer, tone=tone, referer=referer)
            if res.get("ok"):
                try:
                    self.server.store.record_ai_usage(owner, "analyze_lead", res.get("model") or model, res.get("usage"))
                except Exception:
                    pass
            else:
                err_txt = res.get("error") or "Falha ao analisar empresa com OpenRouter."
                log(f"OpenRouter erro: {err_txt}")
                res["message"] = err_txt
            return self.reply(200 if res.get("ok") else 400, res)
        if path == "/api/v1/ai/suggest-reply":
            body = self.body()
            if body is _REPLIED:
                return
            if not isinstance(body, dict):
                return self.fail(400, "Corpo JSON inválido.")
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            cur_env = read_env()
            api_key = cur_env.get("OPENROUTER_API_KEY", "").strip() or getattr(self.server, "openrouter_key", "")
            saved_model = self.server.store.get_setting("ai_model", "")
            default_model = saved_model or cur_env.get("OPENROUTER_MODEL", "").strip() or getattr(self.server, "openrouter_model", ai_agent.DEFAULT_MODEL)
            model = str(body.get("model") or default_model).strip()
            contact_name = str(body.get("contact_name") or "Cliente").strip()
            messages = body.get("messages") if isinstance(body.get("messages"), list) else []
            offer = str(body.get("offer") or "").strip()
            goal = str(body.get("goal") or "").strip()
            tone = str(body.get("tone") or "consultivo").strip()
            referer = getattr(self.server, "frontend_url", "") or "http://localhost:3000"
            res = ai_agent.suggest_chat_reply(
                api_key, model, contact_name, messages,
                offer=offer, goal=goal, tone=tone, referer=referer,
            )
            if res.get("ok"):
                try:
                    self.server.store.record_ai_usage(owner, "suggest_reply", res.get("model") or model, res.get("usage"))
                except Exception:
                    pass
            else:
                err_txt = res.get("error") or "Falha ao sugerir resposta com OpenRouter."
                log(f"OpenRouter suggest-reply erro: {err_txt}")
                res["message"] = err_txt
            return self.reply(200 if res.get("ok") else 400, res)
        if path != "/api/v1/jobs":
            return self.fail(404, "not found")
        body = self.body()
        if body is _REPLIED:
            return
        try:
            name, data = jobs.validate(body)
        except ValueError as e:
            return self.fail(422, str(e))
        sess = self.current_session()
        owner_user = sess["username"] if sess else ""
        try:
            jid = self.server.store.create(name, data, owner_user=owner_user)
        except (UnicodeEncodeError, ValueError) as e:  # validate() keeps these out; a belt for the braces
            return self.fail(422, f"invalid body: {e}")
        except sqlite3.Error as e:  # a full disk or a locked database: answer, do not drop the connection
            return self.fail(500, f"could not store the job: {e}")
        self.server.worker.wake.set()
        log(f"job {jid} created: {len(data['keywords'])} keyword(s)")
        self.reply(201, {"id": jid})

    def do_PATCH(self):
        if not self.guard():
            return
        um = USER_PATH.match(self.path.split("?")[0])
        if not um or um.group(2):
            return self.fail(404, "not found")
        if not self.require_admin():
            return
        body = self.body()
        if body is _REPLIED:
            return
        if not isinstance(body, dict) or not isinstance(body.get("active"), bool):
            return self.fail(422, "Informe active como true ou false.")
        ustore = getattr(self.server, "user_store", None)
        updated = ustore.set_active(um.group(1), body["active"]) if ustore else None
        if not updated:
            return self.fail(404, "Usuário não encontrado.")
        log(f"usuário {updated['username']} -> {'ativo' if updated['active'] else 'inativo'}")
        self.reply(200, updated)

    def do_DELETE(self):
        if not self.guard():
            return
        path, _, query = self.path.partition("?")
        if path == "/api/v1/whatsapp/sent":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            raw_phone = (urllib.parse.parse_qs(query).get("phone") or [""])[0]
            phone_digits = evolution.normalize_whatsapp_number(raw_phone)
            if not phone_digits:
                return self.fail(400, "Informe o telefone para liberar reenvio.")
            self.server.store.unmark_whatsapp_sent(owner, phone_digits)
            return self.reply(200, {"ok": True, "phone_digits": phone_digits})
        if path == "/api/v1/email/sent":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            raw_email = (urllib.parse.parse_qs(query).get("email") or [""])[0]
            clean_email = resend_email.normalize_email(raw_email)
            if not clean_email:
                return self.fail(400, "Informe o e-mail para liberar reenvio.")
            self.server.store.unmark_email_sent(owner, clean_email)
            return self.reply(200, {"ok": True, "email": clean_email})
        if path == "/api/v1/crm/deals":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            raw_phone = (urllib.parse.parse_qs(query).get("phone") or [""])[0]
            phone_digits = evolution.normalize_whatsapp_number(raw_phone)
            if not phone_digits:
                return self.fail(400, "Informe o telefone do deal.")
            self.server.store.delete_crm_deal(owner, phone_digits)
            return self.reply(200, {"ok": True})
        if path == "/api/v1/crm/tasks":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            tid = (urllib.parse.parse_qs(query).get("id") or [""])[0]
            if not tid:
                return self.fail(400, "Informe o id da tarefa.")
            self.server.store.delete_crm_task(owner, tid)
            return self.reply(200, {"ok": True})
        if path == "/api/v1/whatsapp/blacklist":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            raw_phone = (urllib.parse.parse_qs(query).get("phone") or [""])[0]
            phone_digits = evolution.normalize_whatsapp_number(raw_phone)
            if not phone_digits:
                return self.fail(400, "Informe o telefone para desbloquear.")
            self.server.store.remove_blacklist(owner, phone_digits)
            return self.reply(200, {"ok": True})
        if path == "/api/v1/quick-replies":
            sess = self.current_session()
            owner = sess["username"] if sess else "local"
            qid = (urllib.parse.parse_qs(query).get("id") or [""])[0]
            if not qid:
                return self.fail(400, "Informe o id do atalho.")
            self.server.store.delete_quick_reply(owner, qid)
            return self.reply(200, {"ok": True})
        um = USER_PATH.match(path)
        if um and not um.group(2):
            if not self.require_admin():
                return
            ustore = getattr(self.server, "user_store", None)
            if not ustore or not ustore.delete(um.group(1)):
                return self.fail(404, "Usuário não encontrado.")
            log(f"usuário excluído: {um.group(1)}")
            return self.reply(200, {"message": "deleted"})
        m = JOB_PATH.match(path)
        if not m or m.group(2):
            return self.fail(404, "not found")
        job = self.server.store.get(m.group(1))
        if not job or not self.can_access_job(job):
            return self.fail(404, "job not found")
        if not self.server.store.delete(m.group(1)):  # delete first: a job claimed after the cancel sees it is gone
            return self.fail(404, "job not found")
        self.server.worker.cancel(m.group(1))
        log(f"job {m.group(1)} deleted")
        self.reply(200, {"message": "deleted"})


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # on Windows SO_REUSEADDR would let a second server share the port
    daemon_threads = True

    def server_bind(self):
        # HTTPServer.server_bind also calls socket.getfqdn(), a reverse DNS lookup that took over
        # 30 s on a macOS runner before the engine could answer. The name is never used here.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]


def port_taken(port):
    """True if something answers on 127.0.0.1:port. With SO_REUSEADDR, macOS lets a new server bind
    127.0.0.1:port while another listens on *:port (the Docker engine), and takes its traffic."""
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        return True
    except OSError:
        return False


class Server6(Server):
    address_family = socket.AF_INET6


def lock_data(folder):
    """An exclusive lock on <folder>/engine.lock, held for the engine's life: a second engine on the same
    data (serve.py --port N by hand) would flip the first one's job to pending and cut its CSV."""
    os.makedirs(folder, exist_ok=True)
    f = open(os.path.join(folder, "engine.lock"), "a+")
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise OSError("its engine.lock is held")
    return f


def in_container():
    """True inside a Docker or Podman container (each leaves its marker file at the root)."""
    return os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv")


def make_servers(port, store, worker, api_key="", host="127.0.0.1", web_mode=False, allowed_hosts=None,
                 admin_user="", admin_pass="", cors_origins=None, cors_credentials=True,
                 cookie_name=SESSION_COOKIE, cookie_secure=False, db_info=None, user_store=None,
                 jwt_secret="", jwt_expire_days=auth.DEFAULT_EXPIRE_DAYS,
                 evo_url="", evo_key="", evo_prefix="mapsleads",
                 openrouter_key="", openrouter_model=ai_agent.DEFAULT_MODEL,
                 resend_api_key="", resend_from="",
                 is_production=False, frontend_url="", backend_url=""):
    """The server on host:port. On 127.0.0.1 also one on [::1]:port when this machine has IPv6
    loopback (Windows tries ::1 first for "localhost" and waits ~2 s before falling back)."""
    if port and port_taken(port):
        raise OSError(f"something already listens on port {port}")
    servers = [Server((host, port), Handler)]
    if host == "127.0.0.1":
        try:
            servers.append(Server6(("::1", servers[0].server_address[1]), Handler))
        except OSError:
            pass
    eff_secret = jwt_secret or (hashlib.sha256(f"{admin_user}:{admin_pass}:gmskit-jwt".encode("utf-8")).hexdigest() if (admin_user and admin_pass) else "")
    for s in servers:
        s.store, s.worker, s.api_key = store, worker, api_key
        s.web_mode = web_mode
        s.allowed_hosts = allowed_hosts
        s.admin_user = admin_user
        s.admin_pass = admin_pass
        s.jwt_secret = eff_secret
        s.jwt_expire_days = max(1, int(jwt_expire_days or auth.DEFAULT_EXPIRE_DAYS))
        s.cors_origins = cors_origins or set()
        s.cors_credentials = cors_credentials
        s.cookie_name = cookie_name or SESSION_COOKIE
        s.cookie_secure = cookie_secure
        s.db_info = db_info or {"configured": False, "name": "web_screpar"}
        s.user_store = user_store
        s.evo_url = evo_url
        s.evo_key = evo_key
        s.evo_prefix = evo_prefix or "mapsleads"
        s.openrouter_key = openrouter_key
        s.openrouter_model = openrouter_model or ai_agent.DEFAULT_MODEL
        s.resend_api_key = resend_api_key
        s.resend_from = resend_from or resend_email.DEFAULT_FROM_EMAIL
        s.is_production = bool(is_production)
        s.frontend_url = frontend_url
        s.backend_url = backend_url
        s.campaign_runner = campaign_worker.CampaignRunner(store, log)
        s.email_campaign_runner = email_campaign_worker.EmailCampaignRunner(store, log)
    return servers


def main():
    env = read_env()
    is_production = _as_bool(env.get("IS_PRODUCTION"), default=False)
    frontend_url = (
        (env.get("FRONTEND_URL_PROD") or "https://frontendleads-production.up.railway.app").strip().rstrip("/")
        if is_production
        else (env.get("FRONTEND_URL_LOCAL") or "http://localhost:3000").strip().rstrip("/")
    )
    backend_url = (
        (env.get("BACKEND_URL_PROD") or "https://backendleads-production.up.railway.app").strip().rstrip("/")
        if is_production
        else (env.get("BACKEND_URL_LOCAL") or "http://localhost:8081").strip().rstrip("/")
    )
    web_default = True if is_production else (env["SCRAPER_WEB_MODE"].strip().lower() not in ("0", "false", "no", "off"))
    default_host = "0.0.0.0" if (is_production or in_container()) else (env["SCRAPER_HOST"].strip() or "127.0.0.1")
    default_data = env["SCRAPER_DATA_DIR"].strip() or os.path.join(browser.HOME, "data")
    ap = argparse.ArgumentParser(description="Google Maps Scraper Web (HTTP API e interface web).")
    ap.add_argument("--port", type=int, help="porta HTTP (padrão: PORT ou SCRAPER_PORT, senão 8080)")
    ap.add_argument("--data", default=default_data, help="pasta de jobs e resultados")
    ap.add_argument("--host", default=default_host, help="endereço de bind (127.0.0.1 para local ou 0.0.0.0 para Web/Docker)")
    ap.add_argument("--local-only", action="store_true", help="restringe Host/Origin apenas a localhost")
    a = ap.parse_args()
    web_mode = False if a.local_only else web_default
    raw_hosts = env["ALLOWED_HOSTS"].strip()
    allowed_hosts = {h.strip().lower() for h in raw_hosts.split(",") if h.strip()} if raw_hosts else {"*"}
    try:
        port = a.port or int(env["PORT"] or env["SCRAPER_PORT"] or 8080)
    except ValueError:
        sys.exit(f"✗ PORT/SCRAPER_PORT inválido: {(env['PORT'] or env['SCRAPER_PORT'])!r}")
    browser.make_home()
    browser.sweep_profiles()
    try:
        hold = lock_data(a.data)  # noqa: F841 - held for the engine's life
    except OSError as e:
        sys.exit(f"✗ Outro engine já está usando {a.data}: {e}. Pare-o antes (python scripts/engine.py stop).")
    pg_sync = database.PostgresSync(env, log)
    store = jobs.Store(a.data, pg_sync=pg_sync)
    user_store = users.UserStore(a.data, pg_sync=pg_sync)
    headless = env["SCRAPER_HEADLESS"].strip().lower() not in ("0", "false", "no", "off")
    worker = jobs.Worker(store, log, headless=headless)
    admin_user = env["USER_ADMIN"].strip()
    admin_pass = env["PASSWORD_ADMIN"]
    raw_cors = env["CORS_ORIGINS"].strip()
    cors_origins = {o.strip().rstrip("/").lower() for o in raw_cors.split(",") if o.strip()} if raw_cors else set()
    if frontend_url:
        cors_origins.add(frontend_url.lower())
    if not is_production:
        cors_origins.update({"http://localhost:3000", "http://127.0.0.1:3000"})
    cors_credentials = env["CORS_ALLOW_CREDENTIALS"].strip().lower() not in ("0", "false", "no", "off")
    cookie_name = env["SESSION_COOKIE_NAME"].strip() or SESSION_COOKIE
    cookie_secure = True if is_production else _as_bool(env["SESSION_COOKIE_SECURE"], default=False)
    db_info = pg_sync.info()
    jwt_secret = env["JWT_SECRET_KEY"].strip()
    try:
        jwt_expire_days = int(env["JWT_EXPIRE_DAYS"] or auth.DEFAULT_EXPIRE_DAYS)
    except ValueError:
        jwt_expire_days = auth.DEFAULT_EXPIRE_DAYS
    if bool(admin_user) ^ bool(admin_pass):
        log("aviso: defina USER_ADMIN e PASSWORD_ADMIN juntos no .env para ativar a tela de login")
    try:
        servers = make_servers(port, store, worker, env["SCRAPER_API_KEY"], a.host, web_mode=web_mode,
                               allowed_hosts=allowed_hosts, admin_user=admin_user, admin_pass=admin_pass,
                               cors_origins=cors_origins, cors_credentials=cors_credentials,
                               cookie_name=cookie_name, cookie_secure=cookie_secure, db_info=db_info,
                               user_store=user_store, jwt_secret=jwt_secret, jwt_expire_days=jwt_expire_days,
                               evo_url=env["EVOLUTION_API_URL"].strip(), evo_key=env["EVOLUTION_API_KEY"].strip(),
                               evo_prefix=env["EVOLUTION_INSTANCE_PREFIX"].strip() or "mapsleads",
                               openrouter_key=env["OPENROUTER_API_KEY"].strip(),
                               openrouter_model=env["OPENROUTER_MODEL"].strip() or ai_agent.DEFAULT_MODEL,
                               resend_api_key=env["RESEND_API_KEY"].strip(),
                               resend_from=env["RESEND_FROM"].strip(),
                               is_production=is_production, frontend_url=frontend_url, backend_url=backend_url)
    except OSError as e:
        sys.exit(f"✗ Não foi possível escutar em {a.host}:{port}: {e}")
    # Only now: an engine that cannot bind (another one runs on this data) must not touch its jobs.
    resumed, failed = store.recover()
    if resumed:
        log(f"{resumed} job(s) were still working when the engine last stopped: they resume from their last "
            "finished keyword")
    if failed:
        log(f"{failed} job(s) stopped mid-run {jobs.MAX_RESUMES + 1} times: marked failed, rows kept")
    try:
        imported = store.import_kit1(os.path.join(browser.HOME, "kit1"), log)
    except Exception as e:  # the old jobs never stop the engine from starting
        imported = 0
        log(f"kit 1.x jobs not imported, tried again on the next start: {type(e).__name__}: {e}")
    if imported:
        log(f"{imported} job(s) from kit 1.x imported with their results")
    worker.start()
    chrome = browser.find_chrome()
    where = f"http://localhost:{port}" if a.host == "127.0.0.1" else \
        f"{a.host}:{port} in this container, published on the host's 127.0.0.1"
    log(f"engine {VERSION} on {where} (browser: {chrome or 'none found'}{'' if headless else ', as a window'}"
        f"{', login admin ativo' if (admin_user and admin_pass) else ''}"
        f"{', API key required' if env['SCRAPER_API_KEY'] else ''})")
    if not headless and browser.always_headless(chrome):
        log("SCRAPER_HEADLESS=0 is set, but the only browser is the downloaded headless shell, which cannot "
            "open a window: install Google Chrome (or Chromium, Edge, Brave) for window mode")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    if hasattr(signal, "SIGBREAK"):  # Windows: scripts/engine.py stop sends Ctrl-Break to the engine's group
        signal.signal(signal.SIGBREAK, lambda *_: sys.exit(0))
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    code = 0
    try:
        servers[0].serve_forever()
    except KeyboardInterrupt:
        pass
    except Exception as e:  # noqa: BLE001
        log(f"engine crashed: {type(e).__name__}: {e}")
        code = 1
    finally:
        worker.shutdown(wait=8)  # the job in progress saves its place and resumes on the next start
        log("engine stopped")
        # Website-pass threads may still be inside a fetch (up to SITE_HARD s each); the interpreter
        # would wait for them before closing the socket. The job is already saved: leave now.
        os._exit(code)


if __name__ == "__main__":
    main()
