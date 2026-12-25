import {$, el, post, toast, ask, cle} from "/portable/ui.js";
import {act, load, options, sending, size, start, state} from "/portable/fichiers.js";

const GIGA = 2 ** 30;
const SIZES = [[GIGA / 2, "512 Mo"], [GIGA, "1 Go"], [2 * GIGA, "2 Go"], [4 * GIGA, "4 Go"], [8 * GIGA, "8 Go"], [16 * GIGA, "16 Go"], [32 * GIGA, "32 Go"]];
let back = false; // À rebrancher quand l'envoi sera fini
let chosen = GIGA;
let kind = "vfat";
let shown = "";

const plug = (on) => act(() => cle.plug(on), on ? "Le PC voit la clé" : "Clé débranchée du PC");

async function create(again) {
  const room = state.room + (again ? state.total : 0);
  const sizes = SIZES.filter(([n]) => n < room);
  if (!sizes.length) {
    toast("Il n'y a pas assez de place sur le Pi. Supprime d'abord des images.", true);
    return;
  }
  chosen = sizes.some(([n]) => n === chosen) ? chosen : sizes[0][0];
  const amount = el("select", {}, ...sizes.map(([value, textContent]) => el("option", {value, textContent})));
  amount.value = chosen;
  const format = el("select", {}, el("option", {value: "vfat", textContent: "FAT32 : lisible partout, 4 Go max par fichier"}), el("option", {value: "exfat", textContent: "exFAT : gros fichiers, PC récents"}));
  format.value = kind;
  const box = el("dialog", {}, el("form", {method: "dialog", className: "plain"},
    el("h2", {textContent: again ? "Effacer et refaire la clé" : "Créer la clé"}),
    again ? el("p", {textContent: "Tout ce qu'elle contient sera effacé.", style: "color:var(--bad)"}) : null,
    el("label", {}, "Taille", amount), el("label", {}, "Format", format),
    el("p", {className: "muted", textContent: `La place est réservée d'avance sur le Pi, qui a ${size(room)} de libre. La création peut prendre une minute par Go.${state.ready ? "" : "\n\nPour la première fois, le KVM se coupe quelques secondes et tu devras peut-être te reconnecter."}`}),
    el("div", {className: "tools"}, el("button", {type: "button", textContent: "Annuler", onclick: () => box.close("")}), el("button", {className: again ? "bad" : "main", value: "ok", textContent: again ? "Tout effacer" : "Créer"}))));
  box.onclose = () => {
    box.remove();
    if (box.returnValue === "ok") {
      chosen = Number(amount.value);
      kind = format.value;
      act(() => post("/cle/create", {size: chosen, fs: kind, confirm: again ? "EFFACER" : ""}));
    }
  };
  document.body.append(box);
  box.showModal();
}

async function erase() {
  if (await ask("Supprimer la clé ?", "Tout son contenu sera effacé et la place rendue au Pi.", "Supprimer", true)) {
    act(() => post("/cle/erase", {confirm: "EFFACER"}), "Clé supprimée");
  }
}

function top(off) {
  const signature = JSON.stringify([state, off, sending()]);
  if (signature === shown) {
    return;
  }
  shown = signature;
  const line = (lamp, title, text, ...tools) => el("div", {className: "row"}, el("span", {className: `lamp ${lamp}`}),
    el("div", {className: "grow"}, el("strong", {textContent: title}), el("small", {textContent: text})), el("div", {className: "tools"}, ...tools));
  const rows = [];
  if (state.problem) {
    rows.push(line("busy", "Clé indisponible", state.problem));
    if (state.exists) {
      rows.push(line(state.attached ? "on" : "", state.attached ? "Branchée au PC" : "Débranchée", "Tu peux la débrancher, ou l'effacer pour repartir de zéro",
        state.attached ? el("button", {textContent: "Débrancher", disabled: off, onclick: () => plug(false)}) : el("button", {className: "bad", textContent: "Effacer et refaire", disabled: off, onclick: () => create(true)})));
    }
  } else if (!state.exists) {
    rows.push(line("", "Aucune clé pour l'instant", "Une clé USB virtuelle pour passer des fichiers entre cet appareil et le PC contrôlé, sans gêner le KVM ni les images ISO",
      el("button", {className: "main", textContent: "Créer la clé", disabled: off, onclick: () => create(false)})));
  } else if (state.attached) {
    rows.push(line(state.busy ? "busy" : "on", "Branchée au PC", state.busy ? "Le PC écrit sur la clé…"
      : `${state.readonly ? "Le PC peut seulement la lire" : "Tu vois ici ce que le PC y copie. Pour finir, éjecte-la de préférence depuis le PC"}${state.pc ? "" : " · aucun PC détecté sur la prise"}`,
    el("button", {className: "main", textContent: "Débrancher", disabled: off, onclick: () => plug(false)})));
  } else {
    rows.push(line("", "Débranchée du PC", "Prépare tes fichiers, puis branche-la",
      el("button", {className: "main", textContent: "Brancher au PC", disabled: off || sending(), title: sending() ? "Un envoi est en cours" : "", onclick: () => plug(true)})));
  }
  $("usb").replaceChildren(...rows);
  $("danger").hidden = !state.exists || state.attached || Boolean(state.problem);
  for (const button of $("danger").querySelectorAll("button")) {
    button.disabled = off || sending();
  }
}

$("again").onclick = () => create(true);
$("erase").onclick = erase;

start({
  api: "/cle", root: "Clé USB", empty: "La clé est vide. Envoie un fichier ou dépose-le ici.", long: ["cle"],
  top,
  usable: () => state.exists && !state.problem && state.job.state !== "run",
  writable: () => !state.attached,
  button: (item, off) => (item.dir ? null : el("button", {className: "wide", textContent: "Télécharger", disabled: off || state.busy, onclick: () => cle.download(item.path)})),
  // Le PC et le Pi ne peuvent pas écrire en même temps : on débranche le temps de l'envoi.
  async before() {
    if (!state.attached) {
      return true;
    }
    const again = options.again !== false;
    if (!(await ask("Débrancher la clé pour l'envoi ?", `Le PC ne la verra plus pendant l'envoi${again ? ", puis elle sera rebranchée toute seule" : ""}. Ferme d'abord les fichiers de la clé ouverts sur le PC.`, "Débrancher et envoyer"))) {
      return false;
    }
    if (!(await act(() => cle.plug(false)))) {
      return false;
    }
    back = again;
    return true;
  },
  async sent() {
    if (back) {
      back = false;
      await load();
      act(() => cle.plug(true), "Fichiers envoyés, le PC revoit la clé");
    }
  },
});
