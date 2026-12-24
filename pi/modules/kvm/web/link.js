// Liaison avec PiKVM : un seul WebSocket pour l'état, le clavier et la souris.
import {kvmd} from "/portable/ui.js";

export const socket = (path) => new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/${path}`);
export const pause = (ms) => new Promise((done) => setTimeout(done, ms));

export class Link extends EventTarget {
  constructor() {
    super();
    this.state = {}; // hid, streamer, atx, msd, ocr… tels que PiKVM les annonce
    this.wanted = this.open = false;
    this.rtt = 0;
  }

  start() {
    this.wanted = true;
    if (!this.ws) {
      this.connect();
    }
  }

  stop() {
    this.wanted = false;
    clearTimeout(this.retry);
    this.close();
  }

  async connect() {
    const ws = this.ws = socket("ws");
    ws.binaryType = "arraybuffer";
    let missed = 0;
    let sent = 0;
    ws.onopen = () => {
      this.open = true;
      this.fails = 0;
      this.dispatchEvent(new Event("link"));
      const ping = () => {
        if (++missed > 6) {
          this.close();
          this.again();
          return;
        }
        sent = sent || performance.now();
        ws.send(new Uint8Array([0]));
      };
      this.timer = setInterval(ping, 1000);
      ping();
    };
    ws.onmessage = ({data}) => {
      if (typeof data !== "string") {
        if (new Uint8Array(data)[0] === 255) {
          missed = 0;
          this.rtt = sent ? performance.now() - sent : this.rtt;
          sent = 0;
        }
        return;
      }
      const {event_type: type, event} = JSON.parse(data);
      // PiKVM envoie d'abord un état complet, puis seulement ce qui change.
      this.state[type] = event && this.state[type] ? {...this.state[type], ...event} : event;
      this.dispatchEvent(new Event(type));
    };
    ws.onclose = () => {
      this.close();
      this.again();
    };
  }

  close() {
    clearInterval(this.timer);
    const ws = this.ws;
    this.ws = null;
    this.state = {};
    if (ws) {
      ws.onopen = ws.onmessage = ws.onclose = null;
      ws.close();
    }
    if (this.open) {
      this.open = false;
      this.dispatchEvent(new Event("link"));
    }
  }

  again() {
    if (!this.wanted) {
      return;
    }
    this.fails = (this.fails || 0) + 1;
    clearTimeout(this.retry);
    this.retry = setTimeout(async () => {
      // Session expirée : kvmd() renvoie vers la page de connexion.
      await kvmd("/auth/check").catch(() => {});
      if (this.wanted && !this.ws) {
        this.connect();
      }
    }, Math.min(4000, 500 * this.fails));
  }

  send(bytes) {
    if (this.open) {
      this.ws.send(bytes);
    }
  }

  // Réseau engorgé : inutile d'empiler des positions déjà dépassées.
  get late() {
    return !this.open || this.ws.bufferedAmount > 1024;
  }

  named(kind, name, state) {
    const data = new TextEncoder().encode(`\0\0${name}`);
    data[0] = kind;
    data[1] = state ? 1 : 0;
    this.send(data);
  }

  key(code, state) {
    this.named(1, code, state);
  }

  button(name, state) {
    this.named(2, name, state);
  }

  move(x, y) { // De 0 à 1 sur l'image
    const data = new DataView(new ArrayBuffer(5));
    const place = (v) => Math.round(Math.max(0, Math.min(1, v)) * 65535) - 32768;
    data.setUint8(0, 3);
    data.setInt16(1, place(x));
    data.setInt16(3, place(y));
    this.send(data);
  }

  delta(kind, x, y) { // 4 : déplacement relatif, 5 : molette
    const pairs = [];
    while ((x || y) && pairs.length < 64) {
      const dx = Math.max(-127, Math.min(127, x));
      const dy = Math.max(-127, Math.min(127, y));
      pairs.push(dx, dy);
      x -= dx;
      y -= dy;
    }
    if (pairs.length) {
      this.send(new Int8Array([kind, 0, ...pairs]));
    }
  }
}
