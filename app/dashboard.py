"""Live demo dashboard for FirstCall (v2).

GET /dashboard serves a single dependency-free HTML page; GET /api/live
returns the current call state as JSON (polled once a second by the page).
The page shows the live transcript (with timestamps, speaker labels,
red-flag chips and adaptive-difficulty badges), interview progress,
per-dimension score bars updating as answers land, a call timer with an
8-minute budget bar, the final summary card (with red flags and tailored
next-step questions for the human interviewer), a candidate-comparison
table built from the offline evals, and recent screens.

v2 styling: dark by default, light theme via the toggle (persisted in
localStorage, honours prefers-color-scheme on first load), smooth
score-bar animations, and a silky single-page layout with no build step.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .interview import load_json

DIM_ORDER = ["technical_depth", "problem_solving", "communication", "motivation_fit"]


def mask_phone(phone: str) -> str:
    """Show only the last 4 digits of a caller number on the dashboard."""
    digits = "".join(c for c in (phone or "") if c.isdigit())
    return f"…{digits[-4:]}" if len(digits) >= 4 else (phone or "unknown")


def provisional_scores(state, data_dir: Path) -> dict:
    """Per-dimension scores from recorded answers so far.

    Only answers with a real draft score count; unscored answers are
    ignored (not defaulted to 3) so the bars stay honest — a dimension
    with no scored answer yet reports null and renders as "pending".
    """
    try:
        rubric = load_json(data_dir / "rubric.json")
        questions_data = load_json(data_dir / "questions.json")
    except Exception:
        return {}
    q_to_dims: dict[str, list[str]] = {}
    for q in questions_data["questions"]:
        q_to_dims[q["id"]] = q.get("rubric", [])
    if questions_data.get("closing_question"):
        q_to_dims[questions_data["closing_question"]["id"]] = questions_data[
            "closing_question"
        ].get("rubric", [])
    per_dim: dict[str, list[int]] = {d["id"]: [] for d in rubric["dimensions"]}
    for ans in state.answers:
        if ans.score_draft is None:
            continue
        for dim in q_to_dims.get(ans.question_id.split(":")[0], []):
            if dim in per_dim:
                per_dim[dim].append(max(1, min(5, int(ans.score_draft))))
    out = {}
    for dim in rubric["dimensions"]:
        scores = per_dim[dim["id"]]
        out[dim["id"]] = {
            "name": dim["name"],
            "score": round(sum(scores) / len(scores), 1) if scores else None,
            "n_answers": len(scores),
        }
    return out


def call_red_flags(state, summary: dict | None) -> list[dict]:
    """Red flags for this call: the summary's full set once finalised,
    otherwise the live subset attached to recorded answers."""
    if summary:
        return summary.get("red_flags", [])
    flags = []
    for ans in state.answers:
        for flag in ans.red_flags:
            flags.append({"question_id": ans.question_id.split(":")[0], **flag})
    return flags


def comparison_summaries(data_dir: Path) -> list[dict]:
    """Side-by-side scores for the eval personas (data/evals/*.json),
    strongest first. Powers the dashboard comparison table."""
    evals_dir = data_dir / "evals"
    out = []
    if not evals_dir.exists():
        return out
    for path in sorted(evals_dir.glob("*.json")):
        try:
            s = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        out.append({
            "candidate_name": s.get("candidate_name", path.stem),
            "label": s.get("persona_label", ""),
            "overall_score": s.get("overall_score"),
            "recommendation": s.get("recommendation"),
            "dimension_scores": s.get("dimension_scores", {}),
        })
    out.sort(key=lambda s: (s["overall_score"] is None,
                            -(s["overall_score"] or 0)))
    return out


SIMULATED_PREFIXES = ("demo-", "test-", "smoke-", "eval-")


def is_simulated_call(call_sid: str) -> bool:
    """Calls driven through the ConversationRelay WebSocket directly
    (demo/test drivers), not through a Twilio phone number, carry a
    demo-/test-/smoke-/eval- prefix. The dashboard badges them as
    SIMULATED so a viewer never mistakes a simulated call for a live
    phone call."""
    return (call_sid or "").startswith(SIMULATED_PREFIXES)


def live_snapshot(sessions: dict, data_dir: Path,
                  summaries_dir: Path) -> dict:
    """JSON for /api/live: active calls + the latest finished summaries."""
    calls = []
    for call_sid, session in sessions.items():
        state = session["state"]
        summary = session.get("summary")
        current = state.current_question()
        qid = current["id"] if current else (
            "q5_motivation" if not state.closing_sent else "done")
        calls.append({
            "call_sid": call_sid,
            "caller": mask_phone(session.get("caller_phone", "")),
            "status": "complete" if state.is_complete else "live",
            "simulated": is_simulated_call(call_sid),
            "elapsed_seconds": round(state.elapsed_seconds, 0),
            "time_remaining_seconds": round(state.time_remaining_seconds, 0),
            "consent_given": state.consent_given,
            "recording_consented": state.recording_consented,
            "current_question_id": qid,
            "answered": len([a for a in state.answers if not a.was_follow_up]),
            "total_questions": len(state.questions) + 1,
            "transcript": session.get("transcript", [])[-40:],
            "dimension_scores": provisional_scores(state, data_dir),
            "red_flags": call_red_flags(state, summary),
            "follow_up_kinds": dict(state.follow_up_kinds),
            "next_step_questions": (summary or {}).get("next_step_questions", []),
            "summary": summary,
        })
    recent = []
    if summaries_dir.exists():
        for path in sorted(summaries_dir.glob("*.json"),
                           key=lambda p: p.stat().st_mtime, reverse=True)[:3]:
            try:
                recent.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                continue
    return {
        "now": time.time(),
        "calls": calls,
        "recent_summaries": recent,
        "comparison": comparison_summaries(data_dir),
    }


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en" data-theme="dark"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FirstCall — Live Screen</title>
<style>
:root{
  --bg:#0a0f1e; --bg2:#0d1428; --card:#121a30; --card2:#1a2440; --card3:#222e52;
  --ink:#eef2ff; --mut:#9aa7c7; --mut2:#6d7a9e;
  --acc:#5b8cff; --acc2:#8fb0ff; --good:#2fbf71; --good2:#7fe0a8;
  --warn:#f5a623; --bad:#e5484d; --bad2:#ff8a8e;
  --line:#24304f; --shadow:0 10px 30px rgba(2,6,23,.45);
  --grad:linear-gradient(135deg,#5b8cff,#9d7bff);
}
[data-theme="light"]{
  --bg:#eef2fa; --bg2:#e6ecf8; --card:#ffffff; --card2:#eef2fb; --card3:#dfe7f8;
  --ink:#131a2e; --mut:#5b6a8c; --mut2:#8a97b5;
  --acc:#2f5fe0; --acc2:#5b8cff; --good:#178a4c; --good2:#0f7a40;
  --warn:#b97a08; --bad:#d92d32; --bad2:#b91c1c;
  --line:#d5deef; --shadow:0 10px 30px rgba(30,45,90,.12);
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;min-height:100vh;color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  background:radial-gradient(900px 480px at 85% -10%,rgba(91,140,255,.22),transparent 60%),
  radial-gradient(700px 420px at -10% 0%,rgba(157,123,255,.16),transparent 55%),var(--bg);
  transition:background .3s ease,color .3s ease}
header{padding:22px 28px 4px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.logo{width:44px;height:44px;border-radius:13px;background:var(--grad);display:grid;place-items:center;
  font-size:20px;font-weight:900;color:#fff;box-shadow:var(--shadow);flex:none}
h1{margin:0;font-size:25px;letter-spacing:-.02em}
h1 small{display:block;font-size:12px;font-weight:500;color:var(--mut);letter-spacing:.02em;margin-top:2px}
.spacer{flex:1}
.badge{display:inline-block;padding:4px 11px;border-radius:999px;font-size:12px;font-weight:700;letter-spacing:.05em}
.live{background:#e5484d;color:#fff;box-shadow:0 0 0 3px rgba(229,72,77,.25);animation:pulse 1.8s ease-in-out infinite}
@keyframes pulse{0%,100%{box-shadow:0 0 0 3px rgba(229,72,77,.25)}50%{box-shadow:0 0 0 7px rgba(229,72,77,.08)}}
.idle{background:var(--card2);color:var(--mut)}
.mock{background:var(--card2);color:#f5c86e}
.theme-btn{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;
  padding:6px 13px;font-size:13px;cursor:pointer;transition:transform .15s ease}
.theme-btn:hover{transform:translateY(-1px)}
.sub{color:var(--mut);font-size:14px;padding:2px 28px 16px;margin:0}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;padding:0 28px 16px}
@media(max-width:900px){.stats{grid-template-columns:repeat(2,1fr)}}
.stat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;box-shadow:var(--shadow)}
.stat .k{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--mut)}
.stat .v{font-size:26px;font-weight:800;margin-top:2px;font-variant-numeric:tabular-nums}
.stat .v small{font-size:13px;color:var(--mut);font-weight:500}
main{display:grid;grid-template-columns:1.35fr 1fr;gap:16px;padding:0 28px 28px;align-items:start}
@media(max-width:900px){main{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 20px;
  box-shadow:var(--shadow);transition:border-color .2s ease}
.card h2{margin:0 0 12px;font-size:13px;text-transform:uppercase;letter-spacing:.09em;color:var(--mut)}
.steps{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.step{padding:6px 11px;border-radius:999px;background:var(--card2);border:1px solid var(--line);
  font-size:12.5px;color:var(--mut);transition:all .3s ease}
.step.on{background:var(--acc);color:#fff;border-color:var(--acc);transform:scale(1.04)}
.step.done{background:rgba(47,191,113,.16);color:var(--good2);border-color:rgba(47,191,113,.45)}
#timer{font-size:36px;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
#timer small{font-size:13px;color:var(--mut);font-weight:400}
.budget{height:8px;background:var(--card2);border-radius:99px;margin:10px 0 16px;overflow:hidden}
.budget i{display:block;height:100%;border-radius:99px;background:var(--grad);transition:width .8s ease}
#transcript{max-height:460px;overflow:auto;display:flex;flex-direction:column;gap:12px;padding-right:4px;
  scrollbar-width:thin}
.msg{display:flex;gap:10px;max-width:96%;animation:fadein .35s ease}
@keyframes fadein{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.msg.agent{align-self:flex-start}
.msg.candidate{align-self:flex-end;flex-direction:row-reverse}
.avatar{width:30px;height:30px;border-radius:50%;flex:none;display:grid;place-items:center;
  font-size:11px;font-weight:800;color:#fff;background:var(--grad);margin-top:2px}
.msg.candidate .avatar{background:linear-gradient(135deg,#2fbf71,#1d9e5f)}
.bubble{padding:11px 13px;border-radius:14px;line-height:1.5;font-size:15px;background:var(--card2)}
.msg.candidate .bubble{background:rgba(47,191,113,.16);border:1px solid rgba(47,191,113,.3)}
.msg .who{font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--mut);margin-bottom:3px}
.msg .who .ts{float:right;text-transform:none;letter-spacing:0;color:var(--mut2);font-variant-numeric:tabular-nums}
.chip{display:inline-block;margin-top:7px;padding:2px 9px;border-radius:99px;font-size:12px;font-weight:600}
.chip.flag-high{background:rgba(229,72,77,.16);color:var(--bad2);border:1px solid rgba(229,72,77,.4)}
.chip.flag-med{background:rgba(245,166,35,.14);color:var(--warn);border:1px solid rgba(245,166,35,.4)}
.chip.kind{background:rgba(91,140,255,.14);color:var(--acc2);border:1px solid rgba(91,140,255,.4)}
.bar-row{margin:13px 0}.bar-row label{display:flex;justify-content:space-between;font-size:14px}
.bar{height:10px;background:var(--card2);border-radius:99px;margin-top:6px;overflow:hidden}
.bar i{display:block;height:100%;border-radius:99px;background:var(--grad);
  transition:width .7s cubic-bezier(.22,1,.36,1)}
.bar i.good{background:linear-gradient(90deg,#2fbf71,#7fe0a8)}
.bar i.mid{background:linear-gradient(90deg,#f5a623,#ffd27a)}
.bar i.low{background:linear-gradient(90deg,#e5484d,#ff8a8e)}
.pend{color:var(--mut);font-size:13px}
#summary{margin-top:6px}.rec{font-size:23px;font-weight:800;letter-spacing:-.01em}
.rec.Strong{color:var(--good)}.rec.Yes{color:var(--good)}.rec.No{color:var(--bad)}
.pill{display:inline-block;padding:2px 10px;border-radius:99px;font-size:13px;background:var(--card2);border:1px solid var(--line)}
.kv{font-size:14px;line-height:1.65}
.kv b{font-variant-numeric:tabular-nums}
ol.next{margin:8px 0 0;padding-left:20px;font-size:14px;line-height:1.6}
ol.next li{margin-bottom:6px}
ol.next li b{color:var(--acc2)}
table.cmp{width:100%;border-collapse:collapse;font-size:13.5px;margin-top:4px}
table.cmp th,table.cmp td{padding:7px 6px;text-align:center;border-bottom:1px solid var(--line)}
table.cmp th:first-child,table.cmp td:first-child{text-align:left}
table.cmp td.good{color:var(--good2);font-weight:700}
table.cmp td.mid{color:var(--warn);font-weight:700}
table.cmp td.low{color:var(--bad2);font-weight:700}
.empty{color:var(--mut);padding:28px 0;text-align:center;line-height:1.6}
.banner{margin:0 28px 16px;padding:11px 16px;border-radius:12px;font-size:14px;line-height:1.5;
  background:rgba(245,166,35,.13);border:1px solid rgba(245,166,35,.45);color:var(--ink)}
.banner code{background:var(--card2);padding:1px 6px;border-radius:6px;font-size:13px}
.sim-badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;
  letter-spacing:.05em;background:rgba(245,166,35,.16);color:var(--warn);border:1px solid rgba(245,166,35,.45)}
footer{color:var(--mut);font-size:12px;padding:0 28px 22px}
.col{display:flex;flex-direction:column;gap:16px}
</style></head><body>
<header>
  <div class="logo">FC</div>
  <h1>FirstCall — Live Screen<small>AI phone screener · Applied AI Engineer · 8-minute structured screen</small></h1>
  <div class="spacer"></div>
  <span id="status" class="badge idle">NO ACTIVE CALL</span>
  <span id="simBadge" class="sim-badge" style="display:none">SIMULATED CALL</span>
  <span id="mode" class="badge mock">MOCK MODE</span>
  <button class="theme-btn" id="themeBtn" title="Toggle light / dark">☀️ Light</button>
</header>
<p class="sub">Scores update as answers land · red flags surface live · follow-ups adapt to how strong the answer was</p>
<div id="simBanner" class="banner" style="display:none">⚠ <b>Simulated demo</b> — no Twilio number attached yet, so calls shown here run through the ConversationRelay WebSocket directly (<code>demo/demo-call.py</code>). Same code path Twilio will drive once a number is attached — see README → “Live call”.</div>
<section class="stats">
  <div class="stat"><div class="k">Questions answered</div><div class="v" id="statAnswered">0<small> / 5</small></div></div>
  <div class="stat"><div class="k">Red flags</div><div class="v" id="statFlags">0</div></div>
  <div class="stat"><div class="k">Follow-ups</div><div class="v" id="statFollowups">0</div></div>
  <div class="stat"><div class="k">Overall</div><div class="v" id="statOverall">—</div></div>
</section>
<main>
<section class="card"><h2>Live transcript</h2>
<div class="steps" id="steps"></div>
<div id="timer">0:00 <small>elapsed · 8:00 budget</small></div>
<div class="budget"><i id="budgetBar" style="width:0%"></i></div>
<div id="transcript"><div class="empty">No active call — dial the Twilio number to start a screen.<br>Latest finished summaries appear below.</div></div>
</section>
<div class="col">
<div class="card"><h2>Live scores · rubric 1–5</h2><div id="scores"><p class="pend">Waiting for scored answers…</p></div></div>
<div class="card"><h2>Red flags · live</h2><div id="flags"><p class="pend">None flagged yet — thin, vague, or dodging answers show up here.</p></div></div>
<div class="card"><h2>Final summary</h2><div id="summary"><p class="pend">Appears at hang-up, with the full report.</p></div>
<div id="nextsteps"></div></div>
<div class="card"><h2>Candidate comparison · evals</h2><div id="comparison"><p class="pend">Loading eval personas…</p></div></div>
<div class="card"><h2>Recent screens</h2><div id="recent"><p class="pend">None yet.</p></div></div>
</div>
</main>
<footer>FirstCall · Twilio Voice AI Hackathon, Track 1 · ConversationRelay + Gemini · <span id="clock"></span></footer>
<script>
(function(){
  const saved=localStorage.getItem("fc-theme");
  const prefersLight=window.matchMedia&&window.matchMedia("(prefers-color-scheme: light)").matches;
  const theme=saved||(prefersLight?"light":"dark");
  document.documentElement.setAttribute("data-theme",theme);
  const btn=document.getElementById("themeBtn");
  const paint=()=>{btn.textContent=document.documentElement.getAttribute("data-theme")==="light"?"🌙 Dark":"☀️ Light";};
  btn.onclick=()=>{const next=document.documentElement.getAttribute("data-theme")==="light"?"dark":"light";
    document.documentElement.setAttribute("data-theme",next);localStorage.setItem("fc-theme",next);paint();};
  paint();
})();
const STEPS=[["q1_build_0_to_1","Q1 · 0-to-1"],["q2_retrieval","Q2 · Retrieval"],["q3_evals","Q3 · Evals"],["q4_production","Q4 · Production"],["q5_motivation","Q5 · Motivation"],["done","Done"]];
let lastKey="", lastCmpKey="";
function esc(s){return String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
function fmt(s){s=Math.max(0,Math.round(s));return Math.floor(s/60)+":"+String(s%60).padStart(2,"0")}
function clock(t){if(!t)return "";const d=new Date(t*1000);return d.toLocaleTimeString([],{hour12:false})}
function barClass(v){return v>=4?"good":v>=3?"mid":"low"}
function cellClass(v){return v==null?"":v>=4?"good":v>=3?"mid":"low"}
function flagChip(f){return `<span class="chip ${f.severity==="high"?"flag-high":"flag-med"}" title="${esc(f.detail||"")}">⚠ ${esc(f.label)}</span>`}
function kindBadge(kind){if(!kind)return "";const map={harder:"▲ Harder follow-up",simpler:"▼ Simpler rephrase",standard:"↪ Follow-up"};
  return `<span class="chip kind">${esc(map[kind]||"↪ Follow-up")}</span>`}
async function tick(){
  try{
    const r=await fetch("/api/live"); const d=await r.json();
    document.getElementById("clock").textContent=new Date().toLocaleTimeString();
    document.getElementById("simBanner").style.display=d.twilio_number_attached?"none":"block";
    const call=d.calls.find(c=>c.status==="live")||d.calls[0];
    const st=document.getElementById("status");
    document.getElementById("simBadge").style.display=call&&call.simulated?"inline-block":"none";
    if(call){
      st.textContent=call.status==="live"?"● LIVE CALL":"COMPLETE";st.className="badge live";
      document.getElementById("timer").innerHTML=fmt(call.elapsed_seconds)+" <small>elapsed · "+fmt(call.time_remaining_seconds)+" left · caller "+esc(call.caller)+"</small>";
      document.getElementById("budgetBar").style.width=Math.min(100,call.elapsed_seconds/480*100)+"%";
      document.getElementById("statAnswered").innerHTML=call.answered+"<small> / "+call.total_questions+"</small>";
      document.getElementById("statFlags").textContent=(call.red_flags||[]).length;
      document.getElementById("statFollowups").textContent=Object.keys(call.follow_up_kinds||{}).length;
      document.getElementById("statOverall").textContent=call.summary?call.summary.overall_score+"/5":"—";
      document.getElementById("steps").innerHTML=STEPS.map(([id,label])=>{
        const order=["q1_build_0_to_1","q2_retrieval","q3_evals","q4_production","q5_motivation","done"];
        const cur=order.indexOf(call.current_question_id), mine=order.indexOf(id);
        const cls=call.current_question_id==="done"||mine<cur?"done":mine===cur?"on":"";
        return `<span class="step ${cls}">${esc(label)}</span>`}).join("");
      const key=call.transcript.map(m=>m.role+":"+(m.text||"")+(m.flags||[]).map(f=>f.code).join(",")+(m.kind||"")).join("|");
      if(key!==lastKey){lastKey=key;
        document.getElementById("transcript").innerHTML=call.transcript.length?call.transcript.map(m=>{
          const who=m.role==="agent"?"FirstCall":"Candidate";
          const av=m.role==="agent"?"FC":"C";
          const chips=[...(m.flags||[]).map(flagChip),m.kind?kindBadge(m.kind):""].join("");
          return `<div class="msg ${m.role}"><div class="avatar">${av}</div><div class="bubble"><span class="who">${who}<span class="ts">${clock(m.t)}</span></span>${esc(m.text)}${chips?"<br>"+chips:""}</div></div>`}).join(""):"<div class='empty'>Call connected — waiting for the first turn…</div>";
        const t=document.getElementById("transcript");t.scrollTop=t.scrollHeight;}
      const sc=call.dimension_scores||{};
      document.getElementById("scores").innerHTML=Object.values(sc).map(v=>v.score==null?
        `<div class="bar-row"><label><span>${esc(v.name)}</span><span class="pend">pending</span></label><div class="bar"><i style="width:0%"></i></div></div>`:
        `<div class="bar-row"><label><span>${esc(v.name)}</span><span>${v.score} / 5 · ${v.n_answers} answer${v.n_answers===1?"":"s"}</span></label><div class="bar"><i class="${barClass(v.score)}" style="width:${v.score/5*100}%"></i></div></div>`).join("");
      const fl=call.red_flags||[];
      document.getElementById("flags").innerHTML=fl.length?fl.map(f=>
        `<p class="kv" style="margin:6px 0">${flagChip(f)} <b>${esc(f.question_id)}</b> — ${esc(f.detail||f.label)}</p>`).join(""):
        `<p class="pend">None flagged yet — thin, vague, or dodging answers show up here.</p>`;
      const s=call.summary;
      document.getElementById("summary").innerHTML=s?
        `<div class="rec ${s.recommendation.replace(" ","")}">${s.overall_score}/5 — ${esc(s.recommendation)}</div>
         <p class="kv">${esc(s.candidate_name)} · ${esc(s.role)}</p>
         <p class="kv">${Object.values(s.dimension_scores).map(v=>esc(v.name)+": <b>"+v.score+"</b>").join(" · ")}</p>
         <p class="kv">Strengths: ${esc((s.strengths||[]).join(", "))}<br>Risks: ${esc((s.risks||[]).join(", "))}</p>`:
        `<p class="pend">Screen in progress — ${call.answered} of ${call.total_questions} questions answered.</p>`;
      const ns=call.next_step_questions||(s?s.next_step_questions:[]);
      document.getElementById("nextsteps").innerHTML=(ns&&ns.length)?
        `<h2 style="margin-top:16px">Next steps · for the human interviewer</h2><ol class="next">${ns.map(q=>
          `<li><b>${esc(q.dimension_name)}:</b> ${esc(q.question)}</li>`).join("")}</ol>`:"";
    } else {st.textContent="NO ACTIVE CALL";st.className="badge idle";}
    document.getElementById("mode").textContent=(d.mode||"mock").toUpperCase()+" MODE";
    document.getElementById("recent").innerHTML=d.recent_summaries.length?d.recent_summaries.map(s=>
      `<p class="kv"><span class="pill">${esc(s.recommendation)}</span> <b>${s.overall_score}/5</b> — ${esc(s.candidate_name)} · ${esc(s.call_sid)}</p>`).join(""):"<p class='pend'>None yet.</p>";
    const cmp=d.comparison||[];
    const cmpKey=JSON.stringify(cmp);
    if(cmpKey!==lastCmpKey){lastCmpKey=cmpKey;
      document.getElementById("comparison").innerHTML=cmp.length?
        `<table class="cmp"><thead><tr><th></th>${cmp.map(c=>`<th>${esc(c.candidate_name.split(" ")[0])}<br><span class="pend">${esc(c.recommendation||"")}</span></th>`).join("")}</tr></thead><tbody>
         <tr><td><b>Overall</b></td>${cmp.map(c=>`<td class="${cellClass(c.overall_score)}">${c.overall_score??"—"}</td>`).join("")}</tr>
         ${["technical_depth","problem_solving","communication","motivation_fit"].map(dim=>{
           const name=(cmp[0]&&cmp[0].dimension_scores[dim]&&cmp[0].dimension_scores[dim].name)||dim;
           return `<tr><td>${esc(name)}</td>${cmp.map(c=>{const v=c.dimension_scores[dim];return `<td class="${cellClass(v&&v.score)}">${v?v.score:"—"}</td>`}).join("")}</tr>`}).join("")}
         </tbody></table><p class="pend" style="margin:8px 0 0">Offline evals — same 5 questions, hand-scored personas. Strongest first.</p>`:
        `<p class="pend">No eval personas found — run <code>python -m app.evals</code>.</p>`;}
  }catch(e){/* keep polling */}
}
tick(); setInterval(tick,1000);
</script></body></html>
"""
