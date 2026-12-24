// Clavier : touches physiques, clavier du téléphone, raccourcis et texte.
import {kvmd, toast} from "/portable/ui.js";
import {pause} from "./link.js";

export const MODS = {ControlLeft: "Ctrl", ShiftLeft: "Maj", AltLeft: "Alt", AltRight: "AltGr", MetaLeft: "Win"};
const platform = navigator.userAgentData?.platform || navigator.platform || "";
const WINDOWS = /^win/i.test(platform);
const MAC = /^mac/i.test(platform);

export class Keys extends EventTarget {
  constructor(link, values) {
    super();
    this.link = link;
    this.values = values;
    this.down = new Set();
    this.sticky = new Map(); // Touche du bandeau -> "once" ou "lock"
    this.queue = Promise.resolve();
    this.text = "";
  }

  emit(code, state) {
    if (state === this.down.has(code) && state) {
      return;
    }
    this.down[state ? "add" : "delete"](code);
    this.link.key(code, state);
  }

  releaseAll() {
    clearTimeout(this.altgr);
    this.altgr = null;
    for (const code of [...this.down]) {
      this.emit(code, false);
    }
    this.sticky.clear();
    this.dispatchEvent(new Event("sticky"));
  }

  // Tout ce qui est envoyé d'un coup passe par une file, dans l'ordre.
  run(work) {
    const next = this.queue.then(work);
    this.queue = next.catch(() => {});
    return next;
  }

  press(...codes) {
    return this.run(async () => {
      for (const code of codes) {
        this.emit(code, true);
        await pause(30);
      }
      await pause(20);
      for (const code of codes.reverse()) {
        if (!this.sticky.has(code)) {
          this.emit(code, false);
        }
      }
      await pause(20);
      this.used();
    });
  }

  // --- Ctrl, Alt… du bandeau : un appui pour la touche suivante, deux pour garder ---

  toggle(code) {
    const now = this.sticky.get(code);
    if (!now) {
      this.sticky.set(code, "once");
      this.emit(code, true);
    } else if (now === "once") {
      this.sticky.set(code, "lock");
    } else {
      this.sticky.delete(code);
      this.emit(code, false);
    }
    this.dispatchEvent(new Event("sticky"));
  }

  used() {
    for (const [code, mode] of [...this.sticky]) {
      if (mode === "once") {
        this.sticky.delete(code);
        this.emit(code, false);
      }
    }
    this.dispatchEvent(new Event("sticky"));
  }

  // --- Texte : PiKVM le traduit selon le clavier du PC ---

  type(text, slow = false) {
    this.text += text;
    return this.run(async () => {
      const all = this.text;
      this.text = "";
      if (!all) {
        return;
      }
      for (const [kind, value] of split(all, this.values.keymap)) {
        if (kind === "dead") {
          for (const code of value.mods) {
            this.emit(code, true);
          }
          this.link.key("BracketLeft", true);
          this.link.key("BracketLeft", false);
          for (const code of value.mods) {
            this.emit(code, false);
          }
          await pause(20);
        } else {
          await this.print(value, slow);
        }
      }
      this.used();
    }).catch((error) => toast(error.message, true));
  }

  async print(text, slow) {
    const query = new URLSearchParams({limit: 0, keymap: this.values.keymap, ...(slow ? {slow: 1} : {})});
    const answer = await fetch(`/api/hid/print?${query}`, {method: "POST", body: text, headers: {"Content-Type": "text/plain"}}).catch(() => null);
    if (!answer?.ok) {
      throw new Error("Le texte n'a pas pu être envoyé");
    }
  }

  // --- Clavier physique ---

  physical(ev, state) {
    ev.preventDefault();
    if (ev.repeat || !ev.code) {
      return;
    }
    let code = ev.code;
    if (code === "IntlBackslash" && ["`", "~"].includes(ev.key)) {
      code = "Backquote"; // Claviers Apple
    }
    if (MAC && !state && code.startsWith("Meta")) {
      this.releaseAll(); // macOS n'annonce pas le relâchement des autres touches
      return;
    }
    if (WINDOWS) { // AltGr arrive comme Ctrl + Alt : on attend de savoir
      const waiting = this.altgr;
      clearTimeout(this.altgr);
      this.altgr = null;
      if (waiting && !(state && code === "AltRight")) {
        this.emit("ControlLeft", true);
      }
      if (state && code === "ControlLeft" && !this.down.has(code)) {
        this.altgr = setTimeout(() => {
          this.altgr = null;
          this.emit("ControlLeft", true);
        }, 50);
        return;
      }
    }
    if (state || this.down.has(code)) {
      this.emit(code, state);
    }
    if (!state && !(code in MODS)) {
      this.used();
    }
  }
}

// AZERTY : â, ë… se tapent avec la touche ^ puis la lettre. Les majuscules
// accentuées n'existent pas sur ce clavier.
export function split(text, keymap) {
  text = text.normalize("NFC").replace(/\r\n?/g, "\n").replace(/[\u00a0\u202f]/g, " ").replace(/…/g, "...").replace(/—/g, "-").replace(/œ/g, "oe").replace(/Œ/g, "OE");
  if (!["fr", "fr-be"].includes(keymap)) {
    return [["text", text]];
  }
  text = text.replace(/[ÀÁÇÈÉÌÒÙ]/g, (c) => c.normalize("NFD")[0]);
  const parts = [];
  for (const piece of text.split(/([âêîôûäëïöüÂÊÎÔÛÄËÏÖÜ])/)) {
    if (/^[âêîôûäëïöüÂÊÎÔÛÄËÏÖÜ]$/.test(piece)) {
      const [letter, mark] = piece.normalize("NFD");
      parts.push(["dead", {mods: mark === "\u0308" ? ["ShiftLeft"] : []}], ["text", letter]);
    } else if (piece) {
      parts.push(["text", piece]);
    }
  }
  return parts;
}

// Le clavier d'Android ne donne pas de touches : on compare le texte avant et après.
const REST = "\u200b".repeat(3);

export function softKeyboard(field, keys) {
  let before = REST;
  const reset = () => { field.value = before = REST; field.setSelectionRange(REST.length, REST.length); };
  field.addEventListener("focus", reset);
  field.addEventListener("keydown", (ev) => {
    if (ev.isComposing || ev.keyCode === 229) {
      return;
    }
    if (ev.code) {
      return; // Clavier Bluetooth : traité comme un clavier normal
    }
    const code = {Enter: "Enter", Backspace: "Backspace", Tab: "Tab", ArrowLeft: "ArrowLeft", ArrowRight: "ArrowRight", ArrowUp: "ArrowUp", ArrowDown: "ArrowDown"}[ev.key];
    if (code) {
      ev.preventDefault();
      ev.stopPropagation();
      keys.press(code);
    }
  });
  const compare = () => {
    const now = field.value;
    let same = 0;
    while (same < now.length && same < before.length && now[same] === before[same]) {
      same++;
    }
    const removed = [...before.slice(same)].length;
    const added = now.slice(same).replaceAll("\u200b", "");
    before = now;
    for (let i = 0; i < removed; i++) {
      keys.press("Backspace");
    }
    if (added) {
      keys.type(added);
    }
  };
  field.addEventListener("input", (ev) => {
    compare();
    if (!ev.isComposing && (field.value.length > 60 || field.value.length < REST.length)) {
      reset();
    }
  });
  field.addEventListener("compositionend", () => setTimeout(() => {
    compare();
    if (field.value.length > 60 || field.value.length < REST.length) {
      reset();
    }
  }));
}

export const wake = () => kvmd("/hid/events/send_key?key=ShiftLeft", "POST");
