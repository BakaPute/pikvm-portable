import {$, el, get, post, toast, ask} from "/portable/ui.js";

const SECURITY = {open: "Ouvert", wpa2: "WPA2", wpa23: "WPA2/WPA3", wpa3: "WPA3", unsupported: "Non pris en charge"};
let state = null;
let near = null;
let formFor = null; // Réseau dont le formulaire est ouvert
let working = false;

function bars(signal) {
  const level = signal == null ? 0 : signal > -56 ? 4 : signal > -67 ? 3 : signal > -76 ? 2 : 1;
  const box = el("span", {className: "bars", title: signal == null ? "" : `${signal} dBm`, role: "img", ariaLabel: `Signal ${level} sur 4`});
  for (let i = 1; i <= 4; i++) {
    box.append(el("i", {className: i <= level ? "on" : ""}));
  }
  return box;
}

const busy = () => working || ["connecting", "confirm"].includes(state?.job?.state);

async function act(work, done) {
  if (working) {
    return false;
  }
  working = true;
  draw();
  try {
    const result = await work();
    if (result?.networks) {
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

async function connect(target, label) {
  const from = state.hotspot ? "le point d'accès" : state.status.online ? state.status.ssid : "";
  const okay = await ask(`Se connecter à « ${label} » ?`, state.hotspot
    ? "Le point d'accès va s'arrêter. Connecte ensuite cet appareil au même réseau que le Pi : sa nouvelle adresse sera sur son écran.\n\nSi la connexion échoue, le point d'accès revient."
    : from
    ? `Le Pi va quitter « ${from} » et son adresse peut changer.\n\nSi personne ne peut le joindre sur le nouveau réseau, il revient tout seul à « ${from} » après 5 minutes.`
    : "Le Pi va essayer ce réseau.", "Se connecter");
  if (okay && await act(() => post("/wifi/connect", target))) {
    formFor = null;
    draw();
  }
}

function form(network) {
  const manual = !network;
  const ssid = el("input", {value: network?.ssid || "", required: true, maxLength: 32, autocomplete: "off", autocapitalize: "off", spellcheck: false});
  const password = el("input", {type: "password", minLength: 8, maxLength: 63, required: true, autocomplete: "new-password"});
  const show = el("input", {type: "checkbox", className: "switch", onchange: () => { password.type = show.checked ? "text" : "password"; }});
  const hidden = el("input", {type: "checkbox", className: "switch"});
  const security = el("select", {}, ...["wpa2", "wpa23", "wpa3", "open"].map((s) => el("option", {value: s, textContent: SECURITY[s]})));
  security.value = network?.security || "wpa2";
  const passwordRow = el("label", {}, "Mot de passe", password);
  const showRow = el("label", {className: "check"}, show, "Afficher le mot de passe");
  const sync = () => {
    const open = security.value === "open";
    password.required = !open;
    password.disabled = open;
    passwordRow.hidden = showRow.hidden = open;
  };
  security.onchange = sync;
  sync();
  const data = () => ({ssid: ssid.value, password: password.value, security: security.value, hidden: hidden.checked});
  const box = el("form", {onsubmit: async (ev) => {
    ev.preventDefault();
    const values = data();
    if (ev.submitter?.value === "save") {
      if (await act(() => post("/wifi/save", values), `« ${values.ssid} » enregistré`)) {
        formFor = null;
        draw();
      }
    } else {
      await connect(values, values.ssid);
    }
  }},
  manual ? el("label", {}, "Nom du réseau", ssid) : null,
  manual ? el("label", {}, "Sécurité", security) : null,
  passwordRow, showRow,
  manual ? el("label", {className: "check"}, hidden, "Réseau masqué") : null,
  el("div", {className: "tools"},
    el("button", {className: "main", value: "connect", textContent: "Se connecter"}),
    el("button", {value: "save", textContent: "Enregistrer pour plus tard"}),
    el("button", {type: "button", textContent: "Annuler", onclick: () => { formFor = null; draw(); }})));
  return box;
}

function known(network, index, all) {
  const seen = near?.find((n) => n.ssid === network.ssid);
  const move = (step) => {
    const ids = all.map((n) => n.id);
    [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
    act(() => post("/wifi/order", {ids}));
  };
  const active = network.current && state.status.online;
  const id = {id: network.id, ssid: network.ssid};
  return el("div", {className: "row"},
    bars(active ? state.status.signal : seen?.signal),
    el("div", {className: "grow"}, el("strong", {textContent: network.ssid}),
      el("small", {textContent: active ? "Connecté" : seen ? "À portée" : near ? "Hors de portée" : "Enregistré"})),
    el("div", {className: "tools"},
      active ? null : el("button", {textContent: "Se connecter", disabled: busy(), onclick: () => connect(id, network.ssid)}),
      el("button", {className: "icon", textContent: "↑", title: "Plus prioritaire", ariaLabel: `Monter ${network.ssid}`, disabled: busy() || index === 0, onclick: () => move(-1)}),
      el("button", {className: "icon", textContent: "↓", title: "Moins prioritaire", ariaLabel: `Descendre ${network.ssid}`, disabled: busy() || index === all.length - 1, onclick: () => move(1)}),
      el("button", {className: "bad", textContent: "Oublier", title: active ? "Connecte d'abord le Pi à un autre réseau" : "", disabled: busy() || network.current, onclick: async () => {
        if (await ask(`Oublier « ${network.ssid} » ?`, "Il faudra saisir de nouveau son mot de passe pour s'y connecter.", "Oublier", true)) {
          act(() => post("/wifi/forget", id), `« ${network.ssid} » oublié`);
        }
      }})));
}

function drawNotice() {
  const job = state?.job || {};
  const texts = {
    connecting: `Connexion à « ${job.ssid} »… La page peut se figer quelques instants.`,
    confirm: `Le Pi est connecté à « ${job.ssid} » (${job.ip}). Vérification de l'accès…`,
    error: job.message, done: job.message,
  };
  const text = state?.problem || texts[job.state] || "";
  $("notice").hidden = !text;
  $("notice").className = `notice ${state?.problem || job.state === "error" ? "bad" : ""}`;
  $("notice").textContent = text;
}

function draw() {
  drawNotice();
  $("manage").hidden = !state?.networks;
  if (!state?.networks) {
    $("now").replaceChildren(el("div", {className: "row muted", textContent: state?.problem ? "État du Wi-Fi indisponible" : "Lecture…"}));
    return;
  }
  const s = state.status;
  const details = [s.ip, s.signal == null ? "" : `${s.signal} dBm`, s.speed ? `${s.speed} Mbit/s` : "", s.gateway ? `passerelle ${s.gateway}` : ""];
  $("now").replaceChildren(el("div", {className: "row"}, bars(s.online ? s.signal : null),
    el("div", {className: "grow"}, el("strong", {textContent: s.online ? s.ssid : "Non connecté"}),
      el("small", {textContent: s.online ? details.filter(Boolean).join(" · ") : "Le Pi cherche un réseau enregistré"}))));
  drawHotspot();
  $("scan").disabled = busy();
  $("scan").textContent = working === "scan" ? "Recherche…" : "Rechercher";
  if (formFor) { // Ne pas effacer une saisie en cours
    for (const button of document.querySelectorAll("form button")) {
      button.disabled = busy();
    }
    if (formFor.drawn) {
      return;
    }
    formFor.drawn = true;
  }
  $("known").replaceChildren(...state.networks.map(known));
  const names = new Set(state.networks.map((n) => n.ssid));
  const others = (near || []).filter((n) => !names.has(n.ssid));
  $("near").replaceChildren(...others.flatMap((n) => [
    el("div", {className: "row"}, bars(n.signal),
      el("div", {className: "grow"}, el("strong", {textContent: n.ssid}), el("small", {textContent: SECURITY[n.security]})),
      n.security === "unsupported" ? null : el("button", {textContent: "Ajouter", disabled: busy(), onclick: () => { formFor = {ssid: n.ssid}; draw(); }})),
    formFor?.ssid === n.ssid ? form(n) : null].filter(Boolean)));
  if (!others.length) {
    $("near").append(el("div", {className: "row muted", textContent: near ? "Aucun autre réseau trouvé" : "Lance une recherche pour voir les réseaux à portée."}));
  }
  $("other").hidden = !formFor?.manual;
  $("other").replaceChildren(formFor?.manual ? form(null) : "");
  document.querySelector("form input")?.focus();
}

function drawHotspot() {
  const spot = state.hotspot;
  const toggle = el("input", {type: "checkbox", className: "switch", checked: Boolean(spot), ariaLabel: "Point d'accès", disabled: busy()});
  toggle.onchange = async () => {
    const on = toggle.checked;
    toggle.checked = !on;
    if (!await ask(on ? "Créer le point d'accès ?" : "Arrêter le point d'accès ?", on
      ? "Le Pi quitte son réseau actuel et crée le sien. Cette page va se couper : le nom, le mot de passe et un QR code sont dans la page Wi-Fi de l'écran du boîtier.\n\nPour revenir, coupe-le depuis l'écran, depuis cette page, ou redémarre le Pi."
      : "Le Pi retourne sur un réseau enregistré à portée. Cette page va se couper.", on ? "Créer" : "Arrêter")) {
      return;
    }
    working = true;
    draw();
    post("/wifi/hotspot", {on}).then((next) => { state = next; }, (error) => { if (!error.offline) { toast(error.message, true); } }).finally(() => { working = false; draw(); });
  };
  $("ap").replaceChildren(el("div", {className: "row"},
    el("div", {className: "grow"}, el("strong", {textContent: "Point d'accès"}),
      el("small", {textContent: spot ? `« ${spot.ssid} » · mot de passe ${spot.password} · https://${spot.ip}/` : "Rejoindre le Pi sans aucun réseau autour. S'active aussi depuis l'écran"})), toggle));
}

async function scan() {
  if (busy()) {
    return;
  }
  working = "scan";
  draw();
  try {
    near = await post("/wifi/scan");
  } catch (error) {
    toast(error.message, true);
  }
  working = false;
  draw();
}

async function refresh() {
  if (!working && !document.hidden) {
    try {
      const next = await get("/wifi");
      if (!working) {
        state = next;
        if (state.job?.state === "confirm") {
          // Cette page joint le Pi par le nouveau réseau : l'accès est prouvé.
          await post("/wifi/confirm").catch(() => {});
        }
        draw();
      }
    } catch (error) {
      if (error.offline && state?.job?.state === "connecting") {
        $("notice").textContent = `Le Pi change de réseau. S'il ne revient pas ici, connecte cet appareil à « ${state.job.ssid} », ouvre l'adresse affichée sur l'écran du Pi et connecte-toi dans les 5 minutes pour garder ce réseau.`;
      } else if (!state) {
        state = {problem: error.message};
        draw();
        state = null;
      }
    }
  }
  setTimeout(refresh, busy() ? 2000 : 6000);
}

$("scan").onclick = scan;
$("manual").onclick = () => {
  formFor = {manual: true};
  draw();
};
draw();
await refresh();
if (state?.networks) {
  scan();
}
