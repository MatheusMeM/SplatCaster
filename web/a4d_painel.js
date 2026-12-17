// Any4D no visualizador (opção A): a coluna e a barra de reprodução do painel comandam o player que roda no iframe.
// O lado de dentro é a4d_ponte.js (anexado pelo servidor). O painel só desenha o estado que a ponte manda e devolve
// comandos; sem resposta da ponte (versão antiga, erro), a coluna não aparece e o player fica com a barra dele.
const $ = id => document.getElementById(id);
const ic = (d, f = "") => `<svg class="i ${f}" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
const I = {
  ant: '<path d="M6 5v14"/><path d="M18 5.5v13L8.5 12z" fill="currentColor" stroke="none"/>',
  prox: '<path d="M18 5v14"/><path d="M6 5.5v13l9.5-6.5z" fill="currentColor" stroke="none"/>',
  pausa: '<rect x="6.5" y="5" width="4" height="14" rx="1"/><rect x="13.5" y="5" width="4" height="14" rx="1"/>',
  toca: '<path d="M7 4.5v15l12.5-7.5z"/>',
  cam: '<path d="M3 8h3l2-3h8l2 3h3v11H3z"/><circle cx="12" cy="13" r="3.5"/>',
  fit: '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
  prev: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  vistas: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/>',
  proj: '<path d="M4 7h16v10H4z"/><path d="M9 7v10M15 7v10"/>',
};
// modos de repetição: o botão alterna nesta ordem; L faz o mesmo
const LOOP = [
  [T("a4.loop"), '<path d="M17 3l3 3-3 3"/><path d="M4 12V10a4 4 0 0 1 4-4h12"/><path d="M7 21l-3-3 3-3"/><path d="M20 12v2a4 4 0 0 1-4 4H4"/>'],
  [T("a4.pingpong"), '<path d="M4 9h15l-3-3"/><path d="M20 15H5l3 3"/>'],
  [T("a4.once"), '<path d="M4 12h11"/><path d="M11 8l4 4-4 4"/><path d="M19 6v12"/>'],
];
const VISTAS = ["front", "back", "left", "right", "top", "bottom", "iso"].map(v => [v, H("vw.v_" + v)]);
const sw = bg => `<span class="sw" style="background:${bg}"></span>`;
const camada = (id, marca, nome, txt) => `<label class="cam"><input type="checkbox" data-id="${id}">${marca}<span><b>${nome}</b><small>${txt}</small></span></label>`;
const faixa = (id, nome, min, max, step, fmt) => `<label class="par"><span>${nome}</span><input type="range" data-id="${id}" min="${min}" max="${max}" step="${step}" data-fmt="${fmt}"><output></output></label>`;
const FMT = { q: v => `${v} ${T("a4.fr")}`, d: v => F(+v, 1), x: v => F(+v, 1) + "×" };
const n5 = n => String(n).padStart(5, "0");

const COLUNA = `
<section class="sec">
  <header><span class="lbl">${H("a4.videophoto")}</span><label><span class="lbl" style="font-size:9px">${H("a4.show")}</span><input type="checkbox" data-id="vpainel"></label></header>
  <div class="fotos" id="aFotos">
    <figure title="${H("a4.refhint")}"><canvas id="aRef" width="9" height="16"></canvas><figcaption>${H("a4.start")}<br>${H("a4.frame")} <span id="aQref">—</span></figcaption></figure>
    <figure class="ag"><canvas id="aAtual" width="9" height="16"></canvas><figcaption>${H("a4.now")}<br>${H("a4.frame")} <span id="aQat">—</span></figcaption></figure>
  </div>
</section>
<section class="sec">
  <header><span class="lbl">${H("vw.layers")}</span><button id="aSoCena" title="${H("a4.onlyhint")}">${H("a4.only")}</button></header>
  <div class="lista">
    ${camada("vmom", sw("linear-gradient(90deg,#e0507a,#f2b05e,#5fb7e8)"), H("a4.l_mom"), H("a4.l_mom2"))}
    ${camada("vfun", sw("var(--dim)"), H("a4.l_bg"), H("a4.l_bg2"))}
    <label class="par dois" title="${H("a4.colorhint")}"><span>${H("a4.color")}</span><select data-id="vcor"><option value="foto">${H("vw.photo")}</option><option value="mn">${H("a4.normals")}</option><option value="mb">${H("a4.relief")}</option></select></label>
    ${camada("vtr", sw("linear-gradient(90deg,#3fd0c9,#8f6ee8)"), H("a4.l_tr"), H("a4.l_tr2"))}
    ${camada("vse", ic('<path d="M4 16L18 8"/><path d="M13 7l5 1-2 5"/>'), H("a4.l_ar"), H("a4.l_ar2"))}
    <div class="sub" id="aSub">${faixa("cauda", H("a4.tail"), 4, 90, 1, "q")}${faixa("tlinha", H("a4.thick"), 0.5, 6, 0.1, "d")}</div>
    ${camada("vref", sw("repeating-linear-gradient(90deg,var(--fg) 0 2px,transparent 2px 5px)"), H("a4.l_ref"), H("a4.l_ref2"))}
    ${camada("vfrustum", sw("var(--pri)"), H("a4.l_cam"), H("a4.l_cam2"))}
  </div>
</section>
<section class="sec">
  <header><span class="lbl">${H("a4.look")}</span></header>
  <div class="lista">
    ${faixa("tponto", H("a4.point"), 0.3, 4, 0.05, "x")}
    <div class="par dois"><span>${H("a4.density")}</span><div class="seg" data-seg="v2x"><button data-v="0">${H("a4.d1")}</button><button data-v="1">${H("a4.d2")}</button></div></div>
    <div class="par dois"><span>${H("a4.back")}</span><div class="seg" data-seg="fundo"><button data-v="preto">${H("a4.black")}</button><button data-v="branco">${H("a4.white")}</button></div></div>
    <p class="nota" data-para="v2x">${H("a4.slow")}</p>
  </div>
</section>
<section class="sec">
  <header><span class="lbl">${H("a4.camera")}</span></header>
  <div class="lista">
    <label><input type="checkbox" data-id="seguir"> ${H("a4.follow")}</label>
    <label><input type="checkbox" data-id="orbita"> ${H("a4.orbit")}</label>
    <label class="par dois"><span>${H("vw.controls")}</span><select data-id="esquema"></select></label>
  </div>
</section>
<section class="sec">
  <header><span class="lbl">${H("a4.export")}</span></header>
  <div class="lista">
    <label class="par dois"><span>${H("a4.format")}</span><select data-id="res"></select></label>
    <div class="btns"><button id="aGravar" title="${H("a4.rechint")}"><i class="rec"></i><span>${H("vw.rec")}</span></button><button id="aPng" title="${H("a4.pnghint")}">${H("a4.png")}</button></div>
  </div>
</section>
<details><summary>${H("vw.help")}</summary><div class="ajuda">${H("a4.help")}</div></details>`;

const BARRA = `<div class="pl">
  <button class="ic" id="aAnt" title="${H("a4.prev")} · ← ," aria-label="${H("a4.prev")}">${ic(I.ant)}</button>
  <button class="play" id="aPlay" title="${H("a4.pause")}" aria-label="${H("a4.pause")}">${ic(I.pausa, "f")}</button>
  <button class="ic" id="aProx" title="${H("a4.next")} · → ." aria-label="${H("a4.next")}">${ic(I.prox)}</button>
  <span class="tc" id="aQd" title="${H("a4.now")}">00001</span>
  <div class="scrub" id="aScrub" style="--p:0%"><div class="trilho"></div><div class="trecho"></div><div class="cab"></div><input type="range" id="aTempo" min="1" max="2" step="1" value="1" aria-label="${H("a4.frame")}"></div>
  <span class="tc dim" id="aTot"></span>
  <button class="ic on" id="aLoop" aria-label="${LOOP[0][0]}">${ic(LOOP[0][1])}</button>
  <select class="vel" id="aVel" aria-label="${H("a4.speed")}" title="${H("a4.speed")}"></select>
</div>`;

const HUD = `
<button class="a4d" id="aRefCam" title="${H("a4.camhint")}">${ic(I.cam)}<span>${H("a4.l_cam")}</span></button>
<button class="a4d" data-cam="fit" title="${H("a4.fithint")} · F">${ic(I.fit)}<span>${H("a4.fit")}</span></button>
<button class="a4d" data-cam="prev_view" title="${H("a4.backview")} · Ctrl+Shift+Z">${ic(I.prev)}<span>${H("a4.backview")}</span></button>
<label class="a4d" title="${H("vw.views")} · 1–7">${ic(I.vistas)}<span>${H("vw.views")}</span><select id="aVistas" aria-label="${H("vw.views")}"><option value="">${H("vw.views")}</option>${VISTAS.map(([v, t]) => `<option value="${v}">${t}</option>`).join("")}</select></label>
<button class="a4d" data-cam="toggle_projection" id="aProj" title="${H("a4.persp")} / ${H("a4.ortho")} · P">${ic(I.proj)}<span>${H("a4.persp")}</span></button>`;

export function monta(iframe) {
  const cmd = m => iframe.contentWindow?.postMessage({ a4d: "cmd", ...m }, "*");
  let S = null, arrastando = false;
  addEventListener("message", e => {
    if (e.source !== iframe.contentWindow) return;
    const m = e.data;
    if (m?.a4d === "pronto") liga(m);
    else if (m?.a4d === "estado" && document.body.classList.contains("ponte")) desenha(m);
    else if (m?.a4d === "foto") foto(m);
    else if (m?.a4d === "tecla") tecla(m.code);
  });

  function liga(m) {
    if (!$("a4d")) {
      $("panel").querySelector("#stats").insertAdjacentHTML("afterend", `<div id="a4d">${COLUNA}</div>`);
      document.body.insertAdjacentHTML("beforeend", `<section id="transport" aria-label="${H("a4.playback")}">${BARRA}</section>`);
      $("vTag").insertAdjacentHTML("afterend", HUD);
      eventos();
    }
    for (const id of ["esquema", "res"]) {  // texto vindo do iframe isolado entra como texto, nunca como HTML
      const ops = m.opcoes?.[id], s = document.querySelector(`#a4d select[data-id="${id}"]`);
      if (s && Array.isArray(ops)) s.replaceChildren(...ops.map(([v, t]) => new Option(String(t), String(v))));
    }
    $("aVistas").querySelectorAll("[data-estudo]").forEach(o => o.remove());  // vistas prontas do estudo, acima das padrão
    if (Array.isArray(m.vistas)) $("aVistas").options[0].after(...m.vistas.map((n, i) => { const o = new Option(String(n), "estudo:" + i); o.dataset.estudo = 1; return o; }));
    document.body.classList.add("ponte");
  }

  function eventos() {
    const col = $("a4d");
    col.addEventListener("input", e => {
      const el = e.target, id = el.dataset.id;
      if (!id) return;
      if (el.type === "range") el.nextElementSibling.value = FMT[el.dataset.fmt](el.value);
      cmd({ op: "set", id, v: el.type === "checkbox" ? el.checked : el.value });
    });
    col.addEventListener("click", e => {
      const b = e.target.closest(".seg button");
      if (b) { const id = b.parentElement.dataset.seg; cmd({ op: "set", id, v: id === "v2x" ? b.dataset.v === "1" : b.dataset.v }); }
    });
    $("aSoCena").onclick = () => cmd({ op: "click", id: "socena" });
    $("aGravar").onclick = () => cmd({ op: "click", id: "gravar" });
    $("aPng").onclick = () => cmd({ op: "click", id: "png" });
    $("aRefCam").onclick = () => cmd({ op: "click", id: "ref" });
    document.querySelectorAll(".hud [data-cam]").forEach(b => b.onclick = () => cmd({ op: "cam", nome: b.dataset.cam }));
    $("aVistas").onchange = e => { const v = e.target.value; if (v.startsWith("estudo:")) cmd({ op: "vista", i: +v.slice(7) }); else if (v) cmd({ op: "cam", nome: "view", arg: v }); e.target.value = ""; };
    $("aPlay").onclick = () => cmd({ op: "play" });
    $("aAnt").onclick = () => cmd({ op: "passo", d: -1 });
    $("aProx").onclick = () => cmd({ op: "passo", d: 1 });
    $("aLoop").onclick = () => S && cmd({ op: "modo", v: (S.modo + 1) % 3 });
    $("aVel").onchange = e => cmd({ op: "set", id: "vel", v: e.target.value });
    const t = $("aTempo");
    t.oninput = () => { arrastando = true; posicao(+t.value - 1); cmd({ op: "ir", t: +t.value }); };
    t.onchange = () => { arrastando = false; };
    addEventListener("keydown", e => {
      const a = e.target;  // campo com foco fica com a tecla; Espaço num botão ou caixa aciona o próprio botão
      if (e.ctrlKey || e.altKey || e.metaKey || a.closest?.("select,textarea,input:not([type=checkbox])") || e.code === "Space" && a.closest?.("button,summary,input")) return;
      const code = { " ": "Space", l: "KeyL", L: "KeyL", ",": "Comma", ".": "Period", ArrowLeft: "ArrowLeft", ArrowRight: "ArrowRight" }[e.key];
      if (code) { e.preventDefault(); tecla(code); }
    });
  }

  function tecla(code) {
    if (!document.body.classList.contains("ponte")) return;
    if (code === "Space") $("aPlay").click();
    else if (code === "KeyL") $("aLoop").click();
    else if (code === "Comma" || code === "ArrowLeft") $("aAnt").click();
    else if (code === "Period" || code === "ArrowRight") $("aProx").click();
  }

  function posicao(q) {
    const p = S && S.M > 1 ? (q / (S.M - 1)) * 100 : 0;
    $("aScrub").style.setProperty("--p", p.toFixed(3) + "%");
  }

  function desenha(s) {
    const novo = !S || S.M !== s.M || S.fps !== s.fps;
    S = s;
    if (novo) {
      $("aTempo").max = s.M; $("aTot").textContent = n5(s.M); $("aTot").title = `${F(s.M / s.fps, 2)} s`;
      $("aScrub").style.setProperty("--n", (s.M / s.fps).toFixed(3));
      $("aVel").innerHTML = [...new Set([10, 15, 24, s.fps, 30, 60].map(Number))].sort((a, b) => a - b).map(v => `<option value="${v}">${v} fps${v === s.fps ? " · original" : ""}</option>`).join("");
    }
    const q = Math.max(0, s.q);
    $("aQd").textContent = n5(q + 1);
    $("aQd").title = T("a4.frameinfo", { a: q + 1, b: s.M, s: F(q / s.fps, 2), q: s.quadro ?? "—" });
    if (!arrastando) { $("aTempo").value = q + 1; posicao(q); }
    $("aPlay").innerHTML = ic(s.toc ? I.pausa : I.toca, "f");
    $("aPlay").title = T(s.toc ? "a4.pause" : "a4.play");
    $("aPlay").setAttribute("aria-label", T(s.toc ? "a4.pause" : "a4.play"));
    const L = LOOP[s.modo] || LOOP[0];
    $("aLoop").innerHTML = ic(L[1]); $("aLoop").title = L[0] + " · L"; $("aLoop").setAttribute("aria-label", L[0]);
    $("aLoop").classList.toggle("on", s.modo < 2);
    if ($("aVel").value !== String(s.ctl.vel)) {
      if (![...$("aVel").options].some(o => o.value === String(s.ctl.vel))) $("aVel").add(new Option(`${s.ctl.vel} fps`, s.ctl.vel));
      $("aVel").value = String(s.ctl.vel);
    }
    // controles da coluna: valor do player; o que esta versão do player não tem some
    document.querySelectorAll("#a4d [data-id]").forEach(el => {
      const v = s.ctl[el.dataset.id], linha = el.closest(".cam,.par,.lista>label,header>label") || el;
      linha.hidden = v === undefined;
      if (v === undefined || el === document.activeElement && el.type === "range") return;
      if (el.type === "checkbox") el.checked = v; else if (el.value !== String(v)) el.value = v;
      if (el.type === "range") el.nextElementSibling.value = FMT[el.dataset.fmt](el.value);
    });
    document.querySelectorAll("#a4d [data-seg]").forEach(g => {
      const v = s.ctl[g.dataset.seg];
      g.closest(".par").hidden = v === undefined;
      g.querySelectorAll("button").forEach(b => b.classList.toggle("on", String(b.dataset.v) === (typeof v === "boolean" ? (v ? "1" : "0") : String(v))));
    });
    document.querySelectorAll("#a4d [data-para]").forEach(p => p.hidden = s.ctl[p.dataset.para] === undefined);
    $("aSub").classList.toggle("off", !(s.ctl.vtr || s.ctl.vse));
    $("aFotos").classList.toggle("off", !s.ctl.vpainel);
    $("aGravar").classList.toggle("on", s.grav);
    $("aGravar").querySelector("span").textContent = T(s.grav ? "a4.stoprec" : "vw.rec");
    $("aProj").querySelector("span").textContent = T(s.proj === "ortho" ? "a4.ortho" : "a4.persp");
  }

  function foto(m) {
    const cv = $(m.id === "img_ref" ? "aRef" : "aAtual");
    if (!cv) return m.b.close?.();
    if (cv.width !== m.b.width || cv.height !== m.b.height) { cv.width = m.b.width; cv.height = m.b.height; }
    cv.getContext("2d").drawImage(m.b, 0, 0); m.b.close?.();
    $(m.id === "img_ref" ? "aQref" : "aQat").textContent = m.leg;
  }
}
