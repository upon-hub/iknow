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
      case 'iknow-figure':
        return renderFigure(body, meta);
      default:
        return '';
    }
  }

  function processRichContent(html) {
    if (!html || typeof html !== 'string') return html;
    const fences = ['iknow-table', 'iknow-chart', 'iknow-pie', 'iknow-diagram', 'iknow-figure'];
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

  // ---- Interactive figures -------------------------------------------------
  // Teachable-Figures-style loop: predict → try → observe → explain → transfer.
  // Each figure is rendered once as a self-contained HTML string; interactivity is
  // driven by a delegated event listener (wired in index.html) that calls
  // handleFigureEvent below. One model (figureModels[id]) is the single source of
  // truth — the SVG, readouts, and correctness checks all derive from it.

  let figureSeq = 0;
  const figureModels = {};

  function buildWaveSvg(A, f) {
    const W = 420, H = 170, cy = 85;
    const ampPx = A * 18;
    const cycles = f * 2; // show 2 full wavelengths at f = 1 Hz
    let d = '';
    const N = 200;
    for (let i = 0; i <= N; i++) {
      const x = (W / N) * i;
      const y = cy - ampPx * Math.sin((2 * Math.PI * cycles * x) / W);
      d += (i === 0 ? 'M' : 'L') + ' ' + x.toFixed(2) + ' ' + y.toFixed(2);
    }
    const crestX = W / (8 * f);
    const lambdaPx = W / (2 * f);
    const wy = H - 18;
    let svg = svgOpen(W, H);
    svg += `<line x1="0" y1="${cy}" x2="${W}" y2="${cy}" class="iknow-axis" stroke-dasharray="4,4" />`;
    svg += `<path d="${d}" fill="none" stroke="var(--accent, #0f766e)" stroke-width="2.5" />`;
    svg += `<line x1="${crestX}" y1="${cy}" x2="${crestX}" y2="${cy - ampPx}" stroke="#d97706" stroke-width="2" />`;
    svg += `<text x="${crestX + 6}" y="${cy - ampPx / 2}" class="iknow-bar-label" fill="#d97706">A</text>`;
    svg += `<line x1="0" y1="${wy}" x2="${lambdaPx}" y2="${wy}" stroke="#7c3aed" stroke-width="2" />`;
    svg += `<text x="${lambdaPx / 2}" y="${wy - 6}" text-anchor="middle" class="iknow-bar-label" fill="#7c3aed">λ</text>`;
    svg += '</svg>';
    return svg;
  }

  function waveReadout(v, f) {
    const lam = v / f;
    const T = 1 / f;
    return `Wavelength λ = ${lam.toFixed(2)} m &nbsp;·&nbsp; Period T = ${T.toFixed(2)} s`;
  }

  function buildWaveFigure(meta) {
    const v = parseFloat(meta.speed) || 3;
    const id = 'iknow-fig-' + (++figureSeq);
    const A0 = 1.5, f0 = 1.5;
    figureModels[id] = { kind: 'wave', v: v, A: A0, f: f0 };
    return `<div class="iknow-figure" id="${id}" data-figure-kind="wave">` +
      `<div class="iknow-figure-svg">${buildWaveSvg(A0, f0)}</div>` +
      `<div class="iknow-figure-controls gated">` +
        `<label>Amplitude <span class="iknow-figure-val" data-val="A">${A0.toFixed(1)} cm</span></label>` +
        `<input type="range" data-param="A" min="0.5" max="4" step="0.1" value="${A0}" aria-label="Amplitude" disabled />` +
        `<label>Frequency <span class="iknow-figure-val" data-val="f">${f0.toFixed(1)} Hz</span></label>` +
        `<input type="range" data-param="f" min="0.5" max="4" step="0.1" value="${f0}" aria-label="Frequency" disabled />` +
      `</div>` +
      `<div class="iknow-figure-readout">${waveReadout(v, f0)}</div>` +
      `<div class="iknow-figure-predict">` +
        `<div class="iknow-figure-q">Predict: if you <strong>increase the frequency</strong>, the wavelength will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-predict="longer">get longer</button>` +
          `<button data-predict="shorter">get shorter</button>` +
          `<button data-predict="same">stay the same</button>` +
        `</div>` +
      `</div>` +
      `<div class="iknow-figure-feedback hidden"></div>` +
      `<div class="iknow-figure-transfer hidden">` +
        `<div class="iknow-figure-q">Now predict: if the wave <strong>speed doubles</strong> (tighter string) at the same frequency, the wavelength will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-transfer="longer">get longer</button>` +
          `<button data-transfer="shorter">get shorter</button>` +
          `<button data-transfer="same">stay the same</button>` +
        `</div>` +
        `<div class="iknow-figure-feedback2 hidden"></div>` +
      `</div>` +
      `<div class="iknow-figure-caption">${htmlEscape(meta.caption || 'Transverse wave on a string — drag the sliders and watch λ and T respond.')}</div>` +
    `</div>`;
  }

  function renderFigure(body, meta) {
    const kind = (meta.kind || 'wave').toLowerCase();
    if (kind === 'wave') return buildWaveFigure(meta);
    if (kind === 'force' || kind === 'incline' || kind === 'fbd' || kind === 'slope') return buildForceFigure(meta);
    if (kind === 'circuit' || kind === 'electricity' || kind === 'ohm') return buildCircuitFigure(meta);
    if (kind === 'power' || kind === 'energy') return buildPowerFigure(meta);
    if (kind === 'body' || kind === 'anatomy' || kind === 'heart') return buildBodyFigure(meta);
    if (kind === 'meeting' || kind === 'speed' || kind === 'motion' || kind === 'distance') return buildMeetingFigure(meta);
    return '';
  }

  // ---- Force: block on an incline (mass + angle sliders) -------------------
  function buildForceSvg(m, angle) {
    const W = 340, H = 240, g = 9.8;
    const rad = (angle * Math.PI) / 180;
    const base = 50, topY = 30, len = 240;
    const bottomRightX = base + len * Math.cos(rad);
    const bottomY = topY + len * Math.sin(rad);
    const midX = (base + bottomRightX) / 2;
    const midY = (topY + bottomY) / 2;
    const blockSize = 18 + m * 3;
    const nx = midX - (blockSize / 2) * Math.sin(rad);
    const ny = midY + (blockSize / 2) * Math.cos(rad);
    const wScale = Math.min(70, 12 + m * g * 0.4);
    const nScale = Math.min(64, m * g * Math.cos(rad) * 0.5);
    const fScale = Math.min(64, m * g * Math.sin(rad) * 0.5);
    let svg = svgOpen(W, H);
    svg += `<path d="M ${base} ${bottomY} L ${bottomRightX} ${topY} L ${bottomRightX} ${bottomY} Z" class="iknow-slope-plane" />`;
    svg += `<rect x="${nx}" y="${ny - blockSize}" width="${blockSize}" height="${blockSize}" transform="rotate(${angle}, ${nx}, ${ny})" class="iknow-object" />`;
    svg += arrow(nx, ny, nx, ny + wScale, '#374151', 'W=mg');
    svg += arrow(nx, ny, nx - nScale * Math.sin(rad), ny - nScale * Math.cos(rad), '#7c3aed', 'N');
    svg += arrow(nx, ny, nx - fScale * Math.cos(rad), ny + fScale * Math.sin(rad), '#db2777', 'F');
    svg += `<text x="${base + 12}" y="${bottomY - 6}" class="iknow-bar-label">${angle}°</text>`;
    svg += '</svg>';
    return svg;
  }

  function forceReadout(m, angle) {
    const g = 9.8, rad = (angle * Math.PI) / 180;
    const F = m * g * Math.sin(rad);
    const a = g * Math.sin(rad);
    return `Net force F = m·g·sinθ = ${F.toFixed(1)} N &nbsp;·&nbsp; acceleration a = g·sinθ = ${a.toFixed(2)} m/s²`;
  }

  function buildForceFigure(meta) {
    const id = 'iknow-fig-' + (++figureSeq);
    const m0 = 5, a0 = 30;
    figureModels[id] = { kind: 'force', m: m0, angle: a0, g: 9.8 };
    return `<div class="iknow-figure" id="${id}" data-figure-kind="force">` +
      `<div class="iknow-figure-svg">${buildForceSvg(m0, a0)}</div>` +
      `<div class="iknow-figure-controls gated">` +
        `<label>Mass <span class="iknow-figure-val" data-val="m">${m0} kg</span></label>` +
        `<input type="range" data-param="m" min="1" max="10" step="0.5" value="${m0}" aria-label="Mass" disabled />` +
        `<label>Slope angle <span class="iknow-figure-val" data-val="angle">${a0}°</span></label>` +
        `<input type="range" data-param="angle" min="5" max="60" step="1" value="${a0}" aria-label="Slope angle" disabled />` +
      `</div>` +
      `<div class="iknow-figure-readout">${forceReadout(m0, a0)}</div>` +
      `<div class="iknow-figure-predict">` +
        `<div class="iknow-figure-q">Predict: if I <strong>double the mass</strong> (same slope), the block's acceleration down the slope will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-predict="increase">increase</button>` +
          `<button data-predict="same">stay the same</button>` +
          `<button data-predict="decrease">decrease</button>` +
        `</div>` +
      `</div>` +
      `<div class="iknow-figure-feedback hidden"></div>` +
      `<div class="iknow-figure-transfer hidden">` +
        `<div class="iknow-figure-q">Now: if I make the slope <strong>steeper</strong> (bigger angle, same mass), the acceleration will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-transfer="increase">increase</button>` +
          `<button data-transfer="same">stay the same</button>` +
          `<button data-transfer="decrease">decrease</button>` +
        `</div>` +
        `<div class="iknow-figure-feedback2 hidden"></div>` +
      `</div>` +
      `<div class="iknow-figure-caption">${htmlEscape(meta.caption || 'Block on an incline — drag mass and angle, watch the net force and acceleration.')}</div>` +
    `</div>`;
  }

  // ---- Electricity: Ohm law (voltage + resistance sliders) -----------------
  function buildCircuitSvg(V, R) {
    const W = 420, H = 200;
    const leftX = 60, rightX = 360, topY = 60, bottomY = 160;
    const midX = (leftX + rightX) / 2;
    let svg = svgOpen(W, H);
    svg += batterySymbol(leftX, (topY + bottomY) / 2, true);
    svg += componentSymbol('resistor', midX, topY);
    svg += componentSymbol('ammeter', rightX, (topY + bottomY) / 2);
    svg += wire(leftX, topY, rightX, topY);
    svg += wire(rightX, topY, rightX, bottomY);
    svg += wire(rightX, bottomY, leftX, bottomY);
    svg += wire(leftX, topY, leftX, bottomY);
    svg += `<text x="${midX}" y="${topY + 28}" text-anchor="middle" class="iknow-bar-label">R = ${R} Ω</text>`;
    svg += `<text x="${leftX}" y="${(topY + bottomY) / 2 + 28}" text-anchor="middle" class="iknow-bar-label">${V} V</text>`;
    svg += '</svg>';
    return svg;
  }

  function circuitReadout(V, R) {
    const I = V / R;
    return `Current I = V ÷ R = ${I.toFixed(2)} A`;
  }

  function buildCircuitFigure(meta) {
    const id = 'iknow-fig-' + (++figureSeq);
    const V0 = 12, R0 = 6;
    figureModels[id] = { kind: 'circuit', V: V0, R: R0 };
    return `<div class="iknow-figure" id="${id}" data-figure-kind="circuit">` +
      `<div class="iknow-figure-svg">${buildCircuitSvg(V0, R0)}</div>` +
      `<div class="iknow-figure-controls gated">` +
        `<label>Voltage <span class="iknow-figure-val" data-val="V">${V0} V</span></label>` +
        `<input type="range" data-param="V" min="6" max="24" step="1" value="${V0}" aria-label="Voltage" disabled />` +
        `<label>Resistance <span class="iknow-figure-val" data-val="R">${R0} Ω</span></label>` +
        `<input type="range" data-param="R" min="1" max="20" step="0.5" value="${R0}" aria-label="Resistance" disabled />` +
      `</div>` +
      `<div class="iknow-figure-readout">${circuitReadout(V0, R0)}</div>` +
      `<div class="iknow-figure-predict">` +
        `<div class="iknow-figure-q">Predict: if I <strong>increase the resistance</strong> (same voltage), the current will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-predict="increase">increase</button>` +
          `<button data-predict="decrease">decrease</button>` +
          `<button data-predict="same">stay the same</button>` +
        `</div>` +
      `</div>` +
      `<div class="iknow-figure-feedback hidden"></div>` +
      `<div class="iknow-figure-transfer hidden">` +
        `<div class="iknow-figure-q">Now: if I <strong>double the voltage</strong> (same resistance), the current will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-transfer="double">double</button>` +
          `<button data-transfer="half">halve</button>` +
          `<button data-transfer="same">stay the same</button>` +
        `</div>` +
        `<div class="iknow-figure-feedback2 hidden"></div>` +
      `</div>` +
      `<div class="iknow-figure-caption">${htmlEscape(meta.caption || 'Series circuit — drag voltage and resistance, read the current on the ammeter.')}</div>` +
    `</div>`;
  }

  // ---- Power: P = V × I (voltage + current sliders) -------------------------
  function buildPowerSvg(V, I) {
    const W = 300, H = 220, cx = 150, cy = 105;
    const P = V * I;
    const glow = Math.min(1, P / 120);
    let svg = svgOpen(W, H);
    svg += `<circle cx="${cx}" cy="${cy}" r="${40 + glow * 55}" fill="#fbbf24" opacity="${0.12 + glow * 0.5}" />`;
    svg += `<circle cx="${cx}" cy="${cy}" r="26" class="iknow-object" fill="${glow > 0.5 ? '#fde68a' : '#e5e7eb'}" />`;
    svg += `<line x1="${cx - 8}" y1="${cy - 8}" x2="${cx + 8}" y2="${cy + 8}" class="iknow-wire" />`;
    svg += `<line x1="${cx - 8}" y1="${cy + 8}" x2="${cx + 8}" y2="${cy - 8}" class="iknow-wire" />`;
    svg += `<text x="${cx}" y="${cy + 60}" text-anchor="middle" class="iknow-bar-label">V = ${V} V · I = ${I} A</text>`;
    svg += '</svg>';
    return svg;
  }

  function powerReadout(V, I) {
    return `Power P = V × I = ${(V * I).toFixed(1)} W`;
  }

  function buildPowerFigure(meta) {
    const id = 'iknow-fig-' + (++figureSeq);
    const V0 = 12, I0 = 2;
    figureModels[id] = { kind: 'power', V: V0, I: I0 };
    return `<div class="iknow-figure" id="${id}" data-figure-kind="power">` +
      `<div class="iknow-figure-svg">${buildPowerSvg(V0, I0)}</div>` +
      `<div class="iknow-figure-controls gated">` +
        `<label>Voltage <span class="iknow-figure-val" data-val="V">${V0} V</span></label>` +
        `<input type="range" data-param="V" min="0" max="24" step="1" value="${V0}" aria-label="Voltage" disabled />` +
        `<label>Current <span class="iknow-figure-val" data-val="I">${I0} A</span></label>` +
        `<input type="range" data-param="I" min="0" max="10" step="0.5" value="${I0}" aria-label="Current" disabled />` +
      `</div>` +
      `<div class="iknow-figure-readout">${powerReadout(V0, I0)}</div>` +
      `<div class="iknow-figure-predict">` +
        `<div class="iknow-figure-q">Predict: if I <strong>double the current</strong> (same voltage), the power will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-predict="double">double</button>` +
          `<button data-predict="quadruple">quadruple</button>` +
          `<button data-predict="same">stay the same</button>` +
        `</div>` +
      `</div>` +
      `<div class="iknow-figure-feedback hidden"></div>` +
      `<div class="iknow-figure-transfer hidden">` +
        `<div class="iknow-figure-q">Now: if I <strong>double BOTH</strong> voltage and current, the power will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-transfer="double">double</button>` +
          `<button data-transfer="quadruple">quadruple</button>` +
          `<button data-transfer="same">stay the same</button>` +
        `</div>` +
        `<div class="iknow-figure-feedback2 hidden"></div>` +
      `</div>` +
      `<div class="iknow-figure-caption">${htmlEscape(meta.caption || 'Electrical power — the bulb brightness shows P = V × I.')}</div>` +
    `</div>`;
  }

  // ---- Body: 3D heart anatomy (yaw + pitch + cutaway sliders) --------------
  // Hand-rolled 3D: vertices + faces, yaw/pitch rotation, weak-perspective
  // projection, painter's-algorithm depth sort, face shading via surface normal
  // vs a fixed light direction. Red/pink muscle tones outside, darker red for
  // inner chamber walls. Cutaway slider hides near-side faces to reveal the
  // four labelled chambers.
  function _heartMesh() {
    // Build a closed, recognisable heart from two stacked ellipsoids:
    //  - upper (atria): wider, shorter, left/right lobed
    //  - lower (ventricles): tapered to a point (apex) at the bottom.
    // Vertices are in a right-handed coord system: +X right, +Y up, +Z toward viewer.
    const verts = [];
    const faces = [];
    const LAT = 10; // latitude bands
    const LON = 14; // longitude slices
    function ellipsoid(cx, cy, cz, rx, ry, rz, yOff, label, isInner) {
      const base = verts.length;
      for (let i = 0; i <= LAT; i++) {
        const theta = (i / LAT) * Math.PI; // 0..PI (top..bottom)
        const st = Math.sin(theta), ct = Math.cos(theta);
        for (let j = 0; j <= LON; j++) {
          const phi = (j / LON) * 2 * Math.PI;
          verts.push([
            cx + rx * st * Math.cos(phi),
            cy + ry * ct + yOff,
            cz + rz * st * Math.sin(phi),
          ]);
        }
      }
      const w = LON + 1;
      for (let i = 0; i < LAT; i++) {
        for (let j = 0; j < LON; j++) {
          const a = base + i * w + j;
          const b = base + i * w + j + 1;
          const c = base + (i + 1) * w + j + 1;
          const d = base + (i + 1) * w + j;
          // Mark front-facing (near-side, +Z) faces for cutaway hiding.
          const cz2 = (verts[a][2] + verts[b][2] + verts[c][2] + verts[d][2]) / 4;
          faces.push({
            idx: [a, b, c, d],
            near: cz2 > 0.15,
            inner: !!isInner,
            region: label || 'muscle',
          });
        }
      }
    }

    // Outer heart surface: two merged ellipsoids (atria above, ventricles below).
    // Atria: two lobes sitting on top (left/right), slightly squashed vertically.
    ellipsoid(-14, 0, 0, 26, 22, 26, 16, 'atria', false);
    ellipsoid(14, 0, 0, 26, 22, 26, 16, 'atria', false);
    // Ventricles: one big tapered body below, narrowing to the apex.
    ellipsoid(0, 0, 0, 34, 44, 30, -18, 'ventricle', false);

    // Inner chamber walls (darker red) — four small ellipsoids inside.
    // Right atrium (upper-right from viewer's perspective = +X when yaw=0).
    ellipsoid(16, 0, 4, 12, 14, 12, 18, 'RA', true);
    // Left atrium.
    ellipsoid(-16, 0, 4, 12, 14, 12, 18, 'LA', true);
    // Right ventricle (lower right).
    ellipsoid(14, 0, -2, 13, 18, 13, -14, 'RV', true);
    // Left ventricle (lower left, thicker wall = slightly larger).
    ellipsoid(-14, 0, -2, 14, 20, 14, -16, 'LV', true);

    // Aorta stub: a short cylinder/arch rising from the top centre.
    const aortaBase = verts.length;
    const aSegs = 8, aRings = 3;
    for (let r = 0; r <= aRings; r++) {
      const yy = 44 + r * 10;
      for (let s = 0; s <= aSegs; s++) {
        const phi = (s / aSegs) * 2 * Math.PI;
        verts.push([8 * Math.cos(phi), yy, 8 * Math.sin(phi)]);
      }
    }
    for (let r = 0; r < aRings; r++) {
      for (let s = 0; s < aSegs; s++) {
        const a = aortaBase + r * (aSegs + 1) + s;
        const b = aortaBase + r * (aSegs + 1) + s + 1;
        const c = aortaBase + (r + 1) * (aSegs + 1) + s + 1;
        const d = aortaBase + (r + 1) * (aSegs + 1) + s;
        faces.push({ idx: [a, b, c, d], near: false, inner: false, region: 'aorta' });
      }
    }

    return { verts, faces };
  }

  // Label anchor points in 3D (projected alongside vertices).
  function _heartLabels() {
    return [
      { text: 'Right atrium', p: [20, 14, 6] },
      { text: 'Left atrium', p: [-20, 14, 6] },
      { text: 'Right ventricle', p: [18, -12, 4] },
      { text: 'Left ventricle', p: [-18, -14, 4] },
      { text: 'Aorta', p: [2, 62, 4] },
    ];
  }

  function _rotate(v, yaw, pitch) {
    // yaw about Y, pitch about X
    const cy = Math.cos(yaw), sy = Math.sin(yaw);
    const x1 = v[0] * cy + v[2] * sy;
    const z1 = -v[0] * sy + v[2] * cy;
    const y1 = v[1];
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    const y2 = y1 * cp - z1 * sp;
    const z2 = y1 * sp + z1 * cp;
    return [x1, y2, z2];
  }

  function buildBodySvg(yawDeg, pitchDeg, cut) {
    const yaw = (yawDeg * Math.PI) / 180;
    const pitch = (pitchDeg * Math.PI) / 180;
    const W = 360, H = 340;
    const cx = W / 2, cy = H / 2 + 10;
    const focal = 260;
    const light = _rotate([-0.3, 0.5, 0.8], yaw, pitch);
    const llen = Math.hypot(light[0], light[1], light[2]) || 1;
    light[0] /= llen; light[1] /= llen; light[2] /= llen;

    const mesh = _heartMesh();
    const rv = mesh.verts.map((v) => _rotate(v, yaw, pitch));

    // Project each rotated vertex to screen coords (weak perspective).
    const proj = rv.map((v) => {
      const s = focal / (focal + v[2]);
      return [cx + v[0] * s, cy - v[1] * s, v[2], s];
    });

    // Compute face data: centroid z, normal, shading.
    const fdata = mesh.faces.map((f) => {
      const p = f.idx.map((i) => rv[i]);
      const cz = (p[0][2] + p[1][2] + p[2][2] + p[3][2]) / 4;
      // Normal via cross product of two edges.
      const e1 = [p[1][0] - p[0][0], p[1][1] - p[0][1], p[1][2] - p[0][2]];
      const e2 = [p[2][0] - p[0][0], p[2][1] - p[0][1], p[2][2] - p[0][2]];
      let nx = e1[1] * e2[2] - e1[2] * e2[1];
      let ny = e1[2] * e2[0] - e1[0] * e2[2];
      let nz = e1[0] * e2[1] - e1[1] * e2[0];
      const nl = Math.hypot(nx, ny, nz) || 1;
      nx /= nl; ny /= nl; nz /= nl;
      const dot = Math.max(0, nx * light[0] + ny * light[1] + nz * light[2]);
      return { f, cz, nx, ny, nz, dot };
    });

    // Painter's algorithm: sort back-to-front (largest z = furthest first).
    fdata.sort((a, b) => b.cz - a.cz);

    let svg = svgOpen(W, H);
    svg += `<rect x="0" y="0" width="${W}" height="${H}" fill="#fff" />`;

    for (const fd of fdata) {
      const f = fd.f;
      // Cutaway: hide near-side faces of outer muscle to reveal interior.
      if (cut > 0 && f.near && !f.inner) continue;
      // Also hide near-side inner faces partially so far chambers show through.
      if (cut > 0.5 && f.near && f.inner) continue;

      const pts = f.idx.map((i) => `${proj[i][0].toFixed(1)},${proj[i][1].toFixed(1)}`);
      // Base colour by region.
      let base;
      if (f.inner) {
        base = [168, 48, 52]; // medium red for inner chamber walls (readable against muscle)
      } else if (f.region === 'aorta') {
        base = [210, 110, 95];
      } else {
        base = [205, 62, 72]; // red/pink muscle
      }
      // Shade: ambient + diffuse (raised floor so the model never goes near-black).
      const shade = 0.52 + 0.48 * fd.dot;
      const r = Math.round(base[0] * shade);
      const g = Math.round(base[1] * shade);
      const b = Math.round(base[2] * shade);
      const fill = `rgb(${r},${g},${b})`;
      const stroke = f.inner ? 'rgba(60,8,12,0.5)' : 'rgba(80,15,20,0.4)';
      svg += `<polygon points="${pts.join(' ')}" fill="${fill}" stroke="${stroke}" stroke-width="0.5" />`;
    }

    // Project and draw labels.
    const labels = _heartLabels();
    for (const lb of labels) {
      const rp = _rotate(lb.p, yaw, pitch);
      const s = focal / (focal + rp[2]);
      const lx = cx + rp[0] * s;
      const ly = cy - rp[1] * s;
      svg += `<circle cx="${lx.toFixed(1)}" cy="${ly.toFixed(1)}" r="2.5" fill="#1b1c1e" />`;
      svg += `<text x="${(lx + 5).toFixed(1)}" y="${(ly + 3).toFixed(1)}" class="iknow-bar-label" font-size="10" font-weight="600">${htmlEscape(lb.text)}</text>`;
    }

    svg += '</svg>';
    return svg;
  }

  function bodyReadout(yaw, pitch, cut) {
    const cutDesc = cut > 0 ? `cutaway ${Math.round(cut * 100)}%` : 'no cutaway';
    return `Yaw ${yaw}° · Pitch ${pitch}° · ${cutDesc} — rotate to see the chambers; increase cutaway to reveal the interior walls.`;
  }

  function buildBodyFigure(meta) {
    const id = 'iknow-fig-' + (++figureSeq);
    const yaw0 = 0, pitch0 = 0, cut0 = 0;
    figureModels[id] = { kind: 'body', yaw: yaw0, pitch: pitch0, cut: cut0 };
    return `<div class="iknow-figure" id="${id}" data-figure-kind="body">` +
      `<div class="iknow-figure-svg">${buildBodySvg(yaw0, pitch0, cut0)}</div>` +
      `<div class="iknow-figure-controls gated">` +
        `<label>Yaw (rotate) <span class="iknow-figure-val" data-val="yaw">${yaw0}°</span></label>` +
        `<input type="range" data-param="yaw" min="0" max="360" step="1" value="${yaw0}" aria-label="Yaw" disabled />` +
        `<label>Pitch (tilt) <span class="iknow-figure-val" data-val="pitch">${pitch0}°</span></label>` +
        `<input type="range" data-param="pitch" min="-60" max="60" step="1" value="${pitch0}" aria-label="Pitch" disabled />` +
        `<label>Cutaway <span class="iknow-figure-val" data-val="cut">${Math.round(cut0 * 100)}%</span></label>` +
        `<input type="range" data-param="cut" min="0" max="1" step="0.01" value="${cut0}" aria-label="Cutaway" disabled />` +
      `</div>` +
      `<div class="iknow-figure-readout">${bodyReadout(yaw0, pitch0, cut0)}</div>` +
      `<div class="iknow-figure-predict">` +
        `<div class="iknow-figure-q">Predict: which chamber <strong>pumps blood to the lungs</strong> (pulmonary circulation)?</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-predict="rv">Right ventricle</button>` +
          `<button data-predict="lv">Left ventricle</button>` +
          `<button data-predict="both">Both</button>` +
        `</div>` +
      `</div>` +
      `<div class="iknow-figure-feedback hidden"></div>` +
      `<div class="iknow-figure-transfer hidden">` +
        `<div class="iknow-figure-q">Now: which chamber has the <strong>thickest wall</strong> (it pumps to the whole body)?</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-transfer="lv">Left ventricle</button>` +
          `<button data-transfer="rv">Right ventricle</button>` +
          `<button data-transfer="ra">Right atrium</button>` +
        `</div>` +
        `<div class="iknow-figure-feedback2 hidden"></div>` +
      `</div>` +
      `<div class="iknow-figure-caption">${htmlEscape(meta.caption || '3D heart anatomy — rotate with yaw/pitch and drag cutaway to reveal the four chambers.')}</div>` +
    `</div>`;
  }

  // ---- Math/speed: two objects meeting (speed sliders) ----------------------
  function buildMeetingSvg(d, vA, vB) {
    const W = 400, H = 150, pad = 40;
    const lineW = W - 2 * pad;
    const t = d / (vA + vB);
    const meetX = pad + ((vA * t) / d) * lineW;
    let svg = svgOpen(W, H);
    svg += `<line x1="${pad}" y1="90" x2="${W - pad}" y2="90" class="iknow-axis" />`;
    svg += `<circle cx="${pad}" cy="90" r="13" class="iknow-object" fill="#0f766e" />`;
    svg += `<text x="${pad}" y="94" text-anchor="middle" fill="white" class="iknow-bar-label">A</text>`;
    svg += arrow(pad + 18, 62, pad + 18 + Math.min(60, 8 + vA * 5), 62, '#0f766e', 'v_A');
    svg += `<circle cx="${W - pad}" cy="90" r="13" class="iknow-object" fill="#7c3aed" />`;
    svg += `<text x="${W - pad}" y="94" text-anchor="middle" fill="white" class="iknow-bar-label">B</text>`;
    svg += arrow(W - pad - 18, 62, W - pad - 18 - Math.min(60, 8 + vB * 5), 62, '#7c3aed', 'v_B');
    svg += `<line x1="${meetX}" y1="70" x2="${meetX}" y2="110" stroke="#d97706" stroke-width="2" stroke-dasharray="4,3" />`;
    svg += `<text x="${meetX}" y="128" text-anchor="middle" class="iknow-bar-label" fill="#d97706">meet</text>`;
    svg += '</svg>';
    return svg;
  }

  function meetingReadout(d, vA, vB) {
    const t = d / (vA + vB);
    return `Meet after t = ${t.toFixed(1)} s, at ${(vA * t).toFixed(0)} m from start of A`;
  }

  function buildMeetingFigure(meta) {
    const id = 'iknow-fig-' + (++figureSeq);
    const d0 = 100, vA0 = 5, vB0 = 4;
    figureModels[id] = { kind: 'meeting', d: d0, vA: vA0, vB: vB0 };
    return `<div class="iknow-figure" id="${id}" data-figure-kind="meeting">` +
      `<div class="iknow-figure-svg">${buildMeetingSvg(d0, vA0, vB0)}</div>` +
      `<div class="iknow-figure-controls gated">` +
        `<label>Speed of A <span class="iknow-figure-val" data-val="vA">${vA0} m/s</span></label>` +
        `<input type="range" data-param="vA" min="1" max="10" step="0.5" value="${vA0}" aria-label="Speed of A" disabled />` +
        `<label>Speed of B <span class="iknow-figure-val" data-val="vB">${vB0} m/s</span></label>` +
        `<input type="range" data-param="vB" min="1" max="10" step="0.5" value="${vB0}" aria-label="Speed of B" disabled />` +
      `</div>` +
      `<div class="iknow-figure-readout">${meetingReadout(d0, vA0, vB0)}</div>` +
      `<div class="iknow-figure-predict">` +
        `<div class="iknow-figure-q">Predict: A and B are ${d0} m apart. If <strong>A speeds up</strong> (B unchanged), the time until they meet will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-predict="decrease">decrease</button>` +
          `<button data-predict="increase">increase</button>` +
          `<button data-predict="same">stay the same</button>` +
        `</div>` +
      `</div>` +
      `<div class="iknow-figure-feedback hidden"></div>` +
      `<div class="iknow-figure-transfer hidden">` +
        `<div class="iknow-figure-q">Now: if <strong>both speeds double</strong>, the meeting time will…</div>` +
        `<div class="iknow-figure-opts">` +
          `<button data-transfer="half">halve</button>` +
          `<button data-transfer="double">double</button>` +
          `<button data-transfer="same">stay the same</button>` +
        `</div>` +
        `<div class="iknow-figure-feedback2 hidden"></div>` +
      `</div>` +
      `<div class="iknow-figure-caption">${htmlEscape(meta.caption || 'Two objects moving toward each other — they close the gap at the sum of their speeds.')}</div>` +
    `</div>`;
  }

  // ---- Update dispatch ------------------------------------------------------
  function updateFigure(id) {
    const m = figureModels[id];
    const root = document.getElementById(id);
    if (!root || !m) return;
    if (m.kind === 'wave') updateWaveFigure(id);
    else if (m.kind === 'force') updateForceFigure(id);
    else if (m.kind === 'circuit') updateCircuitFigure(id);
    else if (m.kind === 'power') updatePowerFigure(id);
    else if (m.kind === 'body') updateBodyFigure(id);
    else if (m.kind === 'meeting') updateMeetingFigure(id);
  }

  function updateWaveFigure(id) {
    const m = figureModels[id];
    const root = document.getElementById(id);
    if (!root || !m) return;
    root.querySelector('.iknow-figure-svg').innerHTML = buildWaveSvg(m.A, m.f);
    root.querySelector('.iknow-figure-readout').innerHTML = waveReadout(m.v, m.f);
    root.querySelector('[data-val="A"]').textContent = m.A.toFixed(1) + ' cm';
    root.querySelector('[data-val="f"]').textContent = m.f.toFixed(1) + ' Hz';
  }

  function updateForceFigure(id) {
    const m = figureModels[id];
    const root = document.getElementById(id);
    if (!root || !m) return;
    root.querySelector('.iknow-figure-svg').innerHTML = buildForceSvg(m.m, m.angle);
    root.querySelector('.iknow-figure-readout').innerHTML = forceReadout(m.m, m.angle);
    root.querySelector('[data-val="m"]').textContent = m.m + ' kg';
    root.querySelector('[data-val="angle"]').textContent = m.angle + '°';
  }

  function updateCircuitFigure(id) {
    const m = figureModels[id];
    const root = document.getElementById(id);
    if (!root || !m) return;
    root.querySelector('.iknow-figure-svg').innerHTML = buildCircuitSvg(m.V, m.R);
    root.querySelector('.iknow-figure-readout').innerHTML = circuitReadout(m.V, m.R);
    root.querySelector('[data-val="V"]').textContent = m.V + ' V';
    root.querySelector('[data-val="R"]').textContent = m.R + ' Ω';
  }

  function updatePowerFigure(id) {
    const m = figureModels[id];
    const root = document.getElementById(id);
    if (!root || !m) return;
    root.querySelector('.iknow-figure-svg').innerHTML = buildPowerSvg(m.V, m.I);
    root.querySelector('.iknow-figure-readout').innerHTML = powerReadout(m.V, m.I);
    root.querySelector('[data-val="V"]').textContent = m.V + ' V';
    root.querySelector('[data-val="I"]').textContent = m.I + ' A';
  }

  function updateBodyFigure(id) {
    const m = figureModels[id];
    const root = document.getElementById(id);
    if (!root || !m) return;
    root.querySelector('.iknow-figure-svg').innerHTML = buildBodySvg(m.yaw, m.pitch, m.cut);
    root.querySelector('.iknow-figure-readout').innerHTML = bodyReadout(m.yaw, m.pitch, m.cut);
    root.querySelector('[data-val="yaw"]').textContent = m.yaw + '°';
    root.querySelector('[data-val="pitch"]').textContent = m.pitch + '°';
    root.querySelector('[data-val="cut"]').textContent = Math.round(m.cut * 100) + '%';
  }

  function updateMeetingFigure(id) {
    const m = figureModels[id];
    const root = document.getElementById(id);
    if (!root || !m) return;
    root.querySelector('.iknow-figure-svg').innerHTML = buildMeetingSvg(m.d, m.vA, m.vB);
    root.querySelector('.iknow-figure-readout').innerHTML = meetingReadout(m.d, m.vA, m.vB);
    root.querySelector('[data-val="vA"]').textContent = m.vA + ' m/s';
    root.querySelector('[data-val="vB"]').textContent = m.vB + ' m/s';
  }

  // ---- Predict / transfer feedback -----------------------------------------
  function predictFeedback(m, ans) {
    if (m.kind === 'wave') {
      if (ans === 'shorter') return { ok: 'ok', html: 'Correct — wavelength and frequency are <em>inverse</em>: λ = v ÷ f. A higher frequency squeezes more full waves into the same distance, so λ gets <strong>shorter</strong>. Drag the frequency slider up and watch the λ arrow shrink.' };
      if (ans === 'longer') return { ok: 'bad', html: 'Not quite — more waves per second means each one takes <em>less</em> room, so λ actually gets <strong>shorter</strong>. Try it: raise the frequency and watch the λ arrow.' };
      return { ok: 'bad', html: 'Not quite — λ is tied to frequency: λ = v ÷ f. Move the frequency slider and watch λ respond.' };
    }
    if (m.kind === 'force') {
      if (ans === 'same') return { ok: 'ok', html: 'Correct — a = g·sinθ has <strong>no mass</strong> in it. Doubling mass doubles both the pull (mg·sinθ) and the inertia (m), so they cancel exactly. Heavy and light blocks slide at the same rate (ignoring friction).' };
      if (ans === 'increase') return { ok: 'bad', html: 'Not quite — a = g·sinθ has no m. More mass means more pull, but also more inertia; they cancel. Drag the mass slider and watch the acceleration stay unchanged.' };
      return { ok: 'bad', html: 'Not quite — a = g·sinθ has no m. Try dragging the mass slider: the acceleration stays unchanged.' };
    }
    if (m.kind === 'circuit') {
      if (ans === 'decrease') return { ok: 'ok', html: 'Correct — I = V ÷ R. A bigger R means fewer amps for the same voltage. Drag the resistance up and watch the ammeter fall.' };
      if (ans === 'increase') return { ok: 'bad', html: 'Not quite — I = V ÷ R, so a bigger resistance <em>resists</em> more and current <strong>falls</strong>. Drag R up and watch the ammeter.' };
      return { ok: 'bad', html: 'Not quite — I = V ÷ R: changing R must change I. Drag the resistance slider and watch the ammeter.' };
    }
    if (m.kind === 'power') {
      if (ans === 'double') return { ok: 'ok', html: 'Correct — P = V × I, so doubling I at fixed V doubles P. Watch the bulb brighten as you raise the current.' };
      if (ans === 'quadruple') return { ok: 'bad', html: 'Not quite — P = V × I (not V²). Doubling only <em>one</em> of them doubles P. Quadruple happens only if you double <strong>both</strong>.' };
      return { ok: 'bad', html: 'Not quite — P = V × I: double the current and P doubles. Drag the current slider and watch the bulb.' };
    }
    if (m.kind === 'body') {
      if (ans === 'rv') return { ok: 'ok', html: 'Correct — the <strong>right ventricle</strong> pumps deoxygenated blood to the lungs via the pulmonary artery. Rotate the heart and drag the cutaway slider to see the right ventricle on the right side of the interior.' };
      if (ans === 'lv') return { ok: 'bad', html: 'Not quite — the left ventricle pumps <em>oxygenated</em> blood to the <strong>whole body</strong>, not the lungs. The right ventricle sends blood to the lungs. Rotate and use cutaway to see both ventricles.' };
      return { ok: 'bad', html: 'Not quite — only the right ventricle pumps to the lungs; the left ventricle pumps to the body. Drag the cutaway slider to reveal the chambers and rotate to compare the two ventricles.' };
    }
    if (m.kind === 'meeting') {
      if (ans === 'decrease') return { ok: 'ok', html: 'Correct — they close the gap at <strong>vA + vB</strong>. Speeding A up closes it faster, so meeting time <strong>falls</strong>. Drag vA up and watch the meet marker slide toward A.' };
      if (ans === 'increase') return { ok: 'bad', html: 'Not quite — a faster A closes the gap <em>sooner</em>. Drag vA up and watch the meeting time drop.' };
      return { ok: 'bad', html: 'Not quite — time = d ÷ (vA + vB). Change either speed and the time must change. Drag a speed slider.' };
    }
    return { ok: 'bad', html: '' };
  }

  function transferFeedback(m, ans) {
    if (m.kind === 'wave') {
      if (ans === 'longer') return { ok: 'ok', html: 'Yes — λ = v ÷ f, so doubling v at the same f doubles λ. A faster wave carries each crest further in one period.' };
      return { ok: 'bad', html: 'Think of λ = v ÷ f: a faster wave spreads each crest further in one period, so λ grows.' };
    }
    if (m.kind === 'force') {
      if (ans === 'increase') return { ok: 'ok', html: 'Yes — a = g·sinθ, and sinθ grows as θ goes 0° → 90°. Steeper = faster. Drag the angle slider and watch the acceleration climb.' };
      return { ok: 'bad', html: 'Not quite — a = g·sinθ grows with angle. Drag the angle slider and watch a climb toward g.' };
    }
    if (m.kind === 'circuit') {
      if (ans === 'double') return { ok: 'ok', html: 'Yes — I = V ÷ R, so doubling V doubles I. Twice the voltage pushes twice the current through the same resistor.' };
      if (ans === 'half') return { ok: 'bad', html: 'Not quite — I = V ÷ R: more voltage pushes <em>more</em> current, not less. Double V → double I.' };
      return { ok: 'bad', html: 'Not quite — I = V ÷ R: doubling V doubles I. Drag the voltage slider and watch the ammeter.' };
    }
    if (m.kind === 'power') {
      if (ans === 'quadruple') return { ok: 'ok', html: 'Yes — P = V × I, so doubling both multiplies P by 2 × 2 = <strong>4</strong>. The bulb gets four times brighter.' };
      if (ans === 'double') return { ok: 'bad', html: 'Not quite — double V (×2) and double I (×2) together give ×4. Doubling only one gives ×2.' };
      return { ok: 'bad', html: 'Not quite — P = V × I: double both and P quadruples. Drag both sliders up and watch the bulb.' };
    }
    if (m.kind === 'body') {
      if (ans === 'lv') return { ok: 'ok', html: 'Yes — the <strong>left ventricle</strong> has the thickest wall because it must pump oxygenated blood through the entire systemic circulation (the whole body). Rotate to the left side and increase cutaway to see its thick muscular wall versus the thinner right ventricle.' };
      if (ans === 'rv') return { ok: 'bad', html: 'Not quite — the right ventricle only pumps to the nearby lungs (short loop), so its wall is thinner. The left ventricle pumps to the whole body and has the thickest wall. Rotate and use cutaway to compare the two ventricle walls.' };
      return { ok: 'bad', html: 'Not quite — atria are thin-walled receiving chambers. The left ventricle has the thickest wall because it pumps to the whole body. Rotate and increase cutaway to see the chamber walls.' };
    }
    if (m.kind === 'meeting') {
      if (ans === 'half') return { ok: 'ok', html: 'Yes — time = d ÷ (vA + vB). Doubling both doubles the closing speed, so the time <strong>halves</strong>.' };
      if (ans === 'double') return { ok: 'bad', html: 'Not quite — faster closing speed means <em>less</em> time, not more. t = d ÷ (vA + vB).' };
      return { ok: 'bad', html: 'Not quite — t = d ÷ (vA + vB): double both speeds and t halves.' };
    }
    return { ok: 'bad', html: '' };
  }

  function ungateFigure(root) {
    const controls = root.querySelector('.iknow-figure-controls');
    if (controls) {
      controls.classList.remove('gated');
      controls.querySelectorAll('input[type="range"]').forEach((inp) => {
        inp.disabled = false;
      });
    }
    let hint = root.querySelector('.iknow-figure-hint');
    if (!hint) {
      hint = document.createElement('div');
      hint.className = 'iknow-figure-hint';
      const readout = root.querySelector('.iknow-figure-readout');
      if (readout && readout.nextSibling) {
        root.insertBefore(hint, readout.nextSibling);
      } else {
        root.appendChild(hint);
      }
    }
    hint.textContent = 'Now drag the sliders to test it.';
    hint.classList.remove('hidden');
  }

  function handleFigureEvent(e) {
    const t = e.target;
    if (!t || !t.closest) return;
    const root = t.closest('.iknow-figure');
    if (!root) return;
    const m = figureModels[root.id];
    if (!m) return;

    if (t.dataset && t.dataset.param) {
      m[t.dataset.param] = parseFloat(t.value);
      updateFigure(root.id);
      return;
    }
    if (t.dataset && t.dataset.predict !== undefined) {
      const fb = root.querySelector('.iknow-figure-feedback');
      const res = predictFeedback(m, t.dataset.predict);
      fb.className = 'iknow-figure-feedback ' + res.ok;
      fb.innerHTML = res.html;
      root.querySelector('.iknow-figure-transfer').classList.remove('hidden');
      ungateFigure(root);
      return;
    }
    if (t.dataset && t.dataset.transfer !== undefined) {
      const fb2 = root.querySelector('.iknow-figure-feedback2');
      const res = transferFeedback(m, t.dataset.transfer);
      fb2.className = 'iknow-figure-feedback2 ' + res.ok;
      fb2.innerHTML = res.html;
      return;
    }
  }

  global.iKnowRichContent = {
    processRichContent,
    handleFigureEvent
  };
})(typeof window !== 'undefined' ? window : globalThis);
