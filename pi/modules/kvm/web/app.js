// Page KVM : assemble la vidéo, le clavier, la souris et les panneaux.
import {$, el, get, post, kvmd, toast, ask, shell, cle} from "/portable/ui.js";
import * as envoi from "/portable/envoi.js";
import {Link, pause} from "./link.js";
import {Keys, MODS, softKeyboard, wake} from "./keys.js";
import {Video} from "./video.js";
import {View} from "./view.js";
import {Pointer} from "./pointer.js";
import {Zone, centered} from "./zone.js";

const ICONS = {
  back: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  keyboard: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
  bolt: '<path d="M13 3L5 13h6l-1 8 8-10h-6z"/>',
  text: '<path d="M5 6V4h14v2M12 4v16M9 20h6"/>',
  disc: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/>',
  key: '<path d="M8 3h8v6H8zM10.5 5.5v1M13.5 5.5v1M6 9h12v9a3 3 0 0 1-3 3H9a3 3 0 0 1-3-3z"/>',
  dir: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  gear: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
  shot: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  full: '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
  up: '<path d="M12 19V5M6 11l6-6 6 6"/>', down: '<path d="M12 5v14M6 13l6 6 6-6"/>',
  left: '<path d="M19 12H5M11 6l-6 6 6 6"/>', right: '<path d="M5 12h14M13 6l6 6-6 6"/>',
};
const icon = (name) => {
  const holder = document.createElement("template");
  holder.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;
  return holder.content.firstChild;
};
const touch = matchMedia("(pointer: coarse)");

const values = {keymap: "fr", touch: "pad", speed: "1.3", scroll: "1", invert: false, buttons: true, video: "auto", format: "auto", idle: "30", dot: true, awake: true, atx: false};
let schema = [];
let macros = [];
let panel = "";
let fps = 0;
let hammer = null;
let heldCode = null;
let resting = false; // Vidéo en pause, faute d'activité
let touched = Date.now();

const link = new Link();
const keys = new Keys(link, values);
const view = new View($("stage"), $("screen"), $("cursor"));
const video = new Video($("canvas"), $("image"));
const pointer = new Pointer(link, view, values);
const zone = new Zone();

// ===== État =====

const source = () => link.state.streamer?.streamer?.source;
const wired = () => link.state.hid?.keyboard?.online !== false;

function status() {
  const src = source();
  let kind = "good";
  let text;
  let message = null;
  if (resting) {
    [kind, text] = ["", "En pause"];
    message = ["Vidéo en pause", `Rien n'a bougé depuis ${values.idle} minutes : le Pi économise sa batterie. Bouge la souris ou touche l'écran pour reprendre.`];
  } else if (!link.open) {
    [kind, text] = ["bad", "Connexion…"];
    message = link.fails > 1 ? ["Le Pi ne répond pas", "Nouvel essai en cours. Vérifie qu'il est allumé et que cet appareil est sur le même réseau."] : ["Connexion…", ""];
  } else if (!src) {
    [kind, text] = ["warn", "Démarrage de la vidéo…"];
    message = ["Démarrage de la vidéo…", ""];
  } else if (!src.online) {
    [kind, text] = ["warn", "Pas d'image"];
    message = ["Le PC n'envoie pas d'image", "Il est éteint, en veille, ou le câble HDMI est débranché. Le clavier fonctionne quand même.", "wake"];
  } else {
    const {width, height} = src.resolution || {};
    const rate = video.mode === "mjpeg" ? src.captured_fps : fps;
    text = touch.matches ? `${width}×${height} · ${rate} i/s` : `${width}×${height} · ${rate} i/s · ${Math.round(link.rtt)} ms`;
    if (!wired()) {
      [kind, text] = ["warn", "USB non relié au PC"];
    }
  }
  $("status").className = kind;
  $("status-text").textContent = text;
  const signature = JSON.stringify(message);
  if ($("message").dataset.now !== signature) {
    $("message").dataset.now = signature;
    $("message").hidden = !message;
    $("message").replaceChildren(...(message ? [el("h2", {textContent: message[0]}), message[1] ? el("p", {textContent: message[1]}) : null,
      message[2] ? el("div", {className: "tools"}, el("button", {className: "main", textContent: "Réveiller le PC", onclick: () => wake().then(() => toast("Touche Maj envoyée"), fail)}),
        el("button", {textContent: "Entrer dans le BIOS", onclick: () => open("keys")})) : null].filter(Boolean) : []));
  }
  $("stage").classList.toggle("dark", Boolean(message));
  cursor();
}

function cursor() {
  const live = link.open && pointer.absolute;
  $("cursor").hidden = !live || (!touch.matches && !values.dot) || Boolean(source() && !source().online);
  $("stage").classList.toggle("live", live && !touch.matches);
  $("stage").classList.toggle("arrow", !live && !touch.matches);
}

const fail = (error) => toast(error.message, true);

// ===== Partie utile de l'image =====

function crop() {
  const {width, height} = video;
  if (!width) {
    return;
  }
  const [a, b] = String(values.format).split(":").map(Number);
  // 21:9 : les vrais écrans vont de 2,33 à 2,4 ; la mesure tranche si elle le peut.
  const forced = b ? centered(width, height, a === 21 ? 43 / 18 : a / b) : null;
  view.size(width, height, values.format === "auto" ? zone.found : forced);
}

function inspect() {
  if (values.format !== "auto" || document.hidden || !video.width || !source()?.online) {
    return;
  }
  try {
    if (zone.look(video.mode === "mjpeg" ? $("image") : $("canvas"), video.width, video.height)) {
      crop();
    }
  } catch { /* image pas encore prête */ }
}

// ===== Disposition =====

const tallest = new Map();

function layout() {
  // Peu de hauteur et clavier du téléphone ouvert : on ne garde que l'essentiel.
  // Il est ouvert si la page est nettement moins haute que d'habitude à cette largeur.
  const page = window.parent;
  tallest.set(page.innerWidth, Math.max(tallest.get(page.innerWidth) || 0, page.innerHeight));
  const squeezed = innerHeight < tallest.get(page.innerWidth) * 0.75;
  const typing = touch.matches && !$("keys").hidden && document.activeElement === $("soft") && squeezed && innerHeight < 480 && innerWidth > innerHeight;
  document.body.classList.toggle("typing", typing);
  shell().focusMode?.(typing);
  const tall = innerWidth <= 760 && innerHeight > innerWidth;
  view.top = tall && touch.matches;
  $("mouse").hidden = !(touch.matches && tall && values.buttons) || !$("keys").hidden;
  $("hint").hidden = !view.top || values.touch !== "pad" || Boolean(sessionStorage.getItem("kvm.hint"));
  view.measure();
  view.layout();
}

function zoomLabel() {
  $("reset-zoom").hidden = view.zoom < 1.02;
  $("reset-zoom").textContent = `× ${view.zoom.toFixed(1).replace(".", ",")}`;
  $("reset-zoom").title = "Revenir à l'image entière";
}

// ===== Barre de touches =====

const REPEAT = new Set(["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Backspace", "Delete", "PageUp", "PageDown"]);

function keyButton(label, code, name = "") {
  const button = el("button", {type: "button", ariaLabel: name || null}, ICONS[label] ? icon(label) : label);
  if (code in MODS) {
    button.dataset.mod = code;
    button.onpointerdown = (ev) => { ev.preventDefault(); keys.toggle(code); buzz(); };
    return button;
  }
  // Un défilement du bandeau ne doit pas taper de touche : on agit au clic.
  // Les flèches et l'effacement se répètent si on reste appuyé.
  let timer;
  let repeated = false;
  const stop = () => clearTimeout(timer);
  button.onpointerdown = () => {
    repeated = false;
    if (REPEAT.has(code)) {
      const again = () => { repeated = true; keys.press(code); timer = setTimeout(again, 110); };
      timer = setTimeout(again, 420);
    }
  };
  button.onpointerup = button.onpointercancel = button.onpointerleave = stop;
  button.onmousedown = (ev) => ev.preventDefault(); // Garde le clavier du téléphone ouvert
  button.oncontextmenu = (ev) => ev.preventDefault();
  button.onclick = () => {
    if (!repeated) {
      keys.press(code);
      buzz();
    }
  };
  return button;
}

const buzz = () => navigator.vibrate?.(8);

function drawKeys() {
  const soft = el("button", {type: "button", className: "grab", ariaLabel: "Clavier du téléphone", onmousedown: (ev) => ev.preventDefault(), onclick: () => ($("soft") === document.activeElement ? $("soft").blur() : $("soft").focus())}, icon("keyboard"));
  const row = (...list) => el("div", {}, ...list);
  const list = [
    row(touch.matches ? soft : null, ...Object.entries(MODS).filter(([c]) => c !== "AltRight").map(([c, n]) => keyButton(n, c)), keyButton("Échap", "Escape"), keyButton("Tab", "Tab")),
    row(keyButton("left", "ArrowLeft", "Gauche"), keyButton("up", "ArrowUp", "Haut"), keyButton("down", "ArrowDown", "Bas"), keyButton("right", "ArrowRight", "Droite"),
      keyButton("Entrée", "Enter"), keyButton("Suppr", "Delete"), keyButton("Effacer", "Backspace"), ...Array.from({length: 12}, (_, i) => keyButton(`F${i + 1}`, `F${i + 1}`)),
      keyButton("Début", "Home"), keyButton("Fin", "End"), keyButton("Page ↑", "PageUp"), keyButton("Page ↓", "PageDown"), keyButton("Inser", "Insert"), keyButton("AltGr", "AltRight"),
      keyButton("Verr. maj", "CapsLock"), keyButton("Verr. num", "NumLock"), keyButton("Impr. écran", "PrintScreen"), keyButton("Menu", "ContextMenu"), keyButton("Pause", "Pause"))];
  $("keys").replaceChildren(...list);
}

function drawSticky() {
  for (const button of $("keys").querySelectorAll("[data-mod]")) {
    const mode = keys.sticky.get(button.dataset.mod);
    button.className = mode || "";
    button.setAttribute("aria-pressed", String(Boolean(mode)));
  }
}

function toggleKeys() {
  const show = $("keys").hidden;
  $("keys").hidden = !show;
  close();
  if (show && touch.matches) {
    $("soft").focus();
  } else if (!show) {
    $("soft").blur();
    keys.releaseAll();
  }
  layout();
  drawTools();
}

// ===== Outils et panneaux =====

const TOOLS = [["keyboard", "Touches", "board"], ["bolt", "Raccourcis", "keys"], ["text", "Texte", "text"], ["disc", "ISO", "iso"], ["key", "Clé USB", "key"], ["gear", "Options", "options"]];

function drawTools() {
  $("tools").replaceChildren(...TOOLS.map(([glyph, name, id]) => el("button", {
    type: "button", className: "tool", title: name, ariaLabel: name, ariaPressed: String(id === "board" ? !$("keys").hidden : panel === id),
    onclick: () => (id === "board" ? toggleKeys() : panel === id ? close() : open(id)),
  }, icon(glyph), el("span", {textContent: name}))));
}

function open(id) {
  panel = id;
  keys.releaseAll();
  $("soft").blur();
  const page = {keys: shortcuts, text, iso, key: usbKey, options}[id];
  $("sheet").replaceChildren(el("header", {}, el("h2", {textContent: TOOLS.find((t) => t[2] === id)[1]}),
    el("button", {className: "icon", type: "button", ariaLabel: "Fermer", textContent: "×", onclick: close})), ...[page()].flat());
  $("sheet").hidden = false;
  $("sheet").scrollTop = 0;
  drawTools();
}

function close() {
  panel = "";
  $("sheet").hidden = true;
  drawTools();
  $("stage").focus({preventScroll: true});
}

const small = () => innerWidth <= 760 || innerHeight <= 500;
const chip = (label, work, main) => el("button", {type: "button", className: main ? "main" : "", textContent: label, onclick: work});
const title = (textContent) => el("h3", {textContent});

// --- Raccourcis ---

const COMMON = [["Ctrl+Alt+Suppr", "ControlLeft", "AltLeft", "Delete"], ["Windows", "MetaLeft"], ["Alt+Tab", "AltLeft", "Tab"], ["Alt+F4", "AltLeft", "F4"],
  ["Gestionnaire des tâches", "ControlLeft", "ShiftLeft", "Escape"], ["Exécuter (Win+R)", "MetaLeft", "KeyR"], ["Explorateur (Win+E)", "MetaLeft", "KeyE"], ["Menu Win+X", "MetaLeft", "KeyX"],
  ["Bureau (Win+D)", "MetaLeft", "KeyD"], ["Verrouiller (Win+L)", "MetaLeft", "KeyL"], ["Copier", "ControlLeft", "KeyC"], ["Coller", "ControlLeft", "KeyV"]];
const LINUX = [["Ctrl+C", "ControlLeft", "KeyC"], ["Ctrl+D", "ControlLeft", "KeyD"], ["Terminal (Ctrl+Alt+T)", "ControlLeft", "AltLeft", "KeyT"], ["Console 1", "ControlLeft", "AltLeft", "F1"],
  ["Console 2", "ControlLeft", "AltLeft", "F2"], ["Console 3", "ControlLeft", "AltLeft", "F3"], ["Bureau (F7)", "ControlLeft", "AltLeft", "F7"]];
const BOOT = [["Suppr", "Delete"], ["F2", "F2"], ["F12", "F12"], ["F11", "F11"], ["F10", "F10"], ["F9", "F9"], ["F8", "F8"], ["F1", "F1"], ["Échap", "Escape"], ["Entrée", "Enter"]];

function shortcuts() {
  const combo = ([label, ...codes]) => chip(label, () => { keys.press(...codes); buzz(); if (small()) { close(); } });
  const power = link.state.atx?.enabled && values.atx ? [title("Alimentation du PC"), el("div", {className: "chips"},
    chip("Appui sur Power", () => atx("power", "Appuyer sur le bouton Power ?")), chip("Forcer l'arrêt", () => atx("power_long", "Forcer l'arrêt du PC ?", "Le travail non enregistré sera perdu.")),
    chip("Reset", () => atx("reset", "Redémarrer brutalement le PC ?", "Le travail non enregistré sera perdu.")))] : [];
  return [
    title("Entrer dans le BIOS ou le menu de démarrage"),
    el("small", {textContent: "Choisis la touche, puis allume le PC : elle est envoyée en boucle jusqu'à ce que tu l'arrêtes."}),
    el("div", {className: "chips", style: "margin-top:10px"}, ...BOOT.map(([label, code]) => chip(label, () => startHammer(label, code)))),
    ...power,
    title("Mes raccourcis"),
    el("div", {className: "chips"}, ...macros.map((m, i) => el("span", {className: "own"}, chip(m.name, () => play(m)), el("button", {type: "button", textContent: "⋮", ariaLabel: `Modifier ${m.name}`, onclick: () => editMacro(i)}))),
      chip("+ Ajouter", () => editMacro(-1))),
    title("Windows"), el("div", {className: "chips"}, ...COMMON.map(combo)),
    title("Linux"), el("div", {className: "chips"}, ...LINUX.map(combo))];
}

async function atx(button, question, text = "") {
  if (await ask(question, text, "Oui", true)) {
    kvmd(`/atx/click?button=${button}`, "POST").then(() => toast("Envoyé"), fail);
  }
}

async function play(macro) {
  if (macro.keys) {
    keys.press(...macro.keys);
  } else {
    await keys.type(macro.text);
    if (macro.enter) {
      keys.press("Enter");
    }
  }
  buzz();
  if (small()) {
    close();
  }
}

const NAMES = {...MODS, ControlRight: "Ctrl droit", ShiftRight: "Maj droite", MetaRight: "Win droit", Delete: "Suppr", Escape: "Échap", Enter: "Entrée", Space: "Espace", Backspace: "Effacer", ArrowUp: "↑", ArrowDown: "↓", ArrowLeft: "←", ArrowRight: "→", Insert: "Inser", Home: "Début", End: "Fin", PageUp: "Page ↑", PageDown: "Page ↓", PrintScreen: "Impr. écran"};
const keyName = (code) => NAMES[code] || code.replace(/^(Key|Digit)/, "");

function editMacro(index) {
  const macro = macros[index] || {name: "", text: "", enter: false};
  let chosen = [...(macro.keys || [])];
  const name = el("input", {value: macro.name, required: true, maxLength: 30, placeholder: "Par exemple : Mise à jour"});
  const kind = el("select", {}, el("option", {value: "text", textContent: "Taper un texte"}), el("option", {value: "keys", textContent: "Appuyer sur des touches"}));
  kind.value = macro.keys ? "keys" : "text";
  const body = el("textarea", {value: macro.text || "", rows: 3, maxLength: 2000, spellcheck: false, autocapitalize: "none", ariaLabel: "Texte à taper"});
  const enter = el("input", {type: "checkbox", className: "switch", checked: Boolean(macro.enter)});
  const shown = el("strong");
  const list = el("select", {ariaLabel: "Ajouter une touche"}, el("option", {value: "", textContent: "Ajouter une touche…"}),
    ...[...Object.keys(MODS), "Delete", "Escape", "Tab", "Enter", "Space", "Backspace", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End", "PageUp", "PageDown", "Insert", "PrintScreen", ...Array.from({length: 12}, (_, i) => `F${i + 1}`),
      ...[..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"].map((c) => physicalLetter(c)), ...[..."1234567890"].map((c) => `Digit${c}`)].map((c) => el("option", {value: c, textContent: letterName(c)})));
  const drawChosen = () => { shown.textContent = chosen.map(letterName).join(" + ") || "Aucune touche"; };
  list.onchange = () => {
    if (list.value && !chosen.includes(list.value) && chosen.length < 5) {
      chosen.push(list.value);
    }
    list.value = "";
    drawChosen();
  };
  drawChosen();
  const texts = el("div", {style: "display:grid;gap:14px"}, body, el("label", {className: "line"}, enter, "Puis appuyer sur Entrée"), el("small", {textContent: "Enregistré en clair sur le Pi : évite d'y mettre un mot de passe."}));
  const combos = el("div", {className: "tools"}, shown, list, el("button", {type: "button", textContent: "Vider", onclick: () => { chosen = []; drawChosen(); }}));
  const swap = () => { texts.hidden = kind.value !== "text"; combos.hidden = kind.value !== "keys"; texts.style.display = texts.hidden ? "none" : "grid"; };
  kind.onchange = swap;
  swap();
  const store = async (next) => {
    try {
      macros = await post("/kvm/macros", {macros: next});
      open("keys");
    } catch (error) {
      fail(error);
    }
  };
  const form = el("form", {onsubmit: (ev) => {
    ev.preventDefault();
    if (kind.value === "keys" ? !chosen.length : !body.value) {
      toast(kind.value === "keys" ? "Choisis au moins une touche" : "Écris le texte à taper", true);
      return;
    }
    const next = [...macros];
    next[index < 0 ? next.length : index] = kind.value === "keys" ? {name: name.value.trim(), keys: chosen} : {name: name.value.trim(), text: body.value, enter: enter.checked};
    store(next);
  }}, el("label", {}, "Nom", name), el("label", {}, "Action", kind), texts, combos,
  el("div", {className: "tools"}, el("button", {className: "main", textContent: "Enregistrer"}), el("button", {type: "button", textContent: "Annuler", onclick: () => open("keys")}),
    index < 0 ? null : el("button", {type: "button", className: "bad", textContent: "Supprimer", onclick: () => store(macros.filter((_, i) => i !== index))})));
  $("sheet").replaceChildren(el("header", {}, el("h2", {textContent: index < 0 ? "Nouveau raccourci" : "Modifier le raccourci"})), form);
}

// Sur un PC en AZERTY, la touche marquée A est à la place du Q américain.
const AZERTY = {A: "KeyQ", Q: "KeyA", Z: "KeyW", W: "KeyZ", M: "Semicolon"};
const azerty = () => ["fr", "fr-be"].includes(values.keymap);
const physicalLetter = (c) => (azerty() && AZERTY[c]) || `Key${c}`;
const letterName = (code) => (azerty() && Object.keys(AZERTY).find((c) => AZERTY[c] === code)) || keyName(code);

function startHammer(label, code) {
  stopHammer();
  const end = Date.now() + 60000;
  const left = el("span");
  const beat = () => {
    const rest = Math.ceil((end - Date.now()) / 1000);
    if (rest <= 0 || !link.open) {
      stopHammer();
      return;
    }
    left.textContent = `${label} en boucle · ${rest} s`;
    link.key(code, true);
    setTimeout(() => link.key(code, false), 60);
  };
  $("hammer").replaceChildren(left, el("button", {type: "button", className: "main", textContent: "Arrêter", onclick: stopHammer}));
  $("hammer").hidden = false;
  hammer = setInterval(beat, 220);
  beat();
  if (small()) {
    close();
  }
}

function stopHammer() {
  clearInterval(hammer);
  hammer = null;
  $("hammer").hidden = true;
}

// --- Texte ---

let draft = "";

function text() {
  const area = el("textarea", {rows: 6, value: draft, placeholder: "Colle ou écris ici", spellcheck: false, autocapitalize: "none", ariaLabel: "Texte à envoyer"});
  area.oninput = () => { draft = area.value; };
  const slow = el("input", {type: "checkbox", className: "switch"});
  const send = async (enter) => {
    if (!area.value) {
      toast("Écris d'abord un texte", true);
      return;
    }
    for (const b of buttons) {
      b.disabled = true;
    }
    await keys.type(area.value, slow.checked);
    if (enter) {
      await keys.press("Enter");
    }
    for (const b of buttons) {
      b.disabled = false;
    }
    if (small()) {
      close();
    }
  };
  const buttons = [el("button", {type: "button", className: "main", textContent: "Taper sur le PC", onclick: () => send(false)}), el("button", {type: "button", textContent: "Taper + Entrée", onclick: () => send(true)})];
  const paste = navigator.clipboard?.readText ? el("button", {type: "button", textContent: "Coller", onclick: async () => {
    try {
      area.value = draft = await navigator.clipboard.readText();
    } catch {
      toast("Le navigateur refuse l'accès au presse-papiers. Colle à la main.", true);
    }
  }}) : null;
  const ocr = link.state.ocr?.ocr || link.state.ocr;
  return [area, el("div", {className: "tools", style: "margin:12px 0"}, ...buttons, paste),
    el("div", {className: "panel"}, setting("keymap"), el("div", {className: "row"}, el("div", {className: "grow"}, el("strong", {textContent: "Taper lentement"}), el("small", {textContent: "Si le PC perd des lettres"})), slow)),
    ...(ocr?.enabled ? [title("Lire du texte à l'écran"), el("small", {textContent: "Entoure une zone de l'image pour copier le texte qu'elle contient."}),
      el("div", {className: "tools", style: "margin-top:10px"}, el("button", {type: "button", textContent: "Choisir une zone", onclick: () => { close(); pickZone(ocr); }}))] : [])];
}

function pickZone(ocr) {
  const box = $("pick");
  const mark = el("i", {hidden: true});
  box.replaceChildren(mark, el("p", {textContent: "Entoure le texte à lire"}));
  box.hidden = false;
  let from = null;
  const spot = (ev) => pointer.spot(ev);
  const rect = (a, b) => ({left: Math.min(a[0], b[0]), top: Math.min(a[1], b[1]), width: Math.abs(a[0] - b[0]), height: Math.abs(a[1] - b[1])});
  const quit = () => { box.hidden = true; removeEventListener("keydown", escape, true); };
  const escape = (ev) => { if (ev.key === "Escape") { ev.preventDefault(); ev.stopImmediatePropagation(); quit(); } };
  addEventListener("keydown", escape, true);
  box.onpointerdown = (ev) => { ev.preventDefault(); box.setPointerCapture(ev.pointerId); from = spot(ev); };
  box.onpointermove = (ev) => {
    if (from) {
      const r = rect(from, spot(ev));
      mark.hidden = false;
      Object.assign(mark.style, Object.fromEntries(Object.entries(r).map(([k, v]) => [k, `${v}px`])));
    }
  };
  box.onpointercancel = quit;
  box.onpointerup = async (ev) => {
    const r = rect(from, spot(ev));
    quit();
    if (r.width < 8 || r.height < 8) {
      return;
    }
    const [x1, y1] = view.pixel(...view.at(r.left, r.top));
    const [x2, y2] = view.pixel(...view.at(r.left + r.width, r.top + r.height));
    toast("Lecture du texte…");
    const langs = ocr.langs?.default?.join(",") || "";
    const query = new URLSearchParams({ocr: 1, ocr_langs: langs, ocr_left: x1, ocr_top: y1, ocr_right: x2, ocr_bottom: y2});
    const answer = await fetch(`/api/streamer/snapshot?${query}`).catch(() => null);
    const found = answer?.ok ? (await answer.text()).trim() : null;
    if (found === null) {
      toast("La lecture a échoué", true);
      return;
    }
    if (!found) {
      toast("Aucun texte reconnu dans cette zone", true);
      return;
    }
    const field = el("textarea", {value: found, rows: 8, spellcheck: false, ariaLabel: "Texte lu"});
    const dialog = el("dialog", {}, el("h2", {textContent: "Texte lu à l'écran"}), field, el("div", {className: "tools"},
      el("button", {textContent: "Fermer", onclick: () => dialog.close()}),
      el("button", {className: "main", textContent: "Copier", onclick: async () => {
        await navigator.clipboard.writeText(field.value).then(() => toast("Copié"), () => { field.select(); document.execCommand("copy"); });
        dialog.close();
      }})));
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
  };
}

// --- ISO ---

const base = (path) => path.slice(path.lastIndexOf("/") + 1);
const parent = (path) => path.slice(0, Math.max(0, path.lastIndexOf("/")));
const weight = (n) => (n >= 1e9 ? `${(n / 1e9).toFixed(1).replace(".", ",")} Go` : n >= 1e6 ? `${Math.round(n / 1e6)} Mo` : n >= 1000 ? `${Math.round(n / 1000)} Ko` : `${n} o`);
const byName = (a, b) => base(a.path).localeCompare(base(b.path), "fr", {numeric: true});
const places = {iso: "", key: ""}; // Dossier ouvert dans chaque panneau

// Liste rangée par dossiers, avec une recherche partout dès qu'elle est longue.
function browser(id, all, {row, empty, first = []}) {
  const files = all.filter((f) => !f.dir);
  const folders = new Set(all.filter((f) => f.dir).map((f) => f.path));
  while (places[id] && !folders.has(places[id])) {
    places[id] = parent(places[id]);
  }
  const box = el("div");
  let word = "";
  const count = (dir) => files.filter((f) => f.path.startsWith(`${dir}/`)).length;
  const go = (dir) => { places[id] = dir; draw(); };
  const draw = () => {
    const dir = places[id];
    const shown = word ? files.filter((f) => f.path.toLocaleLowerCase("fr").includes(word)).sort(byName) : files.filter((f) => parent(f.path) === dir).sort(byName);
    const inside = word ? [] : [...folders].filter((f) => parent(f) === dir).map((path) => ({path})).sort(byName);
    const list = el("div", {className: "panel files"},
      ...inside.map(({path}) => el("button", {type: "button", className: "dir", onclick: () => go(path)}, icon("dir"), base(path), el("small", {textContent: count(path)}))),
      ...shown.map((f) => row(f, word ? parent(f.path) : "")));
    if (!list.children.length) {
      list.append(el("p", {className: "muted", textContent: word ? "Aucun résultat" : dir ? "Dossier vide" : empty}));
    }
    box.replaceChildren(...[
      !word && !dir && first.length ? el("div", {}, title("Récentes"), el("div", {className: "panel files"}, ...first.map((f) => row(f, parent(f.path)))), title("Toutes")) : null,
      !word && dir ? el("div", {className: "trail"}, el("button", {type: "button", ariaLabel: "Dossier précédent", onclick: () => go(parent(dir))}, icon("left")), el("strong", {textContent: dir.replaceAll("/", " / ")})) : null,
      list].filter(Boolean));
  };
  draw();
  return [files.length > 8 ? el("input", {type: "search", placeholder: "Rechercher", ariaLabel: "Rechercher", style: "width:100%;margin-bottom:10px", oninput: (ev) => { word = ev.target.value.trim().toLocaleLowerCase("fr"); draw(); }}) : null, box].filter(Boolean);
}

const note = (f, where) => el("small", {textContent: [weight(f.size), where].filter(Boolean).join(" · ")});

// Lance une action depuis un bouton, puis redessine le panneau.
const worker = (path, draw) => async (ev, job) => {
  const button = ev.currentTarget;
  button.disabled = true;
  try {
    await job();
  } catch (error) {
    fail(error);
  }
  draw(await get(path).catch(() => null));
};

function iso() {
  const holder = el("div", {}, el("p", {className: "muted", textContent: "Lecture des images…"}));
  const manage = el("div", {className: "tools", style: "margin-top:14px"}, el("button", {type: "button", textContent: "Gérer les images", onclick: () => shell().open("iso")}));
  let recent = 3;
  const draw = (s) => {
    if (!s) {
      return;
    }
    const parts = [];
    if (s.mode === "disk") {
      parts.push(el("p", {textContent: "Tout le stockage est prêté au PC : il gère lui-même les images."}));
    } else if (s.problem) {
      parts.push(el("p", {className: "notice bad", textContent: s.problem}));
    } else {
      if (s.mode === "image") {
        parts.push(el("div", {className: "notice"}, el("div", {className: "grow"}, el("strong", {textContent: base(s.image)}), el("small", {style: "display:block", textContent: s.cdrom ? "Branchée comme lecteur CD" : "Branchée comme clé USB"})),
          el("button", {type: "button", textContent: "Éjecter", onclick: (ev) => work(ev, async () => { await kvmd("/msd/set_connected?connected=0", "POST"); toast("Image éjectée"); })})));
      }
      const files = s.files.filter((f) => f.dir || (f.path !== s.image && !f.incomplete && /\.(iso|img|raw|dd|bin|ima|vfd)$/i.test(f.path)));
      // Un dossier sans image n'a rien à faire ici.
      const useful = files.filter((f) => !f.dir || files.some((g) => !g.dir && g.path.startsWith(`${f.path}/`)));
      const first = (s.recent || []).map((path) => useful.find((f) => !f.dir && f.path === path)).filter(Boolean).slice(0, recent);
      parts.push(...browser("iso", useful, {first, empty: s.mode === "image" ? "Aucune autre image sur le Pi." : "Aucune image sur le Pi. Ajoutes-en depuis la page ISO.",
        row: (f, where) => el("button", {type: "button", onclick: (ev) => work(ev, () => plug(f, s))}, base(f.path), note(f, where))}));
    }
    holder.replaceChildren(...parts);
  };
  const work = worker("/iso", draw);
  Promise.all([get("/iso"), get("/modules").catch(() => ({}))]).then(([s, modules]) => {
    recent = modules.iso?.values.recent ?? recent;
    draw(s);
  }, (error) => holder.replaceChildren(el("p", {className: "notice bad", textContent: error.message})));
  return [holder, manage];
}

async function plug(file, before) {
  const options = (await get("/modules")).iso?.values || {};
  const cdrom = options.drive === "cdrom" || (options.drive !== "flash" && /\.iso$/i.test(file.path));
  if (before.mode === "image") {
    await kvmd("/msd/set_connected?connected=0", "POST");
  }
  await kvmd(`/msd/set_params?image=${encodeURIComponent(file.path)}&cdrom=${cdrom ? 1 : 0}&rw=0`, "POST");
  await kvmd("/msd/set_connected?connected=1", "POST");
  if (cdrom !== before.cdrom && options.replug !== false) {
    await post("/iso/replug");
  }
  toast("Image branchée au PC. Redémarre-le pour l'utiliser.");
}

// --- Clé USB virtuelle ---

let drawKey = () => {};

function usbKey() {
  const holder = el("div", {}, el("p", {className: "muted", textContent: "Lecture de la clé…"}));
  const picker = el("input", {type: "file", multiple: true, hidden: true});
  const manage = el("div", {className: "tools", style: "margin-top:14px"}, el("button", {type: "button", textContent: "Gérer la clé", onclick: () => shell().open("cle")}));
  let state = null;
  let shown = "";
  const draw = (s) => {
    state = s || state;
    const sending = envoi.items().filter((i) => i.state !== "done");
    // Un rafraîchissement sans nouveauté ne doit pas gêner un appui.
    const signature = JSON.stringify([state, sending.map((i) => [i.name, i.state, Math.round(i.sent / i.size * 50), i.error])]);
    if (!state || signature === shown) {
      return;
    }
    shown = signature;
    const parts = [];
    if (state.problem) {
      parts.push(el("p", {className: "notice bad", textContent: state.problem}));
    } else if (state.job.state === "run") {
      parts.push(el("p", {textContent: `${state.job.text}…`}));
    } else if (!state.exists) {
      parts.push(el("p", {textContent: "Une clé USB virtuelle pour échanger des fichiers avec le PC. Crée-la une fois depuis « Gérer la clé »."}));
    } else {
      parts.push(el("div", {className: "notice"}, el("div", {className: "grow"}, el("strong", {textContent: state.attached ? "Branchée au PC" : "Débranchée du PC"}),
        el("small", {style: "display:block", textContent: state.busy ? "Le PC écrit sur la clé…" : `${weight(state.free)} libres`})),
      el("button", {type: "button", className: state.attached ? "" : "main", disabled: envoi.busy(), textContent: state.attached ? "Débrancher" : "Brancher",
        onclick: (ev) => work(ev, async () => { await cle.plug(!state.attached); toast(state.attached ? "Clé débranchée" : "Le PC voit la clé"); })})));
      parts.push(...sending.map((i) => el("div", {}, el("small", {textContent: i.state === "error" ? `${i.name} : ${i.error}` : i.name, style: i.state === "error" ? "color:var(--bad)" : ""}),
        i.state === "error" ? null : el("progress", {max: i.size || 1, value: i.sent}))));
      parts.push(...browser("key", state.files, {empty: "La clé est vide.", row: (f, where) => el("button", {type: "button", title: "Télécharger", onclick: () => cle.download(f.path)}, base(f.path), note(f, where))}));
      parts.push(el("div", {className: "tools", style: "margin-top:14px"}, el("button", {type: "button", disabled: state.attached, textContent: "Envoyer des fichiers", onclick: () => picker.click()}),
        el("small", {textContent: state.attached ? "Débranche la clé pour y envoyer des fichiers. Touche un fichier pour le télécharger." : "Touche un fichier pour le télécharger."})));
    }
    holder.replaceChildren(...parts);
  };
  const refresh = () => get("/cle").then(draw, (error) => state || holder.replaceChildren(el("p", {className: "notice bad", textContent: error.message})));
  const work = worker("/cle", draw);
  drawKey = (finished) => (finished ? refresh() : draw());
  picker.onchange = () => {
    for (const file of picker.files) {
      envoi.add(file, places.key);
    }
    picker.value = "";
  };
  refresh();
  const timer = setInterval(() => {
    if (!holder.isConnected) {
      clearInterval(timer);
    } else if (!document.hidden) {
      refresh();
    }
  }, 3000);
  return [holder, picker, manage];
}

envoi.setup("/cle", (finished) => drawKey(finished));

// --- Options ---

function setting(key, after) {
  const field = schema.find((f) => f.key === key);
  if (!field) {
    return el("span", {hidden: true});
  }
  const save = async (value, revert) => {
    const old = values[key];
    values[key] = value;
    after?.();
    try {
      await post("/module", {id: "kvm", key, value});
    } catch (error) {
      values[key] = old;
      revert(old);
      after?.();
      fail(error);
    }
  };
  let input;
  if (field.type === "switch") {
    input = el("input", {type: "checkbox", className: "switch", checked: values[key], ariaLabel: field.label});
    input.onchange = () => save(input.checked, (old) => { input.checked = old; });
  } else {
    input = el("select", {ariaLabel: field.label}, ...field.options.map(([value, textContent]) => el("option", {value, textContent})));
    input.value = values[key];
    input.onchange = () => save(input.value, (old) => { input.value = old; });
  }
  return el("div", {className: "row"}, el("div", {className: "grow"}, el("strong", {textContent: field.label}), field.help ? el("small", {textContent: field.help}) : null), input);
}

const PRESETS = {eco: ["Économe", {desired_fps: 15, h264_bitrate: 1500, quality: 60}], normal: ["Équilibrée", {desired_fps: 30, h264_bitrate: 5000, quality: 80}], sharp: ["Nette", {desired_fps: 30, h264_bitrate: 12000, quality: 95}]};

function options() {
  const {params = {}, limits = {}} = link.state.streamer || {};
  const fitted = (set) => Object.fromEntries(Object.entries(set).filter(([k]) => params[k] !== undefined).map(([k, v]) => [k, limits[k] ? Math.max(limits[k].min, Math.min(limits[k].max, v)) : v]));
  const now = Object.keys(PRESETS).find((id) => Object.entries(fitted(PRESETS[id][1])).every(([k, v]) => params[k] === v));
  const quality = el("div", {className: "chips"}, ...Object.entries(PRESETS).map(([id, [name, set]]) => chip(name, async () => {
    try {
      await kvmd(`/streamer/set_params?${new URLSearchParams(fitted(set))}`, "POST");
      toast(`Image ${name.toLowerCase()}, la vidéo redémarre`);
      for (const [i, b] of [...quality.children].entries()) {
        b.className = Object.keys(PRESETS)[i] === id ? "main" : "";
      }
    } catch (error) {
      fail(error);
    }
  }, id === now)));
  const {hid} = link.state;
  const outputs = hid?.mouse?.outputs;
  const NAMED = {usb: "Absolue (Windows, Linux)", usb_rel: "Relative (BIOS, jeux)", usb_win98: "Absolue, Windows 98"};
  const mode = outputs?.available?.length > 1 ? el("select", {ariaLabel: "Type de souris"}, ...outputs.available.map((o) => el("option", {value: o, textContent: NAMED[o] || o}))) : null;
  if (mode) {
    mode.value = outputs.active;
    mode.onchange = () => kvmd(`/hid/set_params?mouse_output=${encodeURIComponent(mode.value)}`, "POST").catch(fail);
  }
  const jiggler = hid?.jiggler?.enabled ? el("input", {type: "checkbox", className: "switch", checked: hid.jiggler.active, ariaLabel: "Empêcher la veille du PC"}) : null;
  if (jiggler) {
    jiggler.onchange = () => kvmd(`/hid/set_params?jiggler=${jiggler.checked ? 1 : 0}`, "POST").catch((error) => { jiggler.checked = !jiggler.checked; fail(error); });
  }
  const line = (name, help, input) => el("div", {className: "row"}, el("div", {className: "grow"}, el("strong", {textContent: name}), help ? el("small", {textContent: help}) : null), input);
  const gestures = values.touch === "pad"
    ? [["Glisser", "déplacer le curseur"], ["Toucher", "clic gauche"], ["Deux fois", "double-clic"], ["Toucher, puis glisser", "tenir le clic"], ["Appui long", "clic droit"], ["Deux doigts", "défiler, ou clic droit d'un petit coup"], ["Pincer", "agrandir l'image"]]
    : [["Toucher", "cliquer à cet endroit"], ["Glisser", "tenir le clic"], ["Appui long", "clic droit"], ["Deux doigts", "défiler, ou déplacer l'image agrandie"], ["Pincer", "agrandir l'image"]];
  return [
    title("Qualité de l'image"), quality,
    ...(touch.matches ? [title("Écran tactile"), el("div", {className: "panel"}, setting("touch", () => { layout(); open("options"); }), setting("speed"), setting("scroll"), setting("buttons", layout)),
      title("Gestes"), el("dl", {className: "gestures"}, ...gestures.flatMap(([a, b]) => [el("dt", {textContent: a}), el("dd", {textContent: b})]))] : []),
    title("Machine contrôlée"),
    el("div", {className: "panel"}, setting("keymap"), mode ? line("Type de souris", "Passe en relative si le curseur ne bouge pas", mode) : null,
      jiggler ? line("Empêcher la veille du PC", "", jiggler) : null,
      line("Clavier ou souris bloqués", "Relâche tout, puis rebranche la prise USB", el("button", {type: "button", textContent: "Réparer", onclick: async (ev) => {
        const button = ev.currentTarget;
        button.disabled = true;
        keys.releaseAll();
        pointer.releaseAll();
        try {
          await kvmd("/hid/reset", "POST");
          await post("/iso/replug");
          toast("Clavier et souris reconnectés");
        } catch (error) {
          fail(error);
        }
        button.disabled = false;
      }}))),
    title("Cette page"),
    el("div", {className: "panel"}, setting("video", () => video.start(values.video)), setting("format", () => { zone.reset(); crop(); inspect(); }), touch.matches ? null : setting("scroll"), setting("invert"), touch.matches ? setting("awake", awake) : setting("dot", cursor)),
    el("div", {className: "tools", style: "margin-top:16px"}, el("button", {type: "button", textContent: "Interface d'origine", onclick: () => window.open("/kvm/", "_blank")}))];
}

// ===== Capture d'écran =====

async function shot() {
  try {
    const answer = await fetch("/api/streamer/snapshot?allow_offline=1", {signal: AbortSignal.timeout(15000)});
    if (!answer.ok) {
      throw new Error();
    }
    const url = URL.createObjectURL(await answer.blob());
    const now = new Date();
    const part = (n) => String(n).padStart(2, "0");
    el("a", {href: url, download: `KVM ${now.getFullYear()}-${part(now.getMonth() + 1)}-${part(now.getDate())} ${part(now.getHours())}h${part(now.getMinutes())}m${part(now.getSeconds())}.jpg`}).click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    toast("Capture enregistrée");
  } catch {
    toast("La capture a échoué", true);
  }
}

// ===== Démarrage =====

let lock = null;
async function awake() {
  try {
    if (values.awake && touch.matches && !document.hidden && link.wanted) {
      lock = lock && !lock.released ? lock : await navigator.wakeLock?.request("screen");
    } else {
      await lock?.release();
      lock = null;
    }
  } catch { /* batterie faible : le téléphone refuse */ }
}

// Page masquée : on relâche tout et on coupe la vidéo, le Pi se repose.
function visible() {
  if (document.hidden || resting) {
    stopHammer();
    keys.releaseAll();
    pointer.releaseAll();
    video.stop();
    link.stop();
  } else if (!link.wanted) {
    link.start();
    video.start(values.video);
  }
  awake();
}

// Une page oubliée ouverte ferait tourner la vidéo pour rien.
function rest() {
  const limit = Number(values.idle) * 60000;
  const idle = Boolean(limit) && !document.hidden && !hammer && Date.now() - touched > limit;
  if (idle !== resting) {
    resting = idle;
    visible();
    status();
  }
}

function alive() {
  touched = Date.now();
  if (resting) {
    rest();
  }
}

const typing = (ev) => ev.target !== $("soft") && ev.target.closest?.("input, textarea, select, dialog");

function listen() {
  addEventListener("keydown", (ev) => {
    if (typing(ev) || (ev.target === $("soft") && !ev.code)) {
      return;
    }
    if ((ev.code === "Enter" || ev.code === "Space") && ev.target.closest?.("#sheet button, #top button")) {
      heldCode = ev.code; // Bouton de la page choisi au clavier
      return;
    }
    keys.physical(ev, true);
  });
  addEventListener("keyup", (ev) => {
    if (heldCode === ev.code) {
      heldCode = null;
      return;
    }
    if (!typing(ev) && !(ev.target === $("soft") && !ev.code)) {
      keys.physical(ev, false);
    }
  });
  addEventListener("blur", () => { keys.releaseAll(); pointer.releaseAll(); });
  for (const name of ["pointerdown", "pointermove", "keydown", "wheel"]) {
    addEventListener(name, alive, {capture: true, passive: true});
  }
  document.addEventListener("visibilitychange", () => { touched = Date.now(); resting = false; visible(); });
  addEventListener("pagehide", () => { keys.releaseAll(); link.stop(); video.stop(); });
  addEventListener("pageshow", (ev) => ev.persisted && visible());
  softKeyboard($("soft"), keys);
  keys.addEventListener("sticky", drawSticky);
  // Quitter le clavier du téléphone par son propre bouton retour.
  $("stage").tabIndex = -1;
  pointer.onuse = () => {
    if (document.activeElement !== $("soft")) {
      $("stage").focus({preventScroll: true});
    }
    if (panel && small()) {
      close();
    }
    if (!$("hint").hidden) {
      sessionStorage.setItem("kvm.hint", "1");
      $("hint").hidden = true;
    }
  };
  pointer.onzoom = zoomLabel;
  for (const button of $("mouse").children) {
    const name = button.dataset.button;
    const set = (state) => (ev) => { ev.preventDefault(); button.classList.toggle("on", state); pointer.button(name, state); };
    button.onpointerdown = (ev) => { button.setPointerCapture(ev.pointerId); set(true)(ev); buzz(); };
    button.onpointerup = button.onpointercancel = set(false);
    button.oncontextmenu = (ev) => ev.preventDefault();
  }
  $("reset-zoom").onclick = () => { view.zoomTo(1); zoomLabel(); };
  $("leave").onclick = () => shell().open("");
  $("status").onclick = () => (panel === "options" ? close() : open("options"));
  $("shot").onclick = shot;
  $("full").onclick = async () => {
    if (document.fullscreenElement) {
      document.exitFullscreen();
      return;
    }
    await document.documentElement.requestFullscreen({navigationUI: "hide"}).catch(() => toast("Le navigateur refuse le plein écran", true));
    if (touch.matches) {
      screen.orientation?.lock?.("landscape").catch(() => {});
    }
  };
  document.addEventListener("fullscreenchange", () => {
    if (document.fullscreenElement) {
      navigator.keyboard?.lock?.().catch(() => {});
    } else {
      navigator.keyboard?.unlock?.();
      screen.orientation?.unlock?.();
    }
  });
  addEventListener("resize", layout);
  touch.addEventListener("change", () => { drawKeys(); layout(); cursor(); });
  $("soft").addEventListener("focus", layout);
  $("soft").addEventListener("blur", () => setTimeout(layout));
  for (const name of ["link", "streamer", "hid"]) {
    link.addEventListener(name, status);
  }
  link.addEventListener("link", () => {
    if (!link.open) {
      keys.down.clear();
      keys.sticky.clear();
      drawSticky();
      pointer.held.clear();
      stopHammer();
    }
  });
  video.addEventListener("size", () => { zone.reset(); crop(); });
  const look = () => { inspect(); setTimeout(look, zone.settled ? 3000 : 700); };
  look();
  video.addEventListener("fallback", () => toast("H.264 ne passe pas ici, passage en MJPEG"));
  let before = 0;
  setInterval(() => {
    fps = video.frames - before;
    before = video.frames;
    if (!document.hidden) {
      rest();
      status();
    }
  }, 1000);
}

async function main() {
  for (const [id, name] of [["leave", "back"], ["shot", "shot"], ["full", "full"]]) {
    $(id).append(icon(name));
  }
  $("full").hidden = !document.fullscreenEnabled;
  $("hint").textContent = "Glisse ici pour déplacer la souris, touche pour cliquer";
  drawKeys();
  drawTools();
  listen();
  layout();
  status();
  // La vidéo n'attend pas les réglages plus d'un instant.
  const load = Promise.all([get("/modules"), get("/kvm/macros")]).then(([modules, list]) => {
    schema = modules.kvm?.settings || [];
    Object.assign(values, modules.kvm?.values);
    macros = list;
    layout();
  }).catch(fail);
  await Promise.race([load, pause(1500)]);
  visible();
  $("stage").focus({preventScroll: true});
}

main();
