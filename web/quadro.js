// fotos.html and viewer.html run in a frame of index.html, which holds the only menu, top bar and status bar.
// Opened on their own address, they go to their route. The texts come from the same locales, through parent.SC.
const QROTA = new URLSearchParams(location.search).has("embed") ? "project" : document.documentElement.dataset.rota;
if (parent === self) { location.replace(`./#${QROTA}${location.search}`); self.SC = {t: k => k, tx: k => k, fmt: String, lang: "en"}; }
const {t: H, tx: T, fmt: F} = parent.SC;  // H = HTML (values escaped), T = plain text, F = number
document.documentElement.lang = parent.SC.lang;
for (const e of document.querySelectorAll("[data-t]")) e.innerHTML = H(e.dataset.t);
for (const e of document.querySelectorAll("[data-tt]")) e.title = T(e.dataset.tt);
for (const e of document.querySelectorAll("[data-ta]")) e.setAttribute("aria-label", T(e.dataset.ta));
// the shell shortcuts also work with the focus in here
addEventListener("keydown", e => {
  const busca = e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey);
  if (!busca && !(e.altKey && !e.ctrlKey && /^[1-6]$/.test(e.key))) return;
  e.preventDefault(); if (busca) parent.focus();
  parent.document.dispatchEvent(new KeyboardEvent("keydown", {key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, altKey: e.altKey, bubbles: true}));
});
