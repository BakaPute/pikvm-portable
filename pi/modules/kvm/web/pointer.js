// Souris et gestes tactiles.
const SLOP = 9;      // Tremblement toléré pendant un appui
const DOUBLE = 280;  // Délai pour un double appui
const LONG = 480;    // Appui long

export class Pointer {
  constructor(link, view, values) {
    Object.assign(this, {link, view, values, held: new Set(), plan: null, relX: 0, relY: 0, wheelX: 0, wheelY: 0, touches: new Map(), lastTap: 0});
    this.gesture = null;
    const stage = view.stage;
    for (const [name, work] of Object.entries({pointerdown: "down", pointermove: "move", pointerup: "up", pointercancel: "cancel", wheel: "wheel"})) {
      stage.addEventListener(name, (ev) => this[work](ev), {passive: false});
    }
    stage.addEventListener("contextmenu", (ev) => ev.preventDefault());
    this.last = 0; // Dernier envoi : jamais plus d'un toutes les 12 ms
  }

  get absolute() {
    return this.link.state.hid?.mouse?.absolute !== false;
  }

  // --- Vers le PC ---

  // Le premier mouvement part tout de suite, les suivants sont regroupés.
  soon() {
    if (!this.timer) {
      const rest = 12 - (performance.now() - this.last);
      if (rest <= 0 && !this.link.late) {
        this.flush();
      } else {
        this.timer = setTimeout(() => { this.timer = 0; this.soon(); }, Math.max(4, rest));
      }
    }
  }

  flush() {
    if ((!this.plan && !this.relX && !this.relY) || this.link.late) {
      return;
    }
    this.last = performance.now();
    if (this.plan) {
      if (this.plan.join() !== this.sent) {
        this.sent = this.plan.join();
        this.link.move(...this.plan);
      }
      this.plan = null;
    }
    const [x, y] = [Math.trunc(this.relX), Math.trunc(this.relY)];
    this.relX -= x;
    this.relY -= y;
    this.link.delta(4, x, y);
  }

  go(x, y, follow) {
    this.view.point(x, y, follow);
    this.plan = [this.view.x, this.view.y];
    this.soon();
  }

  button(name, state) {
    if (state === this.held.has(name)) {
      return;
    }
    if (state && this.absolute) { // Le PC a pu bouger sa souris entre-temps
      this.sent = "";
      this.plan = [this.view.x, this.view.y];
    }
    this.flush();
    this.held[state ? "add" : "delete"](name);
    this.link.button(name, state);
  }

  click(name) {
    this.button(name, true);
    setTimeout(() => this.button(name, false), 45);
  }

  releaseAll() {
    for (const name of [...this.held]) {
      this.button(name, false);
    }
    this.finish();
    this.touches.clear();
  }

  scroll(x, y) { // En pixels de la page, vers le bas = positif
    const step = 28 / Number(this.values.scroll);
    const sign = this.values.invert ? 1 : -1;
    this.wheelX += x;
    this.wheelY += y;
    const [nx, ny] = [Math.trunc(this.wheelX / step), Math.trunc(this.wheelY / step)];
    this.wheelX -= nx * step;
    this.wheelY -= ny * step;
    if (nx || ny) {
      this.link.delta(5, nx * sign, ny * sign);
    }
  }

  // --- Souris ---

  spot(ev) {
    const box = this.view.stage.getBoundingClientRect();
    return [ev.clientX - box.left, ev.clientY - box.top];
  }

  get captured() {
    return document.pointerLockElement === this.view.stage;
  }

  wheel(ev) {
    ev.preventDefault();
    const unit = ev.deltaMode === 1 ? 33 : ev.deltaMode === 2 ? 400 : 1;
    // Un cran de molette vaut 100 à 120 pixels : un pas par cran, 3 en « rapide ».
    this.scroll(ev.deltaX * unit * 0.28, ev.deltaY * unit * 0.28);
  }

  down(ev) {
    ev.preventDefault();
    this.onuse?.();
    if (ev.pointerType === "touch") {
      this.touch("down", ev);
      return;
    }
    if (!this.absolute && !this.captured) {
      this.view.stage.requestPointerLock?.();
      return;
    }
    this.view.stage.setPointerCapture(ev.pointerId);
    this.mouse(ev);
    this.button(["left", "middle", "right", "up", "down"][ev.button], true);
  }

  mouse(ev) {
    if (this.absolute) {
      this.go(...this.view.at(...this.spot(ev)));
    } else if (this.captured) {
      this.relX += ev.movementX;
      this.relY += ev.movementY;
      this.soon();
    }
  }

  move(ev) {
    if (ev.pointerType === "touch") {
      this.touch("move", ev);
      return;
    }
    this.mouse(ev);
    // Un second bouton pressé pendant le premier n'envoie pas de pointerdown.
    if (ev.button >= 0 && ev.buttons !== undefined && ev.type === "pointermove") {
      const name = ["left", "middle", "right", "up", "down"][ev.button];
      this.button(name, Boolean(ev.buttons & [1, 4, 2, 8, 16][ev.button]));
    }
  }

  up(ev) {
    ev.preventDefault();
    if (ev.pointerType === "touch") {
      this.touch("up", ev);
      return;
    }
    this.mouse(ev);
    this.button(["left", "middle", "right", "up", "down"][ev.button], false);
  }

  cancel(ev) {
    if (ev.pointerType === "touch") {
      this.touches.delete(ev.pointerId);
    }
    for (const name of [...this.held]) {
      this.button(name, false);
    }
    this.finish();
  }

  // --- Doigts ---

  finish() {
    clearTimeout(this.gesture?.timer);
    this.gesture = null;
  }

  center() {
    const all = [...this.touches.values()];
    const x = all.reduce((sum, p) => sum + p[0], 0) / all.length;
    const y = all.reduce((sum, p) => sum + p[1], 0) / all.length;
    return {x, y, gap: all.length > 1 ? Math.hypot(all[0][0] - all[1][0], all[0][1] - all[1][1]) : 0};
  }

  touch(kind, ev) {
    const point = this.spot(ev);
    if (kind === "down") {
      this.view.stage.setPointerCapture(ev.pointerId);
      this.touches.set(ev.pointerId, point);
      this.begin();
      return;
    }
    const last = this.touches.get(ev.pointerId);
    if (!last) {
      return;
    }
    if (kind === "move") {
      this.touches.set(ev.pointerId, point);
      if (this.touches.size === 1) {
        this.one(point, point[0] - last[0], point[1] - last[1], ev.timeStamp);
      } else {
        this.many();
      }
      return;
    }
    this.end(point);
    this.touches.delete(ev.pointerId);
    if (!this.touches.size) {
      this.finish();
    }
  }

  begin() {
    const count = this.touches.size;
    const now = performance.now();
    const {x, y, gap} = this.center();
    if (count === 1) {
      const g = this.gesture = {count: 1, x, y, at: now, moved: false, drag: false, second: now - this.lastTap < DOUBLE && this.values.touch === "pad", stamp: now};
      if (this.values.touch === "direct" && this.absolute) {
        this.go(...this.view.at(x, y));
      }
      g.timer = setTimeout(() => { // Appui long
        if (!g.moved && !g.second) {
          g.done = true;
          navigator.vibrate?.(18);
          this.click("right");
        } else if (!g.moved) {
          g.drag = true;
          navigator.vibrate?.(18);
          this.button("left", true);
        }
      }, LONG);
      return;
    }
    if (this.gesture?.drag) { // Un doigt de plus pendant un glisser : on lâche
      this.button("left", false);
    }
    clearTimeout(this.gesture?.timer);
    this.gesture = {count, x, y, gap, lastX: x, lastY: y, zoom: this.view.zoom, at: this.gesture?.at ?? now, mode: "", done: false};
  }

  one(point, dx, dy, stamp) {
    const g = this.gesture;
    if (!g || g.count !== 1 || g.done === true) {
      return;
    }
    if (!g.moved) {
      if (Math.hypot(point[0] - g.x, point[1] - g.y) < SLOP) {
        return;
      }
      g.moved = true;
      clearTimeout(g.timer);
      if (g.second || this.values.touch === "direct") {
        g.drag = true;
        this.button("left", true);
      }
      g.stamp = stamp;
    }
    if (this.values.touch === "direct" && this.absolute) {
      this.go(...this.view.at(...point));
      return;
    }
    // Pavé tactile : un geste vif va plus loin qu'un geste lent.
    const time = Math.max(4, stamp - g.stamp);
    g.stamp = stamp;
    const quick = Math.min(2.2, 0.75 + Math.hypot(dx, dy) / time * 0.8);
    const factor = Number(this.values.speed) * quick;
    if (this.absolute) {
      this.go(this.view.x + dx * factor / (this.view.width * this.view.scale), this.view.y + dy * factor / (this.view.height * this.view.scale), true);
    } else {
      this.relX += dx * factor / this.view.scale * 0.6;
      this.relY += dy * factor / this.view.scale * 0.6;
      this.soon();
    }
  }

  many() {
    const g = this.gesture;
    if (!g || g.count !== 2 || this.touches.size !== 2) {
      return;
    }
    const {x, y, gap} = this.center();
    if (!g.mode) {
      if (Math.abs(gap - g.gap) > 26) {
        g.mode = "zoom";
      } else if (Math.hypot(x - g.x, y - g.y) > 12) {
        // En toucher direct, deux doigts déplacent l'image agrandie.
        g.mode = this.view.zoom > 1 && (this.values.touch === "direct" || !this.absolute) ? "pan" : "scroll";
      } else {
        return;
      }
      Object.assign(g, {gap, zoom: this.view.zoom, lastX: x, lastY: y});
    }
    if (g.mode === "zoom") {
      this.view.pan(x - g.lastX, y - g.lastY);
      this.view.zoomTo(g.zoom * gap / g.gap, x, y);
      this.onzoom?.();
    } else if (g.mode === "pan") {
      this.view.pan(x - g.lastX, y - g.lastY);
    } else {
      this.scroll(g.lastX - x, g.lastY - y); // Comme sur un téléphone
    }
    g.lastX = x;
    g.lastY = y;
  }

  end() {
    const g = this.gesture;
    if (!g) {
      return;
    }
    clearTimeout(g.timer);
    const now = performance.now();
    if (g.count === 1) {
      if (g.drag) {
        this.button("left", false);
      } else if (!g.moved && g.done !== true) {
        this.click("left");
        this.lastTap = now;
      }
      g.done = true;
    } else if (g.done !== true) {
      if (!g.mode && now - g.at < 400) {
        this.click(g.count === 2 ? "right" : "middle");
      }
      g.done = true;
    }
  }
}
