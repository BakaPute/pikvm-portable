import {$, el, get, post, kvmd, toast, ask, askText, shell} from "/portable/ui.js";
import * as envoi from "./envoi.js";

const IMAGE = /\.(iso|img|raw|dd|bin|ima|vfd)$/i;
let state = null;
let options = {};
let dir = "";
let search = "";
let menu = null; // Chemin de l'élément dont le menu est ouvert
let dragged = null;
let working = false;
const picked = new Set();

const base = (path) => path.slice(path.lastIndexOf("/") + 1);
const parent = (path) => path.slice(0, Math.max(0, path.lastIndexOf("/")));
const locked = () => working || (state?.job?.state === "run" && !["hash", "url"].includes(state.job.kind));

function size(bytes) {
  const units = ["o", "Ko", "Mo", "Go", "To"];
  let i = 0;
  while (bytes >= 1000 && i < 4) {
    bytes /= 1000;
    i++;
  }
  return `${bytes.toLocaleString("fr-FR", {maximumFractionDigits: bytes < 10 && i > 1 ? 1 : 0})} ${units[i]}`;
}

function left(seconds) {
  if (!Number.isFinite(seconds)) {
    return "";
  }
  return seconds < 90 ? `encore ${Math.ceil(seconds)} s` : seconds < 5400 ? `encore ${Math.round(seconds / 60)} min` : `encore ${(seconds / 3600).toFixed(1).replace(".", ",")} h`;
}

async function act(work, done) {
  if (working) {
    return false;
  }
  working = true;
  menu = null;
  draw();
  try {
    const result = await work();
    if (result?.files) {
      state = result;
    }
    if (done) {
      toast(done);
    }
    return true;
  } catch (error) {
    toast(error.message, true);
    return false;
  } finally {
    working = false;
    draw();
  }
}

// ----- Prise USB -----

async function launch(file) {
  const cdrom = options.drive === "cdrom" || (options.drive !== "flash" && /\.iso$/i.test(file.path));
  if (state.image && !(await ask("Remplacer l'image branchée ?", `« ${base(state.image)} » sera débranchée du PC. Attends si le PC est en train de la lire.`, "Remplacer"))) {
    return;
  }
  const before = state.cdrom;
  await act(async () => {
    if (state.image) {
      await kvmd("/msd/set_connected?connected=0", "POST");
    }
    await kvmd(`/msd/set_params?image=${encodeURIComponent(file.path)}&cdrom=${cdrom ? 1 : 0}&rw=0`, "POST");
    await kvmd("/msd/set_connected?connected=1", "POST");
    const next = await get("/iso");
    if (next.cdrom !== before && options.replug !== false) {
      await post("/iso/replug");
    }
    return next;
  }, `« ${base(file.path)} » est branchée au PC`);
}

const eject = () => act(async () => {
  await kvmd("/msd/set_connected?connected=0", "POST");
  return get("/iso");
}, "Image éjectée");

async function toDisk() {
  const text = `Le PC relié à la prise USB verra une clé « PIKVM » avec tous tes dossiers et images${options.readonly ? ", en lecture seule" : ", et pourra les modifier"}.\n\nPendant ce temps, cette page et le menu KVM n'y ont plus accès. Pour finir, éjecte la clé depuis le PC : le Pi reprend la main tout seul. La molette refusera d'éteindre avant cela.${state.image ? `\n\n« ${base(state.image)} » sera débranchée.` : ""}`;
  if (await ask("Passer en clé USB ?", text, "Passer en clé USB")) {
    act(() => post("/iso/usb", {on: true, eject: true}));
  }
}

async function fromDisk() {
  if (await ask("Terminer le mode clé USB ?", "Éjecte d'abord la clé depuis le PC (« Éjecter » dans l'Explorateur Windows). Sinon, une copie en cours peut être perdue.", "Terminer")) {
    if (!(await act(() => post("/iso/usb", {on: false})))) {
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 2500));
    await load();
    if (state?.mode === "disk" && state.job.state === "error" && await ask("Forcer le retrait ?", `${state.job.message}\n\nForcer revient à arracher une clé : les fichiers en cours de copie peuvent être abîmés.`, "Forcer", true)) {
      act(() => post("/iso/usb", {on: false, force: true}));
    }
  }
}

async function format() {
  const files = state.files.filter((f) => !f.dir);
  const total = files.reduce((sum, f) => sum + f.size, 0);
  const text = files.length ? `Les ${files.length} fichier(s) présents (${size(total)}) seront EFFACÉS. Télécharge avant ceux que tu veux garder.` : "Le stockage est vide, tu ne perdras rien.";
  if (await ask("Préparer le stockage ?", `Pour qu'un PC puisse le lire comme une clé, le stockage des images doit être reformaté en exFAT. C'est à faire une seule fois.\n\n${text}\n\nLe système du Pi n'est pas touché et ne redémarre pas. Ne coupe pas l'alimentation pendant l'opération (moins d'une minute).`, files.length ? "Tout effacer et préparer" : "Préparer", files.length > 0)) {
    act(() => post("/iso/format", {confirm: "EFFACER"}));
  }
}

function drawUsb() {
  const line = (lamp, title, text, ...tools) => el("div", {className: "row"}, el("span", {className: `lamp ${lamp}`}),
    el("div", {className: "grow"}, el("strong", {textContent: title}), el("small", {textContent: text})), el("div", {className: "tools"}, ...tools));
  const off = locked();
  const rows = [];
  const pc = state.pc ? "" : " · aucun PC détecté sur la prise";
  if (state.mode === "disk") {
    const d = state.disk;
    const active = d.idle < 5;
    rows.push(line(active ? "busy" : "on", "Mode clé USB actif", `${active ? "Le PC écrit sur la clé, ne la retire pas" : "Le PC gère les fichiers"} · ${size(d.read)} lus, ${size(d.written)} écrits${pc}`,
      el("button", {className: "main", textContent: "Terminer", disabled: off, onclick: fromDisk})));
  } else {
    if (state.mode === "image") {
      rows.push(line("on", base(state.image), `Branchée au PC comme ${state.cdrom ? "lecteur CD" : "clé USB"}${pc}`,
        el("button", {textContent: "Ouvrir KVM", onclick: () => shell().open("kvm")}), el("button", {textContent: "Éjecter", disabled: off, onclick: eject})));
    } else {
      rows.push(line("", "Rien n'est branché au PC", `Branche une image ci-dessous, ou montre tout au PC comme une clé USB${pc}`));
    }
    if (state.fs === "exfat") {
      rows.push(el("div", {className: "row"}, el("div", {className: "grow"}, el("span", {textContent: "Gérer les fichiers depuis le PC"}), el("small", {textContent: "Il voit une clé USB avec tes dossiers et tes images"})),
        el("button", {textContent: "Passer en clé USB", disabled: off || envoi.busy(), title: envoi.busy() ? "Un envoi est en cours" : "", onclick: toDisk})));
    } else if (state.fs) {
      rows.push(el("div", {className: "row"}, el("div", {className: "grow"}, el("span", {textContent: "Le mode clé USB demande une préparation"}), el("small", {textContent: "Le format actuel du stockage n'est pas lisible par Windows"})),
        el("button", {textContent: "Préparer", disabled: off || state.mode !== "none" || envoi.busy(), title: state.mode !== "none" ? "Éjecte d'abord l'image" : "", onclick: format})));
    } else {
      rows.push(el("div", {className: "row"}, el("div", {className: "grow"}, el("span", {textContent: "Stockage indisponible"}), el("small", {textContent: state.problem || "Le Pi ne trouve pas la partition des images"})),
        el("button", {textContent: "Réessayer", disabled: off, onclick: () => act(() => post("/iso/remount"))})));
    }
  }
  $("usb").replaceChildren(...rows);
}

// ----- Tâches et envois -----

function drawJob() {
  const job = state.job;
  $("job").hidden = job.state === "idle" || (job.state === "done" && !job.sha256);
  if (job.state === "run") {
    const long = ["hash", "url"].includes(job.kind);
    const bar = el("progress", {max: job.total || 1});
    if (job.total) {
      bar.value = job.done;
    } else {
      bar.removeAttribute("value");
    }
    $("job").replaceChildren(el("div", {className: "work"}, el("div", {}, el("span", {className: "grow", textContent: `${job.text}…`}),
      job.done ? el("small", {textContent: `${size(job.done)}${job.total ? ` sur ${size(job.total)}` : ""}`}) : null,
      long ? el("button", {textContent: "Annuler", onclick: () => act(() => post("/iso/cancel"))}) : null), bar));
  } else if (job.state !== "idle") {
    const text = el("div", {className: "grow"}, el("span", {textContent: job.message, style: job.state === "error" ? "color:var(--bad)" : ""}),
      job.sha256 ? el("div", {}, el("small", {}, "SHA-256 : ", el("code", {textContent: job.sha256}))) : null);
    $("job").replaceChildren(el("div", {className: "work"}, el("div", {}, text,
      job.sha256 ? el("button", {textContent: "Comparer", onclick: async () => {
        const wanted = await askText("Comparer l'empreinte", "Colle l'empreinte SHA-256 donnée par le site", "", "Comparer");
        if (wanted) {
          const same = wanted.toLowerCase().replace(/[^0-9a-f]/g, "") === job.sha256;
          toast(same ? "Identique : l'image est intacte" : "Différente : l'image est abîmée ou n'est pas la bonne version", !same);
        }
      }}) : null,
      el("button", {textContent: "Fermer", onclick: () => act(() => post("/iso/cancel"))}))));
  }
}

function drawQueue() {
  const list = envoi.items();
  const mine = new Set(list.map((i) => i.id));
  const stale = (state?.partials || []).filter((p) => !p.active && !mine.has(p.id));
  $("queue").hidden = !list.length && !stale.length;
  const rows = list.map((item) => {
    const texts = {
      wait: "En attente",
      send: `${size(item.sent)} sur ${size(item.size)}${item.speed ? ` · ${size(item.speed)}/s · ${left((item.size - item.sent) / item.speed)}` : ""}${item.resumed ? " · repris" : ""}`,
      retry: "Connexion perdue, reprise automatique…", done: "Envoyé", error: item.error,
    };
    const over = ["done", "error"].includes(item.state);
    return el("div", {className: "work"}, el("div", {}, el("div", {className: "grow"}, el("span", {textContent: item.name}),
      el("small", {textContent: texts[item.state], style: `display:block;${item.state === "error" ? "color:var(--bad)" : ""}`})),
    el("button", {textContent: over ? "Fermer" : "Annuler", onclick: () => (over ? envoi.dismiss(item) : envoi.stop(item))})),
    over ? null : el("progress", {max: item.size, value: item.sent}));
  });
  rows.push(...stale.map((p) => el("div", {className: "work"}, el("div", {}, el("div", {className: "grow"}, el("span", {textContent: p.name}),
    el("small", {style: "display:block", textContent: `Envoi interrompu à ${Math.floor(p.offset / p.size * 100)} %. Choisis de nouveau ce fichier pour le reprendre${p.dir ? ` dans « ${p.dir} »` : ""}.`})),
  el("button", {textContent: "Reprendre", onclick: () => { dir = p.dir; $("picker").click(); }}),
  el("button", {className: "bad", textContent: "Effacer", onclick: () => act(() => post("/iso/drop", {id: p.id}))})))));
  $("queue").replaceChildren(...rows);
}

async function entries(entry, folder) {
  if (entry.isFile) {
    const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
    return file.name.startsWith(".") ? [] : [[file, folder]];
  }
  const reader = entry.createReader();
  const all = [];
  for (let part; (part = await new Promise((resolve, reject) => reader.readEntries(resolve, reject))).length;) {
    all.push(...part);
  }
  const inner = folder ? `${folder}/${entry.name}` : entry.name;
  return (await Promise.all(all.map((e) => entries(e, inner)))).flat();
}

// ----- Fichiers -----

const ICONS = {
  dir: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  image: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/>',
  file: '<path d="M6 3h8l4 4v14H6zM14 3v4h4"/>',
};

function glyph(kind) {
  const box = el("span");
  box.innerHTML = `<svg class="glyph ${kind}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[kind]}</svg>`;
  return box.firstChild;
}

const holds = (path) => state.image && (state.image === path || state.image.startsWith(`${path}/`));

async function rename(item) {
  const name = await askText("Renommer", "Nouveau nom", base(item.path), "Renommer");
  if (name && name !== base(item.path)) {
    act(() => post("/iso/rename", {path: item.path, name}), "Renommé");
  }
}

async function remove(paths) {
  const inside = state.files.filter((f) => !f.dir && paths.some((p) => f.path === p || f.path.startsWith(`${p}/`)));
  const what = paths.length === 1 ? `« ${base(paths[0])} »` : `${paths.length} éléments`;
  if (await ask(`Supprimer ${what} ?`, `${inside.length} fichier(s), ${size(inside.reduce((s, f) => s + f.size, 0))}. C'est définitif.`, "Supprimer", true)
      && await act(() => post("/iso/delete", {paths}), "Supprimé")) {
    picked.clear();
    draw();
  }
}

async function moveTo(paths, target) {
  if (paths.every((p) => parent(p) === target)) {
    return;
  }
  if (await act(() => post("/iso/move", {paths, dir: target}), `Déplacé vers ${target ? `« ${base(target)} »` : "l'accueil"}`)) {
    picked.clear();
    draw();
  }
}

function pickFolder(paths) {
  const folders = ["", ...state.files.filter((f) => f.dir && !paths.some((p) => f.path === p || f.path.startsWith(`${p}/`))).map((f) => f.path).sort((a, b) => a.localeCompare(b, "fr"))];
  const box = el("dialog", {}, el("h2", {textContent: "Déplacer vers"}),
    el("div", {className: "tree"}, ...folders.map((f) => el("button", {textContent: f ? base(f) : "Toutes les images", style: `padding-left:${16 + (f ? f.split("/").length : 0) * 18}px`, onclick: () => { box.close(); moveTo(paths, f); }}))),
    el("div", {className: "tools"}, el("button", {textContent: "Annuler", onclick: () => box.close()})));
  box.onclose = () => box.remove();
  document.body.append(box);
  box.showModal();
}

function dropTarget(node, target) {
  node.ondragover = (ev) => {
    if (dragged && !dragged.includes(target)) {
      ev.preventDefault();
      node.classList.add("drop");
    }
  };
  node.ondragleave = () => node.classList.remove("drop");
  node.ondrop = (ev) => {
    if (dragged) {
      ev.preventDefault();
      node.classList.remove("drop");
      moveTo(dragged, target);
    }
  };
  return node;
}

function drawRow(item, index, all) {
  const image = !item.dir && IMAGE.test(item.path);
  const off = locked();
  const open = () => {
    dir = item.path;
    search = $("search").value = "";
    picked.clear();
    menu = null;
    draw();
  };
  const count = item.dir ? state.files.filter((f) => !f.dir && f.path.startsWith(`${item.path}/`)) : [];
  const where = search && parent(item.path) ? ` · dans ${parent(item.path)}` : "";
  const text = item.dir ? `${count.length} fichier${count.length > 1 ? "s" : ""}, ${size(count.reduce((s, f) => s + f.size, 0))}`
    : `${size(item.size)} · ${new Date(item.time * 1000).toLocaleDateString("fr-FR")}${item.incomplete ? " · incomplet" : ""}`;
  const entry = (label, run, bad) => el("button", {className: bad ? "bad" : "", textContent: label, disabled: off, onclick: () => { menu = null; draw(); run(); }});
  const check = el("input", {type: "checkbox", checked: picked.has(item.path), ariaLabel: `Choisir ${base(item.path)}`, onchange: () => {
    picked[check.checked ? "add" : "delete"](item.path);
    draw();
  }});
  const row = el("div", {className: `row ${picked.has(item.path) ? "on" : ""}`, draggable: !off},
    check, glyph(item.dir ? "dir" : image ? "image" : "file"),
    el("div", {className: `grow ${item.dir ? "link" : ""}`, onclick: item.dir ? open : null},
      item.dir ? el("a", {href: "#", style: "color:inherit;text-decoration:none", onclick: (ev) => { ev.preventDefault(); }}, el("strong", {textContent: base(item.path)})) : el("strong", {textContent: base(item.path)}),
      el("small", {textContent: (holds(item.path) && !item.dir ? "Branchée au PC · " : "") + text + where})),
    image && !item.incomplete && !holds(item.path) ? el("button", {textContent: "Brancher", title: "Présenter cette image au PC", disabled: off, onclick: () => launch(item)}) : null,
    el("div", {className: "more"},
      el("button", {className: "icon", textContent: "⋯", ariaLabel: `Actions pour ${base(item.path)}`, ariaExpanded: String(menu === item.path), onclick: (ev) => { ev.stopPropagation(); menu = menu === item.path ? null : item.path; draw(); }}),
      menu === item.path ? el("div", {className: `menu ${index > 2 && index > all.length - 4 ? "up" : ""}`},
        entry("Renommer", () => rename(item)), entry("Déplacer…", () => pickFolder([item.path])),
        item.dir ? null : entry("Télécharger", () => { location.href = `/portable/api/iso/file?path=${encodeURIComponent(item.path)}`; }),
        item.dir ? null : entry("Vérifier l'empreinte", () => act(() => post("/iso/hash", {path: item.path}))),
        entry("Supprimer", () => remove([item.path]), true)) : null));
  row.ondragstart = (ev) => {
    dragged = picked.has(item.path) ? [...picked] : [item.path];
    ev.dataTransfer.setData("text/plain", dragged.join("\n"));
    ev.dataTransfer.effectAllowed = "move";
  };
  row.ondragend = () => { dragged = null; };
  return item.dir ? dropTarget(row, item.path) : row;
}

function drawFiles() {
  const known = new Set(state.files.filter((f) => f.dir).map((f) => f.path));
  while (dir && !known.has(dir)) {
    dir = parent(dir);
  }
  for (const path of picked) {
    if (!state.files.some((f) => f.path === path)) {
      picked.delete(path);
    }
  }
  const go = (target) => dropTarget(el("button", {textContent: target ? base(target) : "Toutes les images", onclick: () => { dir = target; picked.clear(); draw(); }}), target);
  const crumbs = [go("")];
  dir.split("/").filter(Boolean).forEach((_, i, parts) => crumbs.push(el("span", {className: "muted", textContent: "/"}), go(parts.slice(0, i + 1).join("/"))));
  $("path").replaceChildren(...crumbs);

  const word = search.toLocaleLowerCase("fr");
  const shown = state.files.filter((f) => (word ? base(f.path).toLocaleLowerCase("fr").includes(word) : parent(f.path) === dir));
  const order = {name: () => 0, time: (a, b) => (b.time || 0) - (a.time || 0), size: (a, b) => (b.size || 0) - (a.size || 0)}[options.sort || "name"];
  shown.sort((a, b) => b.dir - a.dir || order(a, b) || base(a.path).localeCompare(base(b.path), "fr", {numeric: true}));
  $("files").replaceChildren(...shown.map(drawRow));
  if (!shown.length) {
    $("files").append(el("div", {className: "row muted", textContent: word ? "Aucun résultat" : dir ? "Dossier vide" : "Aucune image. Envoie un fichier ou dépose-le ici."}));
  }
  const used = state.size - state.free;
  $("space").replaceChildren(el("progress", {max: state.size || 1, value: used, ariaLabel: "Espace utilisé"}), el("small", {textContent: `${size(state.free)} libres sur ${size(state.size)}`}));
  $("many").hidden = !picked.size;
  $("many").replaceChildren(el("div", {className: "row"}, el("span", {className: "grow", textContent: `${picked.size} choisi${picked.size > 1 ? "s" : ""}`}),
    el("div", {className: "tools"},
      el("button", {textContent: "Déplacer…", disabled: locked(), onclick: () => pickFolder([...picked])}),
      el("button", {className: "bad", textContent: "Supprimer", disabled: locked(), onclick: () => remove([...picked])}),
      el("button", {textContent: "Annuler", onclick: () => { picked.clear(); draw(); }}))));
  for (const id of ["send", "folder", "link"]) {
    $(id).disabled = locked();
  }
}

let drawn = "";
function draw(auto = false) {
  if (!state) {
    return;
  }
  // Un rafraîchissement sans nouveauté ne doit pas gêner un clic ou un glisser.
  const key = JSON.stringify([state, options]);
  if (auto && (key === drawn || dragged)) {
    return;
  }
  drawn = key;
  drawUsb();
  drawJob();
  drawQueue();
  $("manage").hidden = !state.fs || state.mode === "disk";
  if (!$("manage").hidden) {
    const focus = document.activeElement?.ariaLabel;
    drawFiles();
    if (focus && document.activeElement === document.body) {
      [...document.querySelectorAll("#files [aria-label]")].find((n) => n.ariaLabel === focus)?.focus();
    }
  }
}

let last = "";
async function load() {
  try {
    const next = await get("/iso");
    if (!working) {
      const job = `${next.job.state}${next.job.kind || ""}`;
      if (last && last !== job && ["done", "error"].includes(next.job.state) && !next.job.sha256) {
        toast(next.job.message, next.job.state === "error");
      }
      last = job;
      state = next;
      draw(true);
    }
  } catch (error) {
    if (!state) {
      $("usb").replaceChildren(el("div", {className: "row muted", textContent: error.message}));
    }
  }
}

async function loop() {
  if (!document.hidden) {
    await load();
  }
  setTimeout(loop, state?.job?.state === "run" ? 1000 : 3000);
}

async function readOptions() {
  options = (await get("/modules").catch(() => ({}))).iso?.values || options;
  envoi.setLimit(options.limit || 0);
}

envoi.setup((finished) => {
  if (state) {
    drawQueue();
    if (finished) {
      load();
    }
  }
});
$("send").onclick = () => $("picker").click();
$("picker").onchange = () => {
  for (const file of $("picker").files) {
    envoi.add(file, dir);
  }
  $("picker").value = "";
};
$("folder").onclick = async () => {
  const name = await askText("Nouveau dossier", "Nom du dossier", "", "Créer");
  if (name) {
    act(() => post("/iso/mkdir", {dir, name}), "Dossier créé");
  }
};
$("link").onclick = async () => {
  const url = await askText("Télécharger depuis un lien", "Adresse directe du fichier. Le Pi le télécharge seul, tu peux fermer cette page.", "", "Télécharger");
  if (url) {
    act(() => post("/iso/url", {url, dir}));
  }
};
$("search").oninput = () => {
  search = $("search").value.trim();
  draw();
};
addEventListener("click", () => {
  if (menu) {
    menu = null;
    draw();
  }
});
addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && menu) {
    menu = null;
    draw();
  }
});
addEventListener("visibilitychange", async () => {
  if (!document.hidden) {
    await readOptions();
    load();
  }
});
const outside = (ev) => !dragged && ev.dataTransfer?.types.includes("Files") && !$("manage").hidden;
addEventListener("dragover", (ev) => {
  if (outside(ev)) {
    ev.preventDefault();
    $("veil").hidden = false;
  }
});
addEventListener("dragleave", (ev) => {
  if (!ev.relatedTarget) {
    $("veil").hidden = true;
  }
});
addEventListener("drop", async (ev) => {
  $("veil").hidden = true;
  if (outside(ev)) {
    ev.preventDefault();
    const folder = dir;
    const roots = [...ev.dataTransfer.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean);
    const found = (await Promise.all(roots.map((r) => entries(r, folder)))).flat();
    found.forEach(([file, target]) => envoi.add(file, target));
  }
});

await readOptions();
loop();
