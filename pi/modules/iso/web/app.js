import {$, el, get, post, kvmd, toast, ask, askText, shell} from "/portable/ui.js";
import {act, base, dir, load, options, sending, size, start, state} from "/portable/fichiers.js";

const IMAGE = /\.(iso|img|raw|dd|bin|ima|vfd)$/i;
const isImage = (item) => !item.dir && IMAGE.test(item.path);
const holds = (path) => state.image && (state.image === path || state.image.startsWith(`${path}/`));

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
  const text = `Le PC relié à la prise USB verra une clé « PIKVM » avec tous tes dossiers et images${options.readonly ? ", en lecture seule" : ", et pourra les modifier"}.\n\nPendant ce temps, cette page, le menu KVM et la clé USB virtuelle n'y ont plus accès. Pour finir, éjecte la clé depuis le PC : le Pi reprend la main tout seul. La molette refusera d'éteindre avant cela.${state.image ? `\n\n« ${base(state.image)} » sera débranchée.` : ""}`;
  if (await ask("Prêter tout le stockage au PC ?", text, "Prêter")) {
    act(() => post("/iso/usb", {on: true, eject: true}));
  }
}

async function fromDisk() {
  if (await ask("Reprendre le stockage ?", "Éjecte d'abord la clé depuis le PC (« Éjecter » dans l'Explorateur Windows). Sinon, une copie en cours peut être perdue.", "Terminer")) {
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
  const key = state.key ? "\n\nLa clé USB virtuelle et son contenu seront effacés aussi." : "";
  const text = files.length ? `Les ${files.length} fichier(s) présents (${size(total)}) seront EFFACÉS. Télécharge avant ceux que tu veux garder.` : state.key ? "Il n'y a aucune image à perdre." : "Le stockage est vide, tu ne perdras rien.";
  if (await ask("Préparer le stockage ?", `Pour qu'un PC puisse le lire comme une clé, le stockage des images doit être reformaté en exFAT. C'est à faire une seule fois.\n\n${text}${key}\n\nLe système du Pi n'est pas touché et ne redémarre pas. Ne coupe pas l'alimentation pendant l'opération (moins d'une minute).`, files.length || state.key ? "Tout effacer et préparer" : "Préparer", files.length > 0 || state.key > 0)) {
    act(() => post("/iso/format", {confirm: "EFFACER"}));
  }
}

function top(off) {
  const line = (lamp, title, text, ...tools) => el("div", {className: "row"}, el("span", {className: `lamp ${lamp}`}),
    el("div", {className: "grow"}, el("strong", {textContent: title}), el("small", {textContent: text})), el("div", {className: "tools"}, ...tools));
  const rows = [];
  const pc = state.pc ? "" : " · aucun PC détecté sur la prise";
  if (state.mode === "disk") {
    const d = state.disk;
    const active = d.idle < 5;
    rows.push(line(active ? "busy" : "on", "Tout le stockage est prêté au PC", `${active ? "Le PC écrit sur la clé, ne la retire pas" : "Le PC gère les fichiers"} · ${size(d.read)} lus, ${size(d.written)} écrits${pc}`,
      el("button", {className: "main", textContent: "Terminer", disabled: off, onclick: fromDisk})));
  } else {
    if (state.mode === "image") {
      rows.push(line("on", base(state.image), `Branchée au PC comme ${state.cdrom ? "lecteur CD" : "clé USB"}${pc}`,
        el("button", {textContent: "Ouvrir KVM", onclick: () => shell().open("kvm")}), el("button", {textContent: "Éjecter", disabled: off, onclick: eject})));
    } else {
      rows.push(line("", "Rien n'est branché au PC", `Choisis une image ci-dessous${pc}`));
    }
    if (state.fs === "exfat") {
      rows.push(el("div", {className: "row"}, el("div", {className: "grow"}, el("span", {textContent: "Prêter tout le stockage au PC"}), el("small", {textContent: "Pour y copier de grosses images par câble. Pour échanger de simples fichiers, utilise la page Clé USB"})),
        el("button", {textContent: "Prêter", disabled: off || sending(), title: sending() ? "Un envoi est en cours" : "", onclick: toDisk})));
    } else if (state.fs) {
      rows.push(el("div", {className: "row"}, el("div", {className: "grow"}, el("span", {textContent: "Prêter tout le stockage au PC demande une préparation"}), el("small", {textContent: "Le format actuel du stockage n'est pas lisible par Windows"})),
        el("button", {textContent: "Préparer", disabled: off || state.mode !== "none" || sending(), title: state.mode !== "none" ? "Éjecte d'abord l'image" : "", onclick: format})));
    } else {
      rows.push(el("div", {className: "row"}, el("div", {className: "grow"}, el("span", {textContent: "Stockage indisponible"}), el("small", {textContent: state.problem || "Le Pi ne trouve pas la partition des images"})),
        el("button", {textContent: "Réessayer", disabled: off, onclick: () => act(() => post("/iso/remount"))})));
    }
  }
  $("usb").replaceChildren(...rows);
}

$("link").onclick = async () => {
  const url = await askText("Télécharger depuis un lien", "Adresse directe du fichier. Le Pi le télécharge seul, tu peux fermer cette page.", "", "Télécharger");
  if (url) {
    act(() => post("/iso/url", {url, dir}));
  }
};

start({
  api: "/iso", root: "Toutes les images", empty: "Aucune image. Envoie un fichier ou dépose-le ici.", long: ["hash", "url"], free: ["hash", "url"],
  top,
  usable: () => state.fs && state.mode !== "disk",
  icon: (item) => (isImage(item) ? "image" : ""),
  note: (item) => (!item.dir && holds(item.path) ? "Branchée au PC · " : ""),
  button: (item, off) => (isImage(item) && !item.incomplete && !holds(item.path)
    ? el("button", {textContent: "Brancher", title: "Présenter cette image au PC", disabled: off, onclick: () => launch(item)}) : null),
  menu: (item) => (item.dir ? [] : [["Vérifier l'empreinte", () => act(() => post("/iso/hash", {path: item.path}))]]),
});
