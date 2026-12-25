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
    ...updateSection(),
    ...section("Services",
      service("webterm", "Terminal web", "Désactivé, il disparaît du menu"),
      service("vnc", "Accès VNC", "Pour un logiciel VNC, avec les identifiants PiKVM"),
      service("janus", "Vidéo WebRTC", "Sert seulement à l'interface d'origine de PiKVM. La page KVM ne s'en sert pas : l'arrêter libère de la mémoire")),
    ...section("Mot de passe web", passForm),
    ...backupSection(),
    ...section("Dépannage",
      row("Redémarrer le service KVM", "Coupe la vidéo et le clavier quelques secondes, le Pi reste allumé",
        el("button", {textContent: "Redémarrer KVM", onclick: () => run("restart-kvmd", "Redémarrer le service KVM ?", "La session en cours sera coupée pendant une minute environ. Un envoi d'image en cours serait perdu.", "Redémarrer KVM")})),
      row("Redémarrer le Pi", "Environ deux minutes sans accès",
        el("button", {className: "bad", textContent: "Redémarrer le Pi", onclick: () => run("reboot", "Redémarrer le Pi ?", "Tu perds l'accès pendant environ deux minutes. S'il ne revient pas, il faudra être sur place.", "Redémarrer le Pi")}))),
    s.kvmd ? el("p", {className: "muted", style: "margin-top:20px", textContent: `PiKVM ${s.kvmd}`}) : "",
  ];
}

// Un fichier à garder, à remettre après une réinstallation.
function backupSection() {
  const save = () => {
    const pass = el("input", {type: "password", autocomplete: "new-password", minLength: 8, maxLength: 200});
    const again = el("input", {type: "password", autocomplete: "new-password", maxLength: 200});
    const box = el("dialog", {}, el("form", {className: "plain", onsubmit: async (ev) => {
      ev.preventDefault();
      if (pass.value !== again.value) {
        toast("Les deux mots de passe sont différents", true);
        return;
      }
      ev.submitter.disabled = true;
      try {
        const file = await post("/sauvegarde/export", {password: pass.value});
        const url = URL.createObjectURL(new Blob([JSON.stringify(file)], {type: "application/json"}));
        const day = new Date(file.date * 1000);
        const two = (n) => String(n).padStart(2, "0");
        el("a", {href: url, download: `Sauvegarde ${file.name} ${day.getFullYear()}-${two(day.getMonth() + 1)}-${two(day.getDate())}.json`}).click();
        setTimeout(() => URL.revokeObjectURL(url), 10000);
        toast("Sauvegarde téléchargée");
        box.close();
      } catch (error) {
        toast(error.message, true);
        ev.submitter.disabled = false;
      }
    }}, el("h2", {textContent: "Sauvegarder les réglages"}),
    el("p", {className: "muted", textContent: "Avec un mot de passe, le fichier est chiffré et contient aussi tes réseaux Wi-Fi. Sans mot de passe, le Wi-Fi n'y est pas."}),
    el("label", {}, "Mot de passe du fichier (facultatif)", pass), el("label", {}, "Encore une fois", again),
    el("p", {className: "muted", textContent: "Garde-le bien : sans lui, le fichier est inutilisable."}),
    el("div", {className: "tools"}, el("button", {type: "button", textContent: "Annuler", onclick: () => box.close()}), el("button", {className: "main", textContent: "Télécharger"}))));
    box.onclose = () => box.remove();
    document.body.append(box);
    box.showModal();
  };
  const picker = el("input", {type: "file", accept: ".json,application/json", hidden: true, ariaLabel: "Fichier de sauvegarde"});
  picker.onchange = async () => {
    const [chosen] = picker.files;
    picker.value = "";
    try {
      const file = await chosen.text().then(JSON.parse).catch(() => { throw new Error("Ce n'est pas une sauvegarde de PiKVM Portable"); });
      restore(file);
    } catch (error) {
      toast(error.message, true);
    }
  };
  return [...section("Sauvegarde des réglages",
    row("Télécharger une sauvegarde", "Modules, écran, voyant, raccourcis, nom du Pi, historique de la batterie et Wi-Fi. Pas les images ISO ni le contenu de la clé USB", el("button", {textContent: "Sauvegarder", onclick: save})),
    row("Remettre une sauvegarde", "Par exemple après une réinstallation. Tu choisis ce qui est repris", el("button", {textContent: "Choisir un fichier", onclick: () => picker.click()}))), picker];
}

function restore(file) {
  const box = el("dialog");
  const cancel = () => el("button", {type: "button", textContent: "Annuler", onclick: () => box.close()});
  let password = "";
  const choose = async () => {
    const found = await post("/sauvegarde/read", {file, password});
    const checks = found.sections.map((s) => [s.id, el("input", {type: "checkbox", className: "switch", checked: true, ariaLabel: s.label}), s]);
    const go = el("button", {className: "main", textContent: "Remettre", onclick: async () => {
      go.disabled = true;
      go.textContent = "En cours…";
      try {
        const {results} = await post("/sauvegarde/restore", {file, password, sections: checks.filter(([, input]) => input.checked).map(([id]) => id)});
        box.replaceChildren(el("h2", {textContent: results.every((r) => r.ok) ? "Réglages remis" : "Remis en partie"}),
          el("div", {className: "panel", style: "margin-top:14px"}, ...results.map((r) => row(`${r.ok ? "✓" : "✗"} ${r.label}`, r.text))),
          el("div", {className: "tools"}, el("button", {className: "main", textContent: "Recharger la page", onclick: () => (window.top || window).location.reload()})));
      } catch (error) {
        toast(error.message, true);
        go.disabled = false;
        go.textContent = "Remettre";
      }
    }});
    box.replaceChildren(el("h2", {textContent: "Remettre cette sauvegarde ?"}),
      el("p", {className: "muted", textContent: `« ${found.name} », du ${new Date(found.date * 1000).toLocaleString("fr-FR", {dateStyle: "long", timeStyle: "short"})}. Les réglages choisis remplacent ceux du Pi.`}),
      el("div", {className: "panel", style: "margin-top:14px"}, ...checks.map(([, input, s]) => row(s.label, s.detail, input))),
      el("div", {className: "tools"}, cancel(), go));
  };
  const unlock = () => {
    const input = el("input", {type: "password", required: true, autocomplete: "off"});
    box.replaceChildren(el("form", {className: "plain", onsubmit: async (ev) => {
      ev.preventDefault();
      ev.submitter.disabled = true;
      password = input.value;
      await choose().catch((error) => { toast(error.message, true); ev.submitter.disabled = false; });
    }}, el("h2", {textContent: "Sauvegarde protégée"}), el("label", {}, "Mot de passe du fichier", input), el("div", {className: "tools"}, cancel(), el("button", {className: "main", textContent: "Ouvrir"}))));
    input.focus();
  };
  box.onclose = () => box.remove();
  document.body.append(box);
  (file.locked ? Promise.resolve(unlock()) : choose()).then(() => box.isConnected && !box.open && box.showModal(), (error) => { box.remove(); toast(error.message, true); });
}

// Cherche la version publiée sur GitHub et l'installe, écran compris.
function updateSection() {
  const list = el("div", {className: "panel"});
  const when = (date) => (date ? new Date(date * 1000).toLocaleString("fr-FR", {dateStyle: "long", timeStyle: "short"}) : "inconnue");
  let follow = false;
  const button = (textContent, work, main) => el("button", {className: main ? "main" : "", textContent, onclick: async (ev) => {
    ev.target.disabled = true;
    try {
      show(await work());
    } catch (error) {
      toast(error.message, true);
      ev.target.disabled = false;
    }
  }});
  const check = (force) => post("/maj/check", {force});
  const install = async () => (await ask("Installer la mise à jour ?", "Environ 3 minutes, écran du boîtier compris. Le KVM peut se couper un instant. Garde le Pi allumé et connecté à Internet.\n\nTes réglages, tes images et ta clé USB sont conservés. En cas d'échec, la version actuelle est remise.", "Installer")
    ? post("/maj/start") : get("/maj"));
  const show = ({installed, latest, job}) => {
    const mine = `Version du ${when(installed.date)}${installed.commit ? ` · ${installed.commit.slice(0, 7)}` : ""}`;
    if (job.state === "run") {
      list.replaceChildren(el("div", {className: "row"}, el("div", {className: "grow"}, el("strong", {textContent: `${job.text}…`}), el("small", {textContent: "N'éteins pas le Pi. Cette page peut perdre le contact un moment, elle reprend toute seule."}), el("progress", {style: "margin-top:12px"}))));
      wait();
      return;
    }
    const rows = [];
    if (job.state !== "idle") {
      rows.push(row(job.message, "", job.state === "done" ? el("button", {className: "main", textContent: "Recharger la page", onclick: () => (window.top || window).location.reload()}) : null));
    }
    if (!latest) {
      rows.push(row("Interface Portable", mine, button("Vérifier", () => check(true))));
    } else if (latest.available) {
      rows.push(row("Nouvelle version disponible", `${latest.trial ? "Remplace la version d'essai installée. " : ""}Publiée le ${when(latest.date)}`, button("Mettre à jour", install, true)));
      if (latest.news.length) {
        rows.push(el("div", {className: "row"}, el("div", {className: "grow"}, el("strong", {textContent: "Nouveautés"}), ...latest.news.map((t) => el("small", {textContent: `• ${t}`})))));
      }
    } else {
      rows.push(row(latest.trial ? "Version d'essai, plus récente que la version publiée" : "À jour", mine, button("Vérifier", () => check(true))));
    }
    list.replaceChildren(...rows);
  };
  const wait = async () => {
    if (follow) {
      return;
    }
    follow = true;
    while (list.isConnected) {
      await new Promise((done) => setTimeout(done, 2000));
      const next = await get("/maj").catch(() => null);
      if (next && next.job.state !== "run") {
        follow = false;
        show(next);
        return;
      }
      if (next) {
        list.querySelector("strong").textContent = `${next.job.text}…`;
      }
    }
    follow = false;
  };
  list.append(row("Interface Portable", "Recherche d'une mise à jour…"));
  get("/maj").then((s) => {
    if (s.job.state === "run" || s.job.state === "done") {
      show(s);
      return;
    }
    check(false).then(show, (error) => { show({...s, latest: null}); list.append(el("div", {className: "row"}, el("small", {textContent: error.message}))); });
  }, (error) => list.replaceChildren(row("Interface Portable", error.message)));
  return [el("div", {className: "head"}, el("h2", {textContent: "Mise à jour"})), list];
}

function kvm() {
  const holder = el("div", {}, el("p", {className: "muted", style: "margin-top:28px", textContent: "Lecture des réglages vidéo…"}));
  (async () => {
    const [stream, hid] = await Promise.all([kvmd("/streamer"), kvmd("/hid")].map((p) => p.catch(() => null)));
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
  })();
  return [holder, ...generic("kvm")];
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

// L'arrêt automatique est tenu par l'écran, mais sa place est ici.
function battery() {
  const holder = el("div", {className: "panel", style: "margin-top:12px"});
  get("/ecran").then(({settings: {low}}) => {
    const levels = [0, 2, 4, 6, 10, 15];
    holder.append(choice("Arrêt automatique", "Éteint proprement le Pi quand la batterie est presque vide, sauf en charge", String(low),
      [...levels, ...(levels.includes(low) ? [] : [low])].map((n) => [String(n), n ? `À ${n} %` : "Jamais"]), (value) => post("/ecran/set", {low: Number(value)})));
  }, () => holder.remove());
  return [...generic("batterie"), holder, el("div", {className: "tools", style: "margin-top:16px"}, el("button", {textContent: "Voir la batterie", onclick: () => shell().open("batterie")}))];
}

// ----- Écran du boîtier -----

let mirror = 0;

function screen() {
  const holder = el("div", {}, el("p", {className: "muted", style: "margin-top:28px", textContent: "Lecture de l'écran…"}));
  get("/ecran").then((s) => holder.replaceChildren(...screenPage(s, holder)), (error) => holder.replaceChildren(el("p", {className: "notice bad", textContent: error.message})));
  return [holder];
}

function screenPage(s, holder) {
  const updates = []; // Une fonction par réglage, pour suivre ce qui change ailleurs
  const again = (next) => holder.replaceChildren(...screenPage(next, holder));
  const set = (key) => async (value) => { await post("/ecran/set", {[key]: value}); };
  // Relie une ligne à son réglage : mise à jour en direct, dans les deux sens.
  const link = (key, line, live = false) => {
    const input = line.querySelector("input, select");
    let busy = false;
    let until = 0;
    if (live) {
      let wanted = null;
      input.addEventListener("input", async () => {
        until = Date.now() + 1500;
        wanted = input.type === "range" ? Number(input.value) : input.value;
        if (busy) {
          return;
        }
        busy = true;
        while (wanted !== null) {
          const value = wanted;
          wanted = null;
          await post("/ecran/live", {[key]: value}).catch(() => {});
          await new Promise((done) => setTimeout(done, 80));
        }
        busy = false;
      });
    }
    updates.push((next) => {
      const value = next.settings[key];
      if (Date.now() < until || input.disabled) {
        return;
      }
      if (input.type === "checkbox") {
        input.checked = value;
      } else if (input.value !== String(value)) {
        if (input.tagName === "SELECT" && ![...input.options].some((o) => o.value === String(value))) {
          input.append(el("option", {value: String(value), textContent: String(value)}));
        }
        input.value = value;
        const out = line.querySelector("output");
        if (out) {
          out.textContent = `${value} %`;
        }
      }
    });
    return line;
  };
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
    watch(canvas, ++mirror, (next) => updates.forEach((update) => update(next)), s.rev);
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
      return el("div", {className: "row"}, el("div", {className: "grow"}, el("strong", {textContent: p.name}), i === 0 ? el("small", {textContent: "Toujours là. Un clic sur la molette ouvre les autres pages"}) : null),
        i === 0 ? null : el("div", {className: "tools"},
          el("button", {className: "icon", textContent: "↑", ariaLabel: `Monter ${p.name}`, disabled: i === 1, onclick: step(-1)}),
          el("button", {className: "icon", textContent: "↓", ariaLabel: `Descendre ${p.name}`, disabled: i === pages.length - 1, onclick: step(1)}),
          el("input", {type: "checkbox", className: "switch", checked: p.visible, ariaLabel: `Afficher ${p.name}`, onchange: () => store(pages.map((o) => (o === p ? {...o, visible: !o.visible} : o)))})));
    }));
    draw();
    updates.push((next) => {
      if (JSON.stringify(next.pages) !== JSON.stringify(pages)) {
        pages = next.pages;
        draw();
      }
    });
    parts.push(el("div", {className: "head"}, el("h2", {textContent: "Pages de l'écran"})), list);
    for (const [name, error] of Object.entries(s.errors)) {
      parts.push(el("p", {className: "notice bad", style: "margin-top:12px", textContent: `Page du module ${name} ignorée : ${error}`}));
    }
  }

  const delays = (first) => [["0", first], ["15", "15 s"], ["30", "30 s"], ["60", "1 min"], ["120", "2 min"], ["300", "5 min"], ["900", "15 min"], ["1800", "30 min"], ["3600", "1 h"]];
  const number = (key) => (value) => set(key)(Number(value));
  parts.push(...(s.legacy ? [] : [
    ...section("Affichage",
      link("light", slider("Luminosité", "Aussi sur l'accueil de l'écran : appuyer et tourner", c.light, 1, 100, 1, "%", set("light")), true),
      link("dim", choice("Baisser la lumière après", "", String(c.dim), delays("Jamais"), number("dim"))),
      link("off", choice("Éteindre l'écran après", "Un geste le rallume. Moins il est allumé, moins il s'use", String(c.off), delays("Jamais"), number("off"))),
      link("rotate", toggle("Écran retourné", "Si le boîtier est monté à l'envers", c.rotate, set("rotate")))),
    ...ledPage(s, set, link, updates),
    ...section("Molette",
      link("home", choice("Revenir à l'accueil après", "Sans geste sur les pages. Le décompte s'affiche en haut. Ne joue pas dans les menus", String(c.home), [["0", "Jamais"], ["5", "5 s"], ["10", "10 s"], ["20", "20 s"], ["30", "30 s"], ["60", "1 min"]], number("home"))),
      link("reverse", toggle("Sens inversé", "", c.reverse, set("reverse"))),
      link("speed", choice("Accélération des réglages", "Plus tu tournes vite, plus la valeur avance : de 1, 5 ou 10", String(c.speed), [["0", "Aucune, toujours de 1"], ["1", "Calme, il faut tourner très vite"], ["2", "Normale"], ["3", "Rapide"]], number("speed"))),
      choice("Sensibilité", "Change-la s'il faut deux crans pour avancer d'une ligne, ou si un cran en saute une", String(c.steps), [["4", "Normale"], ["2", "Double"]], number("steps")))]),
  el("p", {className: "muted", style: "margin-top:16px", textContent: s.linked ? `Écran version ${s.version}${s.trial ? ", à l'essai" : ""}` : ""}));
  return parts;
}

function ledPage(s, set, link, updates) {
  const c = s.settings;
  const colorRow = link("led_color", row("Couleur", "", el("input", {type: "color", value: c.led_color, ariaLabel: "Couleur du voyant"})), true);
  const color = colorRow.querySelector("input");
  color.addEventListener("change", () => set("led_color")(color.value).catch((error) => toast(error.message, true)));
  const effect = link("led_effect", choice("Effet", "", String(c.led_effect), [["0", "Fixe"], ["1", "Respiration"], ["2", "Clignotement"], ["3", "Arc-en-ciel"]], (v) => set("led_effect")(Number(v))));
  const help = {
    etat: "Vert quand tout va bien",
    batterie: "Du vert au rouge. Respire pendant la charge",
    cpu: "Du vert au rouge selon la charge", temp: "Vert jusqu'à 40 °C, rouge à 80 °C",
    wifi: "Du vert au rouge selon le signal, bleu en point d'accès, rouge clignotant sans réseau",
    usb: "Bleu si une image est branchée au PC, violet en mode clé USB, sinon éteint", fixe: "", script: "",
  };
  const mode = link("led_mode", choice("Le voyant indique", help[c.led_mode] || " ", c.led_mode, Object.entries(s.led.modes), set("led_mode")));
  const alert = link("led_alert", toggle("Alerte batterie", "Clignote en rouge à 15 % et moins, sauf en charge", c.led_alert, set("led_alert")));

  const code = el("textarea", {value: s.led.script, spellcheck: false, rows: 18, maxLength: 8000, ariaLabel: "Script du voyant", autocapitalize: "off"});
  const problem = el("p", {id: "led-error", className: "notice bad", style: "margin:0", hidden: !s.led.error, textContent: s.led.error});
  let saved = s.led.script;
  code.onkeydown = (ev) => {
    if (ev.key === "Tab" && !ev.shiftKey) {
      ev.preventDefault();
      code.setRangeText("    ", code.selectionStart, code.selectionEnd, "end");
    }
  };
  const save = el("button", {className: "main", textContent: "Enregistrer et lancer", onclick: async () => {
    save.disabled = true;
    try {
      const next = await post("/ecran/script", {code: code.value});
      saved = next.led.script;
      show(next);
      if (!next.led.error) {
        toast("Script lancé");
      }
    } catch (error) {
      toast(error.message, true);
    }
    save.disabled = false;
  }});
  const script = el("form", {onsubmit: (ev) => ev.preventDefault()}, code, problem,
    el("div", {className: "tools"}, save, el("button", {type: "button", textContent: "Remettre l'exemple", onclick: async () => {
      if (code.value === s.led.example || await ask("Remettre l'exemple ?", "Le texte du script sera remplacé. Rien n'est enregistré avant ton clic sur Enregistrer.", "Remettre")) {
        code.value = s.led.example;
      }
    }})),
    el("small", {textContent: "En Python. Il tourne à part, sans accès au système ni aux fichiers protégés du Pi, et s'arrête s'il bloque plus de 2 secondes."}));

  const rest = el("div", {}, mode, colorRow, effect,
    link("led_light", slider("Luminosité du voyant", "", c.led_light, 1, 100, 1, "%", set("led_light")), true), alert,
    link("led_sleep", toggle("S'éteint avec l'écran", "", c.led_sleep, set("led_sleep"))),
    link("led_swap", toggle("Échanger rouge et vert", "À activer si le rouge s'affiche en vert : ça dépend de la LED", c.led_swap, set("led_swap"))), script);
  rest.className = "rows";
  const show = (next) => {
    const n = next.settings;
    rest.hidden = !n.led;
    colorRow.hidden = n.led_mode !== "fixe" || n.led_effect === 3;
    effect.hidden = n.led_mode !== "fixe";
    script.hidden = n.led_mode !== "script";
    alert.hidden = ["fixe", "script"].includes(n.led_mode);
    mode.querySelector("small").textContent = help[n.led_mode];
    problem.hidden = !next.led.error;
    problem.textContent = next.led.error;
    if (next.led.script !== saved && code.value === saved) {
      code.value = saved = next.led.script;
    }
  };
  show(s);
  updates.push(show);
  return section("Voyant", link("led", toggle("Allumé", "La petite LED RVB du RP2040", c.led, set("led"))), rest);
}

// Le Pi répond seulement quand quelque chose change : image ou réglage.
async function watch(canvas, turn, sync, rev) {
  const pen = canvas.getContext("2d");
  const picture = pen.createImageData(128, 64);
  let frames = -1;
  while (turn === mirror) {
    if (document.hidden || !canvas.offsetParent) {
      await new Promise((done) => setTimeout(done, 400));
      if (!canvas.isConnected) {
        return;
      }
      continue;
    }
    try {
      const next = await post("/ecran/watch", {rev, frames});
      if (next.frames !== frames) {
        frames = next.frames;
        const bytes = Uint8Array.from(atob(next.image), (ch) => ch.charCodeAt(0));
        for (let y = 0; y < 64; y++) {
          for (let x = 0; x < 128; x++) {
            const on = bytes[(y >> 3) * 128 + x] >> (y & 7) & 1;
            picture.data.set(on ? [205, 232, 255, 255] : [6, 8, 12, 255], (y * 128 + x) * 4);
          }
        }
        pen.putImageData(picture, 0, 0);
      }
      if (next.rev !== rev) {
        const now = await get("/ecran");
        rev = now.rev;
        sync(now);
      }
    } catch {
      await new Promise((done) => setTimeout(done, 2000));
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
    if (!["webterm", "wifi", "kvm"].includes(id)) {
      list.push([id, module.name, id === "batterie" ? battery : () => generic(id)]);
    }
  }
  return list;
}

function draw() {
  const list = tabs();
  const active = list.find(([id]) => id === current) || list[0];
  current = active[0];
  $("tabs").replaceChildren(...list.map(([id, name]) => el("button", {role: "tab", ariaSelected: String(id === current), textContent: name, onclick: () => { current = id; draw(); load(); }})));
  $("page").replaceChildren(...active[2]());
}

async function load() {
  try {
    const next = await get("/state");
    // L'onglet est déjà affiché : on ne le refait que si quelque chose a changé ailleurs.
    if (!state || (JSON.stringify(next) !== JSON.stringify(state) && !$("page").contains(document.activeElement))) {
      state = next;
      draw();
    }
  } catch (error) {
    if (state) {
      toast(error.message, true);
      return;
    }
    $("page").replaceChildren(el("p", {className: "notice bad", textContent: error.message}), el("button", {textContent: "Réessayer", onclick: load}));
  }
}

load();
