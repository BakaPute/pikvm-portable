// Socle commun des pages de modules : appels au Pi, messages, questions.
export const $ = (id) => document.getElementById(id);

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node) {
      node[key] = value;
    } else {
      node.setAttribute(key, value);
    }
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

async function call(url, options) {
  let answer;
  try {
    answer = await fetch(url, {cache: "no-store", ...options});
  } catch {
    throw Object.assign(new Error("Le Pi ne répond pas"), {offline: true});
  }
  if (answer.status === 401 || answer.status === 403) {
    (window.top || window).location.href = "/login/";
    throw new Error("Session expirée");
  }
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) {
    throw new Error(data.error || data.result?.error_msg || (answer.status === 502 ? "Le service Portable du Pi ne répond pas" : `Erreur ${answer.status}`));
  }
  return data.result;
}

export const get = (path) => call(`/portable/api${path}`, {signal: AbortSignal.timeout(20000)});
export const post = (path, data = {}) => call(`/portable/api${path}`, {
  method: "POST", body: JSON.stringify(data), headers: {"Content-Type": "application/json", "X-Portable": "1"},
});
export const kvmd = (path, method = "GET") => call(`/api${path}`, {method});

let timer;
export function toast(text, bad = false) {
  $("toast")?.remove();
  document.body.append(el("div", {id: "toast", className: bad ? "bad" : "", role: "status", textContent: text}));
  clearTimeout(timer);
  timer = setTimeout(() => $("toast")?.remove(), bad ? 7000 : 3000);
}

export function ask(title, text, okay, danger = false) {
  return new Promise((resolve) => {
    const box = el("dialog", {},
      el("h2", {textContent: title}), el("p", {className: "muted", textContent: text}),
      el("div", {className: "tools"},
        el("button", {textContent: "Annuler", onclick: () => box.close("")}),
        el("button", {className: danger ? "bad" : "main", textContent: okay, onclick: () => box.close("ok")})));
    box.onclose = () => {
      box.remove();
      resolve(box.returnValue === "ok");
    };
    document.body.append(box);
    box.showModal();
  });
}

export function askText(title, label, value, okay) {
  return new Promise((resolve) => {
    const input = el("input", {value, required: true, maxLength: 4000, autocomplete: "off", autocapitalize: "off", spellcheck: false});
    const box = el("dialog", {}, el("form", {method: "dialog", className: "plain"},
      el("h2", {textContent: title}), el("label", {}, label, input),
      el("div", {className: "tools"},
        el("button", {type: "button", textContent: "Annuler", onclick: () => box.close("")}),
        el("button", {className: "main", value: "ok", textContent: okay}))));
    box.onclose = () => {
      box.remove();
      resolve(box.returnValue === "ok" ? input.value.trim() : null);
    };
    document.body.append(box);
    box.showModal();
    const dot = value.lastIndexOf(".");
    input.setSelectionRange(0, dot > 0 ? dot : value.length);
  });
}

// Coquille de l'interface : ouvrir ou recharger un autre module.
export const shell = () => (window.parent !== window ? window.parent.portable : null) || {isOpen: () => false, reload() {}, settings() {}, open() {}};

// ----- Clé USB virtuelle : gestes communs à sa page et au KVM -----

export const cle = {
  // Renvoie le nouvel état, ou rien si l'utilisateur renonce.
  async plug(on) {
    if (on) {
      return post("/cle/attach", {on: true});
    }
    try {
      return await post("/cle/attach", {on: false});
    } catch (error) {
      if (error.offline || !(await ask("Débrancher quand même ?", `${error.message}\n\nForcer revient à arracher une clé : un fichier en cours de copie peut être abîmé.`, "Forcer", true))) {
        throw error;
      }
      return post("/cle/attach", {on: false, force: true});
    }
  },
  download(path) {
    el("a", {href: `/portable/api/cle/file?path=${encodeURIComponent(path)}`, download: ""}).click();
  },
};
