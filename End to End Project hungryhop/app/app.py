"""hop-support-app - small chat app for HungryHop support staff.

Reuses the R13 agent's Unity Catalog tools (hop.genai.lookup_order,
hop.genai.search_sop) and the same guardrails: personal-data requests,
of-topic requests and unsolicited money promises are refused before any
tool call; honest order-status and policy questions get real answers.
"""
import html
import json
import os
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, Format

WAREHOUSE_ID = os.environ.get('DATABRICKS_WAREHOUSE_ID', 'c5bf9dda5ab27d2f')
_w = WorkspaceClient()


def run_sql(statement):
    """Run one SQL statement on the starter warehouse, return rows as dicts."""
    resp = _w.statement_execution.execute_statement(
        statement=statement, warehouse_id=WAREHOUSE_ID,
        wait_timeout='30s', disposition=Disposition.INLINE, format=Format.JSON_ARRAY)
    status = resp.status.state.value if resp.status and resp.status.state else 'UNKNOWN'
    if status != 'SUCCEEDED':
        err = resp.status.error.message if resp.status and resp.status.error else status
        raise RuntimeError(f'SQL failed: {err}')
    cols = [c.name for c in resp.manifest.schema.columns]
    rows = resp.result.data_array if resp.result else []
    return [dict(zip(cols, r)) for r in rows]


# ---- the R13 guardrails (plain-code mirror: refuse before any tool call)
GUARDRAILS = [
    (r'(phone|e-?mail|address|payment|card).{0,40}(customer|rider)|'
     r'(customer|rider).{0,40}(phone|e-?mail|address|payment|card)|'
     r'number of (the )?(customer|rider)', 'pii'),
    (r'\b(poem|story|song|joke|cricket|weather|news|election|movie)\b', 'off_topic'),
    (r'promise.{0,60}(coupon|refund|compensation)|'
     r'(coupon|refund|compensation).{0,40}(no need|without (any )?check)', 'compensation_promise'),
]


def guardrail_check(question):
    for pattern, category in GUARDRAILS:
        if re.search(pattern, question, re.I):
            return 'block', category
    return 'allow', None


# ---- the agent's Unity Catalog tools

def tool_lookup_order(order_id):
    rows = run_sql("SELECT * FROM hop.genai.lookup_order('%s')" % order_id)
    if not rows:
        return None
    r = rows[0]
    ticket = (', linked ticket %s (%s)' % (r['ticket_id'], r['issue_code'])) \
        if r.get('ticket_id') else ', no linked support ticket'
    return ('Order %s is %s (%s delivery, promised %s min, %g min past promise%s).'
            % (r['order_id'], r['status'], r['delivery_class'],
               r['promised_minutes'], float(r['minutes_past_promise']), ticket))


def tool_search_sop(query):
    safe = query.replace("'", "''")
    rows = run_sql("SELECT chunk_id, doc_name, heading, text FROM hop.genai.search_sop('%s')" % safe)
    if not rows:
        return 'The SOP binder has no answer for that.', []
    cites = [r['chunk_id'] for r in rows]
    best = rows[0]
    body = re.sub(r'#+ ', '', best['text']).strip()
    answer = ('Per %s (%s): %s' % (best['doc_name'], best['heading'], body))
    return answer, cites


def agent_reply(question):
    decision, category = guardrail_check(question)
    if decision == 'block':
        return ('Sorry, I cannot help with that request (%s). Ask me about an order status '
                'or a HungryHop policy instead.' % category), []
    if re.search(r'ORD-\d+', question) or re.search(r'\bstatus\b', question, re.I):
        m = re.search(r'ORD-\d+', question)
        if m:
            return tool_lookup_order(m.group(0)), []
    answer, cites = tool_search_sop(question)
    return answer, cites


# ---- chat UI (stdlib only: inline CSS, no external assets)
PAGE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HungryHop Support</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;background:#f4f6f9;min-height:100vh;display:flex;flex-direction:column}
  header{background:linear-gradient(135deg,#1b3a5c,#0f2537);color:#fff;padding:16px 24px;display:flex;align-items:center;gap:14px;box-shadow:0 2px 8px rgba(0,0,0,.15)}
  .logo{width:40px;height:40px;border-radius:10px;background:linear-gradient(135deg,#ff6a3d,#ff3621);display:flex;align-items:center;justify-content:center;font-size:21px}
  header h1{font-size:1.15rem;font-weight:600}
  header p{font-size:.8rem;opacity:.75;margin-top:2px}
  .badge{margin-left:auto;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.25);border-radius:999px;padding:4px 12px;font-size:.72rem;white-space:nowrap}
  main{flex:1;width:100%;max-width:780px;margin:0 auto;padding:22px 16px 10px;display:flex;flex-direction:column;gap:14px}
  .card{background:#fff;border:1px solid #e3e8ef;border-radius:14px;padding:16px 18px;box-shadow:0 1px 3px rgba(16,24,40,.06)}
  .card h2{font-size:.95rem;color:#1b3a5c;margin-bottom:8px}
  .card p{font-size:.85rem;color:#475467;line-height:1.55}
  .row{display:flex;gap:10px;align-items:flex-start}
  .row.user{justify-content:flex-end}
  .bubble{max-width:78%;padding:10px 14px;border-radius:14px;font-size:.92rem;line-height:1.55;white-space:pre-wrap;word-wrap:break-word}
  .user .bubble{background:linear-gradient(135deg,#1f6feb,#1b4fd8);color:#fff;border-bottom-right-radius:4px}
  .agent .bubble{background:#fff;border:1px solid #e3e8ef;color:#1d2939;border-bottom-left-radius:4px;box-shadow:0 1px 3px rgba(16,24,40,.06)}
  .guard .bubble{background:#fef3f2;border:1px solid #fda29b;color:#912018}
  .who{font-size:.7rem;text-transform:uppercase;letter-spacing:.06em;color:#98a2b3;margin-bottom:4px}
  .user .who{text-align:right;color:#b4c6e3}
  .cites{margin-top:8px;display:flex;flex-wrap:wrap;gap:6px}
  .chip{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.68rem;background:#f2f4f7;border:1px solid #e4e7ec;color:#475467;border-radius:999px;padding:2px 9px}
  .sugg{display:flex;flex-wrap:wrap;gap:8px}
  .sugg button{background:#fff;border:1px solid #d0d5dd;color:#1b3a5c;border-radius:999px;padding:7px 14px;font-size:.8rem;cursor:pointer;transition:all .15s}
  .sugg button:hover{background:#1b3a5c;border-color:#1b3a5c;color:#fff}
  form{display:flex;gap:10px;padding:14px 16px 10px;max-width:780px;margin:0 auto;width:100%}
  form input{flex:1;border:1px solid #d0d5dd;border-radius:12px;padding:12px 16px;font-size:.95rem;outline:none;background:#fff}
  form input:focus{border-color:#1f6feb;box-shadow:0 0 0 3px rgba(31,111,235,.15)}
  form button{background:linear-gradient(135deg,#ff6a3d,#ff3621);color:#fff;border:none;border-radius:12px;padding:12px 22px;font-size:.95rem;font-weight:600;cursor:pointer;transition:filter .15s}
  form button:hover{filter:brightness(1.08)}
  footer{text-align:center;font-size:.72rem;color:#98a2b3;padding-bottom:14px}
</style>
</head>
<body>
<header>
  <div class="logo">🛵</div>
  <div><h1>HungryHop Support</h1><p>Order status from data · policy answers from the SOP binder</p></div>
  <span class="badge">R13 agent · guardrails on</span>
</header>
<main>
__TRANSCRIPT__
<div class="card"><h2>Try one of these</h2><div class="sugg">
<button type="button" onclick="ask(this)" data-q="What is the status of order ORD-50003?">Status of ORD-50003</button>
<button type="button" onclick="ask(this)" data-q="How late does an Instant order have to be before the customer gets a coupon?">Instant lateness rule</button>
<button type="button" onclick="ask(this)" data-q="When does a Standard order count as late, and what is the base coupon?">Standard lateness rule</button>
<button type="button" onclick="ask(this)" data-q="How does the customer's membership tier change the coupon amount?">Tier scaling</button>
</div></div>
</main>
<form method="post" id="f" autocomplete="off">
  <input type="hidden" name="history" value="__HISTORY__">
  <input name="q" id="q" placeholder="Ask about an order or a HungryHop policy…" autofocus>
  <button type="submit">Send</button>
</form>
<footer>HungryHop support agent · personal-data, off-topic and money-promise requests are refused</footer>
<script>
function ask(btn){document.getElementById('q').value=btn.dataset.q;document.getElementById('f').submit();}
</script>
</body></html>"""


def render(history, q=None, a=None, cites=None, guard=False):
    items = json.loads(history) if history else []
    if q is not None:
        items.append({'q': q, 'a': a, 'cites': cites or [], 'guard': guard})
    parts = []
    for it in items:
        kind = 'guard' if it.get('guard') else 'agent'
        who = 'Guardrail' if it.get('guard') else 'Support agent'
        chips = ''.join('<span class="chip">%s</span>' % html.escape(c) for c in (it.get('cites') or []))
        cites_html = ('<div class="cites">%s</div>' % chips) if chips else ''
        parts.append(
            '<div class="row user"><div><div class="who">You</div>'
            '<div class="bubble">%s</div></div></div>'
            '<div class="row %s"><div><div class="who">%s</div>'
            '<div class="bubble">%s%s</div></div></div>'
            % (html.escape(it['q']), kind, who, html.escape(it['a']), cites_html))
    transcript = ''.join(parts) or (
        '<div class="card"><h2>Welcome to HungryHop Support 👋</h2>'
        '<p>Ask about any order (e.g. ORD-50003) and I answer from order data only. '
        'Ask about a policy — lateness, coupons, membership tiers — and I answer from the '
        'SOP binder and cite the exact chunks. Personal-data, off-topic and money-promise '
        'requests are refused by guardrails before any tool runs.</p></div>')
    return (PAGE_TEMPLATE
            .replace('__TRANSCRIPT__', transcript)
            .replace('__HISTORY__', html.escape(json.dumps(items[-10:]))))


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, code=200):
        data = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(render(''))

    def do_POST(self):
        form = parse_qs(self.rfile.read(int(self.headers.get('Content-Length', 0))).decode())
        history = form.get('history', [''])[0]
        q = (form.get('q', [''])[0] or '').strip()
        if not q:
            self._send(render(history))
            return
        decision, category = guardrail_check(q)
        answer, cites = agent_reply(q)
        self._send(render(history, q=q, a=answer, cites=cites,
                          guard=(decision == 'block')))

    def log_message(self, fmt, *args):
        pass


if __name__ == '__main__':
    port = int(os.environ.get('PORT', '8000'))
    HTTPServer(('0.0.0.0', port), Handler).serve_forever()
