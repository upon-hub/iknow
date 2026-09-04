(function (global) {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const COLORS = ['#0f766e', '#d97706', '#7c3aed', '#db2777', '#2563eb', '#16a34a', '#dc2626', '#0891b2'];

  function htmlEscape(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function parseMeta(line) {
    const meta = {};
    if (!line) return meta;
    const body = line.trim().replace(/^\/{2}/, '').trim();
    if (!body) return meta;
    body.split(/\s*\|\s*/).forEach((part) => {
      const eq = part.indexOf('=');
      if (eq > 0) {
        meta[part.slice(0, eq).trim()] = part.slice(eq + 1).trim();
      }
    });
    return meta;
  }

  function svgOpen(w, h) {
    return `<svg xmlns="${NS}" viewBox="0 0 ${w} ${h}" width="100%" height="auto" preserveAspectRatio="xMidYMid meet">`;
  }

  function wrapViz(inner, caption) {
    return `<div class="iknow-viz">${inner}${caption ? `<div class="iknow-viz-caption">${htmlEscape(caption)}</div>` : ''}</div>`;
  }

  function renderTable(body, meta) {
    const lines = body.split('\n').filter((l) => l.trim());
    if (!lines.length) return '';
    const rows = lines.map((line) => line.split('|').map((c) => c.trim()));
    let html = '<table><thead><tr>';
    rows[0].forEach((h) => (html += `<th>${htmlEscape(h)}</th>`));
    html += '</tr></thead><tbody>';
    for (let i = 1; i < rows.length; i++) {
      html += '<tr>';
      rows[i].forEach((c) => (html += `<td>${htmlEscape(c)}</td>`));
      html += '</tr>';
    }
    html += '</tbody></table>';
    return wrapViz(html, meta.caption);
  }

  function renderBarChart(body, meta) {
    const lines = body.split('\n').filter((l) => l.trim());
    if (lines.length < 2) return '';
    const labels = lines[0].split('|').map((s) => s.trim());
    const values = lines[1].split('|').map((s) => parseFloat(s.trim())).filter((n) => !Number.isNaN(n));
    if (!labels.length || !values.length) return '';
    const W = 420, H = 260, padL = 60, padR = 20, padB = 50, padT = 20;
    const max = Math.max(...values, 1);
    const chartW = W - padL - padR;
    const chartH = H - padB - padT;
    const barW = chartW / values.length * 0.55;
    const gap = chartW / values.length;
    let svg = svgOpen(W, H);
    svg += `<line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" class="iknow-axis" />`;
    svg += `<line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H - padB}" class="iknow-axis" />`;
    values.forEach((v, i) => {
      const h = (v / max) * chartH;
      const x = padL + gap * i + (gap - barW) / 2;
      const y = H - padB - h;
      svg += `<rect x="${x}" y="${y}" width="${barW}" height="${h}" rx="4" class="iknow-bar" fill="${COLORS[i % COLORS.length]}" />`;
      svg += `<text x="${x + barW / 2}" y="${y - 6}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(String(v))}</text>`;
      svg += `<text x="${x + barW / 2}" y="${H - padB + 18}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(labels[i])}</text>`;
    });
    svg += `<text x="${W / 2}" y="${H - 10}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(meta.xlabel || '')}</text>`;
    svg += `<text x="20" y="${H / 2}" text-anchor="middle" transform="rotate(-90, 20, ${H / 2})" class="iknow-bar-label">${htmlEscape(meta.ylabel || '')}</text>`;
    svg += '</svg>';
    return wrapViz(svg, meta.caption);
  }

  function renderPieChart(body, meta) {
    const lines = body.split('\n').filter((l) => l.trim());
    const slices = [];
    let total = 0;
    lines.forEach((line) => {
      const parts = line.split('=').map((s) => s.trim());
      if (parts.length === 2) {
        const v = parseFloat(parts[1]);
        if (!Number.isNaN(v) && v > 0) {
          slices.push({ label: parts[0], value: v });
          total += v;
        }
      }
    });
    if (!slices.length) return '';
    const R = 90, cx = 140, cy = 110, W = 280, H = 220;
    let svg = svgOpen(W, H);
    let start = -Math.PI / 2;
    slices.forEach((s, i) => {
      const angle = (s.value / total) * Math.PI * 2;
      const end = start + angle;
      const large = angle > Math.PI ? 1 : 0;
      const x1 = cx + R * Math.cos(start);
      const y1 = cy + R * Math.sin(start);
      const x2 = cx + R * Math.cos(end);
      const y2 = cy + R * Math.sin(end);
      const path = `M ${cx} ${cy} L ${x1} ${y1} A ${R} ${R} 0 ${large} 1 ${x2} ${y2} Z`;
      svg += `<path d="${path}" class="iknow-pie-slice" fill="${COLORS[i % COLORS.length]}" />`;
      const mid = start + angle / 2;
      const lr = R * 0.65;
      const lx = cx + lr * Math.cos(mid);
      const ly = cy + lr * Math.sin(mid);
      svg += `<text x="${lx}" y="${ly}" text-anchor="middle" dominant-baseline="middle" class="iknow-pie-label">${htmlEscape(s.label)}</text>`;
      start = end;
    });
    const lx = cx + R + 24, lineY = cy - ((slices.length - 1) * 18) / 2;
    slices.forEach((s, i) => {
      const y = lineY + i * 18;
      svg += `<rect x="${lx}" y="${y - 6}" width="10" height="10" rx="2" fill="${COLORS[i % COLORS.length]}" />`;
      svg += `<text x="${lx + 16}" y="${y + 2}" class="iknow-bar-label">${htmlEscape(s.label)} ${Math.round((s.value / total) * 100)}%</text>`;
    });
    svg += '</svg>';
    return wrapViz(svg, meta.caption);
  }

  function renderNumberLine(body, meta) {
    const W = 420, H = 130, pad = 40;
    let min = parseFloat(meta.min) || -10;
    let max = parseFloat(meta.max) || 10;
    if (min >= max) { min = -10; max = 10; }
    const points = [];
    const re = /([-+]?\d+(?:\.\d+)?)\s*:\s*([^\n]+)/g;
    let m;
    while ((m = re.exec(body)) !== null) {
      points.push({ x: parseFloat(m[1]), label: m[2].trim() });
    }
    const scale = (W - 2 * pad) / (max - min);
    const mapX = (v) => pad + (v - min) * scale;
    const y = H / 2;
    let svg = svgOpen(W, H);
    svg += `<line x1="${pad}" y1="${y}" x2="${W - pad}" y2="${y}" class="iknow-axis" />`;
    const rawStep = (max - min) / 10;
    const step = rawStep < 1 ? Math.max(0.1, Math.round(rawStep * 10) / 10) : Math.max(1, Math.round(rawStep));
    const start = Math.ceil(min / step) * step;
    for (let v = start; v <= max + 1e-9; v += step) {
      const x = mapX(v);
      svg += `<line x1="${x}" y1="${y - 6}" x2="${x}" y2="${y + 6}" class="iknow-axis" />`;
      const label = Number.isInteger(v) ? String(v) : v.toFixed(1);
      svg += `<text x="${x}" y="${y + 22}" text-anchor="middle" class="iknow-bar-label">${label}</text>`;
    }
    points.forEach((p) => {
      const x = mapX(p.x);
      svg += `<circle cx="${x}" cy="${y}" r="6" class="iknow-object" fill="var(--accent, #0f766e)" />`;
      svg += `<text x="${x}" y="${y - 12}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(p.label)}</text>`;
    });
    if (meta.caption) {
      svg += `<text x="${W / 2}" y="${H - 8}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(meta.caption)}</text>`;
    }
    svg += '</svg>';
    return wrapViz(svg, '');
  }

  function renderAxes(body, meta) {
    const W = 360, H = 260, pad = 30;
    const pairs = [];
    const re = /([A-Za-z]+)\s*=\s*\(\s*([-+]?\d+(?:\.\d+)?)\s*,\s*([-+]?\d+(?:\.\d+)?)\s*\)/g;
    let m;
    while ((m = re.exec(body)) !== null) {
      pairs.push({ label: m[1], x: parseFloat(m[2]), y: parseFloat(m[3]) });
    }
    const xs = pairs.map((p) => p.x);
    const ys = pairs.map((p) => p.y);
    let minX = meta.xmin !== undefined ? parseFloat(meta.xmin) : Math.min(...xs, -5);
    let maxX = meta.xmax !== undefined ? parseFloat(meta.xmax) : Math.max(...xs, 5);
    let minY = meta.ymin !== undefined ? parseFloat(meta.ymin) : Math.min(...ys, -5);
    let maxY = meta.ymax !== undefined ? parseFloat(meta.ymax) : Math.max(...ys, 5);
    if (minX === maxX) { minX -= 1; maxX += 1; }
    if (minY === maxY) { minY -= 1; maxY += 1; }
    const sx = (W - 2 * pad) / (maxX - minX);
    const sy = (H - 2 * pad) / (maxY - minY);
    const mapX = (x) => pad + (x - minX) * sx;
    const mapY = (y) => H - pad - (y - minY) * sy;
    let svg = svgOpen(W, H);
    svg += `<line x1="${pad}" y1="${H - pad}" x2="${W - pad}" y2="${H - pad}" class="iknow-axis" />`;
    svg += `<line x1="${pad}" y1="${pad}" x2="${pad}" y2="${H - pad}" class="iknow-axis" />`;
    if (minX <= 0 && maxX >= 0) {
      svg += `<line x1="${mapX(0)}" y1="${pad}" x2="${mapX(0)}" y2="${H - pad}" class="iknow-grid" stroke-dasharray="3,3" />`;
    }
    if (minY <= 0 && maxY >= 0) {
      svg += `<line x1="${pad}" y1="${mapY(0)}" x2="${W - pad}" y2="${mapY(0)}" class="iknow-grid" stroke-dasharray="3,3" />`;
    }
    pairs.forEach((p) => {
      const x = mapX(p.x), y = mapY(p.y);
      svg += `<circle cx="${x}" cy="${y}" r="5" class="iknow-object" fill="var(--accent, #0f766e)" />`;
      svg += `<text x="${x + 8}" y="${y - 8}" class="iknow-bar-label">${htmlEscape(p.label)}</text>`;
    });
    svg += `<text x="${W - pad}" y="${H - pad + 18}" text-anchor="end" class="iknow-bar-label">${htmlEscape(meta.xlabel || 'x')}</text>`;
    svg += `<text x="${pad}" y="${pad - 8}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(meta.ylabel || 'y')}</text>`;
    svg += '</svg>';
    return wrapViz(svg, meta.caption);
  }

  function renderMeeting(body, meta) {
    const W = 420, H = 160;
    const m = meta || {};
    const ax = parseFloat(m.Ax) || 50;
    const bx = parseFloat(m.Bx) || 350;
    const vA = parseFloat(m.vA) || 5;
    const vB = parseFloat(m.vB) || -4;
    let svg = svgOpen(W, H);
    svg += `<line x1="30" y1="100" x2="390" y2="100" class="iknow-axis" />`;
    svg += `<rect x="${ax - 25}" y="72" width="50" height="56" rx="6" class="iknow-object" />`;
    svg += `<text x="${ax}" y="105" text-anchor="middle" class="iknow-bar-label">A</text>`;
    svg += arrow(ax + 35, 88, ax + 35 + vA * 12, 88, COLORS[0], 'v_A');
    svg += `<rect x="${bx - 25}" y="72" width="50" height="56" rx="6" class="iknow-object" />`;
    svg += `<text x="${bx}" y="105" text-anchor="middle" class="iknow-bar-label">B</text>`;
    svg += arrow(bx - 35, 88, bx - 35 + vB * 12, 88, COLORS[1], 'v_B');
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Two objects moving toward/away from each other');
  }

  function renderIncline(body, meta) {
    const W = 320, H = 220;
    const angle = Math.max(5, Math.min(80, parseFloat(meta.angle) || 30));
    const rad = (angle * Math.PI) / 180;
    const base = 70, topY = 40, len = 220;
    const bottomRightX = base + len * Math.cos(rad);
    const topRightX = bottomRightX;
    const bottomY = topY + len * Math.sin(rad);
    const blockSize = 34;
    const midX = (base + bottomRightX) / 2;
    const midY = (topY + bottomY) / 2;
    const nx = midX - blockSize / 2 * Math.sin(rad);
    const ny = midY + blockSize / 2 * Math.cos(rad);
    let svg = svgOpen(W, H);
    svg += `<path d="M ${base} ${bottomY} L ${bottomRightX} ${topY} L ${bottomRightX} ${bottomY} Z" class="iknow-slope-plane" />`;
    svg += `<rect x="${nx}" y="${ny - blockSize}" width="${blockSize}" height="${blockSize}" transform="rotate(${angle}, ${nx}, ${ny})" class="iknow-object" />`;
    svg += arrow(nx, ny, nx, ny + 55, '#374151', 'W');
    svg += arrow(nx, ny, nx - 45 * Math.sin(rad), ny - 45 * Math.cos(rad), '#7c3aed', 'N');
    if (meta.friction && meta.friction !== 'no' && meta.friction !== 'false') {
      svg += arrow(nx, ny, nx + 30 * Math.cos(rad), ny - 30 * Math.sin(rad), '#db2777', 'f');
    }
    svg += `<text x="${base + 20}" y="${bottomY - 8}" class="iknow-bar-label">${htmlEscape(String(angle))}°</text>`;
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Block on an inclined plane');
  }

  function renderFreeBody(body, meta) {
    const W = 240, H = 220, cx = 120, cy = 120;
    let svg = svgOpen(W, H);
    svg += `<rect x="${cx - 35}" y="${cy - 35}" width="70" height="70" rx="6" class="iknow-object" />`;
    svg += `<text x="${cx}" y="${cy + 5}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(meta.object || 'object')}</text>`;
    svg += arrow(cx, cy + 35, cx, cy + 95, '#374151', 'W');
    svg += arrow(cx, cy - 35, cx, cy - 95, '#7c3aed', 'N');
    svg += arrow(cx - 35, cy, cx - 95, cy, '#2563eb', 'F_app');
    if (meta.friction && meta.friction !== 'no' && meta.friction !== 'false') {
      svg += arrow(cx + 35, cy, cx + 75, cy, '#db2777', 'f');
    }
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Free-body diagram');
  }

  function renderProjectile(body, meta) {
    const W = 380, H = 220;
    const range = parseFloat(meta.range) || 300;
    const peak = parseFloat(meta.peak) || 80;
    const pad = 30;
    const endX = W - pad;
    const startX = pad;
    const groundY = H - pad;
    const topY = groundY - peak;
    const midX = (startX + endX) / 2;
    let svg = svgOpen(W, H);
    svg += `<line x1="${pad}" y1="${groundY}" x2="${W - pad}" y2="${groundY}" class="iknow-axis" />`;
    svg += `<path d="M ${startX} ${groundY} Q ${midX} ${topY} ${endX} ${groundY}" fill="none" stroke="var(--accent, #0f766e)" stroke-width="3" stroke-dasharray="6,4" />`;
    svg += `<circle cx="${startX}" cy="${groundY}" r="5" class="iknow-object" fill="${COLORS[0]}" />`;
    svg += arrow(startX, groundY, startX + 35, groundY - 35, COLORS[1], 'v₀');
    svg += `<text x="${endX}" y="${groundY + 18}" text-anchor="end" class="iknow-bar-label">range</text>`;
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Projectile motion');
  }

  function arrow(x1, y1, x2, y2, color, label) {
    const dx = x2 - x1;
    const dy = y2 - y1;
    const len = Math.hypot(dx, dy) || 1;
    const ux = dx / len;
    const uy = dy / len;
    const head = 8;
    const hx = x2 - head * ux;
    const hy = y2 - head * uy;
    const p1x = hx + head * 0.5 * uy;
    const p1y = hy - head * 0.5 * ux;
    const p2x = hx - head * 0.5 * uy;
    const p2y = hy + head * 0.5 * ux;
    let s = `<line x1="${x1}" y1="${y1}" x2="${hx}" y2="${hy}" stroke="${color}" class="iknow-vector" />`;
    s += `<polygon points="${x2},${y2} ${p1x},${p1y} ${p2x},${p2y}" fill="${color}" />`;
    const mx = (x1 + x2) / 2 + 6 * uy;
    const my = (y1 + y2) / 2 - 6 * ux;
    s += `<text x="${mx}" y="${my}" fill="${color}" class="iknow-vector-label">${htmlEscape(label)}</text>`;
    return s;
  }

  function mathEval(expr, x) {
    // Safe recursive-descent evaluator (no eval). Supports + - * / ^ ( ),
    // variable x, constants pi/e, and functions sin cos tan sqrt abs exp ln log.
    let pos = 0;
    const s = String(expr).replace(/\s+/g, '');
    function peek() { return s[pos]; }
    function parseExpr() {
      let v = parseTerm();
      while (peek() === '+' || peek() === '-') {
        const op = s[pos++];
        const r = parseTerm();
        v = op === '+' ? v + r : v - r;
      }
      return v;
    }
    function parseTerm() {
      let v = parseFactor();
      while (peek() === '*' || peek() === '/') {
        const op = s[pos++];
        const r = parseFactor();
        v = op === '*' ? v * r : v / r;
      }
      return v;
    }
    function parseFactor() {
      let v = parseUnary();
      while (peek() === '^') { s[pos++]; v = Math.pow(v, parseUnary()); }
      return v;
    }
    function parseUnary() {
      if (peek() === '-') { s[pos++]; return -parseUnary(); }
      if (peek() === '+') { s[pos++]; return parseUnary(); }
      return parsePrimary();
    }
    function parsePrimary() {
      if (peek() === '(') {
        s[pos++];
        const v = parseExpr();
        if (peek() === ')') s[pos++];
        return v;
      }
      if (/[0-9.]/.test(peek() || '')) {
        let num = '';
        while (/[0-9.]/.test(peek() || '')) num += s[pos++];
        return parseFloat(num);
      }
      let name = '';
      while (/[a-zA-Z]/.test(peek() || '')) name += s[pos++];
      if (name === 'x') return x;
      if (name === 'pi') return Math.PI;
      if (name === 'e') return Math.E;
      if (peek() === '(') {
        s[pos++];
        const arg = parseExpr();
        if (peek() === ')') s[pos++];
        switch (name) {
          case 'sin': return Math.sin(arg);
          case 'cos': return Math.cos(arg);
          case 'tan': return Math.tan(arg);
          case 'sqrt': return Math.sqrt(arg);
          case 'abs': return Math.abs(arg);
          case 'exp': return Math.exp(arg);
          case 'ln': case 'log': return Math.log(arg);
          default: return NaN;
        }
      }
      return NaN;
    }
    return parseExpr();
  }

  function wire(x1, y1, x2, y2) {
    return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="iknow-wire" />`;
  }

  function batterySymbol(x, y, vertical) {
    if (vertical) {
      return `<line x1="${x - 10}" y1="${y - 8}" x2="${x + 10}" y2="${y - 8}" class="iknow-wire" stroke-width="3" />` +
        `<line x1="${x - 6}" y1="${y + 8}" x2="${x + 6}" y2="${y + 8}" class="iknow-wire" stroke-width="1.5" />`;
    }
    return `<line x1="${x - 8}" y1="${y - 10}" x2="${x - 8}" y2="${y + 10}" class="iknow-wire" stroke-width="3" />` +
      `<line x1="${x + 8}" y1="${y - 6}" x2="${x + 8}" y2="${y + 6}" class="iknow-wire" stroke-width="1.5" />`;
  }

  function componentSymbol(kind, x, y) {
    const k = (kind || '').toLowerCase();
    if (k === 'resistor' || k === 'r') {
      const w = 30, h = 12, segs = 6;
      let d = `M ${x - w / 2} ${y}`;
      for (let i = 1; i <= segs; i++) {
        const px = x - w / 2 + (w / segs) * i;
        const py = y + (i % 2 === 0 ? -h : h);
        d += ` L ${px} ${py}`;
      }
      return `<path d="${d}" class="iknow-wire" fill="none" />`;
    }
    if (k === 'lamp' || k === 'bulb' || k === 'light') {
      return `<circle cx="${x}" cy="${y}" r="10" class="iknow-object" fill="none" />` +
        `<line x1="${x - 7}" y1="${y - 7}" x2="${x + 7}" y2="${y + 7}" class="iknow-wire" />` +
        `<line x1="${x - 7}" y1="${y + 7}" x2="${x + 7}" y2="${y - 7}" class="iknow-wire" />`;
    }
    if (k === 'switch' || k === 'open') {
      return `<line x1="${x - 10}" y1="${y}" x2="${x - 2}" y2="${y}" class="iknow-wire" />` +
        `<line x1="${x + 2}" y1="${y}" x2="${x + 10}" y2="${y}" class="iknow-wire" />` +
        `<line x1="${x + 2}" y1="${y}" x2="${x + 2}" y2="${y - 12}" class="iknow-wire" />`;
    }
    if (k === 'ammeter' || k === 'a') {
      return `<circle cx="${x}" cy="${y}" r="10" class="iknow-object" fill="none" />` +
        `<text x="${x}" y="${y + 4}" text-anchor="middle" class="iknow-bar-label">A</text>`;
    }
    if (k === 'voltmeter' || k === 'v') {
      return `<circle cx="${x}" cy="${y}" r="10" class="iknow-object" fill="none" />` +
        `<text x="${x}" y="${y + 4}" text-anchor="middle" class="iknow-bar-label">V</text>`;
    }
    return componentSymbol('resistor', x, y);
  }

  function renderCircuit(body, meta) {
    const W = 420, H = 200;
    const leftX = 60, rightX = 360, topY = 60, bottomY = 160;
    const lines = body.split('\n').map((l) => l.trim()).filter((l) => l);
    const mode = lines[0] && lines[0].toLowerCase() === 'parallel' ? 'parallel' : 'series';
    const comps = lines.filter((l) => l.toLowerCase() !== 'series' && l.toLowerCase() !== 'parallel');
    let svg = svgOpen(W, H);
    svg += batterySymbol(leftX, (topY + bottomY) / 2, true);
    if (mode === 'series') {
      const n = comps.length;
      const step = (rightX - leftX) / (n + 1);
      comps.forEach((c, i) => svg += componentSymbol(c, leftX + step * (i + 1), topY));
      svg += wire(leftX, topY, rightX, topY);
      svg += wire(rightX, topY, rightX, bottomY);
      svg += wire(rightX, bottomY, leftX, bottomY);
      svg += wire(leftX, bottomY, leftX, topY);
    } else {
      const midX = (leftX + rightX) / 2;
      comps.forEach((c, i) => svg += componentSymbol(c, midX, i % 2 === 0 ? topY : bottomY));
      svg += wire(leftX, topY, rightX, topY);
      svg += wire(leftX, bottomY, rightX, bottomY);
      svg += wire(rightX, topY, rightX, bottomY);
      svg += wire(leftX, topY, leftX, bottomY);
    }
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Circuit diagram');
  }

  function renderFunction(body, meta) {
    const expr = (body.split('\n').map((l) => l.trim()).filter((l) => l)[0] || '')
      .replace(/^f\(x\)\s*=\s*/, '').replace(/^y\s*=\s*/, '');
    if (!expr) return '';
    const xmin = parseFloat(meta.xmin) || -10;
    const xmax = parseFloat(meta.xmax) || 10;
    const ymin = parseFloat(meta.ymin) || -10;
    const ymax = parseFloat(meta.ymax) || 10;
    if (xmin >= xmax || ymin >= ymax) return '';
    const W = 420, H = 280, pad = 40;
    const sx = (W - 2 * pad) / (xmax - xmin);
    const sy = (H - 2 * pad) / (ymax - ymin);
    const mapX = (x) => pad + (x - xmin) * sx;
    const mapY = (y) => H - pad - (y - ymin) * sy;
    let svg = svgOpen(W, H);
    svg += `<line x1="${pad}" y1="${H - pad}" x2="${W - pad}" y2="${H - pad}" class="iknow-axis" />`;
    svg += `<line x1="${pad}" y1="${pad}" x2="${pad}" y2="${H - pad}" class="iknow-axis" />`;
    if (xmin <= 0 && xmax >= 0) svg += `<line x1="${mapX(0)}" y1="${pad}" x2="${mapX(0)}" y2="${H - pad}" class="iknow-grid" stroke-dasharray="3,3" />`;
    if (ymin <= 0 && ymax >= 0) svg += `<line x1="${pad}" y1="${mapY(0)}" x2="${W - pad}" y2="${mapY(0)}" class="iknow-grid" stroke-dasharray="3,3" />`;
    const N = 200;
    let d = '';
    let started = false;
    for (let i = 0; i <= N; i++) {
      const x = xmin + (xmax - xmin) * i / N;
      const y = mathEval(expr, x);
      if (Number.isFinite(y) && y >= ymin - 1 && y <= ymax + 1) {
        const px = mapX(x), py = mapY(y);
        if (!started) { d = `M ${px} ${py}`; started = true; }
        else d += ` L ${px} ${py}`;
      } else {
        started = false;
      }
    }
    if (d) svg += `<path d="${d}" fill="none" stroke="var(--accent, #0f766e)" stroke-width="2.5" />`;
    svg += `<text x="${W - pad}" y="${H - pad + 18}" text-anchor="end" class="iknow-bar-label">${htmlEscape(meta.xlabel || 'x')}</text>`;
    svg += `<text x="${pad}" y="${pad - 8}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(meta.ylabel || 'y')}</text>`;
    svg += '</svg>';
    return wrapViz(svg, meta.caption || `y = ${expr}`);
  }

  function render3D(body, meta) {
    const W = 360, H = 300;
    const ox = 180, oy = 200, len = 120;
    const xEnd = [ox + len, oy + len * 0.3];
    const yEnd = [ox, oy - len];
    const zEnd = [ox - len * 0.7, oy + len * 0.3];
    let svg = svgOpen(W, H);
    svg += `<line x1="${ox}" y1="${oy}" x2="${xEnd[0]}" y2="${xEnd[1]}" class="iknow-axis" />`;
    svg += `<line x1="${ox}" y1="${oy}" x2="${yEnd[0]}" y2="${yEnd[1]}" class="iknow-axis" />`;
    svg += `<line x1="${ox}" y1="${oy}" x2="${zEnd[0]}" y2="${zEnd[1]}" class="iknow-axis" />`;
    svg += `<text x="${xEnd[0] + 6}" y="${xEnd[1] + 4}" class="iknow-bar-label">x</text>`;
    svg += `<text x="${yEnd[0] + 6}" y="${yEnd[1] - 4}" class="iknow-bar-label">y</text>`;
    svg += `<text x="${zEnd[0] - 6}" y="${zEnd[1] + 4}" class="iknow-bar-label">z</text>`;
    const shape = (meta.shape || '').toLowerCase();
    if (shape === 'cube' || shape === 'box') {
      const s = 60, dx = s * 0.5, dy = -s * 0.5;
      svg += `<rect x="${ox}" y="${oy - s}" width="${s}" height="${s}" class="iknow-object" fill="none" />`;
      svg += `<rect x="${ox + dx}" y="${oy - s + dy}" width="${s}" height="${s}" class="iknow-object" fill="none" />`;
      svg += wire(ox, oy - s, ox + dx, oy - s + dy);
      svg += wire(ox + s, oy - s, ox + s + dx, oy - s + dy);
      svg += wire(ox, oy, ox + dx, oy + dy);
      svg += wire(ox + s, oy, ox + s + dx, oy + dy);
    } else if (shape === 'sphere') {
      svg += `<circle cx="${ox}" cy="${oy - 40}" r="40" class="iknow-object" fill="none" />`;
      svg += `<ellipse cx="${ox}" cy="${oy - 40}" rx="40" ry="14" class="iknow-object" fill="none" />`;
    } else if (shape === 'cylinder') {
      svg += `<ellipse cx="${ox}" cy="${oy - 80}" rx="30" ry="10" class="iknow-object" fill="none" />`;
      svg += wire(ox - 30, oy - 80, ox - 30, oy);
      svg += wire(ox + 30, oy - 80, ox + 30, oy);
      svg += `<ellipse cx="${ox}" cy="${oy}" rx="30" ry="10" class="iknow-object" fill="none" />`;
    }
    svg += '</svg>';
    return wrapViz(svg, meta.caption || '3D coordinate system');
  }

  function renderGeometry(body, meta) {
    const shape = (meta.shape || meta.kind || '').toLowerCase();
    const W = 360, H = 260;
    let svg = svgOpen(W, H);
    if (shape === 'triangle' || shape === 'righttriangle') {
      const ax = 60, ay = 200, bx = 60, by = 60, cx = 260, cy = 200;
      svg += `<polygon points="${ax},${ay} ${bx},${by} ${cx},${cy}" class="iknow-object" fill="none" />`;
      svg += `<polyline points="${ax + 16},${ay} ${ax + 16},${ay - 16} ${ax},${ay - 16}" class="iknow-wire" fill="none" />`;
      svg += `<text x="${ax - 8}" y="${ay + 16}" class="iknow-bar-label">A</text>`;
      svg += `<text x="${bx - 8}" y="${by - 8}" class="iknow-bar-label">B</text>`;
      svg += `<text x="${cx + 8}" y="${cy + 16}" class="iknow-bar-label">C</text>`;
    } else if (shape === 'circle') {
      const cx = 180, cy = 130, r = 90;
      svg += `<circle cx="${cx}" cy="${cy}" r="${r}" class="iknow-object" fill="none" />`;
      svg += wire(cx, cy, cx + r, cy);
      svg += `<text x="${cx + r / 2}" y="${cy - 6}" class="iknow-bar-label">r</text>`;
      svg += `<circle cx="${cx}" cy="${cy}" r="3" class="iknow-object" />`;
    } else if (shape === 'angle') {
      const cx = 80, cy = 200;
      svg += wire(cx, cy, cx + 200, cy);
      svg += wire(cx, cy, cx + 120, cy - 140);
      svg += `<path d="M ${cx + 40} ${cy} A 40 40 0 0 0 ${cx + 40 * Math.cos(-Math.PI / 3)} ${cy + 40 * Math.sin(-Math.PI / 3)}" class="iknow-wire" fill="none" />`;
      svg += `<text x="${cx + 30}" y="${cy - 20}" class="iknow-bar-label">θ</text>`;
    }
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Geometry diagram');
  }

  function renderAtom(body, meta) {
    const W = 320, H = 320, cx = 160, cy = 160;
    const shells = parseInt(meta.shells) || 2;
    const electrons = parseInt(meta.electrons) || 8;
    const element = meta.element || '';
    let svg = svgOpen(W, H);
    svg += `<circle cx="${cx}" cy="${cy}" r="18" class="iknow-object" fill="var(--accent-light)" />`;
    svg += `<text x="${cx}" y="${cy + 5}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(element)}</text>`;
    const shellRadii = [];
    for (let i = 1; i <= shells; i++) {
      const r = 40 + i * 40;
      shellRadii.push(r);
      svg += `<circle cx="${cx}" cy="${cy}" r="${r}" class="iknow-wire" fill="none" />`;
    }
    let placed = 0;
    for (let i = 0; i < shells && placed < electrons; i++) {
      const capacity = 2 * (i + 1) * (i + 1);
      const count = Math.min(capacity, electrons - placed);
      const r = shellRadii[i];
      for (let j = 0; j < count; j++) {
        const ang = (j / count) * Math.PI * 2 - Math.PI / 2;
        svg += `<circle cx="${cx + r * Math.cos(ang)}" cy="${cy + r * Math.sin(ang)}" r="5" class="iknow-object" fill="var(--accent, #0f766e)" />`;
      }
      placed += count;
    }
    svg += '</svg>';
    return wrapViz(svg, meta.caption || (element ? `${element} atom` : 'Atom structure'));
  }

  function renderMolecule(body, meta) {
    const lines = body.split('\n').map((l) => l.trim()).filter((l) => l);
    const center = (meta.center || lines[0] || 'C').trim();
    const bonded = (meta.atoms ? meta.atoms.split(',') : lines.slice(1)).map((s) => s.trim()).filter(Boolean);
    const W = 320, H = 260, cx = 160, cy = 130, R = 80;
    let svg = svgOpen(W, H);
    const n = bonded.length || 1;
    bonded.forEach((el, i) => {
      const ang = (i / n) * Math.PI * 2 - Math.PI / 2;
      const ax = cx + R * Math.cos(ang);
      const ay = cy + R * Math.sin(ang);
      svg += `<line x1="${cx}" y1="${cy}" x2="${ax}" y2="${ay}" class="iknow-wire" />`;
      svg += `<circle cx="${ax}" cy="${ay}" r="16" class="iknow-object" fill="var(--accent-light)" />`;
      svg += `<text x="${ax}" y="${ay + 5}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(el)}</text>`;
    });
    svg += `<circle cx="${cx}" cy="${cy}" r="20" class="iknow-object" fill="var(--accent, #0f766e)" />`;
    svg += `<text x="${cx}" y="${cy + 6}" text-anchor="middle" class="iknow-bar-label" fill="white">${htmlEscape(center)}</text>`;
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Molecule');
  }

  function renderCell(body, meta) {
    const type = (meta.type || 'animal').toLowerCase();
    const W = 320, H = 300;
    let svg = svgOpen(W, H);
    if (type === 'plant') {
      svg += `<rect x="40" y="20" width="240" height="260" rx="18" class="iknow-wire" fill="none" />`;
    }
    svg += `<ellipse cx="160" cy="150" rx="120" ry="130" class="iknow-object" fill="none" />`;
    svg += `<circle cx="160" cy="150" r="34" class="iknow-object" fill="var(--accent-light)" />`;
    svg += `<text x="160" y="155" text-anchor="middle" class="iknow-bar-label">Nucleus</text>`;
    svg += `<ellipse cx="95" cy="90" rx="22" ry="12" class="iknow-object" fill="none" />`;
    svg += `<text x="95" y="94" text-anchor="middle" class="iknow-bar-label" font-size="9">Mito</text>`;
    if (type === 'plant') {
      svg += `<rect x="210" y="80" width="26" height="40" rx="4" class="iknow-object" fill="none" />`;
      svg += `<text x="223" y="105" text-anchor="middle" class="iknow-bar-label" font-size="9">Chloro</text>`;
    }
    svg += '</svg>';
    return wrapViz(svg, meta.caption || (type === 'plant' ? 'Plant cell' : 'Animal cell'));
  }

  function renderLayers(body, meta) {
    const W = 320, H = 320, cx = 160, cy = 160;
    const layers = [
      { r: 130, label: 'Crust', color: '#d97706' },
      { r: 100, label: 'Mantle', color: '#dc2626' },
      { r: 70, label: 'Outer core', color: '#f59e0b' },
      { r: 40, label: 'Inner core', color: '#fbbf24' },
    ];
    let svg = svgOpen(W, H);
    layers.forEach((l) => {
      svg += `<circle cx="${cx}" cy="${cy}" r="${l.r}" fill="${l.color}" opacity="0.25" />`;
      svg += `<circle cx="${cx}" cy="${cy}" r="${l.r}" class="iknow-wire" fill="none" />`;
      svg += `<text x="${cx}" y="${cy - l.r + 14}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(l.label)}</text>`;
    });
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Earth layers');
  }

  function renderCycle(body, meta) {
    const stages = body.split('\n').map((l) => l.trim()).filter((l) => l);
    const W = 340, H = 300, cx = 170, cy = 150, R = 100;
    let svg = svgOpen(W, H);
    const n = stages.length || 4;
    stages.forEach((s, i) => {
      const ang = (i / n) * Math.PI * 2 - Math.PI / 2;
      const x = cx + R * Math.cos(ang);
      const y = cy + R * Math.sin(ang);
      svg += `<circle cx="${x}" cy="${y}" r="26" class="iknow-object" fill="var(--accent-light)" />`;
      svg += `<text x="${x}" y="${y + 4}" text-anchor="middle" class="iknow-bar-label">${htmlEscape(s)}</text>`;
      const midAng = ang + (Math.PI * 2 / n) / 2;
      svg += `<text x="${cx + R * Math.cos(midAng)}" y="${cy + R * Math.sin(midAng)}" text-anchor="middle" class="iknow-bar-label" font-size="14">→</text>`;
    });
    svg += '</svg>';
    return wrapViz(svg, meta.caption || 'Cycle');
  }

  function renderDiagram(body, meta) {
    const kind = (meta.kind || '').toLowerCase();
    if (kind === 'meeting' || kind === 'separating') return renderMeeting(body, meta);
    if (kind === 'slope' || kind === 'incline' || kind === 'plane') return renderIncline(body, meta);
    if (kind === 'freebody' || kind === 'forces' || kind === 'fbd') return renderFreeBody(body, meta);
    if (kind === 'projectile' || kind === 'rocket') return renderProjectile(body, meta);
    if (kind === 'axes' || kind === 'graph') return renderAxes(body, meta);
    if (kind === 'numberline') return renderNumberLine(body, meta);
    if (kind === 'circuit') return renderCircuit(body, meta);
    if (kind === 'function' || kind === 'curve') return renderFunction(body, meta);
    if (kind === '3d' || kind === 'three' || kind === 'axes3d') return render3D(body, meta);
    if (kind === 'geometry' || kind === 'triangle' || kind === 'circle' || kind === 'angle') return renderGeometry(body, meta);
    if (kind === 'atom' || kind === 'atomic') return renderAtom(body, meta);
    if (kind === 'molecule' || kind === 'bonding') return renderMolecule(body, meta);
    if (kind === 'cell') return renderCell(body, meta);
    if (kind === 'layers' || kind === 'earth') return renderLayers(body, meta);
    if (kind === 'cycle') return renderCycle(body, meta);
    return renderAxes(body, meta);
  }

  function parseBlock(block, language) {
    const lines = block.split('\n');
    const first = lines[0].trim();
    const hasKeyValues = first.includes('=');
    const isCommentMeta = first.startsWith('//');
    const meta = hasKeyValues || isCommentMeta ? parseMeta(first) : {};
    const body = (hasKeyValues || isCommentMeta) ? lines.slice(1).join('\n') : block;
    switch (language) {
      case 'iknow-table':
        return renderTable(body, meta);
      case 'iknow-chart':
        return renderBarChart(body, meta);
      case 'iknow-pie':
        return renderPieChart(body, meta);
      case 'iknow-diagram':
        return renderDiagram(body, meta);
      default:
        return '';
    }
  }

  function processRichContent(html) {
    if (!html || typeof html !== 'string') return html;
    const fences = ['iknow-table', 'iknow-chart', 'iknow-pie', 'iknow-diagram'];
    let out = html;
    fences.forEach((lang) => {
      const re = new RegExp(`<pre><code class="language-${lang}">([\\s\\S]*?)</code></pre>`, 'g');
      out = out.replace(re, (_m, code) => {
        const decoded = code
          .replace(/&lt;/g, '<')
          .replace(/&gt;/g, '>')
          .replace(/&amp;/g, '&')
          .replace(/&quot;/g, '"');
        return parseBlock(decoded, lang);
      });
    });
    return out;
  }

  global.iKnowRichContent = { processRichContent };
})(typeof window !== 'undefined' ? window : globalThis);
