// Place l'image dans la page : ajustement, zoom et suivi du curseur.
export class View {
  constructor(stage, screen, cursor) {
    Object.assign(this, {stage, screen, cursor, zoom: 1, panX: 0, panY: 0, width: 16, height: 9, x: 0.5, y: 0.5, top: false});
    new ResizeObserver(() => this.layout()).observe(stage);
  }

  size(width, height) {
    this.width = width;
    this.height = height;
    this.layout();
  }

  get fit() {
    return Math.min(this.stage.clientWidth / this.width, this.stage.clientHeight / this.height) || 1;
  }

  get scale() { // Pixels de la page par pixel du PC
    return this.fit * this.zoom;
  }

  layout() {
    const [W, H] = [this.stage.clientWidth, this.stage.clientHeight];
    const [w, h] = [this.width * this.scale, this.height * this.scale];
    const place = (room, size, pan, start) => (size <= room ? (start ? 0 : (room - size) / 2) : Math.max(room - size, Math.min(0, pan)));
    this.panX = place(W, w, this.panX, false);
    this.panY = place(H, h, this.panY, this.top);
    this.screen.style.width = `${w}px`;
    this.screen.style.height = `${h}px`;
    this.screen.style.transform = `translate(${this.panX}px, ${this.panY}px)`;
    this.cursor.style.left = `${this.x * 100}%`;
    this.cursor.style.top = `${this.y * 100}%`;
  }

  // Zoome en gardant le même endroit sous les doigts.
  zoomTo(zoom, x = this.stage.clientWidth / 2, y = this.stage.clientHeight / 2) {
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
      this.panX = keep(this.stage.clientWidth, this.width * this.scale, this.panX, this.x);
      this.panY = keep(this.stage.clientHeight, this.height * this.scale, this.panY, this.y);
    }
    this.layout();
  }
}
