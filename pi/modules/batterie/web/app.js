import {$, el, get, post, toast, ask, shell} from "/portable/ui.js";

const NS = "http://www.w3.org/2000/svg";
const RANGES = [[6, "6 h"], [24, "24 h"], [168, "7 jours"]];
let state = null;
let range = 24;
let drawn = "";

const comma = (value, digits = 1) => Number(value).toLocaleString("fr-FR", {minimumFractionDigits: digits, maximumFractionDigits: digits});
const span = (minutes) => { minutes = Math.round(minutes); return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}` : `${minutes} min`; };
const date = (t, options) => new Date(t * 1000).toLocaleString("fr-FR", options);
const svg = (tag, props = {}, text) => {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(props)) {
    node.setAttribute(key, value);
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
};

// ----- Maintenant -----

function drawNow() {
  const s = state;
  const low = !s.charging && s.percent <= 15;
  const title = s.percent === null ? "Jauge non lue" : s.charging ? (s.full ? "Chargée" : "En charge") : "Sur batterie";
  const text = s.percent === null ? "Vérifie que l'écran du boîtier répond" : s.full ? "Tu peux débrancher le chargeur"
    : s.left ? (s.charging ? `Pleine dans environ ${span(s.left)}` : `Reste environ ${span(s.left)}`) : "Estimation dans quelques minutes";
  const fill = el("i");
  fill.style.width = `${s.percent || 0}%`;
  $("now").replaceChildren(el("div", {className: "level"}, s.percent === null ? "–" : String(s.percent), el("small", {textContent: "%"})),
    el("div", {className: `cell ${s.charging ? "charge" : low ? "low" : ""}`, ariaHidden: "true"}, fill),
    el("div", {className: "say"}, el("strong", {textContent: title}), el("span", {className: "muted", textContent: text})));
  const fact = (name, value, help) => el("div", {}, el("dt", {textContent: name}), el("dd", {}, value, help ? el("small", {className: "muted", textContent: help}) : null));
  $("facts").replaceChildren(
    fact("Autonomie d'une charge", s.endurance ? span(s.endurance) : "À mesurer", s.endurance ? `Mesurée sur ${span(s.observed)}` : "Dès 15 % de batterie utilisés"),
    fact(s.charging ? "Vitesse de charge" : "Consommation", s.rate === null || Math.abs(s.rate) < 0.5 ? "–" : s.watts !== null ? `${comma(s.watts)} W` : `${comma(Math.abs(s.rate))} %/h`,
      s.rate === null || Math.abs(s.rate) < 0.5 ? "" : s.watts !== null ? `Estimée, ${comma(-s.rate)} % par heure` : ""),
    fact("Tension", s.volts === null ? "–" : `${comma(s.volts, 2)} V`),
    fact("Cette utilisation", s.run ? span((s.run.last - s.run.start) / 60) : "–", s.run ? `De ${Math.round(s.run.from)} à ${Math.round(s.run.to)} %` : "Sur secteur"));
}

// ----- Courbe -----

function drawChart() {
  const box = $("chart");
  const end = Math.max(Date.now() / 1000, state.points.at(-1)?.[0] || 0);
  const start = end - range * 3600;
  const points = state.points.filter((p) => p[0] >= start);
  if (points.length < 2) {
    box.replaceChildren(el("div", {className: "none muted", textContent: "La courbe se construit pendant l'utilisation, une mesure par minute."}));
    return;
  }
  const [W, H, L, R, T, B] = [box.clientWidth, 240, 4, 40, 10, 24];
  const x = (t) => L + (t - start) / (end - start) * (W - L - R);
  const y = (p) => T + (100 - p) / 100 * (H - T - B);
  const image = svg("svg", {viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `Charge sur ${RANGES.find(([h]) => h === range)[1]}, de ${Math.round(points[0][1])} à ${Math.round(points.at(-1)[1])} %`});
  // Un trou dans les mesures : l'appareil était éteint, on ne relie pas.
  const parts = [[points[0]]];
  points.slice(1).forEach((p, i) => (p[0] - points[i][0] > 900 ? parts.push([p]) : parts.at(-1).push(p)));
  for (const part of parts) {
    for (let i = 0; i < part.length;) {
      let j = i;
      while (j + 1 < part.length && part[j + 1][2] === part[i][2]) {
        j++;
      }
      if (part[i][2]) {
        image.append(svg("rect", {class: "band", x: x(part[i][0]), y: T, width: Math.max(2, x(part[j][0]) - x(part[i][0])), height: H - T - B}));
      }
      i = j + 1;
    }
  }
  for (const level of [0, 50, 100]) {
    image.append(svg("line", {class: "grid", x1: L, x2: W - R, y1: y(level), y2: y(level)}), svg("text", {x: W - R + 6, y: y(level) + 4}, `${level} %`));
  }
  const step = {6: 1, 24: W < 520 ? 6 : 4, 168: 24}[range] * 3600;
  const zero = new Date(start * 1000);
  zero.setHours(0, 0, 0, 0);
  for (let t = zero / 1000; t < end; t += step) {
    if (t > start && x(t) > 18 && x(t) < W - R - 14) {
      image.append(svg("text", {x: x(t), y: H - 6, "text-anchor": "middle"}, range === 168 ? date(t, {weekday: "short", day: "numeric"}) : `${date(t, {hour: "2-digit"})}`));
    }
  }
  for (const part of parts) {
    image.append(svg("path", {class: "line", d: part.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("") + (part.length < 2 ? "h.1" : "")}));
  }
  const cross = svg("line", {class: "cross", y1: T, y2: H - B, visibility: "hidden"});
  const dot = svg("circle", {class: "dot", r: 5, visibility: "hidden"});
  const tip = el("div", {className: "tip", hidden: true});
  image.append(cross, dot);
  const show = (ev) => {
    const left = ev.clientX - image.getBoundingClientRect().left;
    const near = points.reduce((a, b) => (Math.abs(x(b[0]) - left) < Math.abs(x(a[0]) - left) ? b : a));
    const px = x(near[0]);
    for (const [name, value] of [["x1", px], ["x2", px], ["visibility", "visible"]]) {
      cross.setAttribute(name, value);
    }
    dot.setAttribute("cx", px);
    dot.setAttribute("cy", y(near[1]));
    dot.setAttribute("visibility", "visible");
    tip.hidden = false;
    tip.replaceChildren(el("strong", {textContent: `${comma(near[1])} %`}), `${date(near[0], {weekday: "short", hour: "2-digit", minute: "2-digit"})}${near[2] ? " · en charge" : ""}`);
    tip.style.left = `${Math.max(0, Math.min(W - tip.offsetWidth, px + (px > W / 2 ? -tip.offsetWidth - 12 : 12)))}px`;
  };
  image.addEventListener("pointermove", show);
  image.addEventListener("pointerdown", show);
  image.addEventListener("pointerleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); });
  box.replaceChildren(image, tip, points.some((p) => p[2]) ? el("figcaption", {className: "key"}, el("i"), "En charge") : "");
}

function drawRanges() {
  $("ranges").replaceChildren(...RANGES.map(([hours, name]) => el("button", {type: "button", textContent: name, ariaPressed: String(hours === range), onclick: () => { range = hours; drawRanges(); drawChart(); }})));
}

// ----- Tableaux -----

function table(title, note, heads, rows) {
  return [el("div", {className: "head"}, el("h2", {textContent: title})), note ? el("p", {className: "muted", textContent: note, style: "margin:-4px 0 12px"}) : "",
    el("div", {className: "scroll"}, el("table", {}, el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", {scope: "col", textContent: h})))),
      el("tbody", {}, ...rows.map((r) => el("tr", {}, ...r.map((c) => el("td", {textContent: c})))))))];
}

function drawTables() {
  $("usages").replaceChildren(...(state.usages.length ? table("Selon l'usage", "Moyenne des 7 derniers jours, sur batterie", ["Usage", "Puissance", "Par heure", "Tiendrait"],
    state.usages.map((u) => [u.name, `${comma(u.watts)} W`, `${comma(u.rate)} %`, span(u.full)])) : []));
  $("runs").replaceChildren(...(state.runs.length ? table("Dernières utilisations", "", ["Début", "Durée", "Charge", "Avec KVM", "Par heure"],
    state.runs.map((r) => [date(r.start, {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"}), span((r.last - r.start) / 60), `${Math.round(r.from)} → ${Math.round(r.to)} %`,
      r.video ? span(r.video) : "–", `${comma((r.from - r.to) / (r.last - r.start) * 3600)} %`])) : []));
}

// ----- Économie -----

function drawModes() {
  const auto = state.eco_at ? `Automatique, à ${state.eco_at} %` : "Automatique (désactivé)";
  const input = el("select", {ariaLabel: "Mode économie"}, el("option", {value: "auto", textContent: auto}), el("option", {value: "on", textContent: "Toujours actif"}), el("option", {value: "off", textContent: "Arrêté"}));
  input.value = state.wanted === null ? "auto" : state.wanted ? "on" : "off";
  input.onchange = async () => {
    input.disabled = true;
    try {
      state = await post("/batterie/eco", {mode: input.value});
    } catch (error) {
      toast(error.message, true);
    }
    draw(true);
  };
  $("modes").replaceChildren(el("div", {className: "head"}, el("h2", {textContent: "Mode économie"})), el("div", {className: "panel"}, el("div", {className: "row"},
    el("div", {className: "grow"}, el("strong", {textContent: state.eco ? "Actif en ce moment" : "Inactif en ce moment"}), el("small", {textContent: "Processeur ralenti, vidéo à 15 images par seconde, Wi-Fi en économie, écran du boîtier éteint après 30 s"})), input)));
}

function draw(force) {
  const signature = JSON.stringify(state);
  if (!force && signature === drawn) {
    return;
  }
  drawn = signature;
  $("wait").hidden = true;
  $("page").hidden = false;
  drawNow();
  drawChart();
  drawTables();
  if (document.activeElement?.ariaLabel !== "Mode économie" || force) {
    drawModes();
  }
}

async function loop() {
  if (!document.hidden) {
    try {
      state = await get("/batterie");
      draw();
    } catch (error) {
      if (!state) {
        $("wait").textContent = error.message;
      }
    }
  }
  setTimeout(loop, 15000);
}

$("settings").onclick = () => shell().open("reglages");
$("clear").onclick = async () => {
  if (await ask("Effacer l'historique ?", "La courbe, les utilisations et l'autonomie mesurée repartent de zéro. À faire si tu changes de batterie.", "Effacer", true)) {
    post("/batterie/clear").then((next) => { state = next; draw(true); toast("Historique effacé"); }, (error) => toast(error.message, true));
  }
};
let width = 0;
new ResizeObserver(() => {
  if (state && $("chart").clientWidth !== width) {
    width = $("chart").clientWidth;
    drawChart();
  }
}).observe($("chart"));
document.addEventListener("visibilitychange", () => !document.hidden && get("/batterie").then((s) => { state = s; draw(); }, () => {}));
drawRanges();
loop();
