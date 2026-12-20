"""Interface Web profissional (PT-BR) do Google Maps Scraper Web.

Mantém 100% de compatibilidade com CSP estrito (style/script por nonce, zero CDN externa, zero innerHTML).
"""

PAGE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Maps Leads — Buscador de Empresas (Leads B2B)</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 24 24%27%3E%3Crect width=%2724%27 height=%2724%27 rx=%276%27 fill=%27%23059669%27/%3E%3Cpath fill=%27%23fff%27 d=%27M12 5a5 5 0 0 0-5 5c0 3.7 5 9.2 5 9.2s5-5.5 5-9.2a5 5 0 0 0-5-5zm0 6.8a1.8 1.8 0 1 1 0-3.6 1.8 1.8 0 0 1 0 3.6z%27/%3E%3C/svg%3E">
<style nonce="{nonce}">
:root {{
  color-scheme: light;
  --bg: #f8fafc;
  --surface: #ffffff;
  --surface-2: #f1f5f9;
  --ink: #0f172a;
  --ink-2: #334155;
  --muted: #64748b;
  --border: #e2e8f0;
  --border-strong: #cbd5e1;
  --accent: #059669;
  --accent-hover: #047857;
  --accent-ink: #ffffff;
  --accent-soft: rgba(5, 150, 105, 0.09);
  --blue: #2563eb;
  --blue-soft: rgba(37, 99, 235, 0.10);
  --amber: #d97706;
  --amber-soft: rgba(217, 119, 6, 0.11);
  --danger: #dc2626;
  --danger-soft: rgba(220, 38, 38, 0.09);
  --ring: rgba(5, 150, 105, 0.35);
  --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04);
  --shadow-md: 0 4px 20px rgba(15, 23, 42, 0.06), 0 1px 3px rgba(15, 23, 42, 0.04);
  --radius: 14px;
  --radius-sm: 9px;
  --sans: "Inter", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --bg: #090d12;
  --surface: #111720;
  --surface-2: #18202c;
  --ink: #f1f5f9;
  --ink-2: #cbd5e1;
  --muted: #94a3b8;
  --border: #1e293b;
  --border-strong: #334155;
  --accent: #10b981;
  --accent-hover: #34d399;
  --accent-ink: #052e1e;
  --accent-soft: rgba(16, 185, 129, 0.13);
  --blue: #60a5fa;
  --blue-soft: rgba(96, 165, 250, 0.14);
  --amber: #fbbf24;
  --amber-soft: rgba(251, 191, 36, 0.14);
  --danger: #f87171;
  --danger-soft: rgba(248, 113, 113, 0.14);
  --ring: rgba(16, 185, 129, 0.4);
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.25);
  --shadow-md: 0 8px 28px rgba(0, 0, 0, 0.35);
}}
* {{ box-sizing: border-box; }}
::selection {{ background: var(--accent-soft); color: var(--ink); }}
html {{ scroll-behavior: smooth; }}
body {{
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 15px/1.55 var(--sans);
  -webkit-font-smoothing: antialiased;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}}
a {{ color: inherit; text-underline-offset: 3px; }}
button, input, select, textarea {{ font: inherit; color: inherit; }}
[hidden] {{ display: none !important; }}
:focus-visible {{ outline: 2.5px solid var(--ring); outline-offset: 2px; }}

/* Topbar */
.topbar {{
  position: sticky;
  top: 0;
  z-index: 30;
  background: color-mix(in srgb, var(--surface) 88%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
}}
.topbar-inner {{
  max-width: 1120px;
  margin: 0 auto;
  padding: 0 24px;
  min-height: 64px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}}
.brand {{
  display: flex;
  align-items: center;
  gap: 11px;
  text-decoration: none;
}}
.brand-mark {{
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: var(--accent);
  color: var(--accent-ink);
  display: grid;
  place-items: center;
  flex: none;
  box-shadow: 0 2px 8px color-mix(in srgb, var(--accent) 30%, transparent);
}}
.brand-text {{ display: grid; line-height: 1.15; }}
.brand-name {{ font-weight: 700; font-size: 1rem; letter-spacing: -.02em; }}
.brand-sub {{ font-size: .75rem; color: var(--muted); display: inline-flex; align-items: center; gap: 6px; }}
.live-dot {{
  width: 7px; height: 7px; border-radius: 50%; background: var(--accent); display: inline-block;
  box-shadow: 0 0 0 3px var(--accent-soft);
}}
.tabs {{
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 11px;
}}
.tab {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 36px;
  padding: 0 14px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--muted);
  font-size: .88rem;
  font-weight: 600;
  cursor: pointer;
  transition: color .15s, background-color .15s, box-shadow .15s;
}}
.tab:hover {{ color: var(--ink); }}
.tab[aria-selected=true] {{
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-sm);
}}
.tab-badge {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  font: 600 .72rem/1 var(--mono);
  font-variant-numeric: tabular-nums;
  background: var(--border);
  color: var(--ink-2);
}}
.tab[aria-selected=true] .tab-badge {{ background: var(--accent-soft); color: var(--accent); }}
.top-actions {{ display: flex; align-items: center; gap: 8px; }}
.ghost-link {{
  display: inline-flex; align-items: center; gap: 6px; height: 36px; padding: 0 12px;
  border-radius: 8px; font-size: .85rem; font-weight: 500; color: var(--muted); text-decoration: none;
  transition: background-color .15s, color .15s;
}}
.ghost-link:hover {{ background: var(--surface-2); color: var(--ink); }}
.icon-btn {{
  width: 36px; height: 36px; padding: 0; border: 1px solid var(--border); border-radius: 9px;
  background: var(--surface); color: var(--muted); display: grid; place-items: center; cursor: pointer;
  transition: border-color .15s, color .15s, background-color .15s;
}}
.icon-btn:hover {{ border-color: var(--border-strong); color: var(--ink); background: var(--surface-2); }}

/* Layout */
main {{
  width: 100%;
  max-width: 1120px;
  margin: 0 auto;
  padding: 28px 24px 64px;
  flex: 1;
}}
.stack {{ display: grid; gap: 22px; }}
.card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
}}
.card-pad {{ padding: 24px; }}
.card-head {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 16px;
  margin-bottom: 18px;
}}
.card-title {{ margin: 0; font-size: 1.12rem; font-weight: 700; letter-spacing: -.018em; }}
.card-sub {{ margin: 3px 0 0; font-size: .875rem; color: var(--muted); }}
.soft {{ color: var(--muted); font-size: .85rem; }}
.mono {{ font-family: var(--mono); font-size: .84em; font-variant-numeric: tabular-nums; }}

/* Update banner */
.update {{
  margin-bottom: 18px;
  padding: 12px 16px;
  border: 1px solid color-mix(in srgb, var(--accent) 30%, var(--border));
  border-radius: var(--radius-sm);
  background: var(--accent-soft);
  font-size: .875rem;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}}
.update code {{ font-family: var(--mono); font-size: .82rem; background: var(--surface); padding: 2px 6px; border-radius: 5px; }}

/* Form */
form {{ display: grid; gap: 18px; }}
.ww {{ display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }}
.pick {{ display: grid; gap: 7px; align-content: start; }}
.field-label {{ font-size: .84rem; font-weight: 600; color: var(--ink-2); display: flex; align-items: center; justify-content: space-between; }}
.search {{
  display: flex;
  align-items: center;
  gap: 10px;
  height: 46px;
  padding: 0 14px;
  background: var(--bg);
  border: 1.5px solid var(--border);
  border-radius: 10px;
  transition: border-color .15s, background-color .15s, box-shadow .15s;
}}
.search:hover {{ border-color: var(--border-strong); }}
.search:focus-within {{
  background: var(--surface);
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--ring);
}}
.search svg {{ flex: none; color: var(--muted); }}
.search:focus-within svg {{ color: var(--accent); }}
.search input {{
  flex: 1;
  min-width: 0;
  height: 100%;
  padding: 0;
  border: 0;
  outline: 0;
  background: transparent;
  font-size: .95rem;
}}
.search input::placeholder {{ color: var(--muted); }}
.box {{ position: relative; }}
.opts {{
  position: absolute;
  z-index: 20;
  left: 0;
  right: 0;
  top: calc(100% + 6px);
  max-height: 270px;
  overflow-y: auto;
  margin: 0;
  padding: 5px;
  list-style: none;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 11px;
  box-shadow: var(--shadow-md);
}}
.opts li {{
  padding: 9px 11px;
  border-radius: 7px;
  font-size: .9rem;
  cursor: pointer;
  transition: background-color .1s;
}}
.opts li:hover, .opts li[aria-selected=true] {{ background: var(--accent-soft); color: var(--accent); font-weight: 500; }}
.row {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.tags:empty {{ display: none; }}
.tag {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 10px;
  border: 1px solid color-mix(in srgb, var(--accent) 32%, transparent);
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
  font-size: .82rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color .15s;
}}
.tag:hover {{ background: color-mix(in srgb, var(--accent) 18%, transparent); }}

/* Collect chips */
.collect {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  margin: 0;
  padding: 14px 16px;
  border: 1px solid var(--border);
  border-radius: 11px;
  background: var(--bg);
}}
.collect-title {{ font-size: .8rem; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); margin-right: 6px; }}
.collect-choice {{ display: inline-flex; align-items: center; gap: 4px; }}
.chip {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 36px;
  padding: 0 13px;
  font-size: .88rem;
  font-weight: 500;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface);
  cursor: pointer;
  transition: border-color .15s, background-color .15s, color .15s;
}}
.chip:hover {{ border-color: var(--border-strong); }}
.chip:has(input:checked) {{
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}}
.chip input {{ width: 15px; height: 15px; margin: 0; accent-color: var(--accent); cursor: pointer; }}
button.info-button {{
  width: 28px; height: 28px; padding: 0; border-radius: 50%; border: 1px solid var(--border);
  background: var(--surface); color: var(--muted); font-size: .78rem; font-weight: 700; cursor: pointer;
}}
button.info-button:hover {{ color: var(--ink); border-color: var(--border-strong); }}
.info-note[popover] {{
  width: min(360px, calc(100vw - 32px));
  padding: 18px 20px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface);
  color: var(--ink);
  font-size: .88rem;
  line-height: 1.55;
  box-shadow: var(--shadow-md);
}}
.info-note p {{ margin: 8px 0 0; color: var(--ink-2); }}

/* Collapsible sections */
.accordions {{ border: 1px solid var(--border); border-radius: 11px; overflow: hidden; }}
details {{ border-bottom: 1px solid var(--border); background: var(--surface); }}
details:last-of-type {{ border-bottom: 0; }}
summary {{
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 13px 16px;
  font-size: .9rem;
  font-weight: 600;
  color: var(--ink-2);
  cursor: pointer;
  transition: background-color .15s, color .15s;
}}
summary::-webkit-details-marker {{ display: none; }}
summary:hover {{ background: var(--bg); color: var(--ink); }}
summary::after {{ content: "+"; font: 400 1.2rem/1 var(--mono); color: var(--muted); }}
details[open] summary {{ border-bottom: 1px solid var(--border); background: var(--bg); color: var(--ink); }}
details[open] summary::after {{ content: "\\2212"; }}
.body {{
  display: grid;
  gap: 14px;
  align-items: start;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  padding: 16px;
}}
.body label {{ display: grid; gap: 6px; font-size: .84rem; font-weight: 600; color: var(--ink-2); }}
.body input, .body textarea {{
  width: 100%;
  padding: 9px 12px;
  color: var(--ink);
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 8px;
  font-weight: 400;
  font-size: .9rem;
}}
.body input:focus, .body textarea:focus {{ background: var(--surface); border-color: var(--accent); outline: 0; box-shadow: 0 0 0 3px var(--ring); }}
.body input[type=number] {{ font-family: var(--mono); }}
.body textarea {{ min-height: 82px; font: .86rem/1.5 var(--mono); resize: vertical; }}
.body .wide {{ grid-column: 1 / -1; }}
.body .chip {{ border-radius: 9px; height: auto; padding: 10px 13px; }}

/* Buttons & status */
.btn {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  height: 36px;
  padding: 0 13px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
  color: var(--ink-2);
  font-size: .84rem;
  font-weight: 600;
  cursor: pointer;
  transition: border-color .15s, background-color .15s, color .15s, transform .1s;
}}
.btn:hover {{ border-color: var(--border-strong); background: var(--surface-2); color: var(--ink); }}
.btn:active {{ transform: translateY(0.5px); }}
.btn.primary {{
  height: 44px;
  padding: 0 22px;
  border-color: var(--accent);
  background: var(--accent);
  color: var(--accent-ink);
  font-size: .92rem;
  box-shadow: 0 2px 10px color-mix(in srgb, var(--accent) 26%, transparent);
}}
.btn.primary:hover {{ background: var(--accent-hover); border-color: var(--accent-hover); color: var(--accent-ink); }}
.btn.primary:disabled {{ opacity: .6; cursor: progress; }}
.btn.accent-outline {{
  border-color: color-mix(in srgb, var(--accent) 45%, var(--border));
  color: var(--accent);
  background: var(--accent-soft);
}}
.btn.accent-outline:hover {{ background: color-mix(in srgb, var(--accent) 16%, transparent); border-color: var(--accent); }}
.btn.danger:hover {{ border-color: color-mix(in srgb, var(--danger) 45%, var(--border)); background: var(--danger-soft); color: var(--danger); }}
.go {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 16px;
  padding-top: 4px;
}}
#msg {{ margin: 0; font-size: .88rem; font-weight: 500; }}
#msg.ok {{ color: var(--accent); }}
#msg.bad {{ color: var(--danger); }}
.keybox {{
  display: grid; gap: 6px; padding: 14px 16px; border-radius: 10px;
  border: 1px solid color-mix(in srgb, var(--amber) 40%, var(--border));
  background: var(--amber-soft); font-size: .86rem; font-weight: 600;
}}
.keybox input {{ height: 40px; padding: 0 12px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); }}

/* Jobs Table */
.filter-input {{
  height: 36px;
  width: 240px;
  max-width: 100%;
  padding: 0 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg);
  font-size: .86rem;
}}
.filter-input:focus {{ background: var(--surface); border-color: var(--accent); outline: 0; box-shadow: 0 0 0 3px var(--ring); }}
.scroll {{ overflow-x: auto; margin: 0 -24px; padding: 0 24px; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ padding: 14px 12px 14px 0; text-align: left; vertical-align: middle; border-bottom: 1px solid var(--border); }}
th {{
  padding-top: 0;
  padding-bottom: 10px;
  color: var(--muted);
  font-size: .74rem;
  font-weight: 700;
  letter-spacing: .06em;
  text-transform: uppercase;
}}
tbody tr:last-child td {{ border-bottom: 0; }}
tbody tr:hover td {{ background: color-mix(in srgb, var(--surface-2) 55%, transparent); }}
.job-name {{ font-weight: 600; color: var(--ink); font-size: .92rem; }}
td.when {{ font-family: var(--mono); font-size: .8rem; color: var(--muted); white-space: nowrap; }}
.pill {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: .78rem;
  font-weight: 600;
  background: var(--surface-2);
  color: var(--ink-2);
}}
.pill::before {{ content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--muted); }}
.pill.ok {{ background: var(--accent-soft); color: var(--accent); }}
.pill.ok::before {{ background: var(--accent); }}
.pill.working {{ background: var(--amber-soft); color: var(--amber); }}
.pill.working::before {{ background: var(--amber); animation: pulse 1.4s ease-in-out infinite; }}
.pill.failed {{ background: var(--danger-soft); color: var(--danger); }}
.pill.failed::before {{ background: var(--danger); }}
@keyframes pulse {{ 0%, 100% {{ opacity: 1; transform: scale(1); }} 50% {{ opacity: .45; transform: scale(.8); }} }}
.count {{ margin-top: 4px; font-family: var(--mono); font-size: .78rem; color: var(--muted); font-variant-numeric: tabular-nums; }}
progress {{ display: block; width: 100%; max-width: 170px; height: 5px; margin-top: 6px; accent-color: var(--accent); }}
.note {{ margin-top: 4px; color: var(--danger); font-size: .8rem; max-width: 42ch; }}

/* Analytics */
.an-bar {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 16px;
  padding: 16px 20px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
}}
.an-select-wrap {{ flex: 1 1 300px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }}
.an-select-wrap label {{ font-size: .84rem; font-weight: 600; color: var(--muted); white-space: nowrap; }}
.an-select-wrap select {{
  flex: 1 1 240px;
  height: 40px;
  padding: 0 12px;
  border: 1px solid var(--border);
  border-radius: 9px;
  background: var(--bg);
  font-size: .9rem;
  font-weight: 500;
  cursor: pointer;
}}
.an-select-wrap select:focus {{ border-color: var(--accent); outline: 0; box-shadow: 0 0 0 3px var(--ring); }}
.kpi-strip {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
  gap: 1px;
  background: var(--border);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  box-shadow: var(--shadow-sm);
}}
.kpi {{ padding: 18px 20px; background: var(--surface); display: grid; gap: 4px; align-content: start; }}
.kpi-label {{ font-size: .78rem; font-weight: 600; color: var(--muted); }}
.kpi-val {{ font-size: 1.65rem; font-weight: 700; letter-spacing: -.03em; line-height: 1.15; font-variant-numeric: tabular-nums; }}
.kpi-val.accent {{ color: var(--accent); }}
.kpi-sub {{ font-size: .78rem; font-family: var(--mono); color: var(--muted); font-variant-numeric: tabular-nums; }}
.an-grid {{ display: grid; gap: 18px; grid-template-columns: repeat(2, minmax(0, 1fr)); }}
.an-panel {{
  padding: 22px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
  display: grid;
  gap: 16px;
  align-content: start;
}}
.an-panel.wide {{ grid-column: 1 / -1; }}
.an-panel-head {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border);
}}
.an-panel h3 {{ margin: 0; font-size: .98rem; font-weight: 700; letter-spacing: -.01em; }}
.an-meta {{ font-family: var(--mono); font-size: .76rem; color: var(--muted); }}
.bars {{ display: grid; gap: 12px; }}
.bar-row {{ display: grid; gap: 6px; }}
.bar-row.clickable {{ cursor: pointer; padding: 7px 10px; margin: -7px -10px; border-radius: 9px; transition: background-color .15s; }}
.bar-row.clickable:hover {{ background: var(--surface-2); }}
.bar-top {{ display: flex; align-items: baseline; justify-content: space-between; gap: 12px; font-size: .86rem; }}
.bar-name {{ font-weight: 500; color: var(--ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.bar-num {{ flex: none; font-family: var(--mono); font-size: .8rem; font-weight: 500; color: var(--muted); font-variant-numeric: tabular-nums; }}
.bar-track {{ height: 8px; background: var(--surface-2); border-radius: 999px; overflow: hidden; }}
.bar-fill {{ height: 100%; border-radius: 999px; background: var(--accent); transition: width .4s cubic-bezier(.16, 1, .3, 1); }}
.bar-fill.blue {{ background: var(--blue); }}
.bar-fill.amber {{ background: var(--amber); }}
.bar-fill.danger {{ background: var(--danger); }}
.bar-fill.muted {{ background: var(--muted); }}

/* Donut chart */
.donut-wrap {{ display: flex; flex-wrap: wrap; align-items: center; gap: 24px; }}
.donut-svg {{ width: 152px; height: 152px; flex: none; }}
.donut-legend {{ flex: 1 1 160px; display: grid; gap: 10px; }}
.leg-item {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: .86rem; }}
.leg-left {{ display: flex; align-items: center; gap: 8px; color: var(--ink-2); font-weight: 500; }}
.leg-dot {{ width: 10px; height: 10px; border-radius: 3px; flex: none; }}
.leg-val {{ font-family: var(--mono); font-size: .82rem; color: var(--muted); font-variant-numeric: tabular-nums; }}

/* Preview table inside Analytics */
.lead-link {{ color: var(--accent); text-decoration: none; font-weight: 500; }}
.lead-link:hover {{ text-decoration: underline; }}
.an-empty {{
  padding: 52px 24px;
  text-align: center;
  background: var(--surface);
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius);
  display: grid;
  gap: 12px;
  justify-items: center;
}}
.an-empty h3 {{ margin: 0; font-size: 1.05rem; }}
.an-empty p {{ margin: 0; max-width: 44ch; color: var(--muted); font-size: .9rem; }}
.guide-bar {{
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
  padding: 16px 20px; background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); box-shadow: var(--shadow-sm);
}}
.guide-step {{ display: flex; align-items: flex-start; gap: 11px; }}
.guide-num {{
  width: 26px; height: 26px; border-radius: 8px; flex: none;
  background: var(--accent-soft); color: var(--accent);
  display: grid; place-items: center; font: 700 .8rem/1 var(--mono);
}}
.guide-step strong {{ display: block; font-size: .86rem; color: var(--ink); line-height: 1.3; }}
.guide-step span {{ display: block; font-size: .8rem; color: var(--muted); margin-top: 2px; line-height: 1.4; }}
.info-banner {{
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 16px;
  padding: 12px 16px; border-radius: 10px; background: var(--accent-soft);
  border: 1px solid color-mix(in srgb, var(--accent) 26%, var(--border));
  font-size: .86rem; color: var(--ink-2);
}}
.info-banner strong {{ color: var(--accent); }}
@media (max-width: 780px) {{ .guide-bar {{ grid-template-columns: 1fr; }} }}

footer {{
  max-width: 1120px;
  width: 100%;
  margin: 0 auto;
  padding: 18px 24px 32px;
  border-top: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  font-size: .8rem;
  color: var(--muted);
}}
footer a {{ text-decoration: none; }}
footer a:hover {{ color: var(--accent); }}

@media (max-width: 780px) {{
  .an-grid {{ grid-template-columns: 1fr; }}
  .topbar-inner {{ padding: 10px 16px; }}
  main {{ padding: 18px 16px 48px; }}
  .card-pad {{ padding: 18px; }}
  .scroll {{ margin: 0 -18px; padding: 0 18px; }}
}}
@media (max-width: 560px) {{
  .btn.primary {{ width: 100%; }}
  .filter-input {{ width: 100%; }}
  thead {{ display: none; }}
  tr, td {{ display: block; }}
  tr {{ padding: 12px 0; border-bottom: 1px solid var(--border); }}
  td {{ padding: 3px 0; border: 0; }}
  td .row {{ margin-top: 8px; }}
}}
@media (prefers-reduced-motion: reduce) {{
  * {{ transition: none !important; animation: none !important; }}
}}
</style></head><body>

<header class="topbar">
  <div class="topbar-inner">
    <a href="#busca" class="brand" id="brand-link">
      <span class="brand-mark" aria-hidden="true">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>
      </span>
      <span class="brand-text">
        <span class="brand-name">Maps Leads</span>
        <span class="brand-sub"><span class="live-dot" aria-hidden="true"></span>Empresas &amp; Leads B2B · v{version}</span>
      </span>
    </a>

    <nav class="tabs" role="tablist" aria-label="Navegação principal">
      <button type="button" class="tab" id="tab-main" role="tab" aria-selected="true" aria-controls="panel-main">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
        Buscar Empresas
      </button>
      <button type="button" class="tab" id="tab-analytics" role="tab" aria-selected="false" aria-controls="panel-analytics">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="M7 14l4-4 3 3 5-6"/></svg>
        Análise de Empresas
        <span class="tab-badge" id="an-count">0</span>
      </button>
    </nav>

    <div class="top-actions">
      <a class="ghost-link" href="/api/docs">Docs API</a>
      <button type="button" class="icon-btn" id="theme-btn" aria-label="Alternar tema claro/escuro" title="Alternar tema">
        <svg id="theme-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
      </button>
      <button type="button" class="btn danger" id="logout-btn" {logout_hidden} title="Encerrar sessão">Sair</button>
    </div>
  </div>
</header>

<main>
  <div class="update" id="update" role="status" hidden>
    <span><b>Nova versão v<span id="up-v"></span> disponível</b> (atual: v{version}).</span>
    <span><a id="up-link" href="{repo}/releases/latest" target="_blank" rel="noopener">Ver novidades</a></span>
  </div>

  <!-- ABA 1: BUSCA E JOBS -->
  <div id="panel-main" class="stack" role="tabpanel" aria-labelledby="tab-main">
    <div class="guide-bar" aria-label="Como funciona">
      <div class="guide-step">
        <span class="guide-num">1</span>
        <div><strong>Defina o nicho e a cidade</strong><span>Escolha o tipo de empresa (ex.: Dentistas) e a cidade que deseja prospectar.</span></div>
      </div>
      <div class="guide-step">
        <span class="guide-num">2</span>
        <div><strong>Coleta automática de empresas</strong><span>Cada lead coletado é uma empresa real do Google Maps com telefone, endereço, nota, e-mail e redes sociais.</span></div>
      </div>
      <div class="guide-step">
        <span class="guide-num">3</span>
        <div><strong>Analise e baixe a planilha</strong><span>Veja os gráficos na aba <em>Análise de Empresas</em> e exporte sua lista pronta para Excel ou CRM.</span></div>
      </div>
    </div>

    <section class="card card-pad" aria-labelledby="h-new">
      <div class="card-head">
        <div>
          <h1 class="card-title" id="h-new">Buscar empresas (Leads B2B)</h1>
          <p class="card-sub">Os leads coletados são <strong>empresas e estabelecimentos comerciais</strong> cadastrados no Google Maps. Você pode adicionar vários nichos e cidades.</p>
        </div>
      </div>

      <form id="f">
        <div class="ww">
          <div class="pick">
            <label class="field-label" for="what">Segmento da empresa <span class="soft">O quê buscar</span></label>
            <div class="box">
              <div class="search">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
                <input id="what" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="what-opts" autocomplete="off" placeholder="Digite para buscar (ex.: Dentistas, Cafeterias, Academias)">
              </div>
              <ul class="opts" id="what-opts" role="listbox" aria-label="Tipos de negócio" hidden></ul>
            </div>
            <div class="row tags" id="whats"></div>
          </div>

          <div class="pick">
            <label class="field-label" for="where">Cidade / Região <span class="soft">Onde buscar</span></label>
            <div class="box">
              <div class="search">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>
                <input id="where" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="where-opts" autocomplete="off" placeholder="Digite a cidade (ex.: São Paulo, Curitiba)">
              </div>
              <ul class="opts" id="where-opts" role="listbox" aria-label="Cidades" hidden></ul>
            </div>
            <div class="row tags" id="wheres"></div>
          </div>
        </div>

        <fieldset class="collect">
          <span class="collect-title">Enriquecer com</span>
          <label class="chip"><input type="checkbox" id="email" checked> E-mails</label>
          <div class="collect-choice">
            <label class="chip"><input type="checkbox" id="socials" checked> Redes sociais</label>
            <button type="button" class="info-button" popovertarget="socials-help" aria-label="Sobre redes sociais" title="Como funciona a busca de redes sociais">?</button>
          </div>
          <div class="collect-choice">
            <label class="chip"><input type="checkbox" id="browser-sites"> Renderizar sites (Playwright)</label>
            <button type="button" class="info-button" popovertarget="browser-help" aria-label="Sobre renderização de sites" title="Como funciona o Playwright">?</button>
          </div>

          <div id="socials-help" class="info-note" popover role="note" aria-label="Coleta de redes sociais">
            <strong>Redes sociais</strong>
            <p>Extrai links de Instagram, Facebook, LinkedIn, TikTok, YouTube e X a partir do site da empresa.</p>
            <p>Reaproveita as páginas já acessadas na busca de e-mails. Desative se quiser apenas os dados diretos do Google Maps.</p>
          </div>
          <div id="browser-help" class="info-note" popover role="note" aria-label="Renderização de sites">
            <strong>Renderizar sites (Playwright)</strong>
            <p>Abre com navegador headless os sites em JavaScript em que a leitura HTTP rápida não encontrou e-mail nem redes sociais.</p>
            <p>Possui limite de 30s extras por job. Deixe desativado para máxima velocidade.</p>
          </div>
        </fieldset>

        <div class="accordions">
          <details>
            <summary>Localização e idioma</summary>
            <div class="body">
              <label for="zoom">Zoom do mapa<input id="zoom" type="number" min="1" max="21" value="15"></label>
              <label for="lang">Idioma<input id="lang" value="pt" maxlength="2" pattern="[A-Za-z]{{2}}"></label>
              <label for="country">País (opcional)<input id="country" maxlength="2" pattern="[A-Za-z]{{2}}" placeholder="automático da cidade"></label>
            </div>
          </details>
          <details>
            <summary>Profundidade, tempo limite e avaliações</summary>
            <div class="body">
              <label for="depth">Profundidade<input id="depth" type="number" min="1" max="1000" value="5"><span class="soft">~20 lugares por nível (máx. ~120 por busca).</span></label>
              <label for="max_time">Tempo limite (segundos)<input id="max_time" type="number" min="1" max="86400" value="600"></label>
              <label for="reviews">Avaliações por lugar<input id="reviews" type="number" min="0" max="5" value="0"><span class="soft">0 a 5 (+2 a 4s por empresa).</span></label>
              <label class="chip wide"><input type="checkbox" id="verify"> Validar domínio de cada e-mail via DNS (registro MX) e remover domínios inexistentes</label>
            </div>
          </details>
          <details>
            <summary>Proxies (opcional)</summary>
            <div class="body">
              <label class="wide" for="proxies">Um proxy por linha
                <textarea id="proxies" rows="3" autocomplete="off" placeholder="http://usuario:senha@proxy.exemplo.com:8000"></textarea>
                <span class="soft">Suporta http://, https:// (com ou sem autenticação) e socks5://. As buscas alternam entre os proxies informados.</span>
              </label>
            </div>
          </details>
        </div>

        <label id="keybox" class="keybox" for="key" hidden>
          <span>Chave de acesso necessária (SCRAPER_API_KEY)</span>
          <input id="key" type="password" autocomplete="off" placeholder="Cole sua chave de API aqui">
        </label>

        <div class="go">
          <p id="msg" role="status" aria-live="polite"></p>
          <button class="btn primary" id="go" type="submit">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="6 4 20 12 6 20 6 4"/></svg>
            Buscar empresas agora
          </button>
        </div>
      </form>
    </section>

    <section class="card card-pad" aria-labelledby="h-jobs">
      <div class="card-head">
        <div>
          <h2 class="card-title" id="h-jobs">Histórico de coletas</h2>
          <p class="card-sub" id="jobs-summary">Acompanhe o progresso em tempo real e exporte ou analise os resultados.</p>
        </div>
        <input class="filter-input" id="job-filter" type="search" placeholder="Filtrar buscas…" aria-label="Filtrar histórico de buscas">
      </div>
      <div class="scroll">
        <table>
          <thead>
            <tr><th>Busca</th><th>Criado em</th><th>Status</th><th>Ações</th></tr>
          </thead>
          <tbody id="jobs"></tbody>
        </table>
      </div>
    </section>
  </div>

  <!-- ABA 2: ANÁLISES -->
  <div id="panel-analytics" class="stack" role="tabpanel" aria-labelledby="tab-analytics" hidden>
    <div class="an-bar">
      <div class="an-select-wrap">
        <label for="an-job">Escopo da análise</label>
        <select id="an-job"><option value="__all__">Todos os jobs — visão geral</option></select>
      </div>
      <div class="row">
        <button type="button" class="btn" id="an-refresh">Atualizar</button>
        <button type="button" class="btn accent-outline" id="an-export" hidden>Exportar Leads CSV</button>
      </div>
    </div>

    <div id="an-status" class="soft" role="status" aria-live="polite"></div>
    <div id="an-content" class="stack"></div>
  </div>
</main>

<footer>
  <span>Maps Leads · Engine v{version} (Python + Headless Chrome)</span>
  <span><a href="/api/docs">Documentação da API</a> · <a href="/healthz">Status</a> · <a href="{repo}" target="_blank" rel="noopener">Base Open-Source</a></span>
</footer>

<script nonce="{nonce}">
const $ = id => document.getElementById(id);

/* Tema claro/escuro com persistência */
(function initTheme() {{
  const root = document.documentElement, key = 'gmskit-theme';
  const saved = (() => {{ try {{ return localStorage.getItem(key); }} catch (e) {{ return null; }} }})();
  const dark = saved ? saved === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
  function apply(isDark) {{
    root.setAttribute('data-theme', isDark ? 'dark' : 'light');
    const icon = $('theme-icon');
    icon.replaceChildren();
    const ns = 'http://www.w3.org/2000/svg';
    if (isDark) {{
      const c = document.createElementNS(ns, 'circle'); c.setAttribute('cx', '12'); c.setAttribute('cy', '12'); c.setAttribute('r', '4'); icon.appendChild(c);
      ['M12 2v2','M12 20v2','M4.93 4.93l1.41 1.41','M17.66 17.66l1.41 1.41','M2 12h2','M20 12h2','M6.34 17.66l-1.41 1.41','M19.07 4.93l-1.41 1.41'].forEach(d => {{
        const p = document.createElementNS(ns, 'path'); p.setAttribute('d', d); icon.appendChild(p);
      }});
    }} else {{
      const p = document.createElementNS(ns, 'path'); p.setAttribute('d', 'M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z'); icon.appendChild(p);
    }}
  }}
  apply(dark);
  $('theme-btn').addEventListener('click', () => {{
    const next = root.getAttribute('data-theme') !== 'dark';
    apply(next);
    try {{ localStorage.setItem(key, next ? 'dark' : 'light'); }} catch (e) {{}}
  }});
}})();

/* API helper */
const AUTH_ENABLED = {auth_enabled};
let key = ''; try {{ key = localStorage.getItem('gmskit-key') || ''; }} catch (e) {{}}
$('key').value = key;
$('key').addEventListener('change', () => {{ key = $('key').value; try {{ localStorage.setItem('gmskit-key', key); }} catch (e) {{}} load(); }});
if ($('logout-btn')) {{
  $('logout-btn').addEventListener('click', async () => {{
    await fetch('/api/auth/logout', {{method: 'POST'}}).catch(() => {{}});
    location.href = '/login';
  }});
}}
function api(method, path, body) {{
  const h = {{}}; if (key) h['X-API-Key'] = key; if (body) h['Content-Type'] = 'application/json';
  return fetch(path, {{method, headers: h, body: body ? JSON.stringify(body) : undefined}}).then(r => {{
    if (r.status === 401) {{
      if (AUTH_ENABLED) {{ location.href = '/login'; throw new Error('Sessão expirada. Redirecionando para o login…'); }}
      $('keybox').hidden = false; throw new Error('Informe a chave de acesso (SCRAPER_API_KEY) para continuar.');
    }}
    return r;
  }});
}}
function say(t, kind) {{ $('msg').textContent = t; $('msg').className = kind || ''; }}
function makeEl(tag, cls, text) {{
  const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e;
}}
function cell(tr, text, cls) {{ const td = makeEl('td', cls, text); tr.appendChild(td); return td; }}
function btn(parent, label, cls, fn) {{
  const b = makeEl('button', 'btn' + (cls ? ' ' + cls : ''), label);
  b.type = 'button'; b.addEventListener('click', fn); parent.appendChild(b); return b;
}}
function fileName(j) {{
  const s = (j.Name || '').normalize('NFKD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);
  return (s || 'results') + '-' + j.ID.slice(0, 8);
}}
async function download(j, fmt) {{
  const r = await api('GET', '/api/v1/jobs/' + j.ID + '/download' + (fmt === 'csv' ? '' : '?format=' + fmt));
  if (!r.ok) return say('Ainda não há resultados disponíveis para este job.', 'bad');
  const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob());
  a.download = fileName(j) + (fmt === 'leads' ? '-leads.csv' : '.' + fmt); document.body.appendChild(a); a.click(); a.remove();
}}
const LABEL = {{pending: 'Aguardando', working: 'Em andamento', ok: 'Concluído', failed: 'Falhou'}};
function progressMeta(j) {{
  const p = j.Progress || {{}};
  if (j.Status === 'pending') return p.keywords_done ? 'retoma na busca ' + (p.keywords_done + 1) : '';
  if (j.Status !== 'working') return p.places ? p.places.toLocaleString('pt-BR') + ' lugares' : '';
  const stage = {{
    search: 'busca ' + Math.min(p.keywords_done + 1, p.keywords_total) + '/' + p.keywords_total,
    reviews: 'avaliações' + (p.reviews_total ? ' ' + p.reviews_done + '/' + p.reviews_total : ''),
    websites: 'verificando sites'
  }}[p.stage] || p.stage || '';
  return stage + ' · ' + (p.places || 0) + ' lugares · ' + (p.percent || 0) + '%';
}}
async function remove(j) {{
  if (!confirm('Excluir "' + j.Name + '" e todos os resultados coletados?')) return;
  const r = await api('DELETE', '/api/v1/jobs/' + j.ID);
  say(r.ok ? 'Coleta excluída.' : 'Não foi possível excluir.', r.ok ? 'ok' : 'bad');
  analyticsCache.delete(j.ID);
  load();
}}

/* Lista de Jobs + filtro */
let allJobs = [], selectedJobId = '__all__', activeTab = 'main', analyticsCache = new Map();
$('job-filter').addEventListener('input', () => renderJobsTable(allJobs));

function renderJobsTable(list) {{
  const q = $('job-filter').value.trim().toLowerCase();
  const filtered = q ? list.filter(j => (j.Name || '').toLowerCase().includes(q)) : list;
  const totalPlaces = list.reduce((a, j) => a + ((j.Progress || {{}}).places || 0), 0);
  $('jobs-summary').textContent = list.length
    ? list.length + ' coleta(s) · ' + totalPlaces.toLocaleString('pt-BR') + ' lugares coletados no total.'
    : 'Acompanhe o progresso em tempo real e exporte ou analise os resultados.';
  const tb = $('jobs'); tb.replaceChildren();
  for (const j of filtered) {{
    const tr = document.createElement('tr');
    const nameTd = cell(tr, '');
    nameTd.appendChild(makeEl('div', 'job-name', j.Name));
    if (j.Error) nameTd.appendChild(makeEl('div', 'note', j.Error));
    const when = new Date(j.Date);
    cell(tr, isNaN(when) ? j.Date : when.toLocaleString('pt-BR', {{dateStyle: 'short', timeStyle: 'short'}}), 'when');
    const st = cell(tr, '');
    st.appendChild(makeEl('span', 'pill ' + j.Status, LABEL[j.Status] || j.Status));
    const meta = progressMeta(j);
    if (meta) st.appendChild(makeEl('div', 'count', meta));
    if (j.Status === 'working') {{
      const bar = document.createElement('progress'); bar.max = 100; bar.value = (j.Progress || {{}}).percent || 0;
      bar.setAttribute('aria-label', 'Progresso de ' + j.Name); st.appendChild(bar);
    }}
    const act = cell(tr, ''), row = makeEl('div', 'row'); act.appendChild(row);
    if (j.Status !== 'pending' || (j.Progress || {{}}).places) {{
      btn(row, 'Analisar', 'accent-outline', () => openAnalytics(j.ID));
      btn(row, 'Leads CSV', '', () => download(j, 'leads'));
      btn(row, 'CSV', '', () => download(j, 'csv'));
      btn(row, 'JSON', '', () => download(j, 'json'));
    }}
    btn(row, 'Excluir', 'danger', () => remove(j));
    tb.appendChild(tr);
  }}
  if (!filtered.length) {{
    const tr = document.createElement('tr');
    const td = cell(tr, list.length ? 'Nenhuma coleta corresponde ao filtro.' : 'Nenhuma coleta ainda. Configure uma busca acima para começar.', 'soft');
    td.colSpan = 4; tb.appendChild(tr);
  }}
}}

async function load() {{
  try {{
    const list = await (await api('GET', '/api/v1/jobs')).json() || [];
    allJobs = list;
    renderJobsTable(list);
    syncAnalyticsJobs(list);
  }} catch (e) {{ say(e.message, 'bad'); }}
}}

/* Abas e Análises */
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
$('brand-link').addEventListener('click', ev => {{ ev.preventDefault(); switchTab('main'); }});
$('an-job').addEventListener('change', () => {{ selectedJobId = $('an-job').value; renderAnalytics(false); }});
$('an-refresh').addEventListener('click', () => {{ analyticsCache.clear(); renderAnalytics(true); }});
$('an-export').addEventListener('click', () => {{
  const j = allJobs.find(x => x.ID === selectedJobId);
  if (j) download(j, 'leads');
}});

function syncAnalyticsJobs(list) {{
  const withData = list.filter(j => j.Status !== 'pending' || (j.Progress || {{}}).places);
  $('an-count').textContent = String(withData.length);
  const sel = $('an-job'), prev = selectedJobId;
  sel.replaceChildren();
  const optAll = makeEl('option', '', 'Todos os jobs — visão geral (' + list.length + ')');
  optAll.value = '__all__'; sel.appendChild(optAll);
  for (const j of withData) {{
    const p = (j.Progress || {{}}).places || 0;
    const o = makeEl('option', '', j.Name + (p ? ' · ' + p + ' lugares' : ''));
    o.value = j.ID; sel.appendChild(o);
  }}
  if (prev !== '__all__' && withData.some(j => j.ID === prev)) sel.value = prev;
  else {{ selectedJobId = '__all__'; sel.value = '__all__'; }}
  $('an-export').hidden = selectedJobId === '__all__';
  if (activeTab === 'analytics' && selectedJobId === '__all__') renderOverview();
}}

function pct(part, total) {{ return total ? Math.round((part / total) * 100) : 0; }}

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

function makeDonutPanel(title, meta, centerVal, centerLabel, slices) {{
  const panel = makeEl('div', 'an-panel');
  const head = makeEl('div', 'an-panel-head');
  head.append(makeEl('h3', '', title), makeEl('span', 'an-meta', meta || ''));
  panel.appendChild(head);
  const wrap = makeEl('div', 'donut-wrap');
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 120 120'); svg.setAttribute('class', 'donut-svg'); svg.setAttribute('aria-hidden', 'true');
  const r = 46, circ = 2 * Math.PI * r;
  const bg = document.createElementNS(ns, 'circle');
  bg.setAttribute('cx', '60'); bg.setAttribute('cy', '60'); bg.setAttribute('r', String(r));
  bg.setAttribute('fill', 'none'); bg.setAttribute('stroke', 'var(--surface-2)'); bg.setAttribute('stroke-width', '14');
  svg.appendChild(bg);
  const total = slices.reduce((a, s) => a + s.value, 0) || 1;
  let offset = 0;
  for (const s of slices) {{
    if (!s.value) continue;
    const len = (s.value / total) * circ;
    const c = document.createElementNS(ns, 'circle');
    c.setAttribute('cx', '60'); c.setAttribute('cy', '60'); c.setAttribute('r', String(r));
    c.setAttribute('fill', 'none'); c.setAttribute('stroke', s.color); c.setAttribute('stroke-width', '14');
    c.setAttribute('stroke-dasharray', len + ' ' + circ);
    c.setAttribute('stroke-dashoffset', String(-offset));
    c.setAttribute('transform', 'rotate(-90 60 60)');
    svg.appendChild(c);
    offset += len;
  }}
  const t1 = document.createElementNS(ns, 'text');
  t1.setAttribute('x', '60'); t1.setAttribute('y', '58'); t1.setAttribute('text-anchor', 'middle');
  t1.setAttribute('fill', 'var(--ink)'); t1.setAttribute('font-size', '18'); t1.setAttribute('font-weight', '700');
  t1.textContent = centerVal; svg.appendChild(t1);
  const t2 = document.createElementNS(ns, 'text');
  t2.setAttribute('x', '60'); t2.setAttribute('y', '73'); t2.setAttribute('text-anchor', 'middle');
  t2.setAttribute('fill', 'var(--muted)'); t2.setAttribute('font-size', '9'); t2.setAttribute('font-weight', '600');
  t2.textContent = centerLabel; svg.appendChild(t2);
  wrap.appendChild(svg);

  const legend = makeEl('div', 'donut-legend');
  for (const s of slices) {{
    const item = makeEl('div', 'leg-item');
    const left = makeEl('span', 'leg-left');
    const dot = makeEl('span', 'leg-dot'); dot.style.background = s.color;
    left.append(dot, makeEl('span', '', s.label));
    item.append(left, makeEl('span', 'leg-val', s.value.toLocaleString('pt-BR') + ' (' + pct(s.value, total) + '%)'));
    legend.appendChild(item);
  }}
  wrap.appendChild(legend);
  panel.appendChild(wrap);
  return panel;
}}

function renderEmptyAnalytics(title, desc) {{
  const box = makeEl('div', 'an-empty');
  const ns = 'http://www.w3.org/2000/svg';
  const icon = document.createElementNS(ns, 'svg');
  icon.setAttribute('width', '40'); icon.setAttribute('height', '40'); icon.setAttribute('viewBox', '0 0 24 24');
  icon.setAttribute('fill', 'none'); icon.setAttribute('stroke', 'var(--muted)'); icon.setAttribute('stroke-width', '1.6');
  ['M3 3v18h18','M7 14l4-4 3 3 5-6'].forEach(d => {{ const p = document.createElementNS(ns, 'path'); p.setAttribute('d', d); icon.appendChild(p); }});
  box.append(icon, makeEl('h3', '', title), makeEl('p', '', desc));
  const b = makeEl('button', 'btn primary', 'Iniciar primeira coleta');
  b.type = 'button'; b.addEventListener('click', () => switchTab('main'));
  box.appendChild(b);
  $('an-content').replaceChildren(box);
}}

function renderOverview() {{
  $('an-status').textContent = '';
  $('an-export').hidden = true;
  if (!allJobs.length) return renderEmptyAnalytics('Nenhuma coleta realizada ainda', 'Crie sua primeira busca na aba principal para acompanhar métricas de qualidade, notas, categorias e oportunidades.');
  const totalPlaces = allJobs.reduce((a, j) => a + ((j.Progress || {{}}).places || 0), 0);
  const done = allJobs.filter(j => j.Status === 'ok').length;
  const working = allJobs.filter(j => j.Status === 'working').length;
  const pending = allJobs.filter(j => j.Status === 'pending').length;
  const failed = allJobs.filter(j => j.Status === 'failed').length;
  const avgPlaces = allJobs.length ? Math.round(totalPlaces / allJobs.length) : 0;

  const frag = document.createDocumentFragment();
  frag.appendChild(makeKpiStrip([
    {{label: 'Total de coletas', val: String(allJobs.length), sub: done + ' concluídas', accent: true}},
    {{label: 'Lugares coletados', val: totalPlaces.toLocaleString('pt-BR'), sub: 'média de ' + avgPlaces + '/busca'}},
    {{label: 'Taxa de sucesso', val: pct(done, allJobs.length) + '%', sub: failed + ' com falha'}},
    {{label: 'Ativas na fila', val: String(working + pending), sub: working + ' rodando · ' + pending + ' aguardando'}}
  ]));

  const grid = makeEl('div', 'an-grid');
  grid.appendChild(makeDonutPanel('Distribuição de status', allJobs.length + ' jobs', String(allJobs.length), 'JOBS', [
    {{label: 'Concluídos', value: done, color: 'var(--accent)'}},
    {{label: 'Em andamento', value: working, color: 'var(--amber)'}},
    {{label: 'Aguardando', value: pending, color: 'var(--muted)'}},
    {{label: 'Com falha', value: failed, color: 'var(--danger)'}}
  ]));

  const maxP = Math.max(1, ...allJobs.map(j => (j.Progress || {{}}).places || 0));
  const jobRows = allJobs.slice(0, 10).map(j => {{
    const p = (j.Progress || {{}}).places || 0;
    return {{
      label: j.Name,
      display: p.toLocaleString('pt-BR') + ' lugares',
      pct: Math.round((p / maxP) * 100),
      tone: j.Status === 'failed' ? 'danger' : (j.Status === 'working' ? 'amber' : ''),
      onClick: (j.Status !== 'pending' || p) ? () => openAnalytics(j.ID) : null
    }};
  }});
  grid.appendChild(makeBarPanel('Volume por coleta', 'clique para detalhar', jobRows));
  frag.appendChild(grid);
  $('an-content').replaceChildren(frag);
}}

async function renderAnalytics(force) {{
  if (selectedJobId === '__all__') return renderOverview();
  const job = allJobs.find(j => j.ID === selectedJobId);
  if (!job) return renderOverview();
  $('an-export').hidden = false;
  $('an-status').textContent = 'Carregando análise de "' + job.Name + '"…';
  try {{
    let rows = !force && analyticsCache.get(selectedJobId);
    if (!rows) {{
      const r = await api('GET', '/api/v1/jobs/' + selectedJobId + '/download?format=json');
      if (!r.ok) {{
        $('an-status').textContent = '';
        return renderEmptyAnalytics('Resultados ainda em processamento', 'Esta busca ainda não gravou registros. Aguarde alguns segundos e clique em Atualizar.');
      }}
      rows = await r.json();
      if (job.Status === 'ok' || job.Status === 'failed') analyticsCache.set(selectedJobId, rows);
    }}
    $('an-status').textContent = '';
    if (!Array.isArray(rows) || !rows.length) return renderEmptyAnalytics('Nenhum estabelecimento encontrado', 'Esta busca foi finalizada sem registros para análise.');

    const n = rows.length;
    const has = f => rows.filter(r => (r[f] || '').trim()).length;
    const withPhone = has('phone'), withEmail = has('emails'), withSite = has('website'), noSite = n - withSite;
    const socialsKeys = [['instagram', 'Instagram'], ['facebook', 'Facebook'], ['linkedin', 'LinkedIn'], ['tiktok', 'TikTok'], ['youtube', 'YouTube'], ['x', 'X (Twitter)']];
    const withAnySocial = rows.filter(r => socialsKeys.some(([k]) => (r[k] || '').trim())).length;
    const ratings = rows.map(r => parseFloat(String(r.review_rating || '').replace(',', '.'))).filter(v => !isNaN(v) && v > 0);
    const avgRating = ratings.length ? (ratings.reduce((a, b) => a + b, 0) / ratings.length).toFixed(2).replace('.', ',') : '—';
    const totalReviews = rows.reduce((a, r) => a + (parseInt(String(r.review_count || '').replace(/\D+/g, ''), 10) || 0), 0);

    const frag = document.createDocumentFragment();
    frag.appendChild(makeKpiStrip([
      {{label: 'Total de leads', val: n.toLocaleString('pt-BR'), sub: job.Name.slice(0, 26), accent: true}},
      {{label: 'Com telefone', val: pct(withPhone, n) + '%', sub: withPhone + ' de ' + n}},
      {{label: 'Com e-mail', val: pct(withEmail, n) + '%', sub: withEmail + ' de ' + n}},
      {{label: 'Sem site', val: pct(noSite, n) + '%', sub: noSite + ' oportunidades'}},
      {{label: 'Nota média', val: avgRating, sub: totalReviews.toLocaleString('pt-BR') + ' avaliações'}}
    ]));

    const grid = makeEl('div', 'an-grid');
    grid.appendChild(makeDonutPanel('Presença digital (Site)', n + ' empresas', pct(withSite, n) + '%', 'COM SITE', [
      {{label: 'Possui website', value: withSite, color: 'var(--accent)'}},
      {{label: 'Sem website (oportunidade)', value: noSite, color: 'var(--amber)'}}
    ]));

    grid.appendChild(makeBarPanel('Funil de completude de contato', n + ' leads', [
      {{label: 'Telefone', display: withPhone + ' (' + pct(withPhone, n) + '%)', pct: pct(withPhone, n), tone: ''}},
      {{label: 'Website', display: withSite + ' (' + pct(withSite, n) + '%)', pct: pct(withSite, n), tone: 'blue'}},
      {{label: 'Redes sociais (1+)', display: withAnySocial + ' (' + pct(withAnySocial, n) + '%)', pct: pct(withAnySocial, n), tone: 'blue'}},
      {{label: 'E-mail', display: withEmail + ' (' + pct(withEmail, n) + '%)', pct: pct(withEmail, n), tone: ''}},
      {{label: 'Sem website', display: noSite + ' (' + pct(noSite, n) + '%)', pct: pct(noSite, n), tone: 'amber'}}
    ]));

    const b45 = ratings.filter(v => v >= 4.5).length, b40 = ratings.filter(v => v >= 4.0 && v < 4.5).length,
      b35 = ratings.filter(v => v >= 3.5 && v < 4.0).length, bLow = ratings.filter(v => v < 3.5).length, bNone = n - ratings.length;
    grid.appendChild(makeBarPanel('Distribuição de avaliações', ratings.length + ' avaliados', [
      {{label: '4,5 a 5,0 estrelas', display: b45 + ' (' + pct(b45, n) + '%)', pct: pct(b45, n), tone: ''}},
      {{label: '4,0 a 4,4 estrelas', display: b40 + ' (' + pct(b40, n) + '%)', pct: pct(b40, n), tone: 'blue'}},
      {{label: '3,5 a 3,9 estrelas', display: b35 + ' (' + pct(b35, n) + '%)', pct: pct(b35, n), tone: 'amber'}},
      {{label: 'Abaixo de 3,5', display: bLow + ' (' + pct(bLow, n) + '%)', pct: pct(bLow, n), tone: 'danger'}},
      {{label: 'Sem avaliação', display: bNone + ' (' + pct(bNone, n) + '%)', pct: pct(bNone, n), tone: 'muted'}}
    ]));

    const catMap = new Map();
    for (const r of rows) {{
      const c = (r.category || '').trim() || 'Sem categoria';
      catMap.set(c, (catMap.get(c) || 0) + 1);
    }}
    const topCats = [...catMap.entries()].sort((a, b) => b[1] - a[1]).slice(0, 7);
    const maxCat = topCats.length ? topCats[0][1] : 1;
    grid.appendChild(makeBarPanel('Principais categorias', catMap.size + ' únicas', topCats.map(([c, cnt]) => ({{
      label: c, display: cnt + ' (' + pct(cnt, n) + '%)', pct: Math.round((cnt / maxCat) * 100), tone: ''
    }}))));

    grid.appendChild(makeBarPanel('Presença em redes sociais', withAnySocial + ' empresas com perfil', socialsKeys.map(([k, lbl]) => {{
      const cnt = has(k);
      return {{label: lbl, display: cnt + ' (' + pct(cnt, n) + '%)', pct: pct(cnt, n), tone: 'blue'}};
    }}), {{wide: true}}));

    /* Prévia dos 8 leads mais bem avaliados */
    const topLeads = [...rows].sort((a, b) => {{
      const ra = parseFloat(String(a.review_rating || 0).replace(',', '.')) || 0;
      const rb = parseFloat(String(b.review_rating || 0).replace(',', '.')) || 0;
      const ca = parseInt(String(a.review_count || 0).replace(/\D+/g, ''), 10) || 0;
      const cb = parseInt(String(b.review_count || 0).replace(/\D+/g, ''), 10) || 0;
      return (rb - ra) || (cb - ca);
    }}).slice(0, 8);
    const prevPanel = makeEl('div', 'an-panel wide');
    const prevHead = makeEl('div', 'an-panel-head');
    prevHead.append(makeEl('h3', '', 'Destaques da coleta (Top 8)'), makeEl('span', 'an-meta', 'ordenados por nota e volume'));
    prevPanel.appendChild(prevHead);
    const scroll = makeEl('div', 'scroll');
    const tbl = document.createElement('table');
    const thead = document.createElement('thead'), htr = document.createElement('tr');
    ['Empresa', 'Categoria', 'Nota', 'Telefone', 'E-mail / Site'].forEach(h => {{
      const th = document.createElement('th'); th.textContent = h; htr.appendChild(th);
    }});
    thead.appendChild(htr); tbl.appendChild(thead);
    const tbody = document.createElement('tbody');
    for (const r of topLeads) {{
      const tr = document.createElement('tr');
      cell(tr, (r.title || '—').slice(0, 48), 'job-name');
      cell(tr, (r.category || '—').slice(0, 30), 'soft');
      const rt = (r.review_rating || '').trim(), rc = (r.review_count || '').trim();
      cell(tr, rt ? rt + (rc ? ' (' + rc + ')' : '') : '—', 'mono');
      cell(tr, (r.phone || '—'), 'mono');
      const contactTd = cell(tr, '');
      const em = (r.emails || '').trim(), ws = (r.website || '').trim();
      if (em) contactTd.appendChild(makeEl('div', 'mono', em.split(',')[0].trim()));
      if (ws && /^https?:\/\//i.test(ws)) {{
        const a = makeEl('a', 'lead-link', ws.replace(/^https?:\/\/(www\.)?/i, '').slice(0, 34));
        a.href = ws; a.target = '_blank'; a.rel = 'noopener noreferrer';
        contactTd.appendChild(a);
      }} else if (!em) {{
        contactTd.appendChild(makeEl('span', 'soft', '—'));
      }}
      tbody.appendChild(tr);
    }}
    tbl.appendChild(tbody); scroll.appendChild(tbl); prevPanel.appendChild(scroll);
    grid.appendChild(prevPanel);

    frag.appendChild(grid);
    $('an-content').replaceChildren(frag);
  }} catch (e) {{
    $('an-status').textContent = '';
    say(e.message, 'bad');
  }}
}}

/* Comboboxes: O quê e Onde */
const TYPES = {types};
const whats = [], wheres = [];
const foldStr = s => String(s || '').normalize('NFKD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase();
function tags(box, list) {{
  box.replaceChildren();
  list.forEach((v, i) => {{
    const b = makeEl('button', 'tag', (v.label || v) + ' ×');
    b.type = 'button'; b.setAttribute('aria-label', 'Remover ' + (v.label || v));
    b.addEventListener('click', () => {{ list.splice(i, 1); tags(box, list); }});
    box.appendChild(b);
  }});
}}
function combo(input, box, source, choose) {{
  let items = [], active = -1, stale = false;
  function show(list) {{
    items = list; active = list.length ? 0 : -1; stale = false; box.replaceChildren();
    list.forEach((it, i) => {{
      const li = document.createElement('li'); li.id = box.id + '-' + i; li.setAttribute('role', 'option'); li.textContent = it.display || it.label;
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
  input.addEventListener('input', () => {{
    items = []; active = -1; stale = true; mark(); if ($('msg').className === 'bad') say('', ''); source(input.value.trim(), show);
  }});
  input.addEventListener('focus', () => source(input.value.trim(), show));
  input.addEventListener('blur', () => show([]));
  input.addEventListener('keydown', ev => {{
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {{
      ev.preventDefault(); if (!items.length) return;
      active = (active + (ev.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length; mark();
    }} else if (ev.key === 'Enter') {{
      ev.preventDefault();
      if (active >= 0) pick(active);
      else if (input.value.trim() && !stale) say('"' + input.value.trim() + '" não está na lista. Digite algumas letras e selecione uma opção.', 'bad');
    }} else if (ev.key === 'Escape') show([]);
  }});
}}
combo($('what'), $('what-opts'), (raw, show) => {{
  const q = foldStr(raw);
  const hit = TYPES.filter(t => foldStr(t).includes(q));
  const first = hit.filter(t => foldStr(t).startsWith(q));
  const opts = first.concat(hit.filter(t => !first.includes(t))).slice(0, 50).map(t => ({{label: t}}));
  if (raw && !hit.some(t => foldStr(t) === q)) opts.push({{label: raw, display: 'Usar termo personalizado: "' + raw + '"'}});
  show(opts);
}}, t => {{ if (!whats.includes(t.label)) whats.push(t.label); tags($('whats'), whats); }});

let timer = 0;
combo($('where'), $('where-opts'), (q, show) => {{
  clearTimeout(timer);
  timer = setTimeout(async () => {{
    try {{
      const r = await api('GET', '/api/v1/cities?q=' + encodeURIComponent(q)); if (!r.ok) return;
      const found = await r.json();
      if (q === $('where').value.trim() && document.activeElement === $('where')) show(found);
    }} catch (e) {{ say(e.message, 'bad'); }}
  }}, 120);
}}, c => {{ if (!wheres.some(w => w.label === c.label)) wheres.push(c); tags($('wheres'), wheres); }});

/* Submit */
$('f').addEventListener('submit', async ev => {{
  ev.preventDefault();
  for (const box of [$('what'), $('where')]) if (box.value.trim()) {{ box.focus();
    return say('"' + box.value.trim() + '" ainda não foi selecionado. Escolha na lista ou limpe o campo.', 'bad'); }}
  if (!whats.length || !wheres.length) {{ (whats.length ? $('where') : $('what')).focus();
    return say('Selecione pelo menos um tipo de negócio e uma cidade.', 'bad'); }}
  const proxies = $('proxies').value.split('\\n').map(s => s.trim()).filter(Boolean);
  const go = $('go'); go.disabled = true; go.textContent = 'Iniciando…';
  let started = 0;
  try {{
    for (const c of wheres) {{
      const langVal = $('lang').value.trim().toLowerCase() || 'pt';
      const prep = langVal === 'pt' ? ' em ' : ' in ';
      const keywords = whats.map(w => w + prep + c.label);
      const body = {{
        name: Array.from(keywords[0] + (keywords.length > 1 ? ' +' + (keywords.length - 1) + ' mais' : '')).slice(0, 200).join(''),
        keywords, lang: $('lang').value.trim().toLowerCase(), country: $('country').value.trim().toLowerCase() || c.country.toLowerCase(),
        lat: c.lat, lon: c.lon, zoom: +$('zoom').value || 15, depth: +$('depth').value, max_time: +$('max_time').value,
        email: $('email').checked, socials: $('socials').checked, browser_sites: $('browser-sites').checked, verify_emails: $('verify').checked,
        reviews_max: +$('reviews').value || 0
      }};
      if (proxies.length) body.proxies = proxies;
      const r = await api('POST', '/api/v1/jobs', body), d = await r.json();
      if (!r.ok) return say('Não iniciado' + (started ? ' após ' + started + ' job(s)' : '') + ': ' + d.message, 'bad');
      started++;
    }}
    say(started === 1 ? 'Coleta iniciada em segundo plano. Acompanhe na tabela abaixo.'
      : started + ' coletas iniciadas (uma por cidade). Elas rodam em sequência.', 'ok');
  }} catch (e) {{ say(e.message, 'bad'); }}
  finally {{ go.disabled = false; go.textContent = 'Iniciar coleta'; load(); }}
}});

if (location.hash === '#analises') switchTab('analytics');
load(); setInterval(load, 3000);

/* Aviso discreto de nova versão */
(function () {{
  const key = 'gmskit-update', day = 86400000, mine = '{version}';
  const num = v => (String(v).replace(/^v/, '').split('.').slice(0, 3).map(x => parseInt(x, 10) || 0));
  const newer = (a, b) => {{ const x = num(a), y = num(b); for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i]; return false; }};
  function show(tag) {{
    if (!/^v?\\d+\\.\\d+\\.\\d+/.test(tag || '') || !newer(tag, mine)) return;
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
</script></body></html>"""


LOGIN_PAGE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Entrar — Maps Leads</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 24 24%27%3E%3Crect width=%2724%27 height=%2724%27 rx=%276%27 fill=%27%23059669%27/%3E%3Cpath fill=%27%23fff%27 d=%27M12 5a5 5 0 0 0-5 5c0 3.7 5 9.2 5 9.2s5-5.5 5-9.2a5 5 0 0 0-5-5zm0 6.8a1.8 1.8 0 1 1 0-3.6 1.8 1.8 0 0 1 0 3.6z%27/%3E%3C/svg%3E">
<style nonce="{nonce}">
:root {{
  color-scheme: light;
  --bg: #f8fafc; --surface: #ffffff; --surface-2: #f1f5f9;
  --ink: #0f172a; --ink-2: #334155; --muted: #64748b;
  --border: #e2e8f0; --border-strong: #cbd5e1;
  --accent: #059669; --accent-hover: #047857; --accent-ink: #ffffff;
  --accent-soft: rgba(5, 150, 105, 0.09);
  --danger: #dc2626; --danger-soft: rgba(220, 38, 38, 0.09);
  --ring: rgba(5, 150, 105, 0.35);
  --shadow: 0 12px 36px rgba(15, 23, 42, 0.08), 0 2px 6px rgba(15, 23, 42, 0.04);
  --sans: "Inter", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --bg: #090d12; --surface: #111720; --surface-2: #18202c;
  --ink: #f1f5f9; --ink-2: #cbd5e1; --muted: #94a3b8;
  --border: #1e293b; --border-strong: #334155;
  --accent: #10b981; --accent-hover: #34d399; --accent-ink: #052e1e;
  --accent-soft: rgba(16, 185, 129, 0.13);
  --danger: #f87171; --danger-soft: rgba(248, 113, 113, 0.14);
  --ring: rgba(16, 185, 129, 0.4);
  --shadow: 0 16px 44px rgba(0, 0, 0, 0.45);
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px;
  background: radial-gradient(circle at 50% 0%, var(--accent-soft), transparent 55%), var(--bg);
  color: var(--ink); font: 15px/1.5 var(--sans); -webkit-font-smoothing: antialiased;
}}
button, input {{ font: inherit; color: inherit; }}
.login-wrap {{ width: 100%; max-width: 400px; display: grid; gap: 18px; }}
.login-top {{ display: flex; align-items: center; justify-content: space-between; }}
.brand {{ display: flex; align-items: center; gap: 11px; }}
.brand-mark {{
  width: 38px; height: 38px; border-radius: 10px; background: var(--accent); color: var(--accent-ink);
  display: grid; place-items: center; box-shadow: 0 3px 12px color-mix(in srgb, var(--accent) 32%, transparent);
}}
.brand-name {{ font-weight: 700; font-size: 1.08rem; letter-spacing: -.02em; }}
.brand-sub {{ font-size: .78rem; color: var(--muted); }}
.icon-btn {{
  width: 36px; height: 36px; padding: 0; border: 1px solid var(--border); border-radius: 9px;
  background: var(--surface); color: var(--muted); display: grid; place-items: center; cursor: pointer;
}}
.icon-btn:hover {{ border-color: var(--border-strong); color: var(--ink); }}
.card {{
  padding: 28px; background: var(--surface); border: 1px solid var(--border);
  border-radius: 16px; box-shadow: var(--shadow); display: grid; gap: 20px;
}}
h1 {{ margin: 0; font-size: 1.25rem; font-weight: 700; letter-spacing: -.02em; }}
.sub {{ margin: 4px 0 0; font-size: .88rem; color: var(--muted); }}
form {{ display: grid; gap: 15px; }}
.field {{ display: grid; gap: 6px; }}
label {{ font-size: .84rem; font-weight: 600; color: var(--ink-2); }}
.input-wrap {{
  display: flex; align-items: center; height: 44px; padding: 0 12px; gap: 8px;
  background: var(--bg); border: 1.5px solid var(--border); border-radius: 10px;
  transition: border-color .15s, box-shadow .15s, background-color .15s;
}}
.input-wrap:focus-within {{ background: var(--surface); border-color: var(--accent); box-shadow: 0 0 0 3px var(--ring); }}
.input-wrap input {{ flex: 1; min-width: 0; height: 100%; border: 0; outline: 0; background: transparent; font-size: .95rem; }}
.toggle-pw {{
  border: 0; background: transparent; color: var(--muted); width: 34px; height: 34px; padding: 0;
  display: grid; place-items: center; cursor: pointer; border-radius: 7px; flex: none;
  transition: color .15s, background-color .15s;
}}
.toggle-pw:hover {{ color: var(--ink); background: var(--surface-2); }}
.err {{
  margin: 0; padding: 10px 12px; border-radius: 9px; font-size: .85rem; font-weight: 500;
  background: var(--danger-soft); color: var(--danger);
}}
.err:empty {{ display: none; }}
.submit {{
  height: 44px; border: 0; border-radius: 10px; background: var(--accent); color: var(--accent-ink);
  font-size: .94rem; font-weight: 600; cursor: pointer;
  box-shadow: 0 2px 10px color-mix(in srgb, var(--accent) 26%, transparent);
  transition: background-color .15s;
}}
.submit:hover {{ background: var(--accent-hover); }}
.submit:disabled {{ opacity: .6; cursor: progress; }}
.foot {{ text-align: center; font-size: .78rem; color: var(--muted); }}
</style></head><body>
<div class="login-wrap">
  <div class="login-top">
    <div class="brand">
      <span class="brand-mark" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>
      </span>
      <div>
        <div class="brand-name">Maps Leads</div>
        <div class="brand-sub">Acesso restrito · v{version}</div>
      </div>
    </div>
    <button type="button" class="icon-btn" id="theme-btn" aria-label="Alternar tema">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
    </button>
  </div>
  <div class="card">
    <div>
      <h1>Entrar no painel</h1>
      <p class="sub">Acesse sua conta para buscar empresas (leads B2B) no Google Maps, analisar oportunidades e baixar planilhas para prospecção.</p>
    </div>
    <form id="login-form">
      <div class="field">
        <label for="u">Usuário</label>
        <div class="input-wrap"><input id="u" name="username" autocomplete="username" required autofocus placeholder="Seu usuário"></div>
      </div>
      <div class="field">
        <label for="p">Senha</label>
        <div class="input-wrap">
          <input id="p" name="password" type="password" autocomplete="current-password" required placeholder="Sua senha">
          <button type="button" class="toggle-pw" id="toggle-pw" aria-label="Mostrar senha" title="Mostrar senha">
            <svg id="eye-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
          </button>
        </div>
      </div>
      <p class="err" id="err" role="alert"></p>
      <button type="submit" class="submit" id="go">Entrar</button>
    </form>
  </div>
  <div class="foot">Google Maps Scraper Web · Autenticação por sessão</div>
</div>
<script nonce="{nonce}">
const $ = id => document.getElementById(id);
(function () {{
  const root = document.documentElement, k = 'gmskit-theme';
  const saved = (() => {{ try {{ return localStorage.getItem(k); }} catch (e) {{ return null; }} }})();
  const dark = saved ? saved === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
  root.setAttribute('data-theme', dark ? 'dark' : 'light');
  $('theme-btn').addEventListener('click', () => {{
    const next = root.getAttribute('data-theme') !== 'dark';
    root.setAttribute('data-theme', next ? 'dark' : 'light');
    try {{ localStorage.setItem(k, next ? 'dark' : 'light'); }} catch (e) {{}}
  }});
}})();
$('toggle-pw').addEventListener('click', () => {{
  const show = $('p').type === 'password';
  $('p').type = show ? 'text' : 'password';
  const lbl = show ? 'Ocultar senha' : 'Mostrar senha';
  $('toggle-pw').setAttribute('aria-label', lbl);
  $('toggle-pw').title = lbl;
  const ic = $('eye-icon'), ns = 'http://www.w3.org/2000/svg';
  ic.replaceChildren();
  if (show) {{
    ['M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94',
     'M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19',
     'M14.12 14.12a3 3 0 1 1-4.24-4.24',
     'M1 1l22 22'].forEach(d => {{ const p = document.createElementNS(ns, 'path'); p.setAttribute('d', d); ic.appendChild(p); }});
  }} else {{
    const p = document.createElementNS(ns, 'path'); p.setAttribute('d', 'M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z'); ic.appendChild(p);
    const c = document.createElementNS(ns, 'circle'); c.setAttribute('cx', '12'); c.setAttribute('cy', '12'); c.setAttribute('r', '3'); ic.appendChild(c);
  }}
}});
$('login-form').addEventListener('submit', async ev => {{
  ev.preventDefault();
  $('err').textContent = '';
  const go = $('go'); go.disabled = true; go.textContent = 'Entrando…';
  try {{
    const r = await fetch('/api/auth/login', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{username: $('u').value.trim(), password: $('p').value}})
    }});
    const d = await r.json().catch(() => ({{}}));
    if (!r.ok) {{
      $('err').textContent = d.message || 'Usuário ou senha inválidos.';
      $('p').focus(); $('p').select();
      return;
    }}
    location.href = '/';
  }} catch (e) {{
    $('err').textContent = 'Erro de conexão com o servidor.';
  }} finally {{
    go.disabled = false; go.textContent = 'Entrar';
  }}
}});
</script></body></html>"""

