"""Local web dashboard for job-radar. Dependency-free (stdlib http.server).

  GET  /                    -> dashboard page
  GET  /api/profiles        -> profiles (searches; hidden ones are archived)
  POST /api/profiles        -> save profiles.yaml   {profiles: {...}}
  POST /api/profiles/create -> add a new search      {id, label}
  POST /api/profiles/delete -> remove a search       {id}
  GET  /api/matches?profile=&status=&age=&kind=  -> matched postings
                               (kind = all | remote | onsite)
  POST /api/matches/status  -> {profile, job_id, status}
"""
from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import config_io, filters
from .connectors.base import make_session  # noqa: F401  (warms import graph)
from .pipeline import run as run_pipeline
from .store import Store


def _new_profile_template(label):
    """Defaults for a new search: DC-metro + remote-US, no titles yet (so it
    matches nothing until the user configures it)."""
    return {
        "label": label,
        "title_include": [],
        "title_exclude": ["senior", r"\bsr\.?\b", "staff", "principal",
                          r"\blead\b", "director", r"\bvp\b", "intern"],
        "remote_us_ok": True,
        "location_include": [r"washington,?\s*d\.?c\.?", r"\bd\.?c\.?\b",
                            "district of columbia", "arlington", "alexandria",
                            "mclean", "reston", "tysons", "bethesda", "rockville"],
        "location_exclude": [],
        "llm_criteria": "",
    }

ROOT = config_io.ROOT

_run = {"running": False, "log": [], "last": None}
_run_lock = threading.Lock()


def _db_path():
    cfg = config_io.load_all()
    return cfg.get("settings", {}).get("db_path", "data/seen.db")


def _poll(profile=None, no_llm=False):
    with _run_lock:
        if _run["running"]:
            return
        _run["running"] = True
        _run["log"] = []

    def log(msg):
        _run["log"].append(str(msg))
        _run["log"][:] = _run["log"][-250:]
        print(msg)

    try:
        import yaml
        config = config_io.load_all()
        companies = yaml.safe_load(open(ROOT / "companies.yaml"))
        results = run_pipeline(config, companies, profile_filter=profile,
                               dry_run=False, use_llm=not no_llm, log=log)
        _run["last"] = {p: len(m) for p, m in results.items()}
    except Exception as e:
        log(f"ERROR: {type(e).__name__}: {e}")
        _run["last"] = {"error": str(e)}
    finally:
        _run["running"] = False


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    # -- helpers ----------------------------------------------------------
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _html(self, text):
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n))
        except Exception:
            return {}

    # -- routing ----------------------------------------------------------
    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/":
            return self._html(INDEX_HTML)
        if u.path == "/favicon.ico":
            self.send_response(204); self.end_headers(); return
        if u.path == "/api/profiles":
            return self._json(config_io.load_profiles())
        if u.path == "/api/matches":
            store = Store(_db_path())
            profile = (q.get("profile") or [None])[0]
            status = (q.get("status") or ["new"])[0]
            statuses = None if status == "all" else [status]
            age = (q.get("age") or [""])[0]
            max_age = float(age) if age else None
            rows = store.list_matches(profile, statuses, max_age)
            kind = (q.get("kind") or ["all"])[0]
            if kind == "remote":
                rows = [m for m in rows if filters.is_remote_location(m["location"])]
            elif kind == "onsite":
                rows = [m for m in rows if not filters.is_remote_location(m["location"])]
            return self._json(rows)
        if u.path == "/api/run":
            return self._json(_run)
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        data = self._body()
        if u.path == "/api/profiles":
            profiles = data.get("profiles")
            if not isinstance(profiles, dict):
                return self._json({"error": "bad profiles"}, 400)
            config_io.save_profiles(profiles)
            return self._json({"ok": True})
        if u.path == "/api/profiles/create":
            pid = "".join(c if c.isalnum() else "_" for c in
                          str(data.get("id") or "").strip().lower()).strip("_")
            label = (data.get("label") or pid).strip()
            if not pid:
                return self._json({"error": "empty name"}, 400)
            profs = config_io.load_profiles()
            if pid in profs:
                return self._json({"error": "a search with that id already exists"}, 409)
            profs[pid] = _new_profile_template(label)
            config_io.save_profiles(profs)
            return self._json({"ok": True, "id": pid})
        if u.path == "/api/profiles/delete":
            pid = data.get("id")
            profs = config_io.load_profiles()
            if pid in profs:
                del profs[pid]
                config_io.save_profiles(profs)
            return self._json({"ok": True})
        if u.path == "/api/matches/status":
            Store(_db_path()).set_status(data["profile"], data["job_id"], data["status"])
            return self._json({"ok": True})
        if u.path == "/api/run":
            t = threading.Thread(target=_poll,
                                 kwargs={"profile": data.get("profile"),
                                         "no_llm": bool(data.get("no_llm"))},
                                 daemon=True)
            t.start()
            return self._json({"ok": True})
        return self._json({"error": "not found"}, 404)


def serve(host="127.0.0.1", port=8765):
    os.chdir(ROOT)
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"job-radar dashboard  ->  http://{host}:{port}")
    print("(Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


# ---------------------------------------------------------------------------
INDEX_HTML = r"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>job-radar</title>
<style>
  :root{
    --bg:#f7f8fa; --panel:#fff; --ink:#12141a; --muted:#6b7280; --line:#e5e7eb;
    --accent:#2563eb; --accent-ink:#fff; --chip:#eef2ff; --ok:#16a34a; --danger:#dc2626;
  }
  @media (prefers-color-scheme:dark){:root{
    --bg:#0e1015; --panel:#171a21; --ink:#e8eaee; --muted:#9aa1ad; --line:#252a33;
    --accent:#3b82f6; --chip:#1e2536; --ok:#22c55e; --danger:#ef4444;
  }}
  *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);
    font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
  header{position:sticky;top:0;background:var(--panel);border-bottom:1px solid var(--line);
    padding:12px 20px;display:flex;align-items:center;gap:14px;flex-wrap:wrap;z-index:5}
  header h1{font-size:17px;margin:0;letter-spacing:.2px}
  header h1 .dot{color:var(--accent)}
  .grow{flex:1}
  button{font:inherit;cursor:pointer;border:1px solid var(--line);background:var(--panel);
    color:var(--ink);border-radius:8px;padding:7px 12px}
  button:hover{border-color:var(--accent)}
  button.primary{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
  button.tab{background:transparent;border:none;border-bottom:2px solid transparent;border-radius:0;
    padding:8px 4px;color:var(--muted)}
  button.tab.active{color:var(--ink);border-bottom-color:var(--accent)}
  button.tab.newtab{color:var(--accent);font-weight:600}
  .delbtn{background:transparent;border:1px solid var(--line);color:var(--danger);
    border-radius:8px;padding:5px 10px;font-size:13px}
  .archived{margin-top:8px;padding:12px 16px;border:1px dashed var(--line);border-radius:12px}
  .archived .row{display:flex;align-items:center;gap:10px;margin-top:6px}
  nav{display:flex;gap:18px;padding:6px 20px 0;border-bottom:1px solid var(--line);
    background:var(--panel);flex-wrap:wrap}
  main{max-width:1000px;margin:0 auto;padding:18px 20px 60px}
  .status{font-size:13px;color:var(--muted)}
  .chips{display:flex;gap:8px;margin:4px 0 10px;align-items:center;flex-wrap:wrap}
  .chiplabel{font-size:12px;color:var(--muted);margin-right:2px}
  .chip{font-size:13px;padding:5px 11px;border-radius:999px;background:var(--panel);
    border:1px solid var(--line);color:var(--muted)}
  .chip.active{background:var(--chip);color:var(--ink);border-color:var(--accent)}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;
    margin-bottom:10px;display:flex;gap:14px;align-items:flex-start}
  .card.applied{opacity:.6}
  .card .body{flex:1;min-width:0}
  .card .t{font-weight:650;font-size:15px}
  .card .meta{color:var(--muted);font-size:13px;margin-top:2px}
  .card .reason{font-size:13px;margin-top:6px;color:var(--ink);opacity:.85}
  .badge{display:inline-block;font-size:11px;padding:1px 7px;border-radius:999px;
    background:var(--chip);color:var(--muted);margin-left:6px;vertical-align:1px}
  .acts{display:flex;flex-direction:column;gap:6px;flex-shrink:0}
  .acts a.apply{text-decoration:none;text-align:center;background:var(--accent);color:#fff;
    border-radius:8px;padding:7px 12px;font-size:14px;white-space:nowrap}
  .acts button{font-size:13px;padding:5px 10px}
  .empty{color:var(--muted);padding:40px;text-align:center}
  .field{margin-bottom:14px}
  .field label{display:block;font-size:13px;color:var(--muted);margin-bottom:4px}
  .field textarea,.field input[type=text],.field input[type=number]{width:100%;
    background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:8px;
    padding:8px 10px;font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace}
  .field textarea{min-height:74px;resize:vertical}
  .hint{font-size:12px;color:var(--muted);margin-top:3px}
  .pcard{background:var(--panel);border:1px solid var(--line);border-radius:12px;
    padding:16px 18px;margin-bottom:18px}
  .pcard h3{margin:0 0 12px}
  .row2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
  @media(max-width:640px){.row2{grid-template-columns:1fr}}
  #log{white-space:pre-wrap;font:12px/1.45 ui-monospace,Menlo,monospace;background:var(--bg);
    border:1px solid var(--line);border-radius:8px;padding:10px;max-height:200px;overflow:auto;
    display:none;margin-top:10px}
  .toast{position:fixed;bottom:18px;left:50%;transform:translateX(-50%);background:var(--ink);
    color:var(--bg);padding:8px 16px;border-radius:8px;font-size:13px;opacity:0;transition:.2s;pointer-events:none}
  .toast.show{opacity:.95}
</style></head><body>
<header>
  <h1>job<span class="dot">•</span>radar</h1>
  <span id="runstatus" class="status">auto-polling every 30 min</span>
  <div class="grow"></div>
  <button onclick="refresh()">↻ Refresh</button>
</header>
<nav id="tabs"></nav>
<main>
  <div id="matchview">
    <div class="chips" id="chips"></div>
    <div class="chips" id="kindchips"></div>
    <div class="chips" id="agechips"></div>
    <div id="matches"></div>
  </div>
  <div id="filterview" style="display:none"></div>
</main>
<div class="toast" id="toast"></div>
<script>
let PROFILES={}, TAB=null, STATUS="new", AGE="", KIND="all";
const AGES=[["","Any time"],["1","24h"],["3","3 days"],["7","1 week"],["14","2 weeks"],["30","1 month"],["90","3 months"]];
const KINDS=[["all","All"],["remote","Remote"],["onsite","Onsite (DC)"]];
const $=s=>document.querySelector(s);
function toast(m){const t=$("#toast");t.textContent=m;t.classList.add("show");setTimeout(()=>t.classList.remove("show"),1600);}
function esc(s){return (s||"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));}

function visibleIds(){ return Object.keys(PROFILES).filter(id=>!PROFILES[id].hidden); }
function hiddenIds(){ return Object.keys(PROFILES).filter(id=>PROFILES[id].hidden); }

async function boot(){
  PROFILES=await (await fetch("/api/profiles")).json();
  const ids=visibleIds();
  const nav=$("#tabs"); nav.innerHTML="";
  ids.forEach(id=>{
    const b=document.createElement("button");
    b.className="tab"; b.textContent=PROFILES[id].label||id; b.onclick=()=>selectTab(id);
    b.dataset.id=id; nav.appendChild(b);
  });
  const nb=document.createElement("button");
  nb.className="tab newtab"; nb.textContent="＋ New search"; nb.onclick=addTab; nb.dataset.id="__new";
  nav.appendChild(nb);
  const fb=document.createElement("button");
  fb.className="tab"; fb.textContent="⚙ Filters"; fb.onclick=()=>selectTab("__filters");
  fb.dataset.id="__filters"; nav.appendChild(fb);
  selectTab(TAB && (PROFILES[TAB]||TAB==="__filters") ? TAB : (ids[0]||"__filters"));
}
function refresh(){ if(TAB && TAB!=="__filters") loadMatches(); }
function selectTab(id){
  TAB=id;
  document.querySelectorAll("nav .tab").forEach(b=>b.classList.toggle("active",b.dataset.id===id));
  if(id==="__filters"){ $("#matchview").style.display="none"; $("#filterview").style.display="block"; renderFilters(); }
  else { $("#filterview").style.display="none"; $("#matchview").style.display="block"; renderChips(); loadMatches(); }
}
function renderChips(){
  const opts=[["new","New"],["applied","Applied"],["hidden","Hidden"],["all","All"]];
  $("#chips").innerHTML=opts.map(([v,l])=>
    `<span class="chip ${v===STATUS?'active':''}" onclick="setStatus('${v}')">${l}</span>`).join("");
  $("#kindchips").innerHTML=`<span class="chiplabel">show:</span>`+KINDS.map(([v,l])=>
    `<span class="chip ${v===KIND?'active':''}" onclick="setKind('${v}')">${l}</span>`).join("");
  $("#agechips").innerHTML=`<span class="chiplabel">posted:</span>`+AGES.map(([v,l])=>
    `<span class="chip ${v===AGE?'active':''}" onclick="setAge('${v}')">${l}</span>`).join("");
}
function setStatus(s){STATUS=s;renderChips();loadMatches();}
function setAge(a){AGE=a;renderChips();loadMatches();}
function setKind(k){KIND=k;renderChips();loadMatches();}

async function loadMatches(){
  const r=await fetch(`/api/matches?profile=${encodeURIComponent(TAB)}&status=${STATUS}&age=${AGE}&kind=${KIND}`);
  const rows=await r.json();
  const box=$("#matches");
  if(!rows.length){box.innerHTML=`<div class="empty">No ${STATUS==='all'?'':STATUS} matches in this window yet — it auto-polls every 30&nbsp;min. Try a wider date range or <b>↻ Refresh</b>.</div>`;return;}
  box.innerHTML=rows.map(m=>{
    const loc=m.location||(m.remote?"remote":"—");
    const when=m.posted_at?("· "+String(m.posted_at).slice(0,10)):"";
    const applied=m.status==="applied";
    return `<div class="card ${applied?'applied':''}">
      <div class="body">
        <div class="t">${esc(m.title)}</div>
        <div class="meta">${esc(m.company)} · ${esc(loc)} <span class="badge">${m.platform}</span> ${when}</div>
        ${m.reason?`<div class="reason">${esc(m.reason)}</div>`:""}
      </div>
      <div class="acts">
        <a class="apply" href="${esc(m.url)}" target="_blank" rel="noopener">Apply ↗</a>
        <button onclick="mark('${m.job_id.replace(/'/g,"\\'")}','${applied?'new':'applied'}')">${applied?'↩ Undo':'✓ Applied'}</button>
        <button onclick="mark('${m.job_id.replace(/'/g,"\\'")}','${m.status==='hidden'?'new':'hidden'}')">${m.status==='hidden'?'↩ Unhide':'Hide'}</button>
      </div></div>`;
  }).join("");
}
async function mark(job_id,status){
  await fetch("/api/matches/status",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({profile:TAB,job_id,status})});
  loadMatches();
}

// ---- Filters editor ----
const LISTF=["title_include","title_exclude","location_include","location_exclude"];
function renderFilters(){
  const v=$("#filterview");
  const editor=id=>{
    const p=PROFILES[id];
    const ta=(k,label,hint)=>`<div class="field"><label>${label}</label>
      <textarea data-p="${id}" data-k="${k}">${esc((p[k]||[]).join("\n"))}</textarea>
      <div class="hint">${hint}</div></div>`;
    return `<div class="pcard">
      <h3>${esc(p.label||id)} <span class="badge">${id}</span>
        <button class="delbtn" style="float:right" onclick="deleteTab('${id}')">Delete search</button></h3>
      <div class="field"><label>Label (tab name)</label>
        <input type="text" data-p="${id}" data-k="label" value="${esc(p.label||"")}"></div>
      <div class="row2">
        <div class="field"><label>Max years experience (blank = no cap)</label>
          <input type="number" min="0" data-p="${id}" data-k="yoe_max" value="${p.yoe_max??""}"></div>
        <div class="field"><label>Remote-US OK</label>
          <input type="checkbox" data-p="${id}" data-k="remote_us_ok" ${p.remote_us_ok?"checked":""}></div>
      </div>
      <div class="row2">
        ${ta("title_include","Title must match one of (regex, one per line)","required — a search with no titles matches nothing")}
        ${ta("title_exclude","Title excluded if it matches any of","")}
      </div>
      <div class="row2">
        ${ta("location_include","Onsite/hybrid locations to accept (DC-metro)","")}
        ${ta("location_exclude","Location excluded if it matches any of","non-US is already rejected globally")}
      </div>
      <div class="field"><label>LLM criteria (plain-English yes/no rule)</label>
        <textarea data-p="${id}" data-k="llm_criteria" style="min-height:120px">${esc(p.llm_criteria||"")}</textarea>
        <div class="hint">Used only when the LLM filter is enabled (ANTHROPIC_API_KEY set).</div></div>
    </div>`;
  };
  const vis=visibleIds(), hid=hiddenIds();
  let html=vis.map(editor).join("");
  html+=`<button class="primary" onclick="saveFilters()">Save filters</button>
    <button style="margin-left:8px" onclick="addTab()">＋ New search</button>
    <span class="status" style="margin-left:10px">Saved changes apply on the next poll.</span>`;
  if(hid.length){
    html+=`<div class="archived"><b>Archived searches</b> (not polled; restore to make a tab)`+
      hid.map(id=>`<div class="row"><span class="badge">${id}</span> ${esc(PROFILES[id].label||id)}
        <button style="margin-left:auto" onclick="restoreTab('${id}')">↩ Restore</button>
        <button class="delbtn" onclick="deleteTab('${id}')">Delete</button></div>`).join("")+`</div>`;
  }
  v.innerHTML=html;
}
function collectFilters(){
  const out={};
  for(const id of Object.keys(PROFILES)) out[id]=JSON.parse(JSON.stringify(PROFILES[id]));
  document.querySelectorAll("#filterview [data-p]").forEach(el=>{
    const id=el.dataset.p,k=el.dataset.k;
    if(el.type==="checkbox") out[id][k]=el.checked;
    else if(k==="yoe_max") out[id][k]=el.value===""?null:Number(el.value);
    else if(LISTF.includes(k)) out[id][k]=el.value.split("\n").map(s=>s.trim()).filter(Boolean);
    else out[id][k]=el.value;
  });
  return out;
}
async function saveFilters(){
  const profiles=collectFilters();
  const r=await fetch("/api/profiles",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({profiles})});
  if(r.ok){PROFILES=profiles;toast("Filters saved");}else toast("Save failed");
}
async function saveAll(profiles){
  const r=await fetch("/api/profiles",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({profiles})});
  return r.ok;
}
async function addTab(){
  const label=prompt("Name this search (e.g. 'Data Analyst · DC'):");
  if(!label) return;
  const id=label.toLowerCase().replace(/[^a-z0-9]+/g,"_").replace(/^_|_$/g,"");
  const r=await fetch("/api/profiles/create",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({id,label})});
  const d=await r.json();
  if(!r.ok){toast(d.error||"couldn't create");return;}
  toast("Created — set its titles in Filters");
  TAB="__filters"; await boot(); selectTab("__filters");
}
async function deleteTab(id){
  if(!confirm(`Delete search "${PROFILES[id]?.label||id}"? Its matches stay in the DB.`)) return;
  await fetch("/api/profiles/delete",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({id})});
  if(TAB===id) TAB=null;
  toast("Deleted"); await boot(); if($("#filterview").style.display!=="none") renderFilters();
}
async function restoreTab(id){
  const profiles=JSON.parse(JSON.stringify(PROFILES));
  delete profiles[id].hidden;
  if(await saveAll(profiles)){ toast("Restored"); TAB=id; await boot(); }
  else toast("Restore failed");
}
boot();
</script>
</body></html>
"""
