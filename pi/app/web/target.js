// The target picture, with zoom and pan. Positions in mm from the centre.
const FULL = 140, MIN = 17.5, PELLET = 2.75;
const still = matchMedia('(prefers-reduced-motion: reduce)');

export class Target {
  constructor(box, onSelect) {
    box.classList.add('card', 'target');
    box.innerHTML = `<svg tabindex="0" role="img" aria-label="Target. Pinch or use plus and minus to zoom, drag or use the arrow keys to pan."></svg>
      <button class="whole" hidden>Whole target</button><button class="in" aria-label="Zoom in">+</button>
      <button class="out" aria-label="Zoom out">−</button><div class="scale"><span></span><i></i></div>`;
    this.box = box; this.svg = box.querySelector('svg'); this.onSelect = onSelect;
    this.shots = []; this.colours = null; this.mask = 80; this.selected = null;
    this.view = {x: -70, y: -70, w: FULL};
    box.querySelector('.whole').onclick = () => this.whole();
    box.querySelector('.in').onclick = () => this.go(this.zoomed(.5, .5, this.view.w / 1.6));
    box.querySelector('.out').onclick = () => this.go(this.zoomed(.5, .5, this.view.w * 1.6));
    this.listen();
    new ResizeObserver(() => this.draw()).observe(this.svg);
  }

  // colours: {shooter id: [colour, initial]}, or null with a single shooter
  show({shots, colours, mask, selected}) {
    Object.assign(this, {shots, colours, mask: mask || 80, selected}); this.draw();
  }

  draw() {
    const v = this.view, px = v.w / (this.svg.clientWidth || 358), r = this.mask / 2;
    const ground = s => Math.hypot(s.x, s.y) < r;
    const circle = (s, radius, extra) => `<circle cx="${s.x}" cy="${-s.y}" r="${radius}" ${extra}/>`;
    let h = `<rect x="-70" y="-70" width="140" height="140" fill="#fff"/><circle r="${r}" fill="#111"/>` +
      `<path d="M-3 0H3M0 -3V3" stroke="#fff" stroke-width="${1.5 * px}"/>`;
    const last = this.shots.at(-1);
    for (const s of this.shots) {
      const fill = this.colours ? this.colours[s.shooter_id][0] : s === last ? '#F7931E' : ground(s) ? '#fff' : '#111';
      h += circle(s, PELLET, `fill="${fill}" stroke="${!this.colours && !ground(s) && s !== last ? '#fff' : '#111'}" stroke-width="${1.3 * px}"`);
      if (this.colours) h += `<text x="${s.x}" y="${-s.y}" font-size="${11 * px}">${this.colours[s.shooter_id][1]}</text>`;
    }
    const ring = (s, gap, extra) => circle(s, PELLET + gap * px, `fill="none" stroke="${ground(s) ? '#fff' : '#111'}" ${extra}`);
    if (last) h += ring(last, 5, `stroke-width="${2.5 * px}"`);
    const chosen = this.shots.find(s => s.id === this.selected);
    if (chosen) h += ring(chosen, 9, `stroke-width="${2 * px}" stroke-dasharray="${5 * px} ${4 * px}"`);
    this.svg.setAttribute('viewBox', `${v.x} ${v.y} ${v.w} ${v.w}`);
    this.svg.innerHTML = h;
    this.svg.style.touchAction = this.isFull() ? 'pan-y' : 'none';
    this.box.querySelector('.whole').hidden = this.isFull();
    const mm = [50, 20, 10, 5, 2].find(m => m / px <= 95) || 2;
    this.box.querySelector('.scale span').textContent = mm + ' mm';
    this.box.querySelector('.scale i').style.width = mm / px + 'px';
  }

  isFull() { return this.view.w > FULL - .5; }
  whole() { this.go({x: -70, y: -70, w: FULL}); }
  fit(a) {
    const w = Math.max(MIN, Math.min(FULL, a.w)), c = n => Math.max(-70, Math.min(70 - w, n));
    return {x: c(a.x), y: c(a.y), w};
  }
  zoomed(fx, fy, w) {
    w = Math.max(MIN, Math.min(FULL, w));
    const v = this.view;
    return {x: v.x + fx * (v.w - w), y: v.y + fy * (v.w - w), w};
  }
  go(to) {
    cancelAnimationFrame(this.frame); to = this.fit(to);
    const a = {...this.view}, t0 = performance.now();
    if (still.matches) { this.view = to; return this.draw(); }
    const step = t => {
      const k = Math.max(0, Math.min(1, (t - t0) / 220)), e = 1 - (1 - k) ** 3;
      this.view = k === 1 ? to : {x: a.x + (to.x - a.x) * e, y: a.y + (to.y - a.y) * e, w: a.w + (to.w - a.w) * e};
      this.draw();
      if (k < 1) this.frame = requestAnimationFrame(step);
    };
    this.frame = requestAnimationFrame(step);
  }
  toGroup() {
    if (!this.shots.length) return;
    const X = this.shots.map(s => s.x), Y = this.shots.map(s => -s.y);
    const x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y);
    const w = Math.max(x1 - x0, y1 - y0) + 12;
    this.go({x: (x0 + x1 - w) / 2, y: (y0 + y1 - w) / 2, w});
  }

  listen() {
    const svg = this.svg, points = new Map();
    let moved = 0, multi = false, tap = {t: 0};
    const at = (cx, cy) => { const r = svg.getBoundingClientRect(); return [(cx - r.left) / r.width, (cy - r.top) / r.height]; };
    const middle = () => {
      const [a, b] = [...points.values()];
      return b ? {x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y)} : {...a, d: 0};
    };
    svg.addEventListener('pointerdown', e => {
      if (e.button || points.size > 1) return;
      cancelAnimationFrame(this.frame);
      if (points.size) multi = true; else { moved = 0; multi = false; }
      points.set(e.pointerId, {x: e.clientX, y: e.clientY});
      try { svg.setPointerCapture(e.pointerId); } catch {}
    });
    svg.addEventListener('pointermove', e => {
      if (!points.has(e.pointerId)) return;
      const a = middle(); points.set(e.pointerId, {x: e.clientX, y: e.clientY}); const b = middle();
      moved += Math.hypot(b.x - a.x, b.y - a.y);
      if (moved < 6 && !multi) return;
      const v = this.view, [ax, ay] = at(a.x, a.y), [bx, by] = at(b.x, b.y);
      const w = Math.max(MIN, Math.min(FULL, a.d && b.d ? v.w * a.d / b.d : v.w));
      this.view = this.fit({x: v.x + ax * v.w - bx * w, y: v.y + ay * v.w - by * w, w});
      this.draw();
    });
    const end = e => {
      if (!points.delete(e.pointerId) || points.size || e.type !== 'pointerup' || multi || moved >= 6) return;
      const now = performance.now(), v = this.view, [fx, fy] = at(e.clientX, e.clientY);
      if (now - tap.t < 320 && Math.hypot(e.clientX - tap.x, e.clientY - tap.y) < 30) {
        tap.t = 0; return this.isFull() ? this.toGroup() : this.whole();
      }
      tap = {t: now, x: e.clientX, y: e.clientY};
      const x = v.x + fx * v.w, y = -(v.y + fy * v.w), reach = Math.max(PELLET, 22 * v.w / svg.clientWidth);
      const near = this.shots.map(s => [Math.hypot(s.x - x, s.y - y), s]).filter(n => n[0] <= reach).sort((a, b) => a[0] - b[0])[0];
      if (near) this.onSelect(near[1].id);
    };
    svg.addEventListener('pointerup', end);
    svg.addEventListener('pointercancel', end);
    svg.addEventListener('touchmove', e => { if (e.cancelable && (e.touches.length > 1 || !this.isFull())) e.preventDefault(); }, {passive: false});
    svg.addEventListener('wheel', e => {
      if (this.isFull() && e.deltaY > 0) return;
      e.preventDefault(); cancelAnimationFrame(this.frame);
      this.view = this.fit(this.zoomed(...at(e.clientX, e.clientY), this.view.w * Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * (e.ctrlKey ? .01 : .004))));
      this.draw();
    }, {passive: false});
    svg.addEventListener('keydown', e => {
      const v = this.view, s = v.w * .15, k = {ArrowLeft: [-s, 0], ArrowRight: [s, 0], ArrowUp: [0, -s], ArrowDown: [0, s]}[e.key];
      if (k && !this.isFull()) { e.preventDefault(); this.go({x: v.x + k[0], y: v.y + k[1], w: v.w}); }
      else if (e.key === '+') this.go(this.zoomed(.5, .5, v.w / 1.6));
      else if (e.key === '-') this.go(this.zoomed(.5, .5, v.w * 1.6));
    });
  }
}
