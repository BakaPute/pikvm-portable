// Envoi par morceaux : après une coupure Wi-Fi, il reprend où il en était.
import {post} from "/portable/ui.js";

const queue = [];
let running = false;
let changed = () => {};
let limit = 0;
let api = "";
let lock = null;

export const items = () => queue;
export const busy = () => queue.some((i) => ["wait", "send", "retry"].includes(i.state));
export function setup(path, onchange) { api = path; changed = onchange; }
export function setLimit(value) { limit = value; }

export function add(file, dir) {
  if (!queue.some((i) => i.file === file || (i.state !== "error" && i.name === file.name && i.dir === dir))) {
    queue.push({file, name: file.name, dir, size: file.size, sent: 0, speed: 0, state: "wait"});
    run();
  }
}

export async function stop(item) {
  const id = item.id;
  item.state = "stop";
  item.xhr?.abort();
  queue.splice(queue.indexOf(item), 1);
  changed();
  if (id) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    await post(`${api}/drop`, {id}).catch(() => {});
  }
  changed(true);
}

export function dismiss(item) {
  queue.splice(queue.indexOf(item), 1);
  changed();
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function piece(item, offset, blob) {
  return new Promise((resolve, reject) => {
    const xhr = item.xhr = new XMLHttpRequest();
    xhr.open("POST", `/portable/api${api}/chunk?id=${item.id}&offset=${offset}`);
    xhr.setRequestHeader("X-Portable", "1");
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.timeout = 180000;
    xhr.upload.onprogress = (ev) => {
      item.sent = offset + ev.loaded;
      changed();
    };
    xhr.onload = () => {
      if (xhr.status === 401 || xhr.status === 403) {
        reject(Object.assign(new Error("Session expirée, reconnecte-toi puis choisis de nouveau le fichier"), {fatal: true}));
      } else if (xhr.status === 200) {
        resolve(JSON.parse(xhr.response).result.offset);
      } else {
        reject(new Error());
      }
    };
    xhr.onerror = xhr.ontimeout = xhr.onabort = () => reject(new Error());
    xhr.send(blob);
  });
}

async function send(item) {
  const {file, name, dir, size} = item;
  let offset = 0;
  let begun = false;
  for (let failures = 0; item.state !== "stop";) {
    try {
      if (!begun) {
        const answer = await post(`${api}/begin`, {name, dir, size, stamp: file.lastModified});
        item.id = answer.id;
        offset = item.sent = answer.offset;
        item.resumed = offset > 0 && !item.moved;
        begun = true;
      }
      item.state = "send";
      while (offset < size && item.state !== "stop") {
        const length = Math.min(limit ? 2 << 20 : 8 << 20, size - offset);
        const start = performance.now();
        const next = await piece(item, offset, file.slice(offset, offset + length));
        if (limit) {
          await pause(Math.max(0, length * 8 / (limit * 1000) - (performance.now() - start)));
        }
        const speed = (next - offset) / ((performance.now() - start) / 1000);
        item.speed = item.speed ? item.speed * 0.7 + speed * 0.3 : speed;
        offset = item.sent = next;
        item.moved = true;
        failures = 0;
        changed();
      }
      if (item.state !== "stop") {
        item.closing = true;
        await post(`${api}/finish`, {id: item.id});
        item.state = "done";
      }
      return;
    } catch (error) {
      if (item.state === "stop") {
        return;
      }
      if (item.closing && !error.offline && error.message.includes("existe déjà")) {
        item.state = "done"; // Terminé, seule la réponse s'était perdue
        return;
      }
      // Un refus du Pi pendant la préparation est définitif ; une coupure ne l'est pas.
      if (error.fatal || (error.message && !error.offline && !/502|504/.test(error.message)) || file.size !== size) {
        throw error;
      }
      failures += 1;
      item.state = "retry";
      item.speed = 0;
      begun = false;
      changed();
      await pause(Math.min(15000, 1000 * 2 ** failures));
      try { // Le fichier a pu disparaître de l'ordinateur
        await file.slice(0, 1).arrayBuffer();
      } catch {
        throw new Error("Le fichier n'est plus lisible sur cet appareil");
      }
    }
  }
}

async function run() {
  if (running) {
    return;
  }
  running = true;
  changed();
  for (let item; (item = queue.find((i) => i.state === "wait"));) {
    lock ??= await navigator.wakeLock?.request("screen").catch(() => null);
    try {
      await send(item);
      setTimeout(() => item.state === "done" && queue.includes(item) && dismiss(item), 6000);
    } catch (error) {
      item.state = "error";
      item.error = error.message;
    }
    changed(true);
  }
  lock?.release().catch(() => {});
  lock = null;
  running = false;
}

addEventListener("beforeunload", (ev) => {
  if (busy()) {
    ev.preventDefault();
  }
});
