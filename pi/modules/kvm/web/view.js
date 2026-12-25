// Place l'image dans la page : ajustement, zoom et suivi du curseur.
export class View {
  constructor(stage, screen, cursor) {
    // width, height : partie utile de l'image. frame : image entière reçue.
    Object.assign(this, {stage, screen, cursor, zoom: 1, panX: 0, panY: 0, width: 16, height: 9, frame: [16, 9], left: 0, up: 0, x: 0.5, y: 0.5, top: false});
    this.measure();
    new ResizeObserver(() => { this.measure(); this.layout(); }).observe(stage);
  }

  measure() { // Lu une fois par changement de taille, pas à chaque mouvement
    this.room = [this.stage.clientWidth, this.stage.clientHeight];
  }

  size(width, height, zone) {
    this.frame = [width, height];
    [this.left, this.up, this.width, this.height] = zone ? [zone.x, zone.y, zone.w, zone.h] : [0, 0, width, height];
    const place = {left: -this.left / this.width, top: -this.up / this.height, width: width / this.width, height: height / this.height};
    for (const [name, value] of Object.entries(place)) {
      this.screen.style.setProperty(`--${name}`, `${value * 100}%`);
    }
    this.layout();
  }

  // Pixel de l'image reçue pour une position de 0 à 1 dans la partie utile.
  pixel(x, y) {
    const clamp = (v) => Math.max(0, Math.min(1, v));
    return [Math.round(this.left + clamp(x) * this.width), Math.round(this.up + clamp(y) * this.height)];
  }

  get fit() {
    return Math.min(this.room[0] / this.width, this.room[1] / this.height) || 1;
  }

  get scale() { // Pixels de la page par pixel du PC
    return this.fit * this.zoom;
  }

  layout() {
    const [W, H] = this.room;
    const [w, h] = [this.width * this.scale, this.height * this.scale];
    const place = (room, size, pan, start) => (size <= room ? (start ? 0 : (room - size) / 2) : Math.max(room - size, Math.min(0, pan)));
    this.panX = place(W, w, this.panX, false);
    this.panY = place(H, h, this.panY, this.top);
    // Déplacer la souris ne doit pas refaire la mise en page : seul ce qui change est écrit.
    const where = `${w}|${h}|${this.panX}|${this.panY}`;
    if (where !== this.placed) {
      this.placed = where;
      this.screen.style.width = `${w}px`;
      this.screen.style.height = `${h}px`;
      this.screen.style.transform = `translate(${this.panX}px, ${this.panY}px)`;
    }
    this.cursor.style.transform = `translate(${this.x * w}px, ${this.y * h}px)`;
  }

  // Zoome en gardant le même endroit sous les doigts.
  zoomTo(zoom, x = this.room[0] / 2, y = this.room[1] / 2) {
    const next = Math.max(1, Math.min(8, zoom));
    const ratio = next / this.zoom;
    this.panX = x - (x - this.panX) * ratio;
    this.panY = y - (y - this.panY) * ratio;
    this.zoom = next;
    this.layout();
  }

  pan(dx, dy) {
    this.panX += dx;
    this.panY += dy;
    this.layout();
  }

  // Position dans l'image, de 0 à 1, d'un point de la zone vidéo.
  at(x, y) {
    return [(x - this.panX) / (this.width * this.scale), (y - this.panY) / (this.height * this.scale)];
  }

  point(x, y, follow = false) {
    this.x = Math.max(0, Math.min(1, x));
    this.y = Math.max(0, Math.min(1, y));
    if (follow && this.zoom > 1) {
      const keep = (room, size, pan, at) => {
        const margin = room * 0.2;
        const spot = pan + at * size;
        return spot < margin ? pan + margin - spot : spot > room - margin ? pan - (spot - room + margin) : pan;
      };
      this.panX = keep(this.room[0], this.width * this.scale, this.panX, this.x);
      this.panY = keep(this.room[1], this.height * this.scale, this.panY, this.y);
    }
    this.layout();
  }
}
