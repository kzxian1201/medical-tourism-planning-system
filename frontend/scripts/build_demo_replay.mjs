// frontend/scripts/build_demo_replay.mjs
//
// Renders a recorded offline demo-mode run (ai_service/test/agentic/test_ws_f_demo_replay_capture.py)
// into one self-contained HTML walkthrough, using the REAL frontend components
// (PlanSummaryDisplay for every pause, FinalizedPlanDisplay for every result) and the
// project's own Tailwind build. No network: the Google font import is stripped.
//
//   node --import ./test/support/register.mjs scripts/build_demo_replay.mjs <capture_dir> <out_dir> <styles.css>
//
// A replay is a recording: it is not live interaction, not a real model and not medical validation.
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { readFileSync, readdirSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

const { default: PlanSummaryDisplay } = await import('../components/displays/PlanSummaryDisplay.tsx');
const { default: FinalizedPlanDisplay } = await import('../components/displays/FinalizedPlanDisplay.tsx');

const [captureDir, outDir, cssFile] = process.argv.slice(2);
if (!captureDir || !outDir || !cssFile) {
  console.error('usage: build_demo_replay.mjs <capture_dir> <out_dir> <styles.css>');
  process.exit(2);
}

const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

function renderEvent(event) {
  if (event.type === 'interrupt') {
    const payload = event.data;
    return renderToStaticMarkup(React.createElement(PlanSummaryDisplay, {
      content: { planning_type: payload.planning_type, payload }, onSelect: () => {} }));
  }
  if (event.type === 'result') {
    return renderToStaticMarkup(React.createElement(FinalizedPlanDisplay, { plan: event.data, onReset: () => {} }));
  }
  return `<div class="rounded-2xl border border-red-400/60 bg-red-950/40 p-5 text-red-100">
    <p class="text-xs uppercase tracking-wider text-red-300 mb-1">Refused by the backend (shown to the user as-is)</p>
    <p>${esc(event.content)}</p></div>`;
}

function traceTable(run) {
  if (!run) {
    return '<p class="text-sm text-gray-400">No graph run: the backend refused the request before the workflow ran, or held it (nothing changed).</p>';
  }
  const d = run.decisions || {};
  const rows = [
    ['Run outcome', run.outcome],
    ['System overhead (scripted models)', `${run.duration_ms} ms`],
    ['Paused before', (d.paused_before || []).join(', ') || '—'],
    ['Workflow status / stage', `${d.workflow?.status} / ${d.workflow?.stage}`],
    ['Last stop code', d.workflow?.last_error_code || '—'],
    ['Medical options · KB-matched hospital / treatment', d.medical ? `${d.medical.options} · ${d.medical.kb_matched_hospital} / ${d.medical.kb_matched_treatment}` : '—'],
    ['Selected plan (position)', d.medical?.selected_plan_position ?? '—'],
    ['Travel verdict (proposed → accepted)', d.travel_verification ? `${d.travel_verification.proposed} → ${d.travel_verification.accepted}` : '—'],
    ['Recovery check', d.recovery ? `${d.recovery.outcome} (${d.recovery.rule})` : '—'],
    ['Recovery evidence', d.recovery ? (d.recovery.evidence_id ? `${d.recovery.evidence_id}${d.recovery.evidence_synthetic ? ' — SYNTHETIC' : ''}` : 'none') : '—'],
    ['Proposal', d.proposal ? `${d.proposal.status} · budget ${d.proposal.budget_status} · within_budget=${d.proposal.within_budget}` : '—'],
  ];
  return `<table class="w-full text-sm">${rows.map(([k, v]) =>
    `<tr class="border-b border-white/5"><td class="py-1 pr-4 text-gray-400 align-top w-1/2">${esc(k)}</td><td class="py-1 font-mono text-gray-100">${esc(v)}</td></tr>`).join('')}</table>`;
}

function requestBadge(req) {
  if ('select' in req) return `User clicks <span class="font-mono">Select</span> on card <span class="font-mono text-amber-200">${esc(req.select)}</span>`;
  return `User types: <span class="italic text-amber-100">“${esc(req.user_input)}”</span>`;
}

const files = readdirSync(captureDir).filter((f) => f.endsWith('.json')).sort();
const scenarios = files.flatMap((f) => JSON.parse(readFileSync(join(captureDir, f), 'utf8')));

const sections = scenarios.map((s, i) => `
<section id="s${i + 1}" class="mb-16">
  <h2 class="text-2xl font-bold text-white mb-1">${esc(s.title)}</h2>
  <p class="text-gray-300 mb-1">${esc(s.summary)}</p>
  <p class="text-amber-200 text-sm mb-6">${esc(s.evidence)}</p>
  ${s.steps.map((st, j) => `
  <div class="mb-10 rounded-3xl border border-white/10 bg-black/30 p-5">
    <p class="text-xs uppercase tracking-wider text-gray-400 mb-1">Step ${j + 1} · ${esc(st.label)}</p>
    <p class="mb-4 text-gray-100">${requestBadge(st.request)}</p>
    <div class="grid grid-cols-1 xl:grid-cols-3 gap-6">
      <div class="xl:col-span-2"><p class="text-xs uppercase tracking-wider text-gray-400 mb-2">What the user sees (real frontend component)</p>${renderEvent(st.event)}</div>
      <div><p class="text-xs uppercase tracking-wider text-gray-400 mb-2">Decision trace (run report)</p>${traceTable(st.run)}
        <p class="text-xs text-gray-500 mt-2">Scripted model calls so far: ${esc(JSON.stringify(st.model_calls_so_far))}</p></div>
    </div>
  </div>`).join('')}
</section>`).join('');

const css = readFileSync(cssFile, 'utf8');
const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GoWell MY — recorded demo walkthrough</title><style>${css}</style></head>
<body class="bg-gray-900 text-gray-100"><main class="max-w-7xl mx-auto px-6 py-10">
<header class="mb-10">
  <h1 class="text-3xl font-extrabold text-white">GoWell MY — recorded demo walkthrough</h1>
  <div class="mt-4 rounded-2xl border border-amber-400/60 bg-amber-950/40 p-4 text-amber-100 text-sm">
    <strong>What this is:</strong> a replay of real backend runs (FastAPI, LangGraph workflow, budget and recovery
    gates, HITL pauses and resume) in offline <strong>demo mode</strong>: the four model calls are <strong>scripted</strong>,
    the hospitals, prices and recovery values are <strong>fictional</strong>, and network access was blocked. Each panel is
    rendered by the app's real frontend components from the exact payload the backend returned. It is <strong>not</strong>
    live interaction, <strong>not</strong> real-model output and <strong>not</strong> medical validation.
  </div>
  <nav class="mt-4 text-sm text-gray-300">${scenarios.map((s, i) => `<a class="underline mr-4" href="#s${i + 1}">${esc(s.title)}</a>`).join('')}</nav>
</header>
${sections}
</main></body></html>`;

mkdirSync(outDir, { recursive: true });
writeFileSync(join(outDir, 'index.html'), html, 'utf8');
console.log(`wrote ${join(outDir, 'index.html')} (${scenarios.length} scenarios, ${scenarios.reduce((n, s) => n + s.steps.length, 0)} steps)`);
