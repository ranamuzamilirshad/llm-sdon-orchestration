#!/usr/bin/env python3
"""
dashboard.py — AI-Driven SDON Management Dashboard (port 5001)

Replaces the earlier fix.py / dashboard.py. Talks to server.py on port 5000.

Professional workflow:
1. Mandatory Network Initialization
2. Fiber Resilience and Fault Management
3. SLA Intent Console, Query Result and C-Band WDM Services
4. Optical Telemetry and Diagnostics
5. Complete Live Physical and Optical Topology Visualization

The final visualization shows:
Host -> Transponder -> ROADM -> Optical Ring -> ROADM -> Transponder -> Host
with animated active lightpath overlays.
"""

from flask import Flask, Response

app = Flask(__name__)


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<meta name="viewport" content="width=device-width, initial-scale=1.0">

<title>AI-Driven SDON Management Dashboard</title>

<style>
:root{
  --bg:#070b13;
  --panel:#172033;
  --panel2:#1e293b;
  --dark:#0f172a;
  --black:#050810;
  --border:#334155;
  --blue:#38bdf8;
  --cyan:#22d3ee;
  --green:#4ade80;
  --red:#f87171;
  --orange:#fb923c;
  --yellow:#facc15;
  --purple:#a78bfa;
  --muted:#94a3b8;
  --text:#e2e8f0;
}

*{
  box-sizing:border-box;
}

html{
  scroll-behavior:smooth;
}

body{
  margin:0;
  min-height:100vh;
  color:var(--text);
  font-family:'Segoe UI',sans-serif;
  background:
    radial-gradient(circle at top right,rgba(14,116,144,.12),transparent 30%),
    radial-gradient(circle at bottom left,rgba(76,29,149,.08),transparent 25%),
    var(--bg);
}

button,
input,
select{
  font-family:inherit;
}

button:disabled{
  opacity:.5;
  cursor:not-allowed!important;
}

header{
  position:sticky;
  top:0;
  z-index:800;
  display:flex;
  justify-content:space-between;
  align-items:center;
  gap:20px;
  padding:16px 28px;
  background:rgba(15,23,42,.96);
  border-bottom:1px solid var(--border);
  box-shadow:0 5px 18px rgba(0,0,0,.38);
  backdrop-filter:blur(8px);
}

.brand h1{
  margin:0;
  color:var(--blue);
  font-size:24px;
}

.brand p{
  margin:5px 0 0;
  color:var(--muted);
  font-size:11px;
}

.system-badge{
  display:inline-flex;
  align-items:center;
  gap:7px;
  padding:8px 12px;
  border:1px solid var(--border);
  border-radius:18px;
  background:var(--dark);
  font-size:10px;
  font-weight:bold;
}

.system-badge.ready{
  color:#bbf7d0;
  border-color:#059669;
  background:#022c22;
}

.system-badge.waiting{
  color:#fde68a;
  border-color:#d97706;
  background:#451a03;
}

.system-badge.error{
  color:#fecaca;
  border-color:#dc2626;
  background:#450a0a;
}

.status-dot{
  width:8px;
  height:8px;
  border-radius:50%;
  background:currentColor;
  box-shadow:0 0 8px currentColor;
}

.workflow-nav{
  position:sticky;
  top:75px;
  z-index:790;
  background:rgba(7,11,19,.98);
  backdrop-filter:blur(8px);
  border-bottom:1px solid var(--border);
  box-shadow:0 8px 20px rgba(0,0,0,.4);
  max-width:1660px;
  margin:0 auto;
  padding:14px 20px 14px;
  display:flex;
  gap:8px;
  overflow-x:auto;
}

.workflow-step{
  flex:0 0 auto;
  border:1px solid var(--border);
  border-radius:18px;
  padding:7px 11px;
  background:var(--dark);
  color:var(--muted);
  font-size:10px;
  cursor:pointer;
  transition:.18s;
}

.workflow-step:hover{
  color:var(--blue);
  border-color:var(--blue);
  transform:translateY(-1px);
}

.page{
  max-width:1660px;
  margin:0 auto;
  padding:20px;
}

.section-heading{
  display:flex;
  align-items:center;
  gap:10px;
  margin:9px 0 12px;
}

.section-number{
  width:31px;
  height:31px;
  flex:0 0 31px;
  display:flex;
  align-items:center;
  justify-content:center;
  border:1px solid #0284c7;
  border-radius:50%;
  background:#0c4a6e;
  color:#bae6fd;
  font-weight:bold;
}

.section-heading h2{
  margin:0;
  color:var(--blue);
  font-size:18px;
}

.section-heading p{
  margin:3px 0 0;
  color:var(--muted);
  font-size:10px;
}

.card{
  padding:18px;
  margin-bottom:20px;
  border:1px solid var(--border);
  border-radius:13px;
  background:linear-gradient(145deg,var(--panel2),var(--panel));
  box-shadow:0 8px 26px rgba(0,0,0,.32);
}

.card-title{
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:12px;
  margin-bottom:13px;
}

.card-title h3{
  margin:0;
  color:#a5f3fc;
  font-size:15px;
}

.card-subtitle{
  margin-top:4px;
  color:var(--muted);
  font-size:10px;
  line-height:1.5;
}

.grid-2{
  display:grid;
  grid-template-columns:minmax(0,1fr) minmax(360px,470px);
  gap:18px;
}

.grid-equal{
  display:grid;
  grid-template-columns:1fr 1fr;
  gap:18px;
}

@media(max-width:1100px){
  .grid-2,
  .grid-equal{
    grid-template-columns:1fr;
  }
}

.btn{
  border:none;
  border-radius:6px;
  padding:9px 12px;
  color:#fff;
  font-weight:bold;
  cursor:pointer;
  transition:transform .15s,filter .15s;
}

.btn:hover:not(:disabled){
  transform:translateY(-1px);
  filter:brightness(1.08);
}

.btn-primary{background:#0284c7;}
.btn-success{background:#059669;}
.btn-danger{background:#dc2626;}
.btn-warning{background:#d97706;}
.btn-neutral{background:#475569;}

.btn-small{
  padding:5px 8px;
  font-size:9px;
}

/* =========================================================
   STEP 1 — TOPOLOGY INITIALIZATION
   ========================================================= */

.topology-input-grid{
  display:grid;
  grid-template-columns:repeat(3,1fr);
  gap:12px;
}

@media(max-width:700px){
  .topology-input-grid{
    grid-template-columns:1fr;
  }
}

.form-group{
  margin-bottom:10px;
}

.form-group label,
.control-label{
  display:block;
  margin-bottom:4px;
  color:var(--muted);
  font-size:10px;
  font-weight:600;
}

.form-control,
.form-group input,
.form-group select,
.control-input,
.control-select{
  width:100%;
  padding:9px;
  border:1px solid var(--border);
  border-radius:6px;
  background:var(--dark);
  color:#fff;
}

.form-control:focus,
.form-group input:focus,
.form-group select:focus,
.control-input:focus,
.control-select:focus{
  outline:none;
  border-color:var(--blue);
  box-shadow:0 0 0 2px rgba(56,189,248,.13);
}

.form-group input.invalid{
  border-color:var(--red);
  background:#3f1d1d;
}

.limit-note{
  margin-top:3px;
  color:#64748b;
  font-size:9px;
}

.dist-section{
  margin-top:14px;
  padding-top:13px;
  border-top:1px solid var(--border);
}

.dist-section h3{
  margin:0 0 4px;
  color:#a5f3fc;
  font-size:13px;
}

.dist-note{
  margin-bottom:9px;
  color:var(--muted);
  font-size:10px;
}

.dist-grid{
  display:grid;
  grid-template-columns:repeat(2,1fr);
  gap:9px;
}

@media(max-width:700px){
  .dist-grid{
    grid-template-columns:1fr;
  }
}

.dist-item label{
  display:block;
  margin-bottom:3px;
  color:var(--blue);
  font-size:10px;
  font-weight:bold;
}

.dist-item input{
  width:100%;
  padding:8px;
  border:1px solid #0284c7;
  border-radius:6px;
  background:var(--dark);
  color:#fff;
}

.preview-box{
  margin-top:12px;
  padding:11px;
  border:1px solid var(--border);
  border-radius:8px;
  background:var(--dark);
  font-size:11px;
  line-height:1.6;
}

.preview-box b{
  color:var(--blue);
}

.warning-text{
  min-height:18px;
  margin-top:7px;
  color:#fbbf24;
  font-size:10px;
}

.btn-rebuild{
  width:100%;
  margin-top:12px;
  padding:11px;
  background:#10b981;
}

.setup-state{
  display:flex;
  align-items:center;
  gap:12px;
  margin-top:12px;
  padding:12px;
  border:1px solid var(--border);
  border-radius:8px;
  background:#090d16;
}

.setup-icon{
  font-size:28px;
}

.setup-title{
  color:#e2e8f0;
  font-size:12px;
  font-weight:bold;
}

.setup-message{
  margin-top:3px;
  color:var(--muted);
  font-size:10px;
}

.initialization-banner{
  display:none;
  margin:20px 0;
  padding:30px 20px;
  text-align:center;
  border:1px dashed #d97706;
  border-radius:13px;
  background:linear-gradient(145deg,#111827,#0f172a);
}

.initialization-banner.show{
  display:block;
}

.initialization-banner .icon{
  font-size:38px;
}

.initialization-banner h2{
  margin:8px 0;
  color:#fbbf24;
}

.initialization-banner p{
  max-width:700px;
  margin:0 auto;
  color:var(--muted);
  font-size:11px;
  line-height:1.6;
}

#operationalWorkspace{
  display:none;
}

#operationalWorkspace.ready{
  display:block;
}

/* =========================================================
   RESILIENCE
   ========================================================= */

.stats-row{
  display:flex;
  flex-wrap:wrap;
  gap:7px;
  margin-bottom:11px;
}

.stat-pill{
  padding:7px 10px;
  border:1px solid var(--border);
  border-radius:20px;
  background:var(--dark);
  color:#e2e8f0;
  font-size:10px;
}

.clickable-stat{
  cursor:pointer;
  transition:.18s;
}

.clickable-stat:hover,
.clickable-stat.active{
  transform:translateY(-2px);
  border-color:var(--blue);
  background:#172554;
  box-shadow:0 4px 13px rgba(56,189,248,.16);
}

.stat-up{color:var(--green);}
.stat-down{color:var(--red);}
.stat-warning{color:#fbbf24;}

.counter-help{
  margin-top:-5px;
  margin-bottom:12px;
  color:#64748b;
  font-size:9px;
}

.control-grid{
  display:grid;
  grid-template-columns:1fr 1fr;
  gap:10px;
}

@media(max-width:650px){
  .control-grid{
    grid-template-columns:1fr;
  }
}

.button-row{
  display:flex;
  gap:8px;
  margin-top:9px;
}

.button-row .btn{
  flex:1;
}

.status-box{
  min-height:43px;
  margin-top:10px;
  padding:9px;
  border:1px solid var(--border);
  border-radius:7px;
  background:var(--black);
  color:#a5f3fc;
  white-space:pre-wrap;
  font-size:10px;
}

.alarm-box{
  max-height:310px;
  overflow:auto;
  border:1px solid #7f1d1d;
  border-radius:8px;
  background:var(--black);
}

.alarm-item{
  padding:9px;
  border-bottom:1px solid var(--border);
  font-size:10px;
  line-height:1.5;
}

.alarm-item:last-child{
  border-bottom:none;
}

.alarm-CRITICAL{color:var(--red);}
.alarm-MAJOR{color:var(--orange);}
.alarm-WARNING{color:#fbbf24;}

.alarm-header{
  display:flex;
  justify-content:space-between;
  gap:8px;
  margin-bottom:4px;
}

.alarm-meta{
  margin-top:4px;
  color:var(--muted);
  font-size:9px;
}

/* =========================================================
   SLA + CHAT + QUERY STATUS
   ========================================================= */

.sla-grid{
  display:grid;
  grid-template-columns:repeat(3,1fr);
  gap:10px;
}

@media(max-width:760px){
  .sla-grid{
    grid-template-columns:1fr;
  }
}

.sla-card{
  padding:12px;
  text-align:left;
  border:1px solid var(--border);
  border-radius:9px;
  background:var(--dark);
  color:var(--muted);
  cursor:pointer;
  transition:.18s;
}

.sla-card:hover{
  transform:translateY(-2px);
  border-color:var(--blue);
}

.sla-card.selected{
  border-color:var(--blue);
  background:#0c2238;
  box-shadow:0 0 0 1px rgba(56,189,248,.25);
}

.sla-name{
  margin-bottom:5px;
  font-size:12px;
  font-weight:bold;
}

.sla-name.gold{color:#fde047;}
.sla-name.silver{color:#cbd5e1;}
.sla-name.bronze{color:#fdba74;}

.sla-description{
  font-size:9px;
  line-height:1.5;
}

.sla-select-note{
  margin-top:6px;
  color:#64748b;
  font-size:9px;
}

.sla-badge{
  display:inline-block;
  padding:3px 6px;
  border-radius:4px;
  font-size:9px;
  font-weight:bold;
}

.sla-GOLD{
  background:#854d0e;
  color:#fef08a;
}

.sla-SILVER{
  background:#475569;
  color:#e2e8f0;
}

.sla-BRONZE{
  background:#78350f;
  color:#fed7aa;
}

.chat-result-grid{
  display:grid;
  grid-template-columns:1fr 1fr;
  gap:14px;
}

@media(max-width:900px){
  .chat-result-grid{
    grid-template-columns:1fr;
  }
}

.chat-box{
  display:flex;
  gap:7px;
  padding:11px;
  border:1px solid var(--border);
  border-radius:8px;
  background:var(--dark);
}

.chat-box input{
  flex:1;
  min-width:0;
  padding:9px;
  border:1px solid #475569;
  border-radius:6px;
  background:var(--panel2);
  color:#fff;
}

.chat-log{
  height:200px;
  overflow:auto;
  margin-top:8px;
  padding:9px;
  border:1px solid #1e293b;
  border-radius:7px;
  background:var(--black);
  white-space:pre-wrap;
  font-family:monospace;
  font-size:11px;
}

.intent-result{
  height:252px;
  overflow:auto;
  padding:12px;
  border:1px solid var(--border);
  border-radius:8px;
  background:var(--black);
}

.intent-result-header{
  display:flex;
  justify-content:space-between;
  align-items:flex-start;
  gap:8px;
  padding-bottom:8px;
  margin-bottom:8px;
  border-bottom:1px solid var(--border);
}

.intent-result-title{
  color:#a5f3fc;
  font-size:12px;
  font-weight:bold;
}

.intent-result-time{
  color:#64748b;
  font-size:9px;
}

.intent-result-message{
  color:#e2e8f0;
  font-size:10px;
  line-height:1.5;
}

.intent-result-data{
  margin-top:9px;
  padding:9px;
  border:1px solid #1e293b;
  border-radius:6px;
  background:#020617;
  color:#67e8f9;
  white-space:pre-wrap;
  word-break:break-word;
  font-family:monospace;
  font-size:9px;
}

.result-badge{
  display:inline-block;
  padding:3px 7px;
  border-radius:11px;
  font-size:8px;
  font-weight:bold;
}

.result-success{
  color:#a7f3d0;
  background:#064e3b;
}

.result-info{
  color:#bae6fd;
  background:#0c4a6e;
}

.result-warning{
  color:#fde68a;
  background:#78350f;
}

.result-error{
  color:#fecaca;
  background:#7f1d1d;
}

/* =========================================================
   SPECTRUM + LIGHTPATH TABLE
   ========================================================= */

.spectrum-section{
  padding-bottom:14px;
  margin-bottom:13px;
  border-bottom:1px solid var(--border);
}

.spectrum-stats{
  display:flex;
  justify-content:space-between;
  flex-wrap:wrap;
  gap:8px;
  color:var(--muted);
  font-size:10px;
}

.spectrum-grid{
  display:grid;
  grid-template-columns:repeat(20,1fr);
  gap:4px;
  margin-top:10px;
}

@media(max-width:900px){
  .spectrum-grid{
    grid-template-columns:repeat(10,1fr);
  }
}

@media(max-width:520px){
  .spectrum-grid{
    grid-template-columns:repeat(5,1fr);
  }
}

.spectrum-slot{
  position:relative;
  height:32px;
  display:flex;
  align-items:center;
  justify-content:center;
  border-radius:4px;
  font-size:8px;
  font-weight:bold;
  cursor:crosshair;
  transition:.18s;
}

.spectrum-slot:hover{
  z-index:5;
  transform:scale(1.13);
}

.spectrum-slot.free{
  color:#a7f3d0;
  border:1px solid #059669;
  background:linear-gradient(135deg,#064e3b,#022c22);
}

.spectrum-slot.occupied{
  color:#fecdd3;
  border:1px solid #f43f5e;
  background:linear-gradient(135deg,#881337,#4c0519);
  box-shadow:0 0 5px rgba(244,63,94,.4);
}

.reuse-badge{
  position:absolute;
  right:-5px;
  top:-6px;
  min-width:15px;
  height:15px;
  padding:0 3px;
  display:flex;
  align-items:center;
  justify-content:center;
  border-radius:8px;
  background:#f59e0b;
  color:#111827;
  font-size:8px;
}

.table-wrap{
  width:100%;
  overflow-x:auto;
}

table{
  width:100%;
  min-width:1350px;
  border-collapse:collapse;
  font-size:9px;
}

th,
td{
  padding:7px 8px;
  border-bottom:1px solid var(--border);
  text-align:left;
  vertical-align:top;
}

th{
  color:var(--blue);
  background:var(--dark);
  white-space:nowrap;
}

.path-cell{
  min-width:145px;
  line-height:1.5;
}

.telemetry-cell{
  min-width:105px;
  color:#bae6fd;
  font-family:monospace;
}

.wdm-cell{
  min-width:115px;
  color:#a5f3fc;
  font-family:monospace;
}

.status-UP{
  color:var(--green);
  font-weight:bold;
}

.status-RESTORED{
  color:#60a5fa;
  font-weight:bold;
}

.status-PROTECTION_ACTIVE{
  color:#facc15;
  font-weight:bold;
}

.status-DEGRADED{
  color:#fbbf24;
  font-weight:bold;
}

.status-DOWN,
.status-FAILED{
  color:var(--red);
  font-weight:bold;
}

/* =========================================================
   DIAGNOSTICS
   ========================================================= */

.info-buttons{
  display:flex;
  flex-wrap:wrap;
  gap:6px;
  margin-bottom:9px;
}

.info-box{
  max-height:300px;
  overflow:auto;
  padding:11px;
  border:1px solid var(--border);
  border-radius:7px;
  background:var(--black);
  color:#a5f3fc;
  white-space:pre-wrap;
  font-family:monospace;
  font-size:10px;
}

.empty-state{
  padding:18px;
  color:var(--muted);
  text-align:center;
  font-size:10px;
}

/* =========================================================
   FINAL COMPLETE VISUALIZATION
   ========================================================= */

.visual-card{
  overflow:hidden;
}

.visual-toolbar{
  display:flex;
  gap:7px;
  flex-wrap:wrap;
  align-items:center;
}

.visual-toolbar select{
  min-width:245px;
  padding:7px;
  border:1px solid var(--border);
  border-radius:6px;
  background:var(--dark);
  color:#fff;
  font-size:10px;
}

.visual-layout{
  display:grid;
  grid-template-columns:minmax(0,1fr) 310px;
  gap:14px;
}

@media(max-width:1050px){
  .visual-layout{
    grid-template-columns:1fr;
  }
}

.visual-canvas{
  min-height:690px;
  overflow:hidden;
  position:relative;
  border:1px solid var(--border);
  border-radius:10px;
  background:
    radial-gradient(circle at center,rgba(14,116,144,.12),transparent 48%),
    #050810;
}

#fullTopologySvg{
  display:block;
  width:100%;
  min-height:690px;
}

.physical-link{
  stroke:#334155;
  stroke-width:2;
  opacity:.75;
}

.fiber-link{
  stroke:#22c55e;
  stroke-width:6;
  opacity:.88;
}

.fiber-link.failed{
  stroke:#ef4444;
  stroke-width:8;
  stroke-dasharray:13 8;
  animation:fiberBlink 1s infinite;
}

.fiber-hit{
  stroke:transparent;
  stroke-width:24;
  cursor:pointer;
}

.fiber-label{
  fill:#cbd5e1;
  text-anchor:middle;
  font-size:12px;
  font-weight:bold;
  cursor:pointer;
  paint-order:stroke;
  stroke:#020617;
  stroke-width:5px;
  stroke-linejoin:round;
}

.service-path{
  fill:none;
  stroke-linecap:round;
  stroke-linejoin:round;
  stroke-width:7;
  stroke-dasharray:13 8;
  animation:serviceFlow 1.4s linear infinite;
  cursor:pointer;
  pointer-events:stroke;
  filter:drop-shadow(0 0 5px currentColor);
}

.protection-path{
  fill:none;
  stroke:#facc15;
  stroke-width:4;
  stroke-dasharray:8 8;
  opacity:.65;
  cursor:pointer;
  pointer-events:stroke;
}

.roadm-node{
  cursor:pointer;
}

.roadm-circle{
  fill:#0c4a6e;
  stroke:#38bdf8;
  stroke-width:4;
}

.roadm-node:hover .roadm-circle{
  fill:#075985;
  stroke:#a5f3fc;
  filter:drop-shadow(0 0 9px #38bdf8);
}

.roadm-label{
  fill:#fff;
  text-anchor:middle;
  dominant-baseline:middle;
  font-size:13px;
  font-weight:bold;
  pointer-events:none;
}

.tp-node{
  cursor:pointer;
}

.tp-circle{
  fill:#4c1d95;
  stroke:#a78bfa;
  stroke-width:3;
}

.tp-node:hover .tp-circle{
  fill:#6d28d9;
  filter:drop-shadow(0 0 7px #a78bfa);
}

.tp-label{
  fill:#ede9fe;
  text-anchor:middle;
  dominant-baseline:middle;
  font-size:9px;
  font-weight:bold;
  pointer-events:none;
}

.host-node{
  cursor:pointer;
}

.host-circle{
  fill:#064e3b;
  stroke:#34d399;
  stroke-width:2;
}

.host-node:hover .host-circle{
  fill:#047857;
  filter:drop-shadow(0 0 6px #34d399);
}

.host-circle.endpoint{
  fill:#7c2d12;
  stroke:#fb923c;
  stroke-width:3;
}

.host-label{
  fill:#d1fae5;
  text-anchor:middle;
  dominant-baseline:middle;
  font-size:7px;
  pointer-events:none;
}

.visual-inspector{
  min-height:350px;
  max-height:690px;
  overflow:auto;
  padding:13px;
  border:1px solid var(--border);
  border-radius:10px;
  background:#090d16;
}

.visual-inspector h3{
  margin:0 0 9px;
  color:var(--blue);
  font-size:14px;
}

.detail-row{
  padding:7px 0;
  border-bottom:1px solid #1e293b;
  font-size:10px;
  line-height:1.5;
}

.detail-row:last-child{
  border-bottom:none;
}

.detail-label{
  color:var(--muted);
}

.detail-value{
  color:#e2e8f0;
  font-weight:bold;
}

.service-mini{
  margin-top:6px;
  padding:7px;
  border:1px solid var(--border);
  border-radius:6px;
  background:#111827;
  font-size:9px;
  line-height:1.5;
}

.visual-legend{
  display:flex;
  flex-wrap:wrap;
  gap:12px;
  margin-top:9px;
  color:var(--muted);
  font-size:9px;
}

.legend-node{
  display:inline-block;
  width:11px;
  height:11px;
  margin-right:4px;
  border-radius:50%;
  vertical-align:middle;
}

.legend-line{
  display:inline-block;
  width:25px;
  height:3px;
  margin-right:5px;
  border-radius:2px;
  vertical-align:middle;
}

.legend-roadm{background:#38bdf8;}
.legend-tp{background:#a78bfa;}
.legend-host{background:#34d399;}
.legend-fiber{background:#22c55e;}
.legend-failed{background:#ef4444;}
.legend-gold{background:#facc15;}
.legend-silver{background:#38bdf8;}
.legend-bronze{background:#fb923c;}

@keyframes fiberBlink{
  0%,100%{opacity:1;}
  50%{opacity:.25;}
}

@keyframes serviceFlow{
  to{
    stroke-dashoffset:-42;
  }
}

/* =========================================================
   DETAILS MODAL
   ========================================================= */

.modal-overlay{
  display:none;
  position:fixed;
  inset:0;
  z-index:2000;
  align-items:center;
  justify-content:center;
  padding:20px;
  background:rgba(2,6,23,.84);
  backdrop-filter:blur(4px);
}

.modal-overlay.open{
  display:flex;
}

.modal{
  width:min(900px,96vw);
  max-height:86vh;
  overflow:hidden;
  display:flex;
  flex-direction:column;
  border:1px solid #475569;
  border-radius:13px;
  background:#111827;
  box-shadow:0 25px 80px rgba(0,0,0,.7);
}

.modal-header{
  display:flex;
  align-items:center;
  justify-content:space-between;
  padding:14px 17px;
  border-bottom:1px solid var(--border);
  background:var(--dark);
}

.modal-header h2{
  margin:0;
  color:var(--blue);
  font-size:16px;
}

.modal-close{
  width:32px;
  height:32px;
  border:1px solid #475569;
  border-radius:6px;
  background:#1e293b;
  color:#fff;
  cursor:pointer;
  font-size:19px;
}

.modal-summary{
  padding:10px 17px;
  border-bottom:1px solid var(--border);
  background:#0b1220;
  color:#a5f3fc;
  font-size:10px;
}

.modal-body{
  padding:15px 17px;
  overflow:auto;
}

.modal-record{
  padding:11px;
  margin-bottom:9px;
  border:1px solid var(--border);
  border-radius:8px;
  background:#090d16;
}

.modal-record-title{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:8px;
  color:#f8fafc;
  font-size:12px;
  font-weight:bold;
}

.modal-record-body{
  margin-top:7px;
  color:var(--muted);
  font-size:10px;
  line-height:1.6;
}

.modal-route{
  margin-top:7px;
  padding:7px;
  border-radius:5px;
  background:#020617;
  color:#bae6fd;
  font-family:monospace;
  word-break:break-word;
}

.detail-badge{
  display:inline-block;
  padding:3px 7px;
  border-radius:11px;
  font-size:8px;
  font-weight:bold;
}

.badge-up{
  color:#a7f3d0;
  background:#064e3b;
}

.badge-failed{
  color:#fecdd3;
  background:#4c0519;
}

.badge-warning{
  color:#fde68a;
  background:#78350f;
}

.badge-neutral{
  color:#e2e8f0;
  background:#334155;
}

/* AI THINKING */

.tdot{
  display:inline-block;
  width:7px;
  height:7px;
  margin-right:3px;
  border-radius:50%;
  background:var(--blue);
  animation:thinking 1.2s infinite;
}

.tdot:nth-child(2){animation-delay:.2s;}
.tdot:nth-child(3){animation-delay:.4s;}

@keyframes thinking{
  0%,80%,100%{opacity:.15;}
  40%{opacity:1;}
}
</style>
</head>

<body>

<header>
  <div class="brand">
    <h1>🌐 AI-Driven SDON Management Dashboard</h1>
    <p>
      Intent-Aware Control • Dynamic Optical Topology • C-Band WDM • SLA Resilience • Live Physical Visualization
    </p>
  </div>

  <div>
    <span id="systemBadge" class="system-badge waiting">
      <span class="status-dot"></span>
      <span id="systemBadgeText">Topology Required</span>
    </span>
  </div>
</header>

<div class="workflow-nav">
  <button class="workflow-step" onclick="scrollToSection('initializationSection')">
    1. Initialize Network
  </button>

  <button class="workflow-step" onclick="scrollToSection('resilienceSection')">
    2. Resilience
  </button>

  <button class="workflow-step" onclick="scrollToSection('serviceSection')">
    3. Intent & WDM
  </button>

  <button class="workflow-step" onclick="scrollToSection('diagnosticSection')">
    4. Diagnostics
  </button>

  <button class="workflow-step" onclick="scrollToSection('visualSection')">
    5. Complete Visualization
  </button>
</div>

<div class="page">

  <!-- =====================================================
       STEP 1 — INITIALIZE NETWORK
       ===================================================== -->
  <section id="initializationSection">

    <div class="section-heading">
      <div class="section-number">1</div>

      <div>
        <h2>Network Initialization</h2>
        <p>
          Create the optical network before accessing any operational feature.
        </p>
      </div>
    </div>

    <div class="card">

      <div class="card-title">
        <div>
          <h3>🛠️ Dynamic Topology Architect</h3>
          <div class="card-subtitle">
            The controller starts without a built-in topology. Initialization is mandatory.
          </div>
        </div>
      </div>

      <div class="topology-input-grid">

        <div class="form-group">
          <label>ROADMs</label>
          <input
            type="number"
            id="roadmsCount"
            min="2"
            max="50"
            value="4"
            oninput="onRoadmsChanged()">

          <div class="limit-note">
            Minimum 2 • Maximum 50
          </div>
        </div>

        <div class="form-group">
          <label>Transponders per ROADM</label>
          <input
            type="number"
            id="tpsCount"
            min="1"
            max="10"
            value="2"
            oninput="validateTopologyInputs()">

          <div class="limit-note">
            Minimum 1 • Maximum 10
          </div>
        </div>

        <div class="form-group">
          <label>Hosts per Transponder</label>
          <input
            type="number"
            id="hostsCount"
            min="1"
            max="10"
            value="5"
            oninput="validateTopologyInputs()">

          <div class="limit-note">
            Minimum 1 • Maximum 10
          </div>
        </div>

      </div>

      <div class="dist-section">
        <h3>🔗 Custom Ring Fiber Distances</h3>

        <div class="dist-note">
          Define the physical fiber length for every directly connected ROADM pair.
        </div>

        <div id="distanceGrid" class="dist-grid"></div>
      </div>

      <div class="preview-box">
        <div>
          Total ROADMs:
          <b id="prevRoadms">4</b>
        </div>

        <div>
          Total Transponders:
          <b id="prevTps">8</b>
        </div>

        <div>
          Total Hosts:
          <b id="prevHosts">40</b>
        </div>

        <div>
          Ring Fiber Links:
          <b id="prevLinks">4</b>
        </div>

        <div id="prevDistList" style="margin-top:5px;color:#38bdf8;"></div>
      </div>

      <div id="limitWarning" class="warning-text"></div>

      <button
        id="btnRebuild"
        class="btn btn-rebuild"
        onclick="rebuildTopology()">
        Initialize Optical Network
      </button>

      <!-- Professional initialization status -->
      <div class="setup-state">
        <div id="setupIcon" class="setup-icon">⚠️</div>

        <div>
          <div id="setupTitle" class="setup-title">
            Topology initialization is required
          </div>

          <div id="setupMessage" class="setup-message">
            Configure the topology and press Initialize Optical Network.
          </div>
        </div>
      </div>

    </div>
  </section>

  <div id="initializationBanner" class="initialization-banner show">
    <div class="icon">🔒</div>

    <h2>Operational Workspace Locked</h2>

    <p>
      Complete Step 1 to initialize the Mininet-Optical dataplane.
      Resilience, intent processing, WDM spectrum, diagnostics and
      complete physical visualization will unlock automatically.
    </p>
  </div>

  <main id="operationalWorkspace">

    <!-- =====================================================
         STEP 2 — OLD NUMBER 4 MOVED ABOVE CHAT AND WDM
         ===================================================== -->
    <section id="resilienceSection">

      <div class="section-heading">
        <div class="section-number">2</div>

        <div>
          <h2>Optical Resilience and Fault Management</h2>
          <p>
            Test fiber failures before moving to service and spectrum operations.
          </p>
        </div>
      </div>

      <div class="grid-equal">

        <div class="card">

          <div class="card-title">
            <div>
              <h3>⚡ Fiber Fault and Automatic Restoration</h3>
              <div class="card-subtitle">
                Simulate fiber cuts and observe Gold protection, Silver restoration and Bronze failure.
              </div>
            </div>
          </div>

          <div class="stats-row">

            <button
              id="statHealthy"
              class="stat-pill stat-up clickable-stat"
              onclick="openOperationalDetails('healthy')">
              🟢 Healthy Links:
              <b id="healthyLinks">0</b>
            </button>

            <button
              id="statFailed"
              class="stat-pill stat-down clickable-stat"
              onclick="openOperationalDetails('failed')">
              🔴 Failed Links:
              <b id="failedLinks">0</b>
            </button>

            <button
              id="statServices"
              class="stat-pill clickable-stat"
              onclick="openOperationalDetails('services')">
              🔗 Services:
              <b id="serviceCount">0</b>
            </button>

            <button
              id="statAlarms"
              class="stat-pill stat-warning clickable-stat"
              onclick="openOperationalDetails('alarms')">
              🚨 Active Alarms:
              <b id="activeAlarmCount">0</b>
            </button>

          </div>

          <div class="counter-help">
            Click any operational counter to view complete live details.
          </div>

          <div class="control-grid">

            <div class="form-group">
              <label>Fiber Span</label>

              <select id="faultLinkSelect" class="control-select"></select>
            </div>

            <div class="form-group">
              <label>Repair Policy</label>

              <select id="repairMode" class="control-select">
                <option value="true">
                  Revertive Repair
                </option>

                <option value="false">
                  Non-Revertive Repair
                </option>
              </select>
            </div>

          </div>

          <div class="button-row">
            <button class="btn btn-danger" onclick="severFiberLink()">
              ✂️ Sever Fiber Span
            </button>

            <button class="btn btn-success" onclick="repairFiberLink()">
              🔧 Repair Fiber Span
            </button>
          </div>

          <div id="faultStatus" class="status-box">
            Select a fiber span for controlled failure testing.
          </div>

        </div>

        <div class="card">

          <div class="card-title">
            <div>
              <h3>🚨 Live Optical Alarms</h3>
              <div class="card-subtitle">
                Fiber, protection, restoration, OSNR and BER alarms.
              </div>
            </div>

            <button class="btn btn-primary btn-small" onclick="loadAlarms()">
              Refresh
            </button>
          </div>

          <div class="stats-row">
            <span class="stat-pill stat-down">
              Critical:
              <b id="criticalAlarmCount">0</b>
            </span>

            <span class="stat-pill" style="color:#fb923c;">
              Major:
              <b id="majorAlarmCount">0</b>
            </span>

            <span class="stat-pill stat-warning">
              Warning:
              <b id="warningAlarmCount">0</b>
            </span>
          </div>

          <div id="alarmBox" class="alarm-box">
            <div class="empty-state">
              No active alarms. Network health is normal.
            </div>
          </div>

        </div>
      </div>
    </section>

    <!-- =====================================================
         STEP 3 — CHAT + QUERY RESULT + WDM TOGETHER
         ===================================================== -->
    <section id="serviceSection">

      <div class="section-heading">
        <div class="section-number">3</div>

        <div>
          <h2>SLA Intent Processing and C-Band WDM Services</h2>
          <p>
            Select an SLA, submit an intent and view the complete response beside the chat console.
          </p>
        </div>
      </div>

      <div class="card">

        <div class="card-title">
          <div>
            <h3>🛡️ Select Service Class</h3>
            <div class="card-subtitle">
              Selecting a card only prepares the command. It does not modify the network.
            </div>
          </div>
        </div>

        <div class="sla-grid">

          <button id="slaCardGold" class="sla-card" onclick="selectSla('GOLD')">
            <div class="sla-name gold">GOLD SERVICE</div>

            <div class="sla-description">
              1+1 link-disjoint protection, pre-reserved spectrum and +2 dBm launch power.
            </div>

            <div class="sla-select-note">
              Click to prepare a Gold intent
            </div>
          </button>

          <button id="slaCardSilver" class="sla-card selected" onclick="selectSla('SILVER')">
            <div class="sla-name silver">SILVER SERVICE</div>

            <div class="sla-description">
              Dynamic restoration, wavelength reallocation and standard launch power.
            </div>

            <div class="sla-select-note">
              Click to prepare a Silver intent
            </div>
          </button>

          <button id="slaCardBronze" class="sla-card" onclick="selectSla('BRONZE')">
            <div class="sla-name bronze">BRONZE SERVICE</div>

            <div class="sla-description">
              Best-effort service without automatic restoration and reduced launch power.
            </div>

            <div class="sla-select-note">
              Click to prepare a Bronze intent
            </div>
          </button>

        </div>
      </div>

      <!-- Chat and query result together -->
      <div class="card">

        <div class="chat-result-grid">

          <div>
            <div class="card-title">
              <div>
                <h3>💬 Natural Language Intent Console</h3>

                <div class="card-subtitle">
                  Supports English, Roman Urdu, typo handling and LLM fallback.
                </div>
              </div>

              <button class="btn btn-neutral btn-small" onclick="clearChat()">
                Clear History
              </button>
            </div>

            <div class="chat-box">
              <input
                type="text"
                id="chatInput"
                placeholder="silver connect h1 to h15"
                onkeypress="if(event.key === 'Enter') sendIntent();">

              <button class="btn btn-primary" onclick="sendIntent()">
                Send
              </button>
            </div>

            <div id="chatLog" class="chat-log"></div>
          </div>

          <!-- Read-only query and action result status -->
          <div>
            <div class="card-title">
              <div>
                <h3>📥 Intent Result and Query Status</h3>

                <div class="card-subtitle">
                  Complete result of the latest configuration or read-only query.
                </div>
              </div>
            </div>

            <div id="intentResultBox" class="intent-result">
              <div class="intent-result-header">
                <div class="intent-result-title">
                  Controller Ready
                </div>

                <span class="result-badge result-info">
                  READY
                </span>
              </div>

              <div class="intent-result-message">
                Submit an intent or read-only inquiry from the chat console.
              </div>

              <div class="intent-result-data">
No request has been submitted yet.
              </div>
            </div>
          </div>

        </div>
      </div>

      <!-- C-Band WDM directly with the chat area -->
      <div class="card">

        <div class="card-title">
          <div>
            <h3>📡 C-Band WDM Spectrum and Optical Services</h3>

            <div class="card-subtitle">
              First-Fit wavelength assignment with spatial frequency reuse.
            </div>
          </div>

          <button class="btn btn-primary btn-small" onclick="loadLightpaths()">
            Refresh Services
          </button>
        </div>

        <div class="spectrum-section">

          <div class="spectrum-stats">
            <span>
              🟢 Available Channel Numbers:
              <b id="countFree">40</b>
            </span>

            <span>
              🔴 Observed Channel Numbers:
              <b id="countOccupied">0</b>
            </span>

            <span>
              Spectrum Audit:
              <b id="spectrumAudit">PASS</b>
            </span>
          </div>

          <div id="spectrumGrid" class="spectrum-grid"></div>

          <div style="margin-top:7px;color:#64748b;font-size:9px;">
            The same channel may be reused on non-overlapping fiber spans without creating a wavelength clash.
          </div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Source</th>
                <th>Destination</th>
                <th>SLA</th>
                <th>Active Path</th>
                <th>Protection Path</th>
                <th>Distance</th>
                <th>OSNR</th>
                <th>BER</th>
                <th>Power / Loss / Latency</th>
                <th>Channel / Frequency / λ</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>

            <tbody id="lightpathTable">
              <tr>
                <td colspan="13" style="text-align:center;color:#64748b;">
                  No active optical services
                </td>
              </tr>
            </tbody>
          </table>
        </div>

      </div>
    </section>

    <!-- =====================================================
         STEP 4 — DIAGNOSTICS
         ===================================================== -->
    <section id="diagnosticSection">

      <div class="section-heading">
        <div class="section-number">4</div>

        <div>
          <h2>Optical Telemetry and Diagnostics</h2>
          <p>
            Simulate OSNR degradation, inspect resources and verify dataplane connectivity.
          </p>
        </div>
      </div>

      <div class="grid-equal">

        <div class="card">

          <div class="card-title">
            <div>
              <h3>📉 OSNR Degradation Simulator</h3>

              <div class="card-subtitle">
                Apply a controlled optical penalty to test alarm thresholds.
              </div>
            </div>
          </div>

          <div class="form-group">
            <label>Lightpath</label>

            <select id="degradeLpSelect" class="control-select">
              <option value="">
                No lightpaths available
              </option>
            </select>
          </div>

          <div class="form-group">
            <label>OSNR Penalty (dB)</label>

            <input
              type="number"
              id="osnrPenalty"
              class="control-input"
              min="0"
              max="40"
              step="1"
              value="30">
          </div>

          <div class="button-row">
            <button class="btn btn-warning" onclick="degradeSelectedLightpath()">
              Apply Degradation
            </button>

            <button class="btn btn-neutral" onclick="clearSelectedDegradation()">
              Clear Impairment
            </button>
          </div>

          <div id="degradeStatus" class="status-box">
            Select a lightpath and apply a controlled OSNR penalty.
          </div>

        </div>

        <div class="card">

          <div class="card-title">
            <div>
              <h3>📘 Network Discovery and Verification</h3>

              <div class="card-subtitle">
                Read-only resource discovery and active dataplane testing.
              </div>
            </div>
          </div>

          <div class="info-buttons">
            <button class="btn btn-neutral btn-small" onclick="loadInformation('/api/discover/summary')">
              Summary
            </button>

            <button class="btn btn-neutral btn-small" onclick="loadInformation('/api/discover/roadms')">
              ROADMs
            </button>

            <button class="btn btn-neutral btn-small" onclick="loadInformation('/api/discover/hosts')">
              Hosts
            </button>

            <button class="btn btn-neutral btn-small" onclick="loadInformation('/api/resilience/summary')">
              Resilience
            </button>

            <button class="btn btn-neutral btn-small" onclick="loadInformation('/api/spectrum/audit')">
              Spectrum Audit
            </button>
          </div>

          <div id="informationBox" class="info-box">
            Select a read-only information action.
          </div>

          <button
            class="btn btn-primary"
            style="width:100%;margin-top:10px;"
            onclick="runPing()">
            Run Dataplane Ping on Operational Service
          </button>

          <pre id="pingBox" class="info-box" style="color:#4ade80;margin-top:8px;">Ping results will appear here...</pre>

        </div>
      </div>
    </section>

    <!-- =====================================================
         STEP 5 — VISUALIZATION AT THE END
         ===================================================== -->
    <section id="visualSection">

      <div class="section-heading">
        <div class="section-number">5</div>

        <div>
          <h2>Complete Live Physical and Optical Visualization</h2>

          <p>
            Full Host → Transponder → ROADM → Fiber Ring → ROADM → Transponder → Host visualization.
          </p>
        </div>
      </div>

      <div class="card visual-card">

        <div class="card-title">
          <div>
            <h3>🗺️ End-to-End Optical Network Topology</h3>

            <div class="card-subtitle">
              Active services use animated lightpaths. Click ROADMs, transponders, hosts, fibers or lightpaths for details.
            </div>
          </div>

          <div class="visual-toolbar">
            <select id="visualServiceSelect" onchange="renderFullTopology()">
              <option value="__ALL__">
                Display All Active Services
              </option>

              <option value="">
                Physical Infrastructure Only
              </option>
            </select>

            <button class="btn btn-primary btn-small" onclick="changeVisualZoom(1.2)">
              Zoom In
            </button>

            <button class="btn btn-neutral btn-small" onclick="changeVisualZoom(0.8333)">
              Zoom Out
            </button>

            <button class="btn btn-neutral btn-small" onclick="resetVisualZoom()">
              Reset
            </button>
          </div>
        </div>

        <div class="visual-layout">

          <div>
            <div class="visual-canvas">
              <svg
                id="fullTopologySvg"
                viewBox="0 0 1400 1400"
                preserveAspectRatio="xMidYMid meet">
              </svg>
            </div>

            <div class="visual-legend">
              <span>
                <i class="legend-node legend-roadm"></i>
                ROADM
              </span>

              <span>
                <i class="legend-node legend-tp"></i>
                Transponder
              </span>

              <span>
                <i class="legend-node legend-host"></i>
                Host
              </span>

              <span>
                <i class="legend-line legend-fiber"></i>
                Healthy Fiber
              </span>

              <span>
                <i class="legend-line legend-failed"></i>
                Failed Fiber
              </span>

              <span>
                <i class="legend-line legend-gold"></i>
                Gold Path
              </span>

              <span>
                <i class="legend-line legend-silver"></i>
                Silver Path
              </span>

              <span>
                <i class="legend-line legend-bronze"></i>
                Bronze Path
              </span>
            </div>
          </div>

          <div id="visualInspector" class="visual-inspector">
            <h3>Topology Inspector</h3>

            <div class="detail-row">
              <span class="detail-label">
                Instructions
              </span>
              <br>

              <span class="detail-value">
                Select any host, transponder, ROADM, fiber span or animated lightpath.
              </span>
            </div>
          </div>

        </div>
      </div>
    </section>

  </main>
</div>

<!-- OPERATIONAL DETAILS MODAL -->
<div id="detailsOverlay" class="modal-overlay" onclick="handleModalBackground(event)">

  <div class="modal">

    <div class="modal-header">
      <h2 id="detailsTitle">Operational Details</h2>

      <button class="modal-close" onclick="closeOperationalDetails()">
        ×
      </button>
    </div>

    <div id="detailsSummary" class="modal-summary">
      Retrieving current information...
    </div>

    <div id="detailsBody" class="modal-body"></div>

  </div>
</div>

<script>
const API = "http://127.0.0.1:5000";

const LIMITS = {
  roadms:{min:2,max:50},
  tps:{min:1,max:10},
  hosts:{min:1,max:10},
  fiber:{min:1,max:200}
};

const DEFAULT_DISTANCES = {
  2:[50,50],
  3:[40,50,45],
  4:[40,50,55,30],
  5:[40,45,50,55,35]
};

const CHAT_KEY = "sdon_chat_history_v2";

let topologyReady = false;
let selectedSla = "SILVER";
let cachedSystem = {};
let cachedLinks = [];
let cachedLightpaths = [];
let cachedAlarms = [];
let cachedResilience = {};
let currentDetailsType = null;
let architectSynced = false;
let visualZoom = 1.0;
let visualCanvasSize = 1400;
let visualPositions = {
  roadms:{},
  tps:{},
  hosts:{}
};

let chatHistory = [];

try {
  chatHistory = JSON.parse(
    localStorage.getItem(CHAT_KEY) || "[]"
  );
} catch(error) {
  chatHistory = [];
}

const LINE_COLORS = {
  user:"#38bdf8",
  info:"#a5f3fc",
  removed:"#fbbf24",
  warning:"#f59e0b",
  prov:"#4ade80",
  error:"#f87171",
  sys:"#64748b"
};

/* =========================================================
   GENERAL HELPERS
   ========================================================= */

function escapeHtml(value) {
  return String(
    value === undefined || value === null ? "" : value
  )
  .replace(/&/g,"&amp;")
  .replace(/</g,"&lt;")
  .replace(/>/g,"&gt;")
  .replace(/"/g,"&quot;")
  .replace(/'/g,"&#039;");
}

function escapeJs(value) {
  return String(value || "")
    .replace(/\\/g,"\\\\")
    .replace(/'/g,"\\'");
}

function clamp(value,min,max) {
  if (isNaN(value)) return min;
  return Math.max(min,Math.min(max,value));
}

function scrollToSection(id) {
  const element = document.getElementById(id);

  if (element) {
    element.scrollIntoView({
      behavior:"smooth",
      block:"start"
    });
  }
}

function normalizeNode(value) {
  return String(value || "").trim().toLowerCase();
}

function linkKey(first,second) {
  return [
    normalizeNode(first),
    normalizeNode(second)
  ].sort().join("<->");
}

function formatPath(path) {
  if (Array.isArray(path)) {
    return path.join(" → ");
  }

  return String(path || "");
}

function currentTime() {
  return new Date().toLocaleTimeString();
}

async function fetchJSON(url,options,timeoutMs=60000) {
  const controller = new AbortController();

  const timer = setTimeout(
    () => controller.abort(),
    timeoutMs
  );

  try {
    const response = await fetch(
      url,
      {
        ...(options || {}),
        signal:controller.signal
      }
    );

    const raw = await response.text();
    let data = {};

    try {
      data = raw ? JSON.parse(raw) : {};
    } catch(error) {
      data = {
        error:raw || "Invalid server response"
      };
    }

    if (!response.ok) {
      throw new Error(
        data.error ||
        data.message ||
        `HTTP ${response.status}`
      );
    }

    return data;

  } finally {
    clearTimeout(timer);
  }
}

/* =========================================================
   SYSTEM INITIALIZATION
   ========================================================= */

function updateSystemInterface(data) {
  topologyReady = Boolean(data.topology_ready);
  cachedSystem = data || {};

  const workspace = document.getElementById("operationalWorkspace");
  const banner = document.getElementById("initializationBanner");
  const badge = document.getElementById("systemBadge");
  const badgeText = document.getElementById("systemBadgeText");
  const setupIcon = document.getElementById("setupIcon");
  const setupTitle = document.getElementById("setupTitle");
  const setupMessage = document.getElementById("setupMessage");
  const rebuildButton = document.getElementById("btnRebuild");

  if (data.rebuild_state === "running") {
    workspace.classList.remove("ready");
    banner.classList.add("show");

    badge.className = "system-badge waiting";
    badgeText.innerText = "Topology Building";

    setupIcon.innerText = "⏳";
    setupTitle.innerText = "Topology initialization in progress";
    setupMessage.innerText =
      "The Mininet-Optical dataplane is being created. Please wait.";

    rebuildButton.disabled = true;
    rebuildButton.innerText = "Initializing Optical Network...";
    return;
  }

  if (topologyReady) {
    workspace.classList.add("ready");
    banner.classList.remove("show");

    badge.className = "system-badge ready";
    badgeText.innerText = "Network Operational";

    const counts = data.counts || {};

    setupIcon.innerText = "✅";
    setupTitle.innerText = "Topology initialized successfully";
    setupMessage.innerText =
      `${counts.roadms || 0} ROADMs • ` +
      `${counts.transponders || 0} Transponders • ` +
      `${counts.hosts || 0} Hosts • ` +
      `${counts.fiber_links || 0} Fiber Links`;

    rebuildButton.disabled = false;
    rebuildButton.innerText = "Rebuild Optical Network";

  } else {
    workspace.classList.remove("ready");
    banner.classList.add("show");

    badge.className =
      data.rebuild_state === "failed"
        ? "system-badge error"
        : "system-badge waiting";

    badgeText.innerText =
      data.rebuild_state === "failed"
        ? "Initialization Failed"
        : "Topology Required";

    setupIcon.innerText =
      data.rebuild_state === "failed" ? "❌" : "⚠️";

    setupTitle.innerText =
      data.rebuild_state === "failed"
        ? "Topology initialization failed"
        : "Topology initialization is required";

    setupMessage.innerText =
      data.error ||
      "Configure the topology and press Initialize Optical Network.";

    rebuildButton.disabled = false;
    rebuildButton.innerText = "Initialize Optical Network";
  }
}

async function checkSystemStatus() {
  const wasReady = topologyReady;

  try {
    const data = await fetchJSON(
      API + "/api/system/status",
      {},
      5000
    );

    updateSystemInterface(data);

    if (topologyReady && !wasReady) {
      architectSynced = false;
      await refreshOperationalData();
    }

  } catch(error) {
    updateSystemInterface({
      topology_ready:false,
      rebuild_state:"failed",
      error:
        "The SDON REST API is not reachable: " +
        error.message,
      counts:{}
    });
  }
}

/* =========================================================
   TOPOLOGY ARCHITECT
   ========================================================= */

function onRoadmsChanged() {
  renderDistanceInputs();
}

function renderDistanceInputs() {
  const roadms = clamp(
    parseInt(
      document.getElementById("roadmsCount").value
    ) || 4,
    2,
    50
  );

  document.getElementById("roadmsCount").value = roadms;

  const grid = document.getElementById("distanceGrid");
  grid.innerHTML = "";

  const defaults =
    DEFAULT_DISTANCES[roadms] ||
    Array(roadms).fill(50);

  for (let index=0; index<roadms; index++) {
    const source = index + 1;
    const destination = ((index + 1) % roadms) + 1;

    const item = document.createElement("div");
    item.className = "dist-item";

    item.innerHTML = `
      <label>
        ROADM ${source} ↔ ROADM ${destination} (km)
      </label>

      <input
        type="number"
        id="dist_${index}"
        min="1"
        max="200"
        value="${defaults[index] || 50}"
        oninput="validateTopologyInputs()">
    `;

    grid.appendChild(item);
  }

  validateTopologyInputs();
}

function getDistances() {
  const roadms = clamp(
    parseInt(
      document.getElementById("roadmsCount").value
    ) || 4,
    2,
    50
  );

  const distances = [];

  for (let index=0; index<roadms; index++) {
    const element = document.getElementById(`dist_${index}`);

    let value = element
      ? parseFloat(element.value)
      : 50;

    value = clamp(value,1,200);

    if (element) {
      element.value = value;
    }

    distances.push(value);
  }

  return distances;
}

function validateTopologyInputs() {
  const roadmsElement = document.getElementById("roadmsCount");
  const tpsElement = document.getElementById("tpsCount");
  const hostsElement = document.getElementById("hostsCount");
  const warning = document.getElementById("limitWarning");

  const warnings = [];

  let roadms = parseInt(roadmsElement.value);

  if (
    roadms < LIMITS.roadms.min ||
    roadms > LIMITS.roadms.max
  ) {
    warnings.push(
      `ROADMs: ${LIMITS.roadms.min}-${LIMITS.roadms.max}`
    );
    roadmsElement.classList.add("invalid");
  } else {
    roadmsElement.classList.remove("invalid");
  }

  roadms = clamp(
    roadms,
    LIMITS.roadms.min,
    LIMITS.roadms.max
  );

  roadmsElement.value = roadms;

  let tps = parseInt(tpsElement.value);

  if (
    tps < LIMITS.tps.min ||
    tps > LIMITS.tps.max
  ) {
    warnings.push(
      `TPs/ROADM: ${LIMITS.tps.min}-${LIMITS.tps.max}`
    );
    tpsElement.classList.add("invalid");
  } else {
    tpsElement.classList.remove("invalid");
  }

  tps = clamp(
    tps,
    LIMITS.tps.min,
    LIMITS.tps.max
  );

  tpsElement.value = tps;

  let hosts = parseInt(hostsElement.value);

  if (
    hosts < LIMITS.hosts.min ||
    hosts > LIMITS.hosts.max
  ) {
    warnings.push(
      `Hosts/TP: ${LIMITS.hosts.min}-${LIMITS.hosts.max}`
    );
    hostsElement.classList.add("invalid");
  } else {
    hostsElement.classList.remove("invalid");
  }

  hosts = clamp(
    hosts,
    LIMITS.hosts.min,
    LIMITS.hosts.max
  );

  hostsElement.value = hosts;

  const distances = getDistances();

  document.getElementById("prevRoadms").innerText = roadms;
  document.getElementById("prevTps").innerText = roadms * tps;
  document.getElementById("prevHosts").innerText =
    roadms * tps * hosts;
  document.getElementById("prevLinks").innerText = roadms;

  const distanceText = [];

  for (let index=0; index<roadms; index++) {
    const source = index + 1;
    const destination = ((index + 1) % roadms) + 1;

    distanceText.push(
      `R${source}-R${destination}: ${distances[index]} km`
    );
  }

  document.getElementById("prevDistList").innerText =
    distanceText.join(" | ");

  warning.innerText =
    warnings.length
      ? "⚠️ Values automatically adjusted: " +
        warnings.join(" | ")
      : "";
}

async function rebuildTopology() {
  validateTopologyInputs();

  const roadms = parseInt(
    document.getElementById("roadmsCount").value
  );

  const tps = parseInt(
    document.getElementById("tpsCount").value
  );

  const hosts = parseInt(
    document.getElementById("hostsCount").value
  );

  const distances = getDistances();

  if (
    topologyReady &&
    !confirm(
      "Rebuilding the topology will remove all current services, " +
      "fiber faults and alarms. Continue?"
    )
  ) {
    return;
  }

  updateSystemInterface({
    topology_ready:false,
    rebuild_state:"running",
    counts:{}
  });

  try {
    await fetchJSON(
      API + "/api/topology/rebuild",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          num_roadms:roadms,
          num_tps_per_roadm:tps,
          num_hosts_per_tp:hosts,
          distances:distances,
          distance:distances[0] || 50
        })
      },
      60000
    );

    let attempts = 0;

    const timer = setInterval(
      async () => {
        attempts += 1;

        try {
          const status = await fetchJSON(
            API + "/api/topology/rebuild_status",
            {},
            5000
          );

          if (status.state === "success") {
            clearInterval(timer);

            await checkSystemStatus();
            await refreshOperationalData();

            scrollToSection("resilienceSection");

          } else if (status.state === "failed") {
            clearInterval(timer);
            await checkSystemStatus();
          }

        } catch(error) {}

        if (attempts > 75) {
          clearInterval(timer);

          updateSystemInterface({
            topology_ready:false,
            rebuild_state:"failed",
            error:
              "Topology initialization timed out. " +
              "Check the controller terminal.",
            counts:{}
          });
        }

      },
      2000
    );

  } catch(error) {
    updateSystemInterface({
      topology_ready:false,
      rebuild_state:"failed",
      error:error.message,
      counts:{}
    });
  }
}

/* =========================================================
   CHAT HISTORY + QUERY RESULT
   ========================================================= */

function logLine(type,text,save=true) {
  const log = document.getElementById("chatLog");
  const line = document.createElement("span");

  line.style.color =
    LINE_COLORS[type] || "#e2e8f0";

  line.innerText =
    (type === "user" ? "> You: " : "") + text;

  log.appendChild(line);
  log.appendChild(document.createTextNode("\n"));
  log.scrollTop = log.scrollHeight;

  if (save) {
    chatHistory.push({
      c:type,
      t:text
    });

    if (chatHistory.length > 100) {
      chatHistory = chatHistory.slice(-100);
    }

    try {
      localStorage.setItem(
        CHAT_KEY,
        JSON.stringify(chatHistory)
      );
    } catch(error) {}
  }
}

function clearChat() {
  if (!confirm(
    "Are you sure you want to clear the entire chat history?"
  )) {
    return;
  }

  chatHistory = [];

  try {
    localStorage.removeItem(CHAT_KEY);
  } catch(error) {}

  const log = document.getElementById("chatLog");
  log.innerHTML = "";

  logLine(
    "sys",
    "System is ready for configuration and read-only intents.",
    false
  );
}

function showTyping(enabled) {
  const log = document.getElementById("chatLog");
  let line = document.getElementById("typingLine");

  if (enabled && !line) {
    line = document.createElement("div");
    line.id = "typingLine";

    line.innerHTML =
      '<span class="tdot"></span>' +
      '<span class="tdot"></span>' +
      '<span class="tdot"></span> ' +
      '<span style="color:#94a3b8;">' +
      '🤖 AI controller is processing the intent...' +
      '</span>';

    log.appendChild(line);
    log.scrollTop = log.scrollHeight;

  } else if (!enabled && line) {
    line.remove();
  }
}

function setIntentResult(type,title,message,data) {
  const box = document.getElementById("intentResultBox");

  const badgeClass = {
    success:"result-success",
    info:"result-info",
    warning:"result-warning",
    error:"result-error"
  }[type] || "result-info";

  const badgeText = {
    success:"SUCCESS",
    info:"RETRIEVED",
    warning:"WARNING",
    error:"ERROR"
  }[type] || "INFO";

  let formattedData = "No additional data.";

  if (data !== undefined && data !== null) {
    formattedData =
      typeof data === "string"
        ? data
        : JSON.stringify(data,null,2);
  }

  box.innerHTML = `
    <div class="intent-result-header">
      <div>
        <div class="intent-result-title">
          ${escapeHtml(title)}
        </div>

        <div class="intent-result-time">
          Last updated: ${escapeHtml(currentTime())}
        </div>
      </div>

      <span class="result-badge ${badgeClass}">
        ${badgeText}
      </span>
    </div>

    <div class="intent-result-message">
      ${escapeHtml(message)}
    </div>

    <div class="intent-result-data">${escapeHtml(formattedData)}</div>
  `;
}

function selectSla(sla) {
  selectedSla = sla;

  document
    .querySelectorAll(".sla-card")
    .forEach(card =>
      card.classList.remove("selected")
    );

  const cardId = {
    GOLD:"slaCardGold",
    SILVER:"slaCardSilver",
    BRONZE:"slaCardBronze"
  }[sla];

  if (cardId) {
    document.getElementById(cardId).classList.add("selected");
  }

  const input = document.getElementById("chatInput");
  input.value = `${sla.toLowerCase()} connect `;
  input.focus();

  setIntentResult(
    "info",
    `${sla} SLA Selected`,
    "The service class was selected. Enter source and destination hosts, then press Send.",
    {
      selected_sla:sla,
      network_modified:false
    }
  );
}

async function sendIntent() {
  if (!topologyReady) {
    alert(
      "Initialize the topology before submitting an intent."
    );
    scrollToSection("initializationSection");
    return;
  }

  const input = document.getElementById("chatInput");
  const text = input.value.trim();

  if (!text) return;

  logLine("user",text);
  input.value = "";
  showTyping(true);

  setIntentResult(
    "info",
    "Intent Processing",
    "The SDON controller is processing the submitted intent.",
    {
      query:text
    }
  );

  try {
    const result = await fetchJSON(
      API + "/api/chat_intent",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          text:text
        })
      },
      60000
    );

    if (result.parser) {
      logLine(
        "info",
        "[PARSER] " + result.parser +
        (result.llm_model ? " (" + result.llm_model + ")" : "") +
        " | " + result.total_ms + " ms" +
        (result.state_changed ? " | network changed" : " | network unchanged")
      );
    }

    if (result.action === "VIEW") {
      logLine(
        "info",
        "[INFO] " +
        (result.message || "Query retrieved.")
      );

      setIntentResult(
        "info",
        "Read-Only Query Retrieved",
        result.message ||
        "The requested network information was retrieved without modifying the dataplane.",
        result.data || {}
      );

    } else if (result.action === "PROVISIONED") {
      const lp = result.lightpath || {};

      const message =
        `${lp.id}: ${lp.src} → ${lp.dst} | ` +
        `SLA: ${lp.sla} | Ch${lp.channel} | ` +
        `OSNR: ${lp.osnr} dB`;

      logLine(
        "prov",
        "[PROVISIONED] " + message
      );

      setIntentResult(
        "success",
        "Optical Service Provisioned",
        message,
        lp
      );

    } else if (result.action === "REMOVED") {
      logLine(
        "removed",
        "[REMOVED] " + result.message
      );

      setIntentResult(
        "success",
        "Optical Service Removed",
        result.message,
        result
      );

    } else if (result.action === "FIBER_CUT") {
      logLine(
        "warning",
        "[FIBER CUT] " + result.message
      );

      setIntentResult(
        "warning",
        "Fiber Failure Injected",
        result.message,
        result.details || result
      );

    } else if (result.action === "FIBER_REPAIRED") {
      logLine(
        "prov",
        "[FIBER REPAIRED] " + result.message
      );

      setIntentResult(
        "success",
        "Fiber Span Repaired",
        result.message,
        result.details || result
      );

    } else if (result.action === "DEGRADED") {
      logLine(
        "warning",
        "[DEGRADED] " + result.message
      );

      setIntentResult(
        "warning",
        "Optical Quality Degraded",
        result.message,
        result.lightpath || result
      );

    } else if (result.action === "RECOVERED") {
      logLine(
        "prov",
        "[RECOVERED] " + result.message
      );

      setIntentResult(
        "success",
        "Optical Quality Recovered",
        result.message,
        result.lightpath || result
      );

    } else {
      const message =
        result.message ||
        result.error ||
        "Request completed with a warning.";

      logLine(
        "warning",
        "[WARNING] " + message
      );

      setIntentResult(
        "warning",
        "Controller Warning",
        message,
        result
      );
    }

    await refreshOperationalData();

  } catch(error) {
    logLine(
      "error",
      "[ERROR] " + error.message
    );

    setIntentResult(
      "error",
      "Intent Processing Failed",
      error.message,
      {
        query:text
      }
    );

  } finally {
    showTyping(false);
  }
}

/* =========================================================
   LOAD LIVE OPERATIONAL DATA
   ========================================================= */

async function loadFiberLinks() {
  if (!topologyReady) return;

  try {
    const data = await fetchJSON(
      API + "/api/links",
      {},
      7000
    );

    cachedLinks = data.links || [];

    const selector = document.getElementById("faultLinkSelect");
    const previous = selector.value;

    if (!cachedLinks.length) {
      selector.innerHTML =
        '<option value="">No fiber spans available</option>';
      return;
    }

    selector.innerHTML = cachedLinks.map(link => `
      <option value="${escapeHtml(link.src)}|${escapeHtml(link.dst)}">
        ${escapeHtml(String(link.src).toUpperCase())}
        ↔
        ${escapeHtml(String(link.dst).toUpperCase())}
        • ${escapeHtml(link.distance_km)} km
        • ${escapeHtml(link.status)}
      </option>
    `).join("");

    if (
      previous &&
      Array.from(selector.options).some(
        option => option.value === previous
      )
    ) {
      selector.value = previous;
    }

  } catch(error) {
    console.error("Fiber-link loading error:",error);
  }
}

async function loadLightpaths() {
  if (!topologyReady) return;

  try {
    const data = await fetchJSON(
      API + "/api/lightpaths",
      {},
      7000
    );

    cachedLightpaths = data.paths || [];

    renderSpectrum(
      data.spectrum_audit || {}
    );

    renderLightpathTable();
    updateLightpathSelectors();

  } catch(error) {
    console.error("Lightpath loading error:",error);
  }
}

async function loadAlarms() {
  if (!topologyReady) return;

  try {
    const data = await fetchJSON(
      API + "/api/alarms",
      {},
      7000
    );

    cachedAlarms = data.alarms || [];

    const summary = data.summary || {};

    document.getElementById("activeAlarmCount").innerText =
      summary.active || 0;

    document.getElementById("criticalAlarmCount").innerText =
      summary.critical || 0;

    document.getElementById("majorAlarmCount").innerText =
      summary.major || 0;

    document.getElementById("warningAlarmCount").innerText =
      summary.warning || 0;

    renderAlarmBox();

  } catch(error) {
    console.error("Alarm loading error:",error);
  }
}

async function loadResilienceSummary() {
  if (!topologyReady) return;

  try {
    cachedResilience = await fetchJSON(
      API + "/api/resilience/summary",
      {},
      7000
    );

    document.getElementById("healthyLinks").innerText =
      cachedResilience.healthy_fiber_links || 0;

    document.getElementById("failedLinks").innerText =
      cachedResilience.failed_fiber_links || 0;

    document.getElementById("serviceCount").innerText =
      cachedResilience.active_services || 0;

    if (cachedResilience.alarm_summary) {
      document.getElementById("activeAlarmCount").innerText =
        cachedResilience.alarm_summary.active || 0;
    }

  } catch(error) {
    console.error("Resilience-summary loading error:",error);
  }
}

async function refreshOperationalData() {
  if (!topologyReady) return;

  await Promise.allSettled([
    loadFiberLinks(),
    loadLightpaths(),
    loadAlarms(),
    loadResilienceSummary()
  ]);

  renderFullTopology();

  if (currentDetailsType) {
    renderOperationalDetails(currentDetailsType);
  }
}

/* =========================================================
   SPECTRUM + SERVICES TABLE
   ========================================================= */

function renderSpectrum(audit) {
  const channelMap = {};

  for (let channel=1; channel<=40; channel++) {
    channelMap[channel] = [];
  }

  cachedLightpaths.forEach(lp => {
    const channel = parseInt(lp.channel);

    if (channel >= 1 && channel <= 40) {
      channelMap[channel].push(lp);
    }
  });

  let occupied = 0;
  let html = "";

  for (let channel=1; channel<=40; channel++) {
    const services = channelMap[channel];
    const isOccupied = services.length > 0;

    if (isOccupied) {
      occupied += 1;
    }

    const frequency =
      isOccupied
        ? services[0].freq_thz
        : `${(192.1 + channel * 0.1).toFixed(2)} THz`;

    const wavelength =
      isOccupied
        ? services[0].wavelength_nm
        : `${(
            299792.458 /
            (192.1 + channel * 0.1)
          ).toFixed(2)} nm`;

    const ids =
      isOccupied
        ? services.map(lp => lp.id).join(", ")
        : "None";

    html += `
      <div
        class="spectrum-slot ${isOccupied ? "occupied" : "free"}"
        title="${escapeHtml(
          `Channel ${channel} | ` +
          `${frequency} | ${wavelength} | ` +
          `Services: ${ids}`
        )}">

        CH${channel}

        ${
          services.length > 1
            ? `<span class="reuse-badge">${services.length}</span>`
            : ""
        }
      </div>
    `;
  }

  document.getElementById("spectrumGrid").innerHTML = html;
  document.getElementById("countFree").innerText = 40 - occupied;
  document.getElementById("countOccupied").innerText = occupied;

  const auditElement = document.getElementById("spectrumAudit");

  auditElement.innerText = audit.result || "UNKNOWN";

  auditElement.style.color =
    audit.result === "PASS"
      ? "#4ade80"
      : "#f87171";
}

function renderLightpathTable() {
  const table = document.getElementById("lightpathTable");

  if (!cachedLightpaths.length) {
    table.innerHTML = `
      <tr>
        <td colspan="13" style="text-align:center;color:#64748b;">
          No active optical services
        </td>
      </tr>
    `;
    return;
  }

  table.innerHTML = cachedLightpaths.map(lp => {
    const sla = String(
      lp.sla || "SILVER"
    ).toUpperCase();

    const statusClass =
      "status-" +
      String(lp.status || "UNKNOWN").replace(/\s+/g,"_");

    const activePath = formatPath(lp.path);

    const protectionPath =
      lp.protection_path
        ? formatPath(lp.protection_path)
        : "Not reserved";

    return `
      <tr>
        <td><b>${escapeHtml(lp.id)}</b></td>
        <td><b>${escapeHtml(lp.src)}</b></td>
        <td><b>${escapeHtml(lp.dst)}</b></td>

        <td>
          <span class="sla-badge sla-${sla}">
            ${escapeHtml(sla)}
          </span>
        </td>

        <td class="path-cell">
          <b>${escapeHtml(lp.active_path_role || "WORKING")}</b>
          <br>
          ${escapeHtml(activePath)}
        </td>

        <td class="path-cell">
          ${escapeHtml(protectionPath)}
          <br>
          <span style="color:#94a3b8;">
            ${escapeHtml(lp.protection_status || "NOT APPLICABLE")}
          </span>
        </td>

        <td>
          ${escapeHtml(lp.dist)} km
          ${
            sla === "GOLD"
              ? `<br><span style="color:#94a3b8;">` +
                `Protection: ${escapeHtml(lp.protection_dist)} km` +
                `</span>`
              : ""
          }
        </td>

        <td>
          <b>${escapeHtml(lp.osnr)} dB</b>

          ${
            Number(lp.impairment_db || 0) > 0
              ? `<br><span style="color:#fbbf24;">` +
                `Penalty: ${escapeHtml(lp.impairment_db)} dB` +
                `</span>`
              : ""
          }
        </td>

        <td class="telemetry-cell">
          ${escapeHtml(lp.ber)}
        </td>

        <td class="telemetry-cell">
          Launch: ${escapeHtml(lp.launch_power_dbm)} dBm
          <br>
          Rx: ${escapeHtml(lp.power_dbm)} dBm
          <br>
          Loss: ${escapeHtml(lp.span_loss_db)} dB
          <br>
          Latency: ${escapeHtml(lp.latency_ms)} ms
        </td>

        <td class="wdm-cell">
          Ch${escapeHtml(lp.channel)}
          <br>
          ${escapeHtml(lp.freq_thz)}
          <br>
          ${escapeHtml(lp.wavelength_nm)}
        </td>

        <td class="${statusClass}">
          ${escapeHtml(
            String(lp.status || "UNKNOWN").replace(/_/g," ")
          )}
        </td>

        <td>
          <button
            class="btn btn-danger btn-small"
            onclick="removeLightpath('${escapeJs(lp.id)}')">
            Delete
          </button>
        </td>
      </tr>
    `;
  }).join("");
}

function updateLightpathSelectors() {
  const selector = document.getElementById("degradeLpSelect");
  const previous = selector.value;

  if (!cachedLightpaths.length) {
    selector.innerHTML =
      '<option value="">No lightpaths available</option>';
  } else {
    selector.innerHTML = cachedLightpaths.map(lp => `
      <option value="${escapeHtml(lp.id)}">
        ${escapeHtml(lp.id)}
        • ${escapeHtml(lp.sla)}
        • ${escapeHtml(lp.src)}
        → ${escapeHtml(lp.dst)}
      </option>
    `).join("");

    if (
      previous &&
      cachedLightpaths.some(lp => lp.id === previous)
    ) {
      selector.value = previous;
    }
  }
}

async function removeLightpath(id) {
  if (!confirm(
    `Are you sure you want to delete lightpath ${id}?`
  )) {
    return;
  }

  try {
    const result = await fetchJSON(
      API + "/api/remove",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          id:id
        })
      },
      15000
    );

    logLine(
      "removed",
      "[REMOVED] " + result.message
    );

    setIntentResult(
      "success",
      "Lightpath Removed",
      result.message,
      result
    );

    await refreshOperationalData();

  } catch(error) {
    setIntentResult(
      "error",
      "Lightpath Removal Failed",
      error.message,
      {lightpath_id:id}
    );
  }
}

/* =========================================================
   FIBER FAULT + REPAIR
   ========================================================= */

function selectedFiberLink() {
  const value = document.getElementById("faultLinkSelect").value;

  if (!value || !value.includes("|")) {
    return null;
  }

  const parts = value.split("|");

  return {
    r1:parts[0],
    r2:parts[1]
  };
}

async function severFiberLink() {
  const link = selectedFiberLink();
  const status = document.getElementById("faultStatus");

  if (!link) {
    status.innerText = "No valid fiber span is selected.";
    return;
  }

  if (!confirm(
    `Sever fiber span ${link.r1.toUpperCase()} ↔ ` +
    `${link.r2.toUpperCase()} and trigger service recovery?`
  )) {
    return;
  }

  status.style.color = "#fbbf24";
  status.innerText = "Injecting a controlled fiber failure...";

  try {
    const result = await fetchJSON(
      API + "/api/link/cut",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          r1:link.r1,
          r2:link.r2
        })
      },
      30000
    );

    status.style.color = "#f87171";

    status.innerText =
      `${result.message}\n` +
      `Transient Down: ${result.transient_down_count} | ` +
      `Restored: ${result.restored_count} | ` +
      `Failed: ${result.failed_count}`;

    logLine(
      "warning",
      "[FIBER CUT] " + result.message
    );

    setIntentResult(
      "warning",
      "Fiber Failure Injected",
      result.message,
      result
    );

    await refreshOperationalData();
    await openOperationalDetails("failed");

  } catch(error) {
    status.style.color = "#f87171";
    status.innerText =
      "Fiber fault failed: " + error.message;

    setIntentResult(
      "error",
      "Fiber Failure Injection Failed",
      error.message,
      link
    );
  }
}

async function repairFiberLink() {
  const link = selectedFiberLink();
  const status = document.getElementById("faultStatus");

  if (!link) {
    status.innerText = "No valid fiber span is selected.";
    return;
  }

  const revertive =
    document.getElementById("repairMode").value === "true";

  status.style.color = "#fbbf24";
  status.innerText = "Repairing the selected fiber span...";

  try {
    const result = await fetchJSON(
      API + "/api/link/repair",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          r1:link.r1,
          r2:link.r2,
          revertive:revertive
        })
      },
      30000
    );

    status.style.color = "#4ade80";
    status.innerText = result.message;

    logLine(
      "prov",
      "[FIBER REPAIR] " + result.message
    );

    setIntentResult(
      "success",
      "Fiber Span Repaired",
      result.message,
      result
    );

    await refreshOperationalData();

  } catch(error) {
    status.style.color = "#f87171";
    status.innerText =
      "Fiber repair failed: " + error.message;

    setIntentResult(
      "error",
      "Fiber Repair Failed",
      error.message,
      link
    );
  }
}

/* =========================================================
   ALARMS
   ========================================================= */

function renderAlarmBox() {
  const box = document.getElementById("alarmBox");

  if (!cachedAlarms.length) {
    box.innerHTML = `
      <div class="empty-state">
        ✅ No active alarms. Network health is normal.
      </div>
    `;
    return;
  }

  box.innerHTML = cachedAlarms.map(alarm => `
    <div class="alarm-item alarm-${escapeHtml(alarm.severity)}">

      <div class="alarm-header">
        <b>
          [${escapeHtml(alarm.severity)}]
          ${escapeHtml(alarm.title)}
        </b>

        ${
          alarm.acknowledged
            ? `<span style="color:#94a3b8;">ACK</span>`
            : `<button
                 class="btn btn-neutral btn-small"
                 onclick="acknowledgeAlarm('${escapeJs(alarm.id)}')">
                 Acknowledge
               </button>`
        }
      </div>

      <div>
        ${escapeHtml(
          alarm.message ||
          alarm.description ||
          ""
        )}
      </div>

      <div class="alarm-meta">
        ID: ${escapeHtml(alarm.id)}
        • LP: ${escapeHtml(alarm.lightpath_id || "SYSTEM")}
        • Link: ${escapeHtml(alarm.source_link || "N/A")}
        • ${escapeHtml(alarm.raised_at || "")}
      </div>
    </div>
  `).join("");
}

async function acknowledgeAlarm(id) {
  try {
    await fetchJSON(
      API + "/api/alarms/acknowledge",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          id:id
        })
      },
      10000
    );

    await loadAlarms();

  } catch(error) {
    alert(
      "Alarm acknowledgement failed: " +
      error.message
    );
  }
}

/* =========================================================
   OSNR DEGRADATION
   ========================================================= */

async function degradeSelectedLightpath() {
  const lpId = document.getElementById("degradeLpSelect").value;

  const penalty = parseFloat(
    document.getElementById("osnrPenalty").value
  );

  const status = document.getElementById("degradeStatus");

  if (!lpId) {
    status.innerText = "No lightpath is selected.";
    return;
  }

  try {
    const result = await fetchJSON(
      API + "/api/lightpath/degrade",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          id:lpId,
          penalty_db:penalty
        })
      },
      20000
    );

    status.style.color = "#fbbf24";

    status.innerText =
      `${result.message}\n` +
      `OSNR: ${result.lightpath.osnr} dB | ` +
      `BER: ${result.lightpath.ber} | ` +
      `Status: ${result.lightpath.status}`;

    setIntentResult(
      "warning",
      "OSNR Degradation Applied",
      result.message,
      result.lightpath
    );

    await refreshOperationalData();

  } catch(error) {
    status.style.color = "#f87171";
    status.innerText =
      "Degradation failed: " + error.message;
  }
}

async function clearSelectedDegradation() {
  const lpId = document.getElementById("degradeLpSelect").value;
  const status = document.getElementById("degradeStatus");

  if (!lpId) {
    status.innerText = "No lightpath is selected.";
    return;
  }

  try {
    const result = await fetchJSON(
      API + "/api/lightpath/clear_degradation",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          id:lpId
        })
      },
      20000
    );

    status.style.color = "#4ade80";

    status.innerText =
      `${result.message}\n` +
      `Recovered OSNR: ${result.lightpath.osnr} dB | ` +
      `Status: ${result.lightpath.status}`;

    setIntentResult(
      "success",
      "Optical Impairment Cleared",
      result.message,
      result.lightpath
    );

    await refreshOperationalData();

  } catch(error) {
    status.style.color = "#f87171";
    status.innerText =
      "Optical recovery failed: " + error.message;
  }
}

/* =========================================================
   DISCOVERY + PING
   ========================================================= */

async function loadInformation(endpoint) {
  const box = document.getElementById("informationBox");
  box.innerText = "Loading controller information...";

  try {
    const result = await fetchJSON(
      API + endpoint,
      {},
      10000
    );

    box.innerText = JSON.stringify(
      result,
      null,
      2
    );

  } catch(error) {
    box.innerText = "Error: " + error.message;
  }
}

async function runPing() {
  const box = document.getElementById("pingBox");

  const usable = cachedLightpaths.filter(lp =>
    !["FAILED","DOWN"].includes(
      String(lp.status).toUpperCase()
    )
  );

  if (!usable.length) {
    box.innerText =
      "No operational lightpath is available for testing.";
    return;
  }

  const selected = usable[usable.length - 1];

  box.innerText =
    `Testing ${selected.id}: ` +
    `${selected.src} → ${selected.dst}...`;

  try {
    const result = await fetchJSON(
      API + "/api/ping",
      {
        method:"POST",
        headers:{
          "Content-Type":"application/json"
        },
        body:JSON.stringify({
          src:selected.src,
          dst:selected.dst
        })
      },
      15000
    );

    box.innerText =
      `Testing ${selected.id}: ` +
      `${selected.src} → ${selected.dst}\n` +
      (result.ping_result || result.status);

  } catch(error) {
    box.innerText =
      "Ping verification failed: " +
      error.message;
  }
}

/* =========================================================
   COMPLETE PHYSICAL INVENTORY
   ========================================================= */

function buildPhysicalInventory() {
  const counts = cachedSystem.counts || {};

  const numRoadms = parseInt(counts.roadms || 0);
  const totalTps = parseInt(counts.transponders || 0);
  const totalHosts = parseInt(counts.hosts || 0);

  const tpsPerRoadm =
    numRoadms > 0
      ? Math.round(totalTps / numRoadms)
      : 0;

  const hostsPerTp =
    totalTps > 0
      ? Math.round(totalHosts / totalTps)
      : 0;

  const inventory = {
    roadms:[],
    tps:[],
    hosts:[],
    roadmToTps:{},
    tpToHosts:{},
    tpToRoadm:{},
    hostToTp:{}
  };

  for (let roadmIndex=1; roadmIndex<=numRoadms; roadmIndex++) {
    const roadm = `r${roadmIndex}`;

    inventory.roadms.push(roadm);
    inventory.roadmToTps[roadm] = [];

    for (let localTp=1; localTp<=tpsPerRoadm; localTp++) {
      const tpIndex =
        ((roadmIndex - 1) * tpsPerRoadm) + localTp;

      const tp = `tp${tpIndex}`;

      inventory.tps.push(tp);
      inventory.roadmToTps[roadm].push(tp);
      inventory.tpToRoadm[tp] = roadm;
      inventory.tpToHosts[tp] = [];

      for (let localHost=1; localHost<=hostsPerTp; localHost++) {
        const hostIndex =
          ((tpIndex - 1) * hostsPerTp) + localHost;

        const host = `h${hostIndex}`;

        inventory.hosts.push(host);
        inventory.tpToHosts[tp].push(host);
        inventory.hostToTp[host] = tp;
      }
    }
  }

  return inventory;
}

function serviceColor(lp) {
  const status = String(lp.status || "").toUpperCase();

  if (status === "FAILED" || status === "DOWN") {
    return "#ef4444";
  }

  const sla = String(lp.sla || "SILVER").toUpperCase();

  if (sla === "GOLD") return "#facc15";
  if (sla === "BRONZE") return "#fb923c";

  return "#38bdf8";
}

function makeSvgPath(points) {
  const valid = points.filter(Boolean);

  if (valid.length < 2) {
    return "";
  }

  return valid.map(
    (point,index) =>
      `${index === 0 ? "M" : "L"} ${point.x} ${point.y}`
  ).join(" ");
}

function updateVisualServiceSelector() {
  const selector = document.getElementById("visualServiceSelect");
  const previous = selector.value;

  let html = `
    <option value="__ALL__">
      Display All Active Services
    </option>

    <option value="">
      Physical Infrastructure Only
    </option>
  `;

  html += cachedLightpaths.map(lp => `
    <option value="${escapeHtml(lp.id)}">
      ${escapeHtml(lp.id)}
      • ${escapeHtml(lp.sla)}
      • ${escapeHtml(lp.src)}
      → ${escapeHtml(lp.dst)}
    </option>
  `).join("");

  selector.innerHTML = html;

  if (
    Array.from(selector.options).some(
      option => option.value === previous
    )
  ) {
    selector.value = previous;
  } else {
    selector.value = "__ALL__";
  }
}

function renderFullTopology() {
  if (!topologyReady) return;

  updateVisualServiceSelector();

  const inventory = buildPhysicalInventory();
  const svg = document.getElementById("fullTopologySvg");

  if (!inventory.roadms.length) {
    svg.innerHTML = `
      <text
        x="700"
        y="700"
        text-anchor="middle"
        fill="#94a3b8"
        font-size="18">
        No physical topology is available
      </text>
    `;
    return;
  }

  const numRoadms = inventory.roadms.length;
  const totalHosts = inventory.hosts.length;

  visualCanvasSize = Math.max(
    1400,
    Math.min(
      4000,
      1150 +
      (numRoadms * 55) +
      (Math.min(totalHosts,500) * 2)
    )
  );

  const center = visualCanvasSize / 2;
  const ringRadius = visualCanvasSize * 0.22;
  const tpRadius = ringRadius + 135;
  const hostRadius = tpRadius + 125;

  visualPositions = {
    roadms:{},
    tps:{},
    hosts:{}
  };

  const roadmSector = (2 * Math.PI) / numRoadms;

  inventory.roadms.forEach((roadm,roadmIndex) => {
    const baseAngle =
      (-Math.PI / 2) +
      (roadmSector * roadmIndex);

    visualPositions.roadms[roadm] = {
      x:center + ringRadius * Math.cos(baseAngle),
      y:center + ringRadius * Math.sin(baseAngle),
      angle:baseAngle
    };

    const tps = inventory.roadmToTps[roadm] || [];
    const tpSpread = Math.min(roadmSector * 0.67,0.9);

    tps.forEach((tp,tpIndex) => {
      const normalizedTpOffset =
        tps.length <= 1
          ? 0
          : (
              tpIndex -
              ((tps.length - 1) / 2)
            ) / Math.max(1,tps.length - 1);

      const tpAngle =
        baseAngle +
        (normalizedTpOffset * tpSpread);

      visualPositions.tps[tp] = {
        x:center + tpRadius * Math.cos(tpAngle),
        y:center + tpRadius * Math.sin(tpAngle),
        angle:tpAngle
      };

      const hosts = inventory.tpToHosts[tp] || [];

      const hostSpread =
        Math.min(
          tpSpread / Math.max(1,tps.length),
          0.30
        );

      hosts.forEach((host,hostIndex) => {
        const normalizedHostOffset =
          hosts.length <= 1
            ? 0
            : (
                hostIndex -
                ((hosts.length - 1) / 2)
              ) / Math.max(1,hosts.length - 1);

        const hostAngle =
          tpAngle +
          (normalizedHostOffset * hostSpread);

        const stagger =
          (hostIndex % 2) * 22;

        visualPositions.hosts[host] = {
          x:center +
            (hostRadius + stagger) *
            Math.cos(hostAngle),

          y:center +
            (hostRadius + stagger) *
            Math.sin(hostAngle),

          angle:hostAngle
        };
      });
    });
  });

  let physicalLinks = "";
  let fibers = "";
  let fiberLabels = "";
  let servicePaths = "";
  let nodes = "";

  /* ROADM to TP links */
  inventory.tps.forEach(tp => {
    const roadm = inventory.tpToRoadm[tp];
    const first = visualPositions.roadms[roadm];
    const second = visualPositions.tps[tp];

    if (!first || !second) return;

    physicalLinks += `
      <line
        class="physical-link"
        x1="${first.x}"
        y1="${first.y}"
        x2="${second.x}"
        y2="${second.y}">
      </line>
    `;
  });

  /* TP to Host links */
  inventory.hosts.forEach(host => {
    const tp = inventory.hostToTp[host];
    const first = visualPositions.tps[tp];
    const second = visualPositions.hosts[host];

    if (!first || !second) return;

    physicalLinks += `
      <line
        class="physical-link"
        x1="${first.x}"
        y1="${first.y}"
        x2="${second.x}"
        y2="${second.y}">
      </line>
    `;
  });

  /* Ring fibers */
  cachedLinks.forEach((link,index) => {
    const first =
      visualPositions.roadms[normalizeNode(link.src)];

    const second =
      visualPositions.roadms[normalizeNode(link.dst)];

    if (!first || !second) return;

    const failed =
      String(link.status).toUpperCase() === "FAILED";

    const midX = (first.x + second.x) / 2;
    const midY = (first.y + second.y) / 2;

    const directionX = midX - center;
    const directionY = midY - center;

    const magnitude =
      Math.sqrt(
        directionX * directionX +
        directionY * directionY
      ) || 1;

    const labelX =
      midX + (directionX / magnitude) * 28;

    const labelY =
      midY + (directionY / magnitude) * 28;

    fibers += `
      <line
        class="fiber-hit"
        x1="${first.x}"
        y1="${first.y}"
        x2="${second.x}"
        y2="${second.y}"
        onclick="inspectFiber(${index})">
      </line>

      <line
        class="fiber-link ${failed ? "failed" : ""}"
        x1="${first.x}"
        y1="${first.y}"
        x2="${second.x}"
        y2="${second.y}">
      </line>
    `;

    fiberLabels += `
      <text
        class="fiber-label"
        x="${labelX}"
        y="${labelY}"
        onclick="inspectFiber(${index})">
        ${escapeHtml(link.distance_km)} km
      </text>
    `;
  });

  const selectedService =
    document.getElementById("visualServiceSelect").value;

  const visibleServices =
    selectedService === "__ALL__"
      ? cachedLightpaths
      : selectedService
        ? cachedLightpaths.filter(
            lp => lp.id === selectedService
          )
        : [];

  const endpointHosts = new Set();

  visibleServices.forEach(lp => {
    endpointHosts.add(normalizeNode(lp.src));
    endpointHosts.add(normalizeNode(lp.dst));

    const srcHost = normalizeNode(lp.src);
    const dstHost = normalizeNode(lp.dst);

    const srcTp = normalizeNode(
      lp.src_tp ||
      inventory.hostToTp[srcHost]
    );

    const dstTp = normalizeNode(
      lp.dst_tp ||
      inventory.hostToTp[dstHost]
    );

    const activeRoadms =
      Array.isArray(lp.roadm_path)
        ? lp.roadm_path.map(normalizeNode)
        : [];

    const activePoints = [
      visualPositions.hosts[srcHost],
      visualPositions.tps[srcTp],
      ...activeRoadms.map(
        roadm => visualPositions.roadms[roadm]
      ),
      visualPositions.tps[dstTp],
      visualPositions.hosts[dstHost]
    ].filter(Boolean);

    const activePath = makeSvgPath(activePoints);
    const color = serviceColor(lp);

    if (activePath) {
      servicePaths += `
        <path
          d="${activePath}"
          class="service-path"
          stroke="${color}"
          onclick="inspectService('${escapeJs(lp.id)}')">
        </path>
      `;

      if (
        !["FAILED","DOWN"].includes(
          String(lp.status).toUpperCase()
        )
      ) {
        servicePaths += `
          <circle
            r="7"
            fill="${color}"
            stroke="#ffffff"
            stroke-width="2"
            style="filter:drop-shadow(0 0 6px ${color});pointer-events:none;">

            <animateMotion
              dur="${4 + (activePoints.length * 0.35)}s"
              repeatCount="indefinite"
              path="${activePath}">
            </animateMotion>
          </circle>
        `;
      }
    }

    /* Gold protection path */
    const protectionRoadms =
      Array.isArray(lp.protection_roadm_path)
        ? lp.protection_roadm_path.map(normalizeNode)
        : [];

    if (
      String(lp.sla).toUpperCase() === "GOLD" &&
      protectionRoadms.length > 1
    ) {
      const protectionPoints = [
        visualPositions.hosts[srcHost],
        visualPositions.tps[srcTp],
        ...protectionRoadms.map(
          roadm => visualPositions.roadms[roadm]
        ),
        visualPositions.tps[dstTp],
        visualPositions.hosts[dstHost]
      ].filter(Boolean);

      const protectionPath =
        makeSvgPath(protectionPoints);

      if (protectionPath) {
        servicePaths += `
          <path
            d="${protectionPath}"
            class="protection-path"
            onclick="inspectService('${escapeJs(lp.id)}')">
          </path>
        `;
      }
    }
  });

  /* ROADMs */
  inventory.roadms.forEach(roadm => {
    const position = visualPositions.roadms[roadm];

    nodes += `
      <g
        class="roadm-node"
        onclick="inspectNode('roadm','${escapeJs(roadm)}')">

        <circle
          class="roadm-circle"
          cx="${position.x}"
          cy="${position.y}"
          r="40">
        </circle>

        <text
          class="roadm-label"
          x="${position.x}"
          y="${position.y}">
          ${escapeHtml(roadm.toUpperCase())}
        </text>
      </g>
    `;
  });

  /* Transponders */
  inventory.tps.forEach(tp => {
    const position = visualPositions.tps[tp];

    nodes += `
      <g
        class="tp-node"
        onclick="inspectNode('tp','${escapeJs(tp)}')">

        <circle
          class="tp-circle"
          cx="${position.x}"
          cy="${position.y}"
          r="24">
        </circle>

        <text
          class="tp-label"
          x="${position.x}"
          y="${position.y}">
          ${escapeHtml(tp.toUpperCase())}
        </text>
      </g>
    `;
  });

  /* Hosts */
  const showHostLabels =
    inventory.hosts.length <= 300;

  inventory.hosts.forEach(host => {
    const position = visualPositions.hosts[host];
    const endpoint = endpointHosts.has(host);

    nodes += `
      <g
        class="host-node"
        onclick="inspectNode('host','${escapeJs(host)}')">

        <circle
          class="host-circle ${endpoint ? "endpoint" : ""}"
          cx="${position.x}"
          cy="${position.y}"
          r="${endpoint ? 15 : 12}">
        </circle>

        ${
          showHostLabels
            ? `<text
                 class="host-label"
                 x="${position.x}"
                 y="${position.y}">
                 ${escapeHtml(host.toUpperCase())}
               </text>`
            : `<title>${escapeHtml(host.toUpperCase())}</title>`
        }
      </g>
    `;
  });

  svg.innerHTML =
    physicalLinks +
    fibers +
    servicePaths +
    fiberLabels +
    nodes;

  resetVisualZoom(false);
}

function changeVisualZoom(multiplier) {
  visualZoom = clamp(
    visualZoom * multiplier,
    0.65,
    4
  );

  applyVisualZoom();
}

function resetVisualZoom(apply=true) {
  visualZoom = 1;

  if (apply) {
    applyVisualZoom();
  } else {
    applyVisualZoom();
  }
}

function applyVisualZoom() {
  const svg = document.getElementById("fullTopologySvg");

  const visibleSize =
    visualCanvasSize / visualZoom;

  const offset =
    (visualCanvasSize - visibleSize) / 2;

  svg.setAttribute(
    "viewBox",
    `${offset} ${offset} ${visibleSize} ${visibleSize}`
  );
}

/* =========================================================
   VISUAL INSPECTOR
   ========================================================= */

function servicesUsingRoadm(roadm) {
  roadm = normalizeNode(roadm);

  return cachedLightpaths.filter(lp =>
    [
      lp.roadm_path,
      lp.working_roadm_path,
      lp.protection_roadm_path
    ].some(path =>
      Array.isArray(path) &&
      path.map(normalizeNode).includes(roadm)
    )
  );
}

function servicesUsingHost(host) {
  host = normalizeNode(host);

  return cachedLightpaths.filter(lp =>
    normalizeNode(lp.src) === host ||
    normalizeNode(lp.dst) === host
  );
}

function servicesUsingTp(tp) {
  tp = normalizeNode(tp);

  return cachedLightpaths.filter(lp =>
    normalizeNode(lp.src_tp) === tp ||
    normalizeNode(lp.dst_tp) === tp
  );
}

function inspectNode(type,name) {
  const inventory = buildPhysicalInventory();
  const inspector = document.getElementById("visualInspector");

  if (type === "roadm") {
    const tps = inventory.roadmToTps[name] || [];

    const links = cachedLinks.filter(link =>
      normalizeNode(link.src) === name ||
      normalizeNode(link.dst) === name
    );

    const services = servicesUsingRoadm(name);

    inspector.innerHTML = `
      <h3>ROADM Inspector</h3>

      <div class="detail-row">
        <span class="detail-label">ROADM</span>
        <br>
        <span class="detail-value">
          ${escapeHtml(name.toUpperCase())}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Connected Transponders</span>
        <br>
        <span class="detail-value">
          ${escapeHtml(tps.join(", ").toUpperCase())}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Adjacent Fiber Spans</span>
        <br>
        <span class="detail-value">
          ${links.length}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Passing / Reserved Services</span>

        ${
          services.length
            ? services.map(lp => `
                <div class="service-mini">
                  <b>${escapeHtml(lp.id)}</b>
                  • ${escapeHtml(lp.sla)}
                  • Ch${escapeHtml(lp.channel)}
                  <br>
                  ${escapeHtml(lp.src)}
                  → ${escapeHtml(lp.dst)}
                  • ${escapeHtml(
                    String(lp.status).replace(/_/g," ")
                  )}
                </div>
              `).join("")
            : `<div class="service-mini">No service uses this ROADM.</div>`
        }
      </div>
    `;
    return;
  }

  if (type === "tp") {
    const roadm = inventory.tpToRoadm[name];
    const hosts = inventory.tpToHosts[name] || [];
    const services = servicesUsingTp(name);

    inspector.innerHTML = `
      <h3>Transponder Inspector</h3>

      <div class="detail-row">
        <span class="detail-label">Transponder</span>
        <br>
        <span class="detail-value">
          ${escapeHtml(name.toUpperCase())}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Connected ROADM</span>
        <br>
        <span class="detail-value">
          ${escapeHtml(String(roadm || "").toUpperCase())}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Connected Hosts</span>
        <br>
        <span class="detail-value">
          ${escapeHtml(hosts.join(", ").toUpperCase())}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Endpoint Services</span>

        ${
          services.length
            ? services.map(lp => `
                <div class="service-mini">
                  <b>${escapeHtml(lp.id)}</b>
                  • ${escapeHtml(lp.src)}
                  → ${escapeHtml(lp.dst)}
                  • ${escapeHtml(lp.status)}
                </div>
              `).join("")
            : `<div class="service-mini">No active endpoint service.</div>`
        }
      </div>
    `;
    return;
  }

  if (type === "host") {
    const tp = inventory.hostToTp[name];
    const roadm = inventory.tpToRoadm[tp];
    const services = servicesUsingHost(name);

    inspector.innerHTML = `
      <h3>Host Inspector</h3>

      <div class="detail-row">
        <span class="detail-label">Host</span>
        <br>
        <span class="detail-value">
          ${escapeHtml(name.toUpperCase())}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Connected Transponder</span>
        <br>
        <span class="detail-value">
          ${escapeHtml(String(tp || "").toUpperCase())}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Connected ROADM</span>
        <br>
        <span class="detail-value">
          ${escapeHtml(String(roadm || "").toUpperCase())}
        </span>
      </div>

      <div class="detail-row">
        <span class="detail-label">Active Host Services</span>

        ${
          services.length
            ? services.map(lp => `
                <div class="service-mini">
                  <b>${escapeHtml(lp.id)}</b>
                  • ${escapeHtml(lp.sla)}
                  • Ch${escapeHtml(lp.channel)}
                  <br>
                  ${escapeHtml(lp.src)}
                  → ${escapeHtml(lp.dst)}
                  • ${escapeHtml(lp.status)}
                </div>
              `).join("")
            : `<div class="service-mini">No active service for this host.</div>`
        }
      </div>
    `;
  }
}

function inspectFiber(index) {
  const link = cachedLinks[index];

  if (!link) return;

  const related = cachedLightpaths.filter(lp =>
    [
      lp.roadm_path,
      lp.working_roadm_path,
      lp.protection_roadm_path
    ].some(path =>
      pathUsesLink(path,link)
    )
  );

  const channels = [
    ...new Set(
      related
        .map(lp => lp.channel)
        .filter(Boolean)
    )
  ];

  const inspector = document.getElementById("visualInspector");

  inspector.innerHTML = `
    <h3>Fiber Span Inspector</h3>

    <div class="detail-row">
      <span class="detail-label">Fiber Span</span>
      <br>

      <span class="detail-value">
        ${escapeHtml(String(link.src).toUpperCase())}
        ↔
        ${escapeHtml(String(link.dst).toUpperCase())}
      </span>
    </div>

    <div class="detail-row">
      <span class="detail-label">Operational Status</span>
      <br>

      <span
        class="detail-value"
        style="color:${
          String(link.status).toUpperCase() === "FAILED"
            ? "#f87171"
            : "#4ade80"
        };">
        ${escapeHtml(link.status)}
      </span>
    </div>

    <div class="detail-row">
      <span class="detail-label">Physical Distance</span>
      <br>

      <span class="detail-value">
        ${escapeHtml(link.distance_km)} km
      </span>
    </div>

    <div class="detail-row">
      <span class="detail-label">Active / Reserved Channels</span>
      <br>

      <span class="detail-value">
        ${
          channels.length
            ? "Ch " + escapeHtml(channels.join(", Ch "))
            : "None"
        }
      </span>
    </div>

    <div class="detail-row">
      <span class="detail-label">Associated Services</span>

      ${
        related.length
          ? related.map(lp => `
              <div class="service-mini">
                <b>${escapeHtml(lp.id)}</b>
                • ${escapeHtml(lp.sla)}
                • Ch${escapeHtml(lp.channel)}
                <br>
                ${escapeHtml(lp.src)}
                → ${escapeHtml(lp.dst)}
                • ${escapeHtml(
                  String(lp.status).replace(/_/g," ")
                )}
              </div>
            `).join("")
          : `<div class="service-mini">No service uses this fiber span.</div>`
      }
    </div>
  `;
}

function pathUsesLink(path,link) {
  if (!Array.isArray(path) || path.length < 2) {
    return false;
  }

  const required = linkKey(link.src,link.dst);

  for (let index=0; index<path.length-1; index++) {
    if (
      linkKey(path[index],path[index+1]) === required
    ) {
      return true;
    }
  }

  return false;
}

function inspectService(id) {
  const lp = cachedLightpaths.find(
    item => item.id === id
  );

  if (!lp) return;

  const inspector = document.getElementById("visualInspector");

  inspector.innerHTML = `
    <h3>Optical Lightpath Inspector</h3>

    <div class="detail-row">
      <span class="detail-label">Lightpath</span>
      <br>
      <span class="detail-value">
        ${escapeHtml(lp.id)}
      </span>
    </div>

    <div class="detail-row">
      <span class="detail-label">End-to-End Connection</span>
      <br>
      <span class="detail-value">
        ${escapeHtml(lp.src)}
        →
        ${escapeHtml(lp.dst)}
      </span>
    </div>

    <div class="detail-row">
      <span class="detail-label">SLA and Status</span>
      <br>
      <span class="detail-value">
        ${escapeHtml(lp.sla)}
        •
        ${escapeHtml(
          String(lp.status).replace(/_/g," ")
        )}
      </span>
    </div>

    <div class="detail-row">
      <span class="detail-label">Active Route</span>

      <div class="service-mini">
        ${escapeHtml(formatPath(lp.roadm_path))}
      </div>
    </div>

    <div class="detail-row">
      <span class="detail-label">Protection Route</span>

      <div class="service-mini">
        ${escapeHtml(
          lp.protection_roadm_path &&
          lp.protection_roadm_path.length
            ? formatPath(lp.protection_roadm_path)
            : "Not reserved"
        )}
      </div>
    </div>

    <div class="detail-row">
      <span class="detail-label">WDM Assignment</span>
      <br>
      <span class="detail-value">
        Channel ${escapeHtml(lp.channel)}
        • ${escapeHtml(lp.freq_thz)}
        • ${escapeHtml(lp.wavelength_nm)}
      </span>
    </div>

    <div class="detail-row">
      <span class="detail-label">Optical Telemetry</span>
      <br>
      <span class="detail-value">
        OSNR: ${escapeHtml(lp.osnr)} dB
        <br>
        BER: ${escapeHtml(lp.ber)}
        <br>
        Latency: ${escapeHtml(lp.latency_ms)} ms
      </span>
    </div>
  `;
}

/* =========================================================
   CLICKABLE COUNTER MODAL
   ========================================================= */

function statusBadge(status) {
  const normalized = String(
    status || "UNKNOWN"
  ).toUpperCase();

  let cssClass = "badge-neutral";

  if (
    ["UP","RESTORED","PROTECTION_ACTIVE","ACTIVE"]
    .includes(normalized)
  ) {
    cssClass = "badge-up";

  } else if (
    ["FAILED","DOWN","CRITICAL"]
    .includes(normalized)
  ) {
    cssClass = "badge-failed";

  } else if (
    ["WARNING","MAJOR","DEGRADED"]
    .includes(normalized)
  ) {
    cssClass = "badge-warning";
  }

  return `
    <span class="detail-badge ${cssClass}">
      ${escapeHtml(normalized.replace(/_/g," "))}
    </span>
  `;
}

async function openOperationalDetails(type) {
  currentDetailsType = type;

  document.getElementById("detailsOverlay").classList.add("open");

  document.getElementById("detailsTitle").innerText =
    "Operational Details";

  document.getElementById("detailsSummary").innerText =
    "Retrieving current controller information...";

  document.getElementById("detailsBody").innerHTML = `
    <div class="empty-state">
      Loading...
    </div>
  `;

  await Promise.allSettled([
    loadFiberLinks(),
    loadLightpaths(),
    loadAlarms(),
    loadResilienceSummary()
  ]);

  renderOperationalDetails(type);
}

function renderOperationalDetails(type) {
  const title = document.getElementById("detailsTitle");
  const summary = document.getElementById("detailsSummary");
  const body = document.getElementById("detailsBody");

  if (type === "healthy" || type === "failed") {
    const requiredStatus =
      type === "healthy" ? "UP" : "FAILED";

    const links = cachedLinks.filter(link =>
      String(link.status).toUpperCase() === requiredStatus
    );

    title.innerText =
      type === "healthy"
        ? "🟢 Healthy Fiber Links"
        : "🔴 Failed Fiber Links";

    summary.innerText =
      `${links.length} matching fiber span(s) found.`;

    if (!links.length) {
      body.innerHTML = `
        <div class="empty-state">
          ${
            type === "failed"
              ? "✅ No failed fiber spans are present."
              : "No healthy fiber spans are present."
          }
        </div>
      `;
      return;
    }

    body.innerHTML = links.map(link => {
      const related = cachedLightpaths.filter(lp =>
        [
          lp.roadm_path,
          lp.working_roadm_path,
          lp.protection_roadm_path
        ].some(path =>
          pathUsesLink(path,link)
        )
      );

      return `
        <div class="modal-record">

          <div class="modal-record-title">
            <span>
              ${escapeHtml(String(link.src).toUpperCase())}
              ↔
              ${escapeHtml(String(link.dst).toUpperCase())}
            </span>

            ${statusBadge(link.status)}
          </div>

          <div class="modal-record-body">
            Distance:
            <b>${escapeHtml(link.distance_km)} km</b>
            <br>

            Link ID:
            <b>
              ${escapeHtml(
                link.link_id ||
                `${link.src}<->${link.dst}`
              )}
            </b>
            <br>

            Associated Services:
            <b>${related.length}</b>

            ${
              related.length
                ? related.map(lp => `
                    <div class="modal-route">
                      ${escapeHtml(lp.id)}
                      • ${escapeHtml(lp.sla)}
                      • ${escapeHtml(lp.src)}
                      → ${escapeHtml(lp.dst)}
                      • Status:
                      ${escapeHtml(
                        String(lp.status).replace(/_/g," ")
                      )}
                    </div>
                  `).join("")
                : `
                  <div class="modal-route">
                    No service uses this span.
                  </div>
                `
            }
          </div>
        </div>
      `;
    }).join("");

    return;
  }

  if (type === "services") {
    title.innerText = "🔗 Provisioned Optical Services";

    summary.innerText =
      `${cachedLightpaths.length} service(s) are registered.`;

    if (!cachedLightpaths.length) {
      body.innerHTML = `
        <div class="empty-state">
          No optical services are provisioned.
        </div>
      `;
      return;
    }

    body.innerHTML = cachedLightpaths.map(lp => `
      <div class="modal-record">

        <div class="modal-record-title">
          <span>
            ${escapeHtml(lp.id)}
            • ${escapeHtml(lp.src)}
            → ${escapeHtml(lp.dst)}
          </span>

          ${statusBadge(lp.status)}
        </div>

        <div class="modal-record-body">
          SLA:
          <b>${escapeHtml(lp.sla)}</b>
          • Channel:
          <b>Ch${escapeHtml(lp.channel)}</b>
          • OSNR:
          <b>${escapeHtml(lp.osnr)} dB</b>

          <div class="modal-route">
            Active:
            ${escapeHtml(formatPath(lp.roadm_path))}
          </div>

          <div class="modal-route">
            Protection:
            ${escapeHtml(
              lp.protection_roadm_path &&
              lp.protection_roadm_path.length
                ? formatPath(lp.protection_roadm_path)
                : "Not reserved"
            )}
          </div>
        </div>
      </div>
    `).join("");

    return;
  }

  if (type === "alarms") {
    title.innerText = "🚨 Active Optical Alarms";

    summary.innerText =
      `${cachedAlarms.length} active alarm(s) found.`;

    if (!cachedAlarms.length) {
      body.innerHTML = `
        <div class="empty-state">
          ✅ No active alarms are present.
        </div>
      `;
      return;
    }

    body.innerHTML = cachedAlarms.map(alarm => `
      <div class="modal-record">

        <div class="modal-record-title">
          <span>
            ${escapeHtml(alarm.id)}
            • ${escapeHtml(alarm.title)}
          </span>

          ${statusBadge(alarm.severity)}
        </div>

        <div class="modal-record-body">
          ${escapeHtml(
            alarm.message ||
            alarm.description ||
            ""
          )}
          <br>

          Lightpath:
          <b>${escapeHtml(alarm.lightpath_id || "SYSTEM")}</b>
          <br>

          Fiber Link:
          <b>${escapeHtml(alarm.source_link || "Not link-specific")}</b>
          <br>

          Raised:
          ${escapeHtml(alarm.raised_at || "-")}
        </div>
      </div>
    `).join("");
  }
}

function closeOperationalDetails() {
  currentDetailsType = null;

  document
    .getElementById("detailsOverlay")
    .classList.remove("open");
}

function handleModalBackground(event) {
  if (event.target.id === "detailsOverlay") {
    closeOperationalDetails();
  }
}

/* =========================================================
   INITIALIZATION
   ========================================================= */

function initializeChat() {
  const log = document.getElementById("chatLog");
  log.innerHTML = "";

  if (chatHistory.length) {
    chatHistory.forEach(message =>
      logLine(
        message.c,
        message.t,
        false
      )
    );
  } else {
    logLine(
      "sys",
      "System is ready after topology initialization.",
      false
    );
  }
}

document.addEventListener(
  "keydown",
  event => {
    if (event.key === "Escape") {
      closeOperationalDetails();
    }
  }
);

async function initializeDashboard() {
  renderDistanceInputs();
  initializeChat();

  await checkSystemStatus();

  if (topologyReady) {
    await refreshOperationalData();
  }

  setInterval(
    checkSystemStatus,
    2000
  );

  setInterval(
    async () => {
      if (topologyReady) {
        await refreshOperationalData();
      }
    },
    4000
  );
}

initializeDashboard();
</script>

</body>
</html>
"""


@app.route("/")
def index():
    response = Response(
        DASHBOARD_HTML,
        mimetype="text/html"
    )

    response.headers["Cache-Control"] = (
        "no-cache, no-store, must-revalidate, max-age=0"
    )
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"

    return response


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5001,
        debug=False,
        threaded=True
    )