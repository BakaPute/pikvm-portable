// Coquille de l'interface Portable. Les modules viennent des manifestes
// /usr/share/kvmd/extras/*/manifest.yaml, lus par PiKVM à chaque demande.
const $ = (id) => document.getElementById(id);
const LINES = {
  home: '<path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/>',
  kvm: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  webterm: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M13 15h4"/>',
  logout: '<path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4M10 8l-4 4 4 4M6 12h9"/>',
};
const KVM = {id: "kvm", name: "KVM", path: "modules/kvm", description: "Écran, clavier et souris de la machine", place: -Infinity};
const TEXTS = {webterm: "Ligne de commande du Pi"};

let modules = [KVM];
let current = "";
let signature = "";
const frames = new Map();
const settings = {}; // Réglages des modules, voir le menu Réglages
const THEMES = {
  portable: {background: "#1b1f26", foreground: "#d5dbe3", cursor: "#62c6f2"},
  black: {background: "#000000", foreground: "#d2d2d2", cursor: "#ffffff"},
  green: {background: "#000000", foreground: "#4dff88", cursor: "#4dff88"},
  light: {background: "#fafafa", foreground: "#24292f", cursor: "#24292f", selectionBackground: "#b6d7ff"},
};

function icon(module) {
  const el = document.createElement("span");
  el.className = "icon";
  if (LINES[module.id]) {
    el.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${LINES[module.id]}</svg>`;
  } else {
    el.classList.add("mask");
    el.style.setProperty("--src", `url("${encodeURI("/" + String(module.icon || "share/svg/led-square.svg"))}")`);
  }
  return el;
}

function span(tag, className, text) {
  const el = document.createElement(tag);
  el.className = className;
  el.textContent = text;
  return el;
}

function draw() {
  $("modules").replaceChildren(...modules.map((m) => {
    const slot = span("div", "slot", "");
    const link = span("a", "item", "");
    link.href = `#/${m.id}`;
    link.title = m.name;
    if (m.id === current) {
      link.setAttribute("aria-current", "page");
    }
    link.append(icon(m), span("span", "label", m.name));
    slot.append(link);
    if (frames.has(m.id)) {
      const close = span("button", "close", "×");
      close.type = "button";
      close.title = `Fermer ${m.name}`;
      close.setAttribute("aria-label", close.title);
      close.onclick = () => closeModule(m.id);
      slot.append(close);
    }
    return slot;
  }));
  $("cards").replaceChildren(...modules.map((m) => {
    const card = span("a", "card", "");
    card.href = `#/${m.id}`;
    const text = document.createElement("span");
    text.append(span("strong", "", m.name), span("small", "", TEXTS[m.id] || m.description || ""));
    card.append(icon(m), text);
    return card;
  }));
  $("home-link").toggleAttribute("aria-current", !current);
}

// Un module masqué se croit dans un onglet inactif : PiKVM relâche alors les
// touches et peut suspendre la vidéo (réglage « Suspend stream »).
function prepare(id, frame) {
  let win, doc, path;
  try {
    win = frame.contentWindow;
    doc = frame.contentDocument;
    path = win.location.pathname;
  } catch {
    return; // Module servi par un autre site
  }
  if (path === "/login" || path === "/login/") {
    location.href = "/login/";
    return;
  }
  if (path === "/" || path === "/index.html" || path.startsWith("/portable")) {
    closeModule(id);
    location.hash = "#/";
    return;
  }
  const hidden = () => id !== current || document.hidden;
  Object.defineProperty(doc, "hidden", {configurable: true, get: hidden});
  Object.defineProperty(doc, "visibilityState", {configurable: true, get: () => (hidden() ? "hidden" : "visible")});
  doc.addEventListener("click", (ev) => {
    const link = ev.target.closest?.("a[href]");
    if (link && link.target !== "_blank" && link.origin === location.origin && link.pathname === "/") {
      ev.preventDefault();
      location.hash = "#/";
    }
  }, true);
  if (id === current) {
    win.focus();
  } else {
    notify(id);
  }
}

function notify(id) {
  try {
    const doc = frames.get(id)?.contentDocument;
    doc?.dispatchEvent(new doc.defaultView.Event("visibilitychange"));
  } catch { /* autre site */ }
}

function address(module) {
  const path = `/${String(module.path).replace(/^\/+|\/+$/g, "")}/`;
  if (module.id !== "webterm") {
    return path;
  }
  const {theme, ...values} = settings.webterm || {};
  return `${path}?${new URLSearchParams({disableLeaveAlert: "true", ...values, theme: JSON.stringify(THEMES[theme] || THEMES.portable)})}`;
}

function openFrame(module) {
  const frame = document.createElement("iframe");
  frame.title = module.name;
  frame.allow = "fullscreen; autoplay; clipboard-read; clipboard-write; microphone; camera; keyboard-map; screen-wake-lock";
  frame.addEventListener("load", () => prepare(module.id, frame));
  frame.src = address(module);
  frames.set(module.id, frame);
  $("stage").append(frame);
}

function closeModule(id) {
  frames.get(id)?.remove();
  frames.delete(id);
  if (current === id) {
    location.hash = "#/";
  }
  draw();
}

function route() {
  const wanted = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
  const module = modules.find((m) => m.id === wanted);
  const previous = current;
  current = module ? module.id : "";
  document.body.classList.toggle("deep", current === "kvm");
  if (module && !frames.has(module.id)) {
    openFrame(module);
  }
  $("home").classList.toggle("on", !current);
  for (const [id, frame] of frames) {
    frame.classList.toggle("on", id === current);
  }
  if (previous && previous !== current) {
    notify(previous);
  }
  if (current) {
    notify(current);
    frames.get(current).contentWindow?.focus();
  } else {
    document.activeElement?.blur?.();
    window.focus();
  }
  document.title = `${module ? module.name : "Accueil"} · ${$("host").textContent}`;
  draw();
}

function apply(info) {
  const extras = Object.entries(info.extras || {})
    .filter(([id, m]) => id !== "kvm" && m && m.path && (m.place ?? 0) >= 0 && (m.enabled || m.started))
    .map(([id, m]) => ({...m, id, name: String(m.name || id), place: Number(m.place) || 0}))
    .sort((a, b) => a.place - b.place || a.name.localeCompare(b.name));
  if (info.extras) { // null : lecture en erreur, on garde la liste précédente
    const next = JSON.stringify(extras);
    if (next !== signature) {
      signature = next;
      modules = [KVM, ...extras];
      for (const id of [...frames.keys()]) {
        if (!modules.some((m) => m.id === id)) {
          closeModule(id);
        }
      }
      route();
    }
  }
  $("logout").hidden = !info.auth?.enabled;
  $("host").textContent = info.node?.host || "PiKVM";

  const health = info.health;
  const percent = (value) => (value == null ? "–" : `${Math.round(value)} %`);
  const temp = health?.temp?.cpu;
  $("s-temp").textContent = temp == null ? "–" : `${Number(temp).toFixed(1).replace(".", ",")} °C`;
  $("s-cpu").textContent = percent(health?.cpu?.percent);
  $("s-mem").textContent = percent(health?.mem?.percent);
  const up = info.uptime?.parts;
  $("s-up").textContent = up ? `${up.days ? `${up.days} j ` : ""}${up.hours} h ${String(up.minutes).padStart(2, "0")}` : "–";
  const flags = health?.throttling?.parsed_flags || {};
  const alert = flags.undervoltage?.now ? "Tension d'alimentation trop basse"
    : (flags.freq_capped?.now || flags.throttled?.now) ? "Processeur ralenti (chaleur ou alimentation)" : "";
  status(alert || "En ligne", Boolean(alert));
}

function status(text, warn) {
  $("state").textContent = text;
  $("state").classList.toggle("warn", warn);
}

async function refresh() {
  try {
    let answer = await fetch("/api/info?legacy=0&fields=auth,node,extras,health,uptime", {cache: "no-store", signal: AbortSignal.timeout(15000)});
    if (answer.status === 400) { // Version de PiKVM sans certains champs
      answer = await fetch("/api/info?fields=auth,extras", {cache: "no-store", signal: AbortSignal.timeout(15000)});
    }
    if (answer.status === 401 || answer.status === 403) {
      leave();
      return;
    }
    if (!answer.ok) {
      throw new Error(answer.status);
    }
    apply((await answer.json()).result);
  } catch (error) {
    console.warn("Portable:", error);
    status("Le Pi ne répond pas. Nouvel essai en cours…", true);
  }
}

async function loadSettings() {
  try {
    const answer = await fetch("/portable/api/modules", {cache: "no-store", signal: AbortSignal.timeout(4000)});
    for (const [id, module] of Object.entries((await answer.json()).result)) {
      settings[id] = module.values;
    }
  } catch { /* valeurs par défaut */ }
}

// Ouvrir l'interface par un nouveau réseau Wi-Fi prouve qu'il fonctionne.
async function confirmWifi() {
  try {
    const answer = await fetch("/portable/api/wifi/pending", {cache: "no-store", signal: AbortSignal.timeout(8000)});
    if ((await answer.json()).result.confirm) {
      await fetch("/portable/api/wifi/confirm", {method: "POST", body: "{}", headers: {"Content-Type": "application/json", "X-Portable": "1"}});
    }
  } catch { /* nouvel essai au prochain passage */ }
}

// Accès pour les pages de modules (même site).
window.portable = {
  isOpen: (id) => frames.has(id),
  reload(id) {
    const module = modules.find((m) => m.id === id);
    if (module && frames.has(id)) {
      closeModule(id);
      openFrame(module);
      draw();
    }
  },
  open(id) {
    location.hash = `#/${id}`;
  },
  focusMode(on) {
    document.body.classList.toggle("focus", on);
  },
  settings(id, values) {
    settings[id] = values;
  },
};

// Selon le navigateur et l'écran, le clavier du téléphone réduit la page, la
// recouvre ou la fait glisser. La coquille occupe toujours la partie visible.
function fit() {
  const seen = window.visualViewport;
  const covered = seen && Math.abs(seen.scale - 1) < 0.01 && (innerHeight - seen.height > 1 || seen.offsetTop > 1);
  document.body.style.height = covered ? `${seen.height}px` : "";
  document.body.style.transform = covered && seen.offsetTop > 1 ? `translateY(${seen.offsetTop}px)` : "";
}

// Batterie : valeur sur l'accueil, et alerte par-dessus n'importe quel module.
const told = {low: false, full: false};
let hide;
async function battery() {
  let b;
  try {
    b = (await (await fetch("/portable/api/batterie/bref", {cache: "no-store", signal: AbortSignal.timeout(8000)})).json()).result;
  } catch {
    return;
  }
  $("s-bat").textContent = b.percent === null ? "–" : `${b.percent} %${b.charging ? " ⚡" : ""}`;
  const left = b.left ? `, reste environ ${b.left >= 60 ? `${Math.floor(b.left / 60)} h ${String(b.left % 60).padStart(2, "0")}` : `${b.left} min`}` : "";
  for (const [kind, text] of [["low", `Batterie à ${b.percent} %${left}. Branche le chargeur.`], ["full", "Batterie chargée, tu peux débrancher."]]) {
    if (b[kind] && !told[kind]) {
      $("alert").textContent = text;
      $("alert").className = kind === "full" ? "good" : "";
      $("alert").hidden = false;
      clearTimeout(hide);
      hide = setTimeout(() => { $("alert").hidden = true; }, 12000);
    }
    told[kind] = b[kind];
  }
}

function leave() {
  for (const frame of frames.values()) {
    try {
      frame.contentWindow.onbeforeunload = null;
    } catch { /* autre site */ }
  }
  location.href = "/login/";
}

async function loop() {
  if (!document.hidden) {
    await refresh();
    await confirmWifi();
    battery();
  }
  setTimeout(loop, current ? 30000 : 6000);
}

function start() {
  for (const el of document.querySelectorAll("[data-icon]")) {
    el.replaceWith(icon({id: el.dataset.icon}));
  }
  try { // Économie de batterie, sauf si l'utilisateur a déjà choisi
    if (localStorage.getItem("stream.suspend") === null) {
      localStorage.setItem("stream.suspend", "1");
    }
  } catch { /* stockage bloqué */ }
  addEventListener("hashchange", route);
  for (const name of ["resize", "scroll"]) {
    window.visualViewport?.addEventListener(name, fit);
  }
  addEventListener("visibilitychange", () => current && notify(current));
  // Dans un cadre, seule la page principale peut capturer Alt+Tab, Ctrl+W…
  document.addEventListener("fullscreenchange", () => {
    if (document.fullscreenElement) {
      navigator.keyboard?.lock?.().catch(() => {});
    } else {
      navigator.keyboard?.unlock?.();
    }
  });
  $("alert").onclick = () => { $("alert").hidden = true; };
  $("logout").onclick = async () => {
    const answer = await fetch("/api/auth/logout", {method: "POST"}).catch(() => null);
    if (answer && (answer.ok || answer.status === 401 || answer.status === 403)) {
      leave();
    } else {
      status("La déconnexion a échoué. Réessaie.", true);
      location.hash = "#/";
    }
  };
  loadSettings().then(() => {
    route();
    loop();
  });
}

if (window.top === window.self) {
  start();
}
