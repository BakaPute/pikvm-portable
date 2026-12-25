// Partie utile de l'image. Quand le format de l'écran du PC n'est pas celui du
// signal HDMI, le PC ajoute des bandes noires : la souris, elle, ne va que
// d'un bord à l'autre de son bureau. On retire donc ces bandes.
const RATIOS = [16 / 10, 3 / 2, 4 / 3, 5 / 4, 21 / 9, 64 / 27, 43 / 18, 32 / 9, 1, 9 / 16, 10 / 16, 2 / 3, 3 / 4];
const DARK = 22;      // Un noir compressé n'est jamais tout à fait à zéro
const SMALL = [160, 90];

// Zone centrée d'un format donné.
export function centered(width, height, ratio) {
  const [w, h] = width / height > ratio ? [Math.round(height * ratio), height] : [width, Math.round(width / ratio)];
  return {x: Math.round((width - w) / 2), y: Math.round((height - h) / 2), w, h};
}

const lit = (data, from, to) => {
  for (let i = from; i < to; i += 4) {
    if (data[i] > DARK || data[i + 1] > DARK || data[i + 2] > DARK) {
      return true;
    }
  }
  return false;
};

export class Zone {
  constructor() {
    this.pen = Object.assign(document.createElement("canvas"), {width: 1, height: 1}).getContext("2d", {willReadFrequently: true});
    this.reset();
  }

  reset() {
    this.found = null; // Zone retenue, ou rien pour l'image entière
    this.wait = 2;     // Mesures identiques demandées avant de la retenir
    this.same = 0;
    this.last = "";
    this.looks = 0;
  }

  // L'image est connue : inutile de la mesurer sans cesse.
  get settled() {
    return this.looks > 20;
  }

  read(source, x, y, w, h, toW = w, toH = h) {
    const {canvas} = this.pen;
    if (canvas.width !== toW || canvas.height !== toH) {
      canvas.width = toW;
      canvas.height = toH;
    }
    this.pen.drawImage(source, x, y, w, h, 0, 0, toW, toH);
    return this.pen.getImageData(0, 0, toW, toH).data;
  }

  // Bande noire d'un côté, au pixel près. along : elle est verticale.
  edge(source, width, height, along, far, guess) {
    const [length, cross] = along ? [width, height] : [height, width];
    const deep = Math.min(length >> 1, guess);
    const at = far ? length - deep : 0;
    const data = along ? this.read(source, at, 0, deep, cross) : this.read(source, 0, at, cross, deep);
    for (let n = 0; n < deep; n++) {
      const i = far ? deep - 1 - n : n;
      let light = 0;
      for (let j = 0; j < cross; j++) {
        const p = (along ? j * deep + i : i * cross + j) * 4;
        light += data[p] > DARK || data[p + 1] > DARK || data[p + 2] > DARK;
      }
      if (light > 1) {
        return n;
      }
    }
    return deep;
  }

  // null : image entière ; undefined : impossible à dire (écran noir)
  measure(source, width, height) {
    const [W, H] = SMALL;
    const data = this.read(source, 0, 0, width, height, W, H);
    const row = (y) => lit(data, y * W * 4, (y + 1) * W * 4);
    const column = (x) => {
      for (let y = 0; y < H; y++) {
        if (lit(data, (y * W + x) * 4, (y * W + x + 1) * 4)) {
          return true;
        }
      }
      return false;
    };
    const first = (test, n) => { let i = 0; while (i < n && !test(i)) { i++; } return i; };
    const [left, right] = [first(column, W), first((i) => column(W - 1 - i), W)];
    if (left >= W) {
      return undefined;
    }
    const [top, bottom] = [first(row, H), first((i) => row(H - 1 - i), H)];
    if (Math.max(left, right) < 1 && Math.max(top, bottom) < 1) {
      return null;
    }
    const near = (cells, n, length) => Math.ceil((cells + 2) * length / n);
    const [a, b] = [this.edge(source, width, height, true, false, near(left, W, width)), this.edge(source, width, height, true, true, near(right, W, width))];
    const [c, d] = [this.edge(source, width, height, false, false, near(top, H, height)), this.edge(source, width, height, false, true, near(bottom, H, height))];
    // De vraies bandes sont égales des deux côtés, sur un seul axe, et laissent
    // un format d'écran connu. Le reste est juste une image sombre.
    const slack = 3;
    if (Math.abs(a - b) > slack || Math.abs(c - d) > slack) {
      return undefined;
    }
    const [w, h] = [a > slack ? width - a - b : width, c > slack ? height - c - d : height];
    if (w === width && h === height) {
      return null;
    }
    if (w !== width && h !== height) {
      return undefined;
    }
    const ratio = RATIOS.find((r) => Math.abs(w / h / r - 1) < 0.008);
    return ratio ? {x: w === width ? 0 : Math.round((a + width - b - w) / 2), y: h === height ? 0 : Math.round((c + height - d - h) / 2), w, h} : undefined;
  }

  // Quelque chose est-il affiché dans les bandes retirées ?
  spoiled(source, width, height) {
    const {x, y, w} = this.found;
    const part = x ? [[0, 0, x - 3, height], [x + w + 3, 0, width - x - w - 3, height]] : [[0, 0, width, y - 3], [0, height - y + 3, width, y - 3]];
    return part.some(([px, py, pw, ph]) => {
      const size = [Math.max(1, pw >> 2), Math.max(1, ph >> 2)];
      return pw > 0 && ph > 0 && lit(this.read(source, px, py, pw, ph, ...size), 0, size[0] * size[1] * 4);
    });
  }

  // À appeler de temps en temps. Vrai si la zone a changé.
  look(source, width, height) {
    this.looks++;
    if (this.found && this.spoiled(source, width, height)) {
      this.found = null;
      this.looks = 0;
      this.wait = 8; // On s'est trompé : plus de prudence avant de recommencer
      this.same = 0;
      return true;
    }
    const zone = this.measure(source, width, height);
    if (zone === undefined) {
      return false;
    }
    const last = JSON.stringify(zone);
    if (last !== this.last) {
      this.looks = 0; // Du nouveau : on regarde de plus près
    }
    this.same = last === this.last ? this.same + 1 : 1;
    this.last = last;
    // Déjà retenue, ou un autre PC au format encore plus étroit : on attend d'en être sûr.
    if (!zone || last === JSON.stringify(this.found) || this.same < (this.found ? 6 : this.wait)) {
      return false;
    }
    this.found = zone;
    return true;
  }
}
