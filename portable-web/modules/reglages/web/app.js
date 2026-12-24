// Un onglet par menu. Les modules qui déclarent « settings: » dans leur
// manifest.yaml obtiennent leur onglet sans modifier ce fichier.
import {$, el, get, post, kvmd, toast, ask, shell} from "/portable/ui.js";

let state = null;
let current = "pi";

const row = (label, help, ...tools) => el("div", {className: "row"},
  el("div", {className: "grow"}, el("strong", {textContent: label}), help ? el("small", {textContent: help}) : null),
  el("div", {className: "tools"}, ...tools));
const section = (title, ...rows) => {
  const list = rows.filter(Boolean);
  return list.length ? [el("div", {className: "head"}, el("h2", {textContent: title})), el("div", {className: "panel"}, ...list)] : [];
};

// Enregistre ; en cas de refus, remet l'ancienne valeur à l'écran.
async function save(input, work, back) {
  input.disabled = true;
  try {
    await work();
    toast("Enregistré");
  } catch (error) {
    toast(error.message, true);
    back?.();
  }
  input.disabled = false;
}

function toggle(label, help, value, work) {
  const input = el("input", {type: "checkbox", className: "switch", checked: Boolean(value), ariaLabel: label});
  input.onchange = () => save(input, () => work(input.checked), () => { input.checked = !input.checked; });
  return row(label, help, input);
}

function choice(label, help, value, options, work) {
  const input = el("select", {ariaLabel: label}, ...options.map((o) => el("option", {value: Array.isArray(o) ? o[0] : o, textContent: Array.isArray(o) ? o[1] : o})));
  input.value = value;
  let last = input.value;
  input.onchange = () => save(input, async () => { await work(input.value); last = input.value; }, () => { input.value = last; });
  return row(label, help, input);
}

function field(label, help, value, props, work) {
  const input = el("input", {ariaLabel: label, ...props, value});
  let last = String(value);
  input.onchange = () => {
    if (!input.reportValidity()) {
      return;
    }
    save(input, async () => { await work(props.type === "number" ? Number(input.value) : input.value); last = input.value; }, () => { input.value = last; });
  };
  return row(label, help, input);
}

function slider(label, help, value, min, max, step, unit, work) {
  const text = (v) => `${Number(v).toLocaleString("fr-FR")} ${unit}`;
  const out = el("output", {textContent: text(value)});
  const input = el("input", {type: "range", min, max, step, ariaLabel: label});
  input.value = value;
  input.oninput = () => { out.textContent = text(input.value); };
  input.onchange = () => work(Number(input.value)).catch((error) => toast(error.message, true));
  return row(label, help, input, out);
}

// ----- Onglets -----

function pi() {
  const s = state.system;
  const set = (data) => post("/system", data).then((next) => { state.system = next; });
  const pass = {};
  const passField = (key, label, type, extra) => el("label", {}, label, pass[key] = el("input", {type, required: true, ...extra}));
  const passForm = el("form", {onsubmit: async (ev) => {
    ev.preventDefault();
    if (pass.fresh.value !== pass.again.value) {
      toast("Les deux nouveaux mots de passe sont différents", true);
      return;
    }
    ev.submitter.disabled = true;
    try {
      await post("/password", {user: pass.user.value, old: pass.old.value, new: pass.fresh.value});
      toast("Mot de passe changé");
      pass.old.value = pass.fresh.value = pass.again.value = "";
    } catch (error) {
      toast(error.message, true);
    }
    ev.submitter.disabled = false;
  }},
  passField("user", "Utilisateur", "text", {value: "admin", autocomplete: "username", autocapitalize: "off"}),
  passField("old", "Mot de passe actuel", "password", {autocomplete: "current-password"}),
  passField("fresh", "Nouveau mot de passe", "password", {autocomplete: "new-password", minLength: 8}),
  passField("again", "Nouveau mot de passe, encore une fois", "password", {autocomplete: "new-password", minLength: 8}),
  el("div", {className: "tools"}, el("button", {className: "main", textContent: "Changer le mot de passe"})),
  el("small", {textContent: "Concerne la connexion à cette page, pas le mot de passe root de SSH. Les sessions déjà ouvertes le restent."}));
  const service = (id, label, help) => (id in s.services ? toggle(label, help, s.services[id], (v) => set({service: id, enabled: v})) : null);
  const run = async (name, title, text, okay) => {
    if (await ask(title, text, okay, true)) {
      post("/action", {name}).then(() => toast("C'est parti"), (error) => toast(error.message, true));
    }
  };
  return [
    ...section("Appareil",
      field("Nom", "Affiché sur l'accueil et sur l'écran du Pi", s.hostname, {required: true, maxLength: 32, pattern: "[a-zA-Z0-9]([a-zA-Z0-9\\-]*[a-zA-Z0-9])?"}, (v) => set({hostname: v})),
      choice("Fuseau horaire", "", s.timezone, s.timezones, (v) => set({timezone: v}))),
    ...section("Services",
      service("webterm", "Terminal web", "Désactivé, il disparaît du menu"),
      service("vnc", "Accès VNC", "Pour un logiciel VNC, avec les identifiants PiKVM")),
    ...section("Mot de passe web", passForm),
    ...section("Dépannage",
      row("Redémarrer le service KVM", "Coupe la vidéo et le clavier quelques secondes, le Pi reste allumé",
        el("button", {textContent: "Redémarrer KVM", onclick: () => run("restart-kvmd", "Redémarrer le service KVM ?", "La session en cours sera coupée pendant une minute environ. Un envoi d'image en cours serait perdu.", "Redémarrer KVM")})),
      row("Redémarrer le Pi", "Environ deux minutes sans accès",
        el("button", {className: "bad", textContent: "Redémarrer le Pi", onclick: () => run("reboot", "Redémarrer le Pi ?", "Tu perds l'accès pendant environ deux minutes. S'il ne revient pas, il faudra être sur place.", "Redémarrer le Pi")}))),
    s.kvmd ? el("p", {className: "muted", style: "margin-top:20px", textContent: `PiKVM ${s.kvmd}`}) : "",
  ];
}

const stored = (key, fallback) => localStorage.getItem(key) ?? fallback;
const reloadNote = () => shell().isOpen("kvm") && toast("Enregistré. Recharge KVM pour l'appliquer.");

function kvm() {
  const holder = el("div", {}, el("p", {className: "muted", style: "margin-top:28px", textContent: "Lecture des réglages vidéo…"}));
  const local = (key) => async (value) => {
    localStorage.setItem(key, typeof value === "boolean" ? (value ? "1" : "0") : value);
    setTimeout(reloadNote, 0);
  };
  const flag = (label, help, key, fallback) => toggle(label, help, stored(key, fallback ? "1" : "0") === "1", local(key));
  const keymap = el("div");
  (async () => {
    const [stream, hid, maps] = await Promise.all([kvmd("/streamer"), kvmd("/hid"), kvmd("/hid/keymaps")].map((p) => p.catch(() => null)));
    const parts = [];
    if (stream?.params) {
      const {params, limits} = stream;
      const live = (key) => async (value) => {
        await kvmd(`/streamer/set_params?${key}=${value}`, "POST");
        params[key] = value;
      };
      const range = (key, label, help, step, unit) => (params[key] === undefined ? null
        : slider(label, help, params[key], limits[key].min, limits[key].max, step, unit, live(key)));
      parts.push(...section("Vidéo",
        range("desired_fps", "Images par seconde", "Moins d'images ménage la batterie et le Wi-Fi. 0 = sans limite", 1, "i/s"),
        range("h264_bitrate", "Débit H.264", "Baisse-le si l'image saccade en Wi-Fi", 25, "kbit/s"),
        range("h264_gop", "Intervalle entre images complètes", "0 = latence minimale", 1, "images"),
        state.system.video === null ? null : row("Garder ces valeurs", "Les curseurs agissent tout de suite, mais reviennent aux valeurs par défaut au redémarrage du Pi",
          el("button", {textContent: "Garder", onclick: async (ev) => {
            const button = ev.target;
            button.textContent = "Vérification…";
            await save(button, () => post("/video", Object.fromEntries(["desired_fps", "h264_bitrate", "h264_gop"].filter((k) => params[k] !== undefined).map((k) => [k, params[k]]))));
            button.textContent = "Garder";
          }}))));
    }
    if (hid?.jiggler?.enabled) {
      parts.push(...section("Machine contrôlée", toggle("Empêcher la mise en veille", "Bouge légèrement la souris quand elle ne sert pas", hid.jiggler.active,
        (v) => kvmd(`/hid/set_params?jiggler=${v ? 1 : 0}`, "POST"))));
    }
    holder.replaceChildren(...parts);
    if (!parts.length) {
      holder.append(el("p", {className: "muted", style: "margin-top:28px", textContent: "KVM ne répond pas, ses réglages vidéo sont indisponibles."}));
    }
    const list = maps?.keymaps;
    if (list) {
      keymap.replaceChildren(choice("Clavier pour coller du texte", "Disposition réglée sur la machine contrôlée (fr = AZERTY)", stored("hid.pak.keymap", list.default), list.available, local("hid.pak.keymap")));
    }
  })();
  return [holder,
    ...section("Dans ce navigateur",
      choice("Mode vidéo", "WebRTC est le plus fluide, MJPEG le plus compatible", stored("stream.mode", "janus"), [["janus", "WebRTC H.264"], ["media", "H.264 direct"], ["mjpeg", "MJPEG"]], local("stream.mode")),
      flag("Pause quand KVM est masqué", "Économise la batterie du Pi", "stream.suspend", false),
      flag("Vidéo sur toute la page", "Ouvre KVM sans fenêtre autour de l'image", "page.full_tab_stream", false),
      flag("Confirmer avant de quitter", "Évite de fermer une session par erreur", "page.close.ask", true),
      flag("Inverser la molette", "", "hid.mouse.reverse_scrolling", false),
      flag("Afficher le point de la souris", "", "hid.mouse.dot", true)),
    el("div", {className: "panel", style: "margin-top:12px"}, keymap),
    ...reloadRow("kvm", "KVM", "Un envoi d'image en cours serait interrompu.")];
}

function reloadRow(id, name, warning) {
  if (!shell().isOpen(id)) {
    return [];
  }
  return [el("div", {className: "panel", style: "margin-top:12px"}, row(`${name} est ouvert`, "Certains réglages s'appliquent à la prochaine ouverture", el("button", {textContent: `Recharger ${name}`, onclick: async () => {
    if (await ask(`Recharger ${name} ?`, warning, "Recharger")) {
      shell().reload(id);
      toast(`${name} rechargé`);
    }
  }})))];
}

function wifi() {
  const s = state.system;
  const set = (data) => post("/system", data).then((next) => { state.system = next; });
  const names = new Intl.DisplayNames(["fr"], {type: "region"});
  const country = (code) => { try { return names.of(code); } catch { return code; } };
  return [...section("Carte Wi-Fi",
    s.power_save === null ? null : toggle("Économie d'énergie", "Prolonge un peu la batterie, mais peut rendre la souris et la vidéo moins réactives", s.power_save, (v) => set({power_save: v})),
    s.regdom ? choice("Pays", "Fixe les canaux autorisés. Pris en compte au prochain démarrage du Pi", s.regdom.value,
      [...(s.regdom.value ? [] : [["", "Non défini"]]), ...s.regdom.options.map((c) => [c, `${country(c)} (${c})`]).sort((a, b) => a[1].localeCompare(b[1], "fr"))], (v) => set({regdom: v})) : null),
  ...(state.modules.wifi ? generic("wifi") : []),
  el("p", {className: "muted", style: "margin-top:16px", textContent: "Le nouveau nom ou mot de passe s'applique au prochain démarrage du point d'accès. Les réseaux se gèrent dans le menu Wi-Fi."})];
}

function generic(id) {
  const module = state.modules[id];
  const set = (key) => async (value) => {
    state.modules[id] = await post("/module", {id, key, value});
    shell().settings(id, state.modules[id].values);
  };
  return [...section(module.name, ...module.settings.map((f) => {
    const value = module.values[f.key];
    const help = [f.help, f.unit && `En ${f.unit}`, f.type === "number" && f.min !== undefined && f.max !== undefined ? `de ${f.min} à ${f.max}` : ""].filter(Boolean).join(" · ");
    if (f.type === "switch") {
      return toggle(f.label || f.key, help, value, set(f.key));
    }
    if (f.type === "select") {
      return choice(f.label || f.key, help, value, f.options, set(f.key));
    }
    return field(f.label || f.key, help, value ?? "", f.type === "number" ? {type: "number", required: true, min: f.min ?? "", max: f.max ?? "", step: 1} : {type: "text", maxLength: 200}, set(f.key));
  })), ...reloadRow(id, module.name, "Ce qui tourne dans ce module sera fermé.")];
}

// ----- Écran du boîtier -----

let mirror = 0;

function screen() {
  const holder = el("div", {}, el("p", {className: "muted", style: "margin-top:28px", textContent: "Lecture de l'écran…"}));
  get("/ecran").then((s) => holder.replaceChildren(...screenPage(s, holder)), (error) => holder.replaceChildren(el("p", {className: "notice bad", textContent: error.message})));
  return [holder];
}

function screenPage(s, holder) {
  const again = (next) => holder.replaceChildren(...screenPage(next, holder));
  const set = (key) => async (value) => { await post("/ecran/set", {[key]: value}); };
  const c = s.settings;
  const old = s.legacy || (s.linked && s.version !== s.available);
  const parts = [];

  const text = el("div", {className: "grow"});
  const bar = el("progress", {max: 100, value: 0, hidden: true});
  const button = el("button", {className: "main", textContent: "Mettre à jour l'écran"});
  const show = (u) => {
    bar.hidden = u.state !== "run";
    bar.value = u.done || 0;
    button.hidden = u.state === "run" || (u.state === "done" && s.legacy);
    text.replaceChildren(el("strong", {textContent: u.state === "run" ? u.text : u.message || (s.legacy ? `Nouvel écran ${s.available} prêt à installer` : `Version ${s.available} disponible`)}),
      ...(u.state === "idle" && s.legacy ? [el("small", {textContent: "Clique ici, puis maintiens la molette appuyée jusqu'à ce que l'envoi commence. Environ 2 minutes."})] : []));
  };
  const follow = async () => {
    try {
      const next = await get("/ecran");
      show(next.update);
      if (next.update.state === "run") {
        setTimeout(follow, 700);
      } else if (next.update.state === "done" && !s.legacy) {
        toast(next.update.message);
        setTimeout(async () => again(await get("/ecran")), 5000);
      }
    } catch (error) {
      toast(error.message, true);
      setTimeout(follow, 2000);
    }
  };
  button.onclick = () => post("/ecran/update").then((next) => { show(next.update); follow(); }, (error) => toast(error.message, true));
  if (old || s.update.state === "run") {
    show(s.update);
    text.append(bar);
    parts.push(el("div", {className: "notice", style: "margin-top:24px"}, text, button));
    if (s.update.state === "run") {
      follow();
    }
  } else if (!s.linked) {
    parts.push(el("div", {className: "notice bad", style: "margin-top:24px"}, el("div", {className: "grow", textContent: s.problem || "L'écran ne répond pas"}), el("button", {textContent: "Réessayer", onclick: load})));
  }

  if (s.linked) {
    const canvas = el("canvas", {width: 128, height: 64, role: "img", ariaLabel: "Copie de l'écran", id: "mirror"});
    const move = (value) => post("/ecran/move", {move: value}).catch((error) => toast(error.message, true));
    const key = (label, title, value) => el("button", {className: "icon", textContent: label, title, ariaLabel: title, onclick: () => move(value)});
    canvas.onwheel = (ev) => { ev.preventDefault(); move(ev.deltaY > 0 ? "r1" : "r-1"); };
    canvas.onclick = () => move("c");
    parts.push(...section("Écran en direct", el("div", {className: "row", style: "justify-content:center"}, canvas,
      el("div", {className: "tools"}, key("◀", "Tourner à gauche", "r-1"), key("●", "Clic", "c"), key("▶", "Tourner à droite", "r1"), key("↩", "Retour (appui long)", "l")))));
    watch(canvas, ++mirror);
  }

  if (!s.legacy) {
    const list = el("div", {className: "panel"});
    let pages = s.pages;
    const store = async (next) => {
      try {
        pages = (await post("/ecran/pages", {order: next.map((p) => p.id), hidden: next.filter((p) => !p.visible).map((p) => p.id)})).pages;
      } catch (error) {
        toast(error.message, true);
      }
      draw();
    };
    const draw = () => list.replaceChildren(...pages.map((p, i) => {
      const step = (n) => () => { const next = [...pages]; [next[i], next[i + n]] = [next[i + n], next[i]]; store(next); };
      return el("div", {className: "row"}, el("div", {className: "grow"}, el("strong", {textContent: p.name}), i === 0 && p.visible ? el("small", {textContent: "Affichée au démarrage"}) : null),
        el("div", {className: "tools"},
          el("button", {className: "icon", textContent: "↑", ariaLabel: `Monter ${p.name}`, disabled: i === 0, onclick: step(-1)}),
          el("button", {className: "icon", textContent: "↓", ariaLabel: `Descendre ${p.name}`, disabled: i === pages.length - 1, onclick: step(1)}),
          el("input", {type: "checkbox", className: "switch", checked: p.visible, ariaLabel: `Afficher ${p.name}`, onchange: () => store(pages.map((o) => (o === p ? {...o, visible: !o.visible} : o)))})));
    }));
    draw();
    parts.push(el("div", {className: "head"}, el("h2", {textContent: "Pages de l'écran"})), list);
    for (const [name, error] of Object.entries(s.errors)) {
      parts.push(el("p", {className: "notice bad", style: "margin-top:12px", textContent: `Page du module ${name} ignorée : ${error}`}));
    }
  }

  const delays = (first) => [["0", first], ["15", "15 s"], ["30", "30 s"], ["60", "1 min"], ["120", "2 min"], ["300", "5 min"], ["900", "15 min"], ["1800", "30 min"], ["3600", "1 h"]];
  const number = (key) => (value) => set(key)(Number(value));
  parts.push(...(s.legacy ? [] : [
    ...section("Affichage",
      slider("Luminosité", "Aussi sur l'accueil de l'écran : appuyer et tourner", c.light, 1, 100, 1, "%", set("light")),
      choice("Baisser la lumière après", "", String(c.dim), delays("Jamais"), number("dim")),
      choice("Éteindre l'écran après", "Un geste le rallume. Moins il est allumé, moins il s'use", String(c.off), delays("Jamais"), number("off")),
      toggle("Écran retourné", "Si le boîtier est monté à l'envers", c.rotate, set("rotate")),
      toggle("Voyant lumineux", "La petite LED du RP2040", c.led, set("led"))),
    ...section("Molette",
      toggle("Sens inversé", "", c.reverse, set("reverse")),
      choice("Sensibilité", "Change-la s'il faut deux crans pour avancer d'une ligne, ou si un cran en saute une", String(c.steps), [["4", "Normale"], ["2", "Double"]], number("steps")))]),
  ...section("Batterie",
    choice("Arrêt automatique", "Éteint proprement le Pi quand la batterie est presque vide, sauf en charge", String(c.low), [["0", "Jamais"], ["2", "À 2 %"], ["4", "À 4 %"], ["6", "À 6 %"], ["10", "À 10 %"], ["15", "À 15 %"], ...([0, 2, 4, 6, 10, 15].includes(c.low) ? [] : [[String(c.low), `À ${c.low} %`]])], number("low"))),
  el("p", {className: "muted", style: "margin-top:16px", textContent: s.linked ? `Écran version ${s.version}${s.trial ? ", à l'essai" : ""}` : ""}));
  return parts;
}

async function watch(canvas, turn) {
  const pen = canvas.getContext("2d");
  const picture = pen.createImageData(128, 64);
  while (turn === mirror) {
    if (canvas.isConnected && !document.hidden) {
      try {
        const bytes = Uint8Array.from(atob((await get("/ecran/image")).image), (ch) => ch.charCodeAt(0));
        for (let y = 0; y < 64; y++) {
          for (let x = 0; x < 128; x++) {
            const on = bytes[(y >> 3) * 128 + x] >> (y & 7) & 1;
            picture.data.set(on ? [205, 232, 255, 255] : [6, 8, 12, 255], (y * 128 + x) * 4);
          }
        }
        pen.putImageData(picture, 0, 0);
      } catch {
        await new Promise((done) => setTimeout(done, 2000));
      }
    }
    await new Promise((done) => setTimeout(done, 150));
    if (!canvas.isConnected && current !== "ecran") {
      return;
    }
  }
}

function tabs() {
  const list = [["pi", "PiKVM", pi], ["ecran", "Écran", screen], ["kvm", "KVM", kvm]];
  if (state.modules.webterm && state.system.services.webterm !== false) {
    list.push(["webterm", "Terminal", () => generic("webterm")]);
  }
  list.push(["wifi", "Wi-Fi", wifi]);
  for (const [id, module] of Object.entries(state.modules)) {
    if (!["webterm", "wifi"].includes(id)) {
      list.push([id, module.name, () => generic(id)]);
    }
  }
  return list;
}

function draw() {
  const list = tabs();
  const active = list.find(([id]) => id === current) || list[0];
  current = active[0];
  $("tabs").replaceChildren(...list.map(([id, name]) => el("button", {role: "tab", ariaSelected: String(id === current), textContent: name, onclick: () => { current = id; load(); }})));
  $("page").replaceChildren(...active[2]());
}

async function load() {
  try {
    state = await get("/state");
    draw();
  } catch (error) {
    $("page").replaceChildren(el("p", {className: "notice bad", textContent: error.message}), el("button", {textContent: "Réessayer", onclick: load}));
  }
}

load();
