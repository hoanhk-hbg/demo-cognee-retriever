"""
graph_viewer.py — Cognee static graph renderer for Streamlit.
- Static layout (no animation/physics)
- All nodes and edges visible at once
- Click node or edge → right panel shows full content
- Long content truncated with Show more / Show less toggle
"""

import json
import re
import streamlit as st
import streamlit.components.v1 as components


# ─────────────────────────────────────────────
# Parser
# ─────────────────────────────────────────────

def parse_cognee_result(raw_text: str) -> dict:
    nodes, edges = [], []

    parts = raw_text.split("Connections:")
    node_block = parts[0]
    edge_block  = parts[1] if len(parts) > 1 else ""

    for chunk in re.split(r"(?m)^Node:", node_block)[1:]:
        lines = chunk.strip().splitlines()
        if not lines:
            continue
        name = lines[0].strip()
        m = re.search(r"__node_content_start__\n([\s\S]*?)__node_content_end__", chunk)
        content = m.group(1).strip() if m else ""
        is_chunk   = bool(re.search(r"\[.+\]", name))
        is_generic = (content == name or len(content) < 5)
        nodes.append({
            "id": name, "name": name, "content": content,
            "isChunk": is_chunk, "isGeneric": is_generic,
        })

    for line in edge_block.strip().splitlines():
        m = re.match(r"^(.+?)\s*--\[(.+?)\]-->\s*(.+)$", line.strip())
        if not m:
            continue
        src, rel, tgt = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        label = ""
        if rel != "None":
            label = re.split(r";", rel.replace("relationship_name:", ""))[0].strip()
        edges.append({"source": src, "target": tgt, "label": label})

    return {"nodes": nodes, "edges": edges}


def extract_raw_text(results: list) -> tuple[str, str]:
    raw_parts, debug_lines = [], []
    for i, item in enumerate(results):
        debug_lines.append(f"[{i}] type={type(item).__name__}")
        if isinstance(item, str):
            debug_lines.append(f"     len={len(item)}, preview={repr(item[:200])}")
            raw_parts.append(item)
        elif isinstance(item, dict):
            debug_lines.append(f"     keys={list(item.keys())}")
            found = False
            for key in ("content", "result", "text", "data", "value", "output", "summary"):
                if key in item and isinstance(item[key], str):
                    debug_lines.append(f"     → key='{key}'  preview={repr(item[key][:200])}")
                    raw_parts.append(item[key])
                    found = True
                    break
            if not found:
                dumped = json.dumps(item, ensure_ascii=False, indent=2)
                debug_lines.append("     → no known key, dumping JSON")
                raw_parts.append(dumped)
        else:
            debug_lines.append("     → str() fallback")
            raw_parts.append(str(item))
    return "\n".join(raw_parts), "\n".join(debug_lines)


# ─────────────────────────────────────────────
# HTML
# ─────────────────────────────────────────────

_HTML = r"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;font-family:system-ui,sans-serif;font-size:13px;background:#F8F7F4}

/* ── layout ── */
#shell{display:flex;height:100vh;overflow:hidden}
#left{flex:1;display:flex;flex-direction:column;overflow:hidden;min-width:0}
#panel{width:300px;flex-shrink:0;border-left:1px solid #E0DED6;background:#fff;
       display:flex;flex-direction:column;overflow:hidden;transition:width .2s}
#panel.hidden{width:0;border:none}

/* ── toolbar ── */
#toolbar{display:flex;align-items:center;gap:8px;padding:8px 12px;
         border-bottom:1px solid #E0DED6;background:#fff;flex-shrink:0;flex-wrap:wrap}
.stat{background:#F1EFE8;border-radius:6px;padding:3px 9px;font-size:12px;color:#5F5E5A}
.stat b{color:#2C2C2A;font-weight:600}
.leg{display:flex;align-items:center;gap:4px;font-size:11px;color:#888780}
.ld{width:8px;height:8px;border-radius:50%;flex-shrink:0}
#zoom-info{margin-left:auto;background:#F1EFE8;border-radius:6px;padding:3px 9px;font-size:12px;color:#5F5E5A}

/* ── svg canvas ── */
#canvas{flex:1;overflow:auto;position:relative}
svg{display:block;cursor:grab}
svg.dragging{cursor:grabbing}

/* ── right panel ── */
#panel-header{padding:12px 14px 8px;border-bottom:1px solid #E0DED6;flex-shrink:0;
              display:flex;align-items:flex-start;justify-content:space-between;gap:8px}
#panel-title{font-size:13px;font-weight:500;color:#2C2C2A;word-break:break-word;line-height:1.4}
#panel-close{background:none;border:none;cursor:pointer;font-size:16px;color:#888780;
             flex-shrink:0;padding:0 2px;line-height:1}
#panel-badge{display:inline-block;padding:2px 7px;border-radius:10px;font-size:10px;
             font-weight:500;margin-top:4px;letter-spacing:.03em}
#panel-body{flex:1;overflow-y:auto;padding:12px 14px}

.section-label{font-size:10px;font-weight:600;letter-spacing:.07em;text-transform:uppercase;
               color:#888780;margin:12px 0 5px}
.section-label:first-child{margin-top:0}
.content-box{background:#F8F7F4;border:0.5px solid #E0DED6;border-radius:6px;
             padding:8px 10px;font-size:12px;color:#444441;line-height:1.6;
             white-space:pre-wrap;word-break:break-word}
.show-more-btn{background:none;border:none;color:#0F6E56;font-size:11px;cursor:pointer;
               padding:4px 0 2px;font-weight:500;display:block}
.show-more-btn:hover{text-decoration:underline}

.conn-item{display:flex;align-items:flex-start;gap:6px;padding:5px 0;
           border-bottom:0.5px solid #F0EDE6;font-size:12px}
.conn-item:last-child{border:none}
.conn-arrow{flex-shrink:0;font-size:11px;font-weight:600;padding-top:1px}
.conn-out{color:#0F6E56}.conn-in{color:#534AB7}
.conn-peer{color:#2C2C2A;flex:1;word-break:break-word}
.conn-rel{color:#888780;font-size:11px;display:block;margin-top:1px}

/* ── tooltip ── */
#tooltip{position:fixed;background:#fff;border:0.5px solid #D3D1C7;border-radius:7px;
         padding:7px 10px;font-size:12px;max-width:200px;line-height:1.5;
         pointer-events:none;opacity:0;transition:opacity .1s;z-index:100;
         color:#2C2C2A;box-shadow:0 2px 8px rgba(0,0,0,.08)}
#tooltip b{display:block;font-size:12px;font-weight:500;margin-bottom:2px}
#tooltip i{font-style:normal;font-size:11px;color:#888780}
</style>
</head>
<body>
<div id="shell">

  <div id="left">
    <div id="toolbar">
      <span class="stat">Nodes <b id="sn">0</b></span>
      <span class="stat">Connections <b id="se">0</b></span>
      <span class="leg"><span class="ld" style="background:#5DCAA5"></span>Entity</span>
      <span class="leg"><span class="ld" style="background:#AFA9EC"></span>Doc chunk</span>
      <span class="leg"><span class="ld" style="background:#D3D1C7"></span>Generic</span>
      <span id="zoom-info">Zoom: 100%</span>
    </div>
    <div id="canvas"><svg id="svg"></svg></div>
  </div>

  <div id="panel" class="hidden">
    <div id="panel-header">
      <div>
        <div id="panel-title">—</div>
        <span id="panel-badge"></span>
      </div>
      <button id="panel-close" onclick="closePanel()">✕</button>
    </div>
    <div id="panel-body"></div>
  </div>

</div>
<div id="tooltip"></div>

<script>
const DATA = __DATA_JSON__;
const nodes = DATA.nodes;
const edges = DATA.edges;

document.getElementById('sn').textContent = nodes.length;
document.getElementById('se').textContent = edges.length;

/* ── Zoom & Pan State ── */
let zoomLevel = 1;
let panX = 0, panY = 0;
let isDragging = false, dragStartX = 0, dragStartY = 0;

function updateZoomDisplay() {
  document.getElementById('zoom-info').textContent = `Zoom: ${(zoomLevel * 100).toFixed(0)}%`;
}

function applyTransform() {
  const g = document.getElementById('svg-content');
  if (g) g.setAttribute('transform', `translate(${panX}, ${panY}) scale(${zoomLevel})`);
}

/* ── colour helpers ── */
const nFill    = n => n.isGeneric ? '#D3D1C7' : n.isChunk ? '#AFA9EC' : '#5DCAA5';
const nStroke  = n => n.isGeneric ? '#888780' : n.isChunk ? '#534AB7' : '#0F6E56';
const nTxt     = n => n.isGeneric ? '#5F5E5A' : n.isChunk ? '#26215C' : '#04342C';
const nType    = n => n.isGeneric ? 'generic' : n.isChunk ? 'doc chunk' : 'entity';
const nBadgeBg = n => n.isGeneric ? '#F1EFE8' : n.isChunk ? '#EEEDFE' : '#E1F5EE';
const nBadgeFg = n => n.isGeneric ? '#5F5E5A' : n.isChunk ? '#534AB7' : '#0F6E56';

const nLabel = n => {
  let s = n.isChunk ? n.name.replace(/\[.*?\]/g, '').split('...')[0].trim() : n.name;
  // Strip leading # markdown headings
  s = s.replace(/^#+\s*/, '').trim();
  // For doc chunks: take only text before first sentence-ending punctuation
  if (n.isChunk) {
    const m = s.match(/^(.+?)[？?。\.]/);
    if (m) s = m[1].trim();
  }
  return s.length > 18 ? s.slice(0, 16) + '…' : s;
};

/* ── static layout: layered by connectivity ── */
const NW = 140, NH = 40, GAPX = 120, GAPY = 100, PAD = 80;

function computeLayout(nodes, edges) {
  const outDeg = {}, inDeg = {};
  nodes.forEach(n => { outDeg[n.id] = 0; inDeg[n.id] = 0; });
  edges.forEach(e => {
    outDeg[e.source] = (outDeg[e.source] || 0) + 1;
    inDeg[e.target]  = (inDeg[e.target]  || 0) + 1;
  });

  const layer = {}, queue = [];
  nodes.forEach(n => { if (!inDeg[n.id]) { layer[n.id] = 0; queue.push(n.id); } });
  if (queue.length === 0) { nodes.forEach((n, i) => { layer[n.id] = i % 4; queue.push(n.id); }); }

  let qi = 0;
  while (qi < queue.length) {
    const cur = queue[qi++];
    edges.filter(e => e.source === cur).forEach(e => {
      if (layer[e.target] === undefined) { layer[e.target] = (layer[cur] || 0) + 1; queue.push(e.target); }
    });
  }
  const maxL = Math.max(0, ...Object.values(layer));
  nodes.forEach(n => { if (layer[n.id] === undefined) layer[n.id] = maxL; });

  const byLayer = {};
  nodes.forEach(n => { const l = layer[n.id]; (byLayer[l] = byLayer[l] || []).push(n); });
  const layers = Object.keys(byLayer).sort((a, b) => +a - +b);
  const maxPerRow = Math.max(...layers.map(l => byLayer[l].length));

  const pos = {};
  layers.forEach((l, li) => {
    const row = byLayer[l];
    const totalW = row.length * NW + (row.length - 1) * GAPX;
    const startX = PAD + Math.max(0, (maxPerRow * (NW + GAPX) - totalW) / 2);
    row.forEach((n, ni) => {
      pos[n.id] = { x: startX + ni * (NW + GAPX) + NW / 2, y: PAD + li * (NH + GAPY) + NH / 2 };
    });
  });

  return {
    pos,
    svgW: PAD * 2 + Math.max(maxPerRow * (NW + GAPX) - GAPX, 600),
    svgH: PAD * 2 + Math.max(layers.length * (NH + GAPY) - GAPY, 400),
  };
}

const { pos, svgW, svgH } = computeLayout(nodes, edges);

/* ── SVG setup ── */
const NS  = 'http://www.w3.org/2000/svg';
const svg = document.getElementById('svg');
const canvas = document.getElementById('canvas');

svg.setAttribute('width',   svgW);
svg.setAttribute('height',  svgH);
svg.setAttribute('viewBox', `0 0 ${svgW} ${svgH}`);

const mainGroup = document.createElementNS(NS, 'g');
mainGroup.setAttribute('id', 'svg-content');
svg.appendChild(mainGroup);

const defs = document.createElementNS(NS, 'defs');
defs.innerHTML = `<marker id="arr" viewBox="0 0 10 10" refX="9" refY="5"
  markerWidth="7" markerHeight="7" orient="auto-start-reverse">
  <path d="M2 2L8 5L2 8" fill="none" stroke="#B4B2A9" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
</marker>`;
mainGroup.appendChild(defs);

/* ── draw edges ── */
const edgeGroup = document.createElementNS(NS, 'g');
mainGroup.appendChild(edgeGroup);

edges.forEach((e, ei) => {
  const sp = pos[e.source], tp = pos[e.target];
  if (!sp || !tp || e.source === e.target) return;

  const dx = tp.x - sp.x, dy = tp.y - sp.y;
  const dist = Math.sqrt(dx * dx + dy * dy) || 1;
  const offX = (NW / 2 + 3) * dx / dist, offY = (NH / 2 + 3) * dy / dist;
  const x1 = sp.x + offX, y1 = sp.y + offY;
  const x2 = tp.x - offX * 1.15, y2 = tp.y - offY * 1.15;

  const sameDir = edges.filter(e2 => e2.source === e.source && e2.target === e.target);
  const curve = sameDir.indexOf(e) > 0 ? 50 * sameDir.indexOf(e) : 0;
  let d;
  if (curve === 0) {
    d = `M${x1},${y1} L${x2},${y2}`;
  } else {
    const mx = (x1 + x2) / 2 - curve * dy / dist;
    const my = (y1 + y2) / 2 + curve * dx / dist;
    d = `M${x1},${y1} Q${mx},${my} ${x2},${y2}`;
  }

  const path = document.createElementNS(NS, 'path');
  path.setAttribute('d', d);
  path.setAttribute('fill', 'none');
  path.setAttribute('stroke', '#C4C2BA');
  path.setAttribute('stroke-width', '1.2');
  path.setAttribute('marker-end', 'url(#arr)');
  path.setAttribute('cursor', 'pointer');
  path.dataset.ei = ei;
  edgeGroup.appendChild(path);

  if (e.label) {
    const mx = curve === 0 ? (x1 + x2) / 2 : (x1 + x2) / 2 - curve * dy / dist * 0.5;
    const my = curve === 0 ? (y1 + y2) / 2 : (y1 + y2) / 2 + curve * dx / dist * 0.5;
    const lbl = e.label.length > 26 ? e.label.slice(0, 24) + '…' : e.label;
    const tw = Math.max(lbl.length * 5.5 + 10, 40);

    const bg = document.createElementNS(NS, 'rect');
    bg.setAttribute('x', mx - tw / 2); bg.setAttribute('y', my - 10);
    bg.setAttribute('width', tw);      bg.setAttribute('height', 18);
    bg.setAttribute('rx', 4);          bg.setAttribute('fill', '#FAFAF9');
    bg.setAttribute('stroke', '#E0DED6'); bg.setAttribute('stroke-width', '0.5');
    edgeGroup.appendChild(bg);

    const txt = document.createElementNS(NS, 'text');
    txt.setAttribute('x', mx); txt.setAttribute('y', my + 2);
    txt.setAttribute('text-anchor', 'middle');
    txt.setAttribute('dominant-baseline', 'central');
    txt.setAttribute('font-size', '10'); txt.setAttribute('fill', '#555552');
    txt.setAttribute('font-weight', '500'); txt.setAttribute('pointer-events', 'none');
    txt.textContent = lbl;
    edgeGroup.appendChild(txt);
  }

  path.addEventListener('click', ev => { ev.stopPropagation(); highlightEdge(path); showEdgePanel(e); });
  path.addEventListener('mouseenter', ev => showTip(ev, null, e));
  path.addEventListener('mouseleave', hideTip);
});

/* ── draw nodes ── */
const nodeGroup = document.createElementNS(NS, 'g');
mainGroup.appendChild(nodeGroup);
const nodeEls = {};

nodes.forEach(n => {
  const p = pos[n.id];
  if (!p) return;
  const g = document.createElementNS(NS, 'g');
  g.setAttribute('cursor', 'pointer');
  g.dataset.nid = n.id;

  const rect = document.createElementNS(NS, 'rect');
  rect.setAttribute('x', p.x - NW / 2); rect.setAttribute('y', p.y - NH / 2);
  rect.setAttribute('width', NW);        rect.setAttribute('height', NH);
  rect.setAttribute('rx', n.isChunk ? 6 : 18);
  rect.setAttribute('fill', nFill(n));
  rect.setAttribute('stroke', nStroke(n));
  rect.setAttribute('stroke-width', '1.2');
  g.appendChild(rect);

  const txt = document.createElementNS(NS, 'text');
  txt.setAttribute('x', p.x); txt.setAttribute('y', p.y);
  txt.setAttribute('text-anchor', 'middle');
  txt.setAttribute('dominant-baseline', 'central');
  txt.setAttribute('font-size', '11'); txt.setAttribute('font-weight', '500');
  txt.setAttribute('fill', nTxt(n)); txt.setAttribute('pointer-events', 'none');
  txt.textContent = nLabel(n);
  g.appendChild(txt);

  nodeGroup.appendChild(g);
  nodeEls[n.id] = { g, rect };

  g.addEventListener('click', ev => { ev.stopPropagation(); resetHighlight(); rect.setAttribute('stroke-width', '2.5'); showNodePanel(n); });
  g.addEventListener('mouseenter', ev => showTip(ev, n, null));
  g.addEventListener('mouseleave', hideTip);
});

/* ── Zoom & Pan ── */
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  const oldZoom = zoomLevel;
  zoomLevel = Math.max(0.5, Math.min(3, zoomLevel * (e.deltaY > 0 ? 0.9 : 1.1)));
  const r = svg.getBoundingClientRect();
  const cx = (e.clientX - r.left - panX) / oldZoom;
  const cy = (e.clientY - r.top  - panY) / oldZoom;
  panX = e.clientX - r.left - cx * zoomLevel;
  panY = e.clientY - r.top  - cy * zoomLevel;
  applyTransform(); updateZoomDisplay();
});

svg.addEventListener('mousedown', e => {
  if (e.button !== 2) {
    isDragging = true;
    dragStartX = e.clientX - panX;
    dragStartY = e.clientY - panY;
    svg.classList.add('dragging');
  }
});
document.addEventListener('mousemove', e => {
  if (isDragging) { panX = e.clientX - dragStartX; panY = e.clientY - dragStartY; applyTransform(); }
});
document.addEventListener('mouseup', () => { isDragging = false; svg.classList.remove('dragging'); });
svg.addEventListener('dblclick', () => { zoomLevel = 1; panX = 0; panY = 0; applyTransform(); updateZoomDisplay(); });

updateZoomDisplay();
applyTransform();

/* ── highlight helpers ── */
function resetHighlight() {
  Object.values(nodeEls).forEach(({ rect }) => rect.setAttribute('stroke-width', '1'));
  edgeGroup.querySelectorAll('path').forEach(p => { p.setAttribute('stroke', '#C4C2BA'); p.setAttribute('stroke-width', '1'); });
}
function highlightEdge(path) {
  resetHighlight();
  path.setAttribute('stroke', '#1D9E75');
  path.setAttribute('stroke-width', '2');
}

/* ── tooltip ── */
const tip = document.getElementById('tooltip');
function showTip(ev, node, edge) {
  let html = '';
  if (node) {
    html = `<b>${node.name.length > 40 ? node.name.slice(0, 38) + '…' : node.name}</b>
            <i>${node.content.slice(0, 80)}${node.content.length > 80 ? '…' : ''}</i>`;
  } else if (edge) {
    const s = edge.source.length > 20 ? edge.source.slice(0, 18) + '…' : edge.source;
    const t = edge.target.length > 20 ? edge.target.slice(0, 18) + '…' : edge.target;
    html = `<b>${s} → ${t}</b><i>${edge.label || '(no relation label)'}</i>`;
  }
  tip.innerHTML = html;
  tip.style.opacity = '1';
  moveTip(ev);
}
function moveTip(ev) { tip.style.left = (ev.clientX + 14) + 'px'; tip.style.top = (ev.clientY + 10) + 'px'; }
function hideTip() { tip.style.opacity = '0'; }
document.addEventListener('mousemove', ev => { if (tip.style.opacity === '1') moveTip(ev); });

/* ── helpers ── */
function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

const PREVIEW = 200;

function contentBlock(id, fullText) {
  const full    = fullText || '—';
  const isLong  = full.length > PREVIEW;
  const preview = isLong ? full.slice(0, PREVIEW) + '…' : full;
  let html = `<div class="content-box" id="${id}">${esc(preview)}</div>`;
  if (isLong) {
    html += `<button class="show-more-btn" onclick="toggleBox('${id}', this)">Show more ▾</button>`;
  }
  return { html, full, preview };
}

function toggleBox(id, btn) {
  const box = document.getElementById(id);
  if (!box) return;
  const isExpanded = btn.textContent.includes('▴');
  if (isExpanded) {
    box.textContent = box.dataset.preview;
    btn.textContent = 'Show more ▾';
  } else {
    box.dataset.preview = box.textContent;   // save current preview text
    box.textContent = box.dataset.full;
    btn.textContent = 'Show less ▴';
  }
}

/* ── right panel ── */
const panel      = document.getElementById('panel');
const panelTitle = document.getElementById('panel-title');
const panelBadge = document.getElementById('panel-badge');
const panelBody  = document.getElementById('panel-body');

function openPanel()  { panel.classList.remove('hidden'); }
function closePanel() { panel.classList.add('hidden'); }

function shortName(s, max) { return s.length > max ? s.slice(0, max - 2) + '…' : s; }

function showNodePanel(n) {
  openPanel();
  panelTitle.textContent = shortName(n.name, 50);
  panelBadge.textContent = nType(n);
  panelBadge.style.background = nBadgeBg(n);
  panelBadge.style.color = nBadgeFg(n);

  const out = edges.filter(e => e.source === n.id);
  const inn = edges.filter(e => e.target === n.id);

  const cb = contentBlock('cb-content', n.content);

  let html = `<div class="section-label">Content</div>${cb.html}`;

  if (out.length) {
    html += `<div class="section-label">Outgoing (${out.length})</div>`;
    out.forEach(e => {
      html += `<div class="conn-item">
        <span class="conn-arrow conn-out">→</span>
        <span class="conn-peer">${esc(shortName(e.target, 35))}
          ${e.label ? `<span class="conn-rel">${esc(e.label)}</span>` : ''}
        </span></div>`;
    });
  }
  if (inn.length) {
    html += `<div class="section-label">Incoming (${inn.length})</div>`;
    inn.forEach(e => {
      html += `<div class="conn-item">
        <span class="conn-arrow conn-in">←</span>
        <span class="conn-peer">${esc(shortName(e.source, 35))}
          ${e.label ? `<span class="conn-rel">${esc(e.label)}</span>` : ''}
        </span></div>`;
    });
  }

  panelBody.innerHTML = html;

  // Store full/preview text on the DOM element for toggleBox to use
  const box = document.getElementById('cb-content');
  if (box) { box.dataset.full = cb.full; box.dataset.preview = box.textContent; }
}

function showEdgePanel(e) {
  openPanel();
  panelTitle.textContent = `${shortName(e.source, 22)} → ${shortName(e.target, 22)}`;
  panelBadge.textContent = 'connection';
  panelBadge.style.background = '#F1EFE8';
  panelBadge.style.color = '#5F5E5A';

  const srcNode = nodes.find(n => n.id === e.source);
  const tgtNode = nodes.find(n => n.id === e.target);

  let html = `<div class="section-label">Relation</div>
              <div class="content-box">${esc(e.label || '(none)')}</div>`;

  if (srcNode) {
    const cb = contentBlock('cb-src', srcNode.content);
    html += `<div class="section-label">Source — ${esc(shortName(srcNode.name, 28))}</div>${cb.html}`;
  }
  if (tgtNode) {
    const cb = contentBlock('cb-tgt', tgtNode.content);
    html += `<div class="section-label">Target — ${esc(shortName(tgtNode.name, 28))}</div>${cb.html}`;
  }

  panelBody.innerHTML = html;

  // Store full/preview on DOM elements
  ['cb-src', 'cb-tgt'].forEach(id => {
    const box = document.getElementById(id);
    if (box) { box.dataset.full = box.textContent.replace(/…$/, '') + (box.textContent.endsWith('…') ? '' : ''); }
  });
  if (srcNode) {
    const b = document.getElementById('cb-src');
    if (b) { b.dataset.full = srcNode.content || '—'; b.dataset.preview = b.textContent; }
  }
  if (tgtNode) {
    const b = document.getElementById('cb-tgt');
    if (b) { b.dataset.full = tgtNode.content || '—'; b.dataset.preview = b.textContent; }
  }
}
</script>
</body>
</html>"""


def render_graph_result(results: list, height: int = 520, debug: bool = False):
    """
    Render Cognee search results as a static knowledge graph with a right-side info panel.

    Parameters
    ----------
    results : list   — list returned by perform_search()
    height  : int    — iframe height in pixels (default 520)
    debug   : bool   — show raw content expander expanded (use when graph shows 0 nodes)
    """
    if not results:
        st.info("No results to display.")
        return

    raw_text, debug_info = extract_raw_text(results)
    parsed   = parse_cognee_result(raw_text)
    parse_ok = len(parsed["nodes"]) > 0

    data_json = json.dumps(parsed, ensure_ascii=False)
    html = _HTML.replace("__DATA_JSON__", data_json)
    components.html(html, height=height, scrolling=False)

    with st.expander("Raw result", expanded=(not parse_ok or debug)):
        if not parse_ok:
            st.caption("Debug — items received:")
            st.code(debug_info, language="text")
        st.code(raw_text, language="text")