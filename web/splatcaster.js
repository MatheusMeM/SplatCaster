// SplatCaster app shell: Projects, Queue, Methods, Knowledge, Settings.
// Data comes from the local server (dashboard.py). This is the only page with a menu: every screen is a #route here.
// fotos.html and viewer.html have no menu of their own and run in a frame inside #photos and #viewer.
(async () => {
  const P = Painel, {esc} = P, $ = id => document.getElementById(id);

  // ---- i18n: English is built in; a pack only overrides the keys it has (missing keys fall back to English)
  const LANGS = {"en": "English", "pt-BR": "Português (Brasil)"};
  let lang = localStorage.getItem("sc_lang") || "en";
  if (!LANGS[lang]) lang = "en";
  const load = l => fetch(`locales/${l}.json`).then(r => r.ok ? r.json() : {}).catch(() => ({}));
  const EN = await load("en"), CUR = lang === "en" ? EN : await load(lang);
  document.documentElement.lang = lang;
  const plural = new Intl.PluralRules(lang);
  const fmt = (x, d = 0) => new Intl.NumberFormat(lang, {minimumFractionDigits: d, maximumFractionDigits: d}).format(x);
  function tx(k, v = {}, f = String) {  // plain text: confirm, textContent
    let s = CUR[k] ?? EN[k] ?? k;
    if (typeof s === "object") s = s[plural.select(v.n ?? 0)] ?? s.other;
    return s.replace(/\{(\w+)\}/g, (_, x) => x === "n" ? fmt(v.n) : f(v[x] ?? ""));
  }
  const t = (k, v) => tx(k, v, esc);  // HTML: values are escaped
  window.SC = {t, tx, fmt, lang, envia: (a, b) => envia(a, b)};  // comum.js, fotos.html and viewer.html translate through this
  const hm = ts => ts ? new Intl.DateTimeFormat(lang, {hour: "2-digit", minute: "2-digit"}).format(ts * 1000) : "—";
  const rtf = new Intl.RelativeTimeFormat(lang, {numeric: "auto"});
  function rel(ts) {
    if (typeof ts !== "number") return "";
    const s = ts - Date.now() / 1000;
    for (const [u, d] of [["year", 31536000], ["month", 2592000], ["week", 604800], ["day", 86400], ["hour", 3600], ["minute", 60]])
      if (Math.abs(s) >= d) return rtf.format(Math.round(s / d), u);
    return rtf.format(0, "minute");
  }
  const dur = s => s == null ? "—" : s < 90 ? `${Math.max(1, Math.round(s))} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${fmt(s / 3600, 1)} h`;

  // ---- icons (stroke, 24 px grid)
  const I = {
    proj: '<path d="M3 7h7l2 2h9v10H3z"/>', fila: '<path d="M4 6h16M4 12h16M4 18h10"/>',
    met: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M17.5 14v7M14 17.5h7"/>',
    saber: '<path d="M4 5h6a2 2 0 012 2v12a2 2 0 00-2-2H4zM20 5h-6a2 2 0 00-2 2v12a2 2 0 012-2h6z"/>',
    ag: '<rect x="4" y="7" width="16" height="12" rx="3"/><path d="M12 3v4M9 12h.01M15 12h.01M9 16h6"/>',
    cfg: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/>',
    busca: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>', mais: '<path d="M12 5v14M5 12h14"/>', pasta: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    up: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
    cards: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    rows: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>', sobe: '<path d="M6 15l6-6 6 6"/>', desce: '<path d="M6 9l6 6 6-6"/>', lapis: '<path d="M4 20h4L19 9l-4-4L4 16z"/>', ok: '<path d="M5 12l5 5 9-10"/>',
  };
  const ic = k => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${I[k]}</svg>`;
  const ROTAS = [["projects", "proj"], ["queue", "fila"], ["methods", "met"], ["knowledge", "saber"], ["agents", "ag"]];
  const COR = ["#A8E05E", "#B7AED9", "#E8B25A", "#7FB7E8", "#E8837A", "#8a8680"];

  // ---- data
  let S = null, TG = {tags: {}, of: {}}, C = null, A = null, PL = null, PR = null, LI = null, PA = null, NV = null, AK = null, AG = null, MD = null, CH = [], CHo = false;  // MD: user's model settings; CH: chat with it
  const key = s => s.group + "/" + s.name;
  const jobs = s => s.jobs || [];
  const busy = s => [s.prep, s.sfm, s.train].includes("rodando") || jobs(s).some(j => j.status === "rodando");
  const livre = s => !busy(s) && !jobs(s).length && !s.deleted && !s.externo;
  const cenas = () => (S?.scenes || []).filter(s => !s.deleted);
  const acha = k => (S?.scenes || []).find(s => key(s) === k) || (S?.scenes || []).find(s => s.cena && s.cena.g + "/" + s.cena.n === k);  // a study's jobs run on its linked scene
  function estado(s) {
    if (busy(s)) return "running";
    if (jobs(s).length) return "queued";
    if (s.sfm === "fail" || s.train === "fail") return "failed";
    if (s.train === "ok" || (s.versoes || []).length) return "ready";
    if (s.midias) return "media";
    if (s.sfm === "ok") return "posed";
    return "photos";
  }
  const EST_CL = {running: "run", queued: "run", failed: "fail"};
  const DOT = {running: "dot r", queued: "dot w", failed: "dot s", ready: "dot", media: "dot", posed: "dot o", photos: "dot o"};
  const estTxt = s => {
    const e = estado(s), j = jobs(s)[0];
    return `<span class="${DOT[e]}"></span>${e === "running" || e === "queued" ? t("state." + e, {step: t("step." + (j?.etapa || (s.train === "rodando" ? "lichtfeld" : "colmap")))}) : t("state." + e)}`;
  };
  const href = s => `#project?g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}`;
  const quando = s => typeof s.mexido === "number" ? s.mexido : typeof s.criado === "number" ? s.criado : 0;
  function splat(s) {  // default splat (or first), for the PSNR cell link
    const vs = s.versoes || [], v = vs.find(x => x.id === s.padrao) || vs[0];
    if (!v) return "";
    return `#viewer?g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}&m=splat&v=${encodeURIComponent(v.id)}${v.ply ? "&ply=" + encodeURIComponent(v.ply) : ""}`;
  }
  const psnr = s => {
    const v = s.psnr != null ? `${fmt(s.psnr, 1)}<small> dB</small>` : (s.versoes || []).some(x => x.html) ? "4D" : "—", u = splat(s);
    return u ? `<a href="${u}" title="${esc(t("open_splat"))}">${v}</a>` : v;
  };
  const tagsDe = s => TG.of[key(s)] || [];
  const tg = n => `<span class="tag"><i style="background:${esc(TG.tags[n] || COR[5])}"></i>${esc(n)}</span>`;

  // ---- view state
  const V = {
    f: localStorage.getItem("sc_f") || "all", tag: localStorage.getItem("sc_tag") || "",
    view: localStorage.getItem("sc_view") || "rows", ord: localStorage.getItem("sc_ord") || "recent", grp: localStorage.getItem("sc_grp") || "", q: "",
  };
  const guarda = () => { for (const k of ["f", "tag", "view", "ord", "grp"]) localStorage.setItem("sc_" + k, V[k]); };
  const sel = new Set();
  let ancora = null;  // last project clicked: Shift+click selects from here
  const rota = () => { const r = location.hash.slice(1).split("?")[0]; return TELA[r] ? r : "projects"; };
  const MAE = {project: "projects", photos: "projects", viewer: "projects", plan: "knowledge", docs: "knowledge"};  // inner screens light their section in the menu

  // ---- frame
  function moldura() {
    const r0 = rota(), r = MAE[r0] || r0, on = k => k === r ? ' class="on" aria-current="page"' : "";
    $("rail").innerHTML = `<a class="logo" href="#projects" title="SplatCaster"><img src="icone.svg" alt="SplatCaster"></a>`
      + ROTAS.map(([k, i]) => `<a href="#${k}"${on(k)}>${ic(i)}${t("nav." + k)}</a>`).join("")
      + `<span class="sp"></span><a href="#settings"${on("settings")}>${ic("cfg")}${t("nav.settings")}</a>`;
    $("tabbar").innerHTML = `<a href="#projects"${on("projects")}>${ic("proj")}${t("nav.projects")}</a>`
      + `<a href="#queue"${on("queue")}>${ic("fila")}${t("nav.queue")}</a>`
      + `<button class="mais" data-novo aria-label="${esc(t("new_project"))}">${ic("mais")}</button>`
      + `<a href="#methods"${on("methods")}>${ic("met")}${t("nav.methods")}</a>`
      + `<a href="#knowledge"${on("knowledge")}>${ic("saber")}${t("nav.knowledge")}</a>`;
    $("mt").textContent = t("nav." + r);
    $("mtr").innerHTML = [["agents", "ag"], ["settings", "cfg"]].map(([k, i]) => `<a href="#${k}"${on(k)} aria-label="${esc(t("nav." + k))}">${ic(i)}</a>`).join("");
    $("q").placeholder = t("search");
    $("app").classList.toggle("sem", r0 !== "projects");
    $("app").classList.toggle("qd", r0 in QUADRO);
    $("app").classList.toggle("qp", r0 === "project" || r === "knowledge");
    document.title = `${MAE[r0] === "projects" ? (pjCena()?.titulo || pq().get("n") || t("nav.projects")) : t("nav." + r0)} · SplatCaster`;
  }

  // bar of the inner screens: where you are on the left, the sibling screens on the right. parts: [href | null, html]
  const barra = (partes, abas = "") => `<div class="qh"><h1 class="crumb">${partes.map(([h, x], i) => (i ? "<i>/</i>" : "") + (h ? `<a href="${esc(h)}">${x}</a>` : `<span>${x}</span>`)).join("")}</h1>${abas}</div>`;
  const abasK = on => `<nav class="seg pjn" aria-label="${esc(t("nav.knowledge"))}">${[["knowledge", "k.overview"], ["plan", "k.plan"], ["docs", "k.docs"]].map(([k, x]) => `<a href="#${k}"${k === on ? ' class="on" aria-current="page"' : ""}>${t(x)}</a>`).join("")}</nav>`;

  function status() {
    const g = A?.gpu, pr = A?.procs || [], dup = pr.length - new Set(pr.map(x => x.cmd)).size;  // the same command twice = one training started two times
    $("sb").innerHTML = `<span><span class="dot ${A ? "" : "s"}"></span> ${A ? t("sb.server") : t("sb.offline")}</span>`
      + (g ? `<span>${esc(g.nome.replace(/NVIDIA GeForce |Laptop GPU/g, "").trim())} <b>${g.uso} %</b></span>`
        + `<span>VRAM <b>${fmt(g.mem_mb / 1024, 1)}/${fmt(g.mem_total_mb / 1024)} GB</b></span><span${g.temp >= 85 ? ` class="al" title="${esc(t("sb.hot"))}"` : ""}><b>${g.temp} °C</b></span>` : "")
      + (A ? `<a href="#queue" title="${esc(t("sb.openqueue"))}">${t("sb.queue", {run: A.fila_rodando, wait: A.fila_espera})}${A.pausada ? " · " + t("q.paused") : ""}</a>` : "")
      + (pr.length || A?.trava ? `<span${dup ? ' class="al"' : ""} title="${esc(pr.map(x => `${x.nome} (PID ${x.pid}) ${x.cmd}`).join("\n"))}">${dup ? t("sb.dup", {x: dup + 1}) : pr.length ? esc([...new Set(pr.map(x => x.nome.replace(/\.exe$/i, "")))].join(" · ")) : t("sb.lock")}</span>` : "")
      + `<span style="margin-left:auto">${esc(lang.toUpperCase())}</span>`;
  }

  // ---- Projects
  const parcial = s => s.sfm === "fail";  // COLMAP ran and registered too few photos
  const gb = mb => mb >= 1024 ? `${fmt(mb / 1024, 1)} GB` : `${fmt(mb || 0)} MB`;
  const VERED = {apto: "vd.good", fraco: "vd.fair", reprovado: "vd.hard"};
  const detalhe = s => [V.ord === "disk" ? gb(s.mb) : "", V.ord === "added" && s.criado ? t("added", {t: rel(s.criado)}) : "", VERED[s.verdict] ? t(VERED[s.verdict]) : ""].filter(Boolean).map(x => " · " + x).join("");
  function filtrados() {
    let L = cenas();
    const st = {running: s => ["running", "queued"].includes(estado(s)), failed: s => estado(s) === "failed", ready: s => estado(s) === "ready"}[V.f];
    if (st) L = L.filter(st);
    if (V.f === "partial") L = L.filter(parcial);
    if (V.grp) L = L.filter(s => s.group === V.grp);
    if (V.tag) L = L.filter(s => tagsDe(s).includes(V.tag));
    if (V.q) L = L.filter(s => `${s.titulo || ""} ${s.name} ${tagsDe(s).join(" ")}`.toLowerCase().includes(V.q));
    const by = {recent: s => -quando(s), name: s => (s.titulo || s.name).toLowerCase(), psnr: s => -(s.psnr ?? -1), added: s => -(s.criado || 0), reg: s => -(s.frames ? (s.registered ?? -1) / s.frames : -1), disk: s => -(s.mb || 0)}[V.ord];
    return [...L].sort((a, b) => { const x = by(a), y = by(b); return x < y ? -1 : x > y ? 1 : 0; });
  }
  function linha(s) {
    const k = esc(key(s)), on = sel.has(key(s)) ? "on" : "", T = tagsDe(s).map(tg).join("");
    const sub = s.midias && !(s.versoes || []).length ? t("files", {n: s.midias.reduce((a, g) => a + g.itens.length, 0)})
      : s.frames != null ? (s.registered != null ? t("photos_reg", {reg: fmt(s.registered), n: s.frames}) : t("photos", {n: s.frames})) : "";
    return `<div class="ln ${on}" data-href="${href(s)}" data-k="${k}"><span class="cx ${on}" data-cx role="checkbox" aria-checked="${!!on}" aria-label="${esc(t("select"))}"></span>
      <div class="th" style="${s.thumb ? `background-image:url('${esc(s.thumb)}')` : ""}"></div>
      <div class="nm"><a href="${href(s)}"><b title="${esc(s.titulo || s.name)}">${esc(s.titulo || s.name)}</b></a><small>${sub}${detalhe(s)}</small><div class="tags m">${T}</div></div>
      <div class="tags d">${T}</div><div class="es ${EST_CL[estado(s)] || ""}">${estTxt(s)}</div><div class="ps">${psnr(s)}</div><div class="al">${rel(quando(s))}</div></div>`;
  }
  function card(s) {
    const k = esc(key(s)), on = sel.has(key(s)) ? "on" : "";
    const reg = s.frames != null && (V.ord === "reg" || parcial(s)) && s.registered != null ? t("photos_reg", {reg: fmt(s.registered), n: s.frames}) : s.frames != null ? t("photos", {n: s.frames}) : "";
    return `<div class="cd ${on}" data-href="${href(s)}" data-k="${k}"><div class="im" style="${s.thumb ? `background-image:url('${esc(s.thumb)}')` : ""}">
      <span class="es ${EST_CL[estado(s)] || ""}">${estTxt(s)}</span><span class="cx ${on}" data-cx role="checkbox" aria-checked="${!!on}" aria-label="${esc(t("select"))}"></span></div>
      <div class="bd"><div class="l1"><a href="${href(s)}" style="min-width:0;display:flex"><b title="${esc(s.titulo || s.name)}">${esc(s.titulo || s.name)}</b></a><span class="ps">${psnr(s)}</span></div>${reg ? `<small class="dt2">${reg}${detalhe(s)}</small>` : ""}<div class="tags">${tagsDe(s).map(tg).join("")}</div></div></div>`;
  }
  function projetos() {
    if (!S) return `<div class="hd"><div><h1>${t("nav.projects")}</h1></div></div><div class="vazio">${t("loading")}</div>`;
    const L = cenas(), vis = filtrados(), n = st => L.filter(s => st.includes(estado(s))).length;
    const cont = {}; for (const s of L) for (const x of tagsDe(s)) cont[x] = (cont[x] || 0) + 1;
    if (V.tag && !TG.tags[V.tag]) V.tag = "";
    const nPar = L.filter(parcial).length, grupos = [...new Set(L.map(s => s.group))].sort(), del = (S.scenes || []).filter(s => s.deleted), mb = L => L.reduce((a, s) => a + (s.freed_mb ?? s.mb ?? 0), 0);
    if (V.grp && !grupos.includes(V.grp)) V.grp = "";
    const resumo = [t("proj.summary", {n: L.length, ready: fmt(n(["ready"]))}), t("proj.disk", {gb: gb(L.reduce((a, s) => a + (s.mb || 0), 0))}), t("proj.poses", {ok: fmt(L.filter(s => s.sfm === "ok").length), part: fmt(nPar)}), del.length ? t("proj.deleted", {n: del.length, gb: gb(mb(del))}) : ""].filter(Boolean).join(" · ");
    const achados = V.q ? L.flatMap(s => (s.versoes || []).filter(v => v.ply && String(v.id).toLowerCase().includes(V.q)).map(v => [s, v])).slice(0, 12) : [];  // the search also finds a splat by name
    const chip = (f, txt, c) => `<button class="${V.f === f ? "on" : ""}" data-f="${f}">${txt} <i>${fmt(c)}</i></button>`;
    const flt = chip("all", t("f.all"), L.length) + chip("running", t("f.running"), n(["running", "queued"]))
      + chip("failed", t("f.failed"), n(["failed"])) + (nPar || V.f === "partial" ? chip("partial", t("f.partial"), nPar) : "") + chip("ready", t("f.ready"), n(["ready"])) + `<b class="sep"></b>`
      + Object.entries(TG.tags).map(([x, c]) => `<button class="tg2 ${V.tag === x ? "on" : ""}" data-tag="${esc(x)}"><i style="background:${esc(c)}"></i>${esc(x)} <i class="n">${fmt(cont[x] || 0)}</i></button>`).join("")
      + `<button class="mtag" data-gtags>${Object.keys(TG.tags).length ? t("tags.manage") : t("tags.first")}</button>`;
    const lista = !vis.length ? `<div class="vazio">${L.length ? t("empty.filter") : t("empty.none")}</div>`
      : V.view === "cards" ? `<div class="cds">${vis.map(card).join("")}</div>`
      : `<div class="rows"><div class="ln h"><span></span><span></span><span class="lbl">${t("col.project")}</span><span class="lbl">${t("col.tags")}</span><span class="lbl">${t("col.state")}</span><span class="lbl" style="text-align:right">PSNR</span><span class="lbl" style="text-align:right">${t("col.changed")}</span></div>${vis.map(linha).join("")}</div>`;
    return `<div class="hd"><div><span class="lbl">${resumo}</span><h1>${t("nav.projects")}</h1></div>
      <div class="r"><button class="b p" data-novo>${ic("mais")}${t("new_project")}</button></div></div>
      <div class="tb"><div class="flt">${flt}</div><div class="vw">${grupos.length > 1 ? `<select class="ord" id="grp" aria-label="${esc(t("group"))}"><option value="">${t("group.all")}</option>${grupos.map(g => `<option ${g === V.grp ? "selected" : ""}>${esc(g)}</option>`).join("")}</select>` : ""}<select class="ord" id="ord" aria-label="${esc(t("sort"))}">
        ${["recent", "added", "name", "psnr", "reg", "disk"].map(o => `<option value="${o}" ${V.ord === o ? "selected" : ""}>${t("sort." + o)}</option>`).join("")}</select>
        <span class="seg"><a href="#projects" data-view="cards" class="${V.view === "cards" ? "on" : ""}">${ic("cards")}${t("view.cards")}</a><a href="#projects" data-view="rows" class="${V.view === "rows" ? "on" : ""}">${ic("rows")}${t("view.rows")}</a></span></div></div>
      ${achados.length ? `<div class="card ach"><span class="lbl">${t("proj.splats")}</span>${achados.map(([s, v]) => `<a class="esq" href="#viewer?${esc(vurl(s, v, "splat"))}"><div class="nm"><b>${esc(v.id)}</b><small>${esc(s.titulo || s.name)} · ${gb(v.mb)}</small></div><span class="num">${dB(v) != null ? fmt(dB(v), 2) + " dB" : ""}</span></a>`).join("")}</div>` : ""}
      ${vis.length || !achados.length ? lista : ""}`;
  }
  // can this step enter the queue now? training may also wait behind the poses of the same project
  const roda = (s, e) => s.frames >= 3 && (livre(s) && (e !== "lichtfeld" || s.sfm === "ok")
    || e === "lichtfeld" && !s.externo && !s.deleted && s.train !== "rodando" && !jobs(s).some(j => j.etapa === "lichtfeld") && (s.sfm === "rodando" || jobs(s).some(j => j.etapa === "colmap")));
  function selbar() {
    const L = [...sel].map(acha).filter(Boolean);
    $("selb").hidden = !L.length;
    if (!L.length) return;
    $("selb").innerHTML = `<b>${t("sel.n", {n: L.length})}</b><button class="b sm g" data-todas>${t("sel.all")}</button><button class="b sm" data-ptags>${t("sel.tags")}</button>
      ${[["tudo", "sel.run"], ["colmap", "step.colmap"], ["lichtfeld", "step.lichtfeld"]].map(([e, x]) => `<button class="b sm" data-run="${e}" ${L.some(s => roda(s, e)) ? "" : "disabled"}>${t(x)}</button>`).join("")}
      ${L.some(s => jobs(s).length) ? `<button class="b sm" data-scancel>${t("sel.cancel")}</button>` : ""}
      <button class="b sm" data-del ${L.some(livre) ? "" : "disabled"}>${t("sel.delete")}</button><button class="x" data-limpa aria-label="${esc(t("close"))}">${ic("x")}</button>`;
  }

  // ---- Now column (Projects, desktop)
  function agora() {
    if (rota() !== "projects") return "";
    const T = C ? Object.values(C.faixas).flat() : [], R = T.filter(i => i.status === "rodando"), W = T.filter(i => i.status !== "rodando"), g = A?.gpu;
    return (R.length ? R.map(i => `<div class="card job"><div class="kv"><span class="lbl">${t("q.running")}</span><span class="pill ok"><span class="dot r"></span>${t("step." + i.etapa)}${i.frac != null ? " " + fmt(100 * i.frac) + " %" : ""}</span></div>
        <b class="t">${esc(i.titulo)}</b><div class="pb"><i style="width:${Math.round(100 * (i.frac || 0))}%"></i></div>
        <div class="kv"><span>${esc(i.passo || t("q.starting"))}</span><span>${t("q.ends")} <b>${hm(i.fim)}</b></span></div></div>`).join("")
      : `<div class="card"><span class="lbl">${t("q.running")}</span><div class="sub" style="margin-top:8px">${C ? t("q.idle") : t("loading")}</div></div>`)
      + vramAviso()
      + gpuBox()
      + (W.length ? `<span class="lbl">${t("q.next")} · ${fmt(W.length)}</span><div class="feed">${W.slice(0, 5).map((i, n) => `<div class="ev"><span class="av">${n + 1}</span><div><b>${esc(i.titulo)}</b><small>${t("step." + i.etapa)} · ${t("q.starts", {t: hm(i.inicio_prev)})}</small></div></div>`).join("")}</div>` : "");
  }

  const gpuBox = (g = A?.gpu) => g ? `<div class="gpu"><div><span class="lbl">GPU</span><b>${g.uso}%</b></div><div><span class="lbl">VRAM</span><b>${fmt(g.mem_mb / 1024, 1)}</b></div><div><span class="lbl">${t("temp")}</span><b>${g.temp}°</b></div></div>` : "";
  // the server writes the reason of a wait in Portuguese; the known ones are translated, any other shows as it came
  const ESPERA = [["fila pausada", "q.w_paused"], ["GPU travada", "q.w_lock"], ["esperando o COLMAP", "q.w_colmap"], ["aguardando download", "q.w_onnx"], ["GPU ocupada", "q.w_gpu"], ["esperando VRAM", "q.w_vram"], ["esperando a cena", "q.w_busy"]];
  const espera = x => { const k = ESPERA.find(e => x.startsWith(e[0])); return k ? t(k[1]) : esc(x); };
  const ehref = i => i.etapa === "teste" ? `#methods?g=${encodeURIComponent(i.g)}&n=${encodeURIComponent(i.n)}` : href({group: i.g, name: i.n});  // a test is compared in Methods

  function vramAviso() {  // /api/agora: free VRAM below what the next GPU job needs. Warning only, the queue does not wait for it.
    const v = A?.vram; if (!v) return "";
    const apps = v.apps.map(a => `${a.nome} ${fmt(a.mb / 1024, 1)} GB`).join(", ");
    return `<div class="warn">${t("q.vram", {free: fmt(v.livre_mb / 1024, 1), need: fmt(v.precisa_mb / 1024, 1), job: v.n})}${apps ? " " + t("q.vramapps", {apps}) : ""}</div>`;
  }

  // ---- Queue
  function fila() {
    if (!C) return `<div class="hd"><div><h1>${t("nav.queue")}</h1></div></div><div class="vazio">${t("loading")}</div>`;
    const T = Object.values(C.faixas).flat(), R = T.filter(i => i.status === "rodando");
    const W = T.filter(i => i.status !== "rodando").sort((a, b) => (a.ordem ?? Infinity) - (b.ordem ?? Infinity));  // queue order; batch items last
    const ids = W.filter(i => i.id).map(i => i.id);
    const t0 = C.agora, t1 = Math.max(C.fim || 0, t0 + 1800), x = ts => Math.max(0, Math.min(100, 100 * (ts - t0) / (t1 - t0)));
    const lanes = Object.entries(C.faixas).filter(([, L]) => L.length);
    const tl = T.length ? `<div class="tl2"><div class="ag2">${[0, 1, 2, 3, 4].map(k => `<span>${hm(t0 + k * (t1 - t0) / 4)}</span>`).join("")}</div><div class="tr">
      ${lanes.map(([, L]) => `<div>${L.map(i => { const a = i.status === "rodando" ? t0 : i.inicio_prev, b = i.fim;
        return `<i class="${i.status === "rodando" ? "run" : ""}" style="left:${x(a)}%;width:${Math.max(1, x(b) - x(a))}%" title="${esc(i.titulo)} · ${hm(a)}–${hm(b)}">${esc(i.titulo)} · ${t("step." + i.etapa)}</i>`; }).join("")}</div>`).join("")}</div></div>` : "";
    const th = (g, n) => { const s = acha(g + "/" + n); return s?.thumb ? `background-image:url('${esc(s.thumb)}')` : ""; };
    const log = i => `/log?g=${encodeURIComponent(i.g)}&n=${encodeURIComponent(i.n)}${i.etapa === "lichtfeld" ? "&e=train" : ""}`;
    const run = R.map(i => `<div class="card"><div class="kv"><span class="lbl">${t("q.running")}</span><span class="pill ok"><span class="dot r"></span>${t("step." + i.etapa)}${i.frac != null ? " " + fmt(100 * i.frac) + " %" : ""}</span></div>
      <div style="display:flex;gap:14px;align-items:center;margin-top:12px"><div class="th" style="width:76px;height:56px;${th(i.g, i.n)}"></div><div style="min-width:0"><a href="${esc(ehref(i))}" style="font:500 20px var(--display)">${esc(i.titulo)}</a><div class="sub" style="font-size:13px">${i.preset ? esc(i.preset) + " · " : ""}${esc(i.passo || t("q.starting"))}</div></div></div>
      <div class="pb" style="height:10px;margin:16px 0 10px"><i style="width:${Math.round(100 * (i.frac || 0))}%"></i></div>
      <div class="kv"><span>${t("q.left", {t: dur(i.resta)})}</span><span>${t("q.ends")} <b>${hm(i.fim)}</b></span></div>
      <div style="display:flex;gap:8px;margin-top:12px"><a class="b sm" href="${log(i)}" target="_blank">${t("q.log")}</a>${i.id ? `<button class="b sm g" style="color:var(--err)" data-cancel="${esc(i.id)}">${t("q.cancel")}</button>` : `<span class="lbl" style="align-self:center">${t("q.external")}</span>`}</div></div>`).join("")
      || `<div class="card"><span class="lbl">${t("q.running")}</span><div class="sub" style="margin-top:10px">${t("q.idle")}</div></div>`;
    const mv = (i, d) => { const k = ids.indexOf(i.id) + d; return i.id && k >= 0 && k < ids.length ? `<button class="mv" data-mover="${esc(i.id)}" data-d="${d}" title="${esc(t(d < 0 ? "q.up" : "q.down"))}">${ic(d < 0 ? "sobe" : "desce")}</button>` : `<span class="mv"></span>`; };
    const prox = `<div class="card"><div class="kv"><span class="lbl">${t("q.next")}${ids.length > 1 ? " · " + t("q.drag") : ""}</span><span class="lbl">${t("q.start")}</span></div>
      ${C.pausada ? `<div class="warn">${t("q.pausedtxt")}</div>` : ""}${vramAviso()}
      ${W.length ? W.map((i, n) => `<div class="jq"${i.id ? ` draggable="true" data-jid="${esc(i.id)}"` : ""}><span class="hdl">${i.id ? "⋮⋮" : ""}</span><span class="ix">${n + 1}</span><div class="th" style="width:52px;height:38px;${th(i.g, i.n)}"></div><div class="nm"><b><a href="${esc(ehref(i))}">${esc(i.titulo)}</a></b><small>${t("step." + i.etapa)}${i.preset ? " · " + esc(i.preset) : ""} · ~${dur(i.est)}${i.espera ? ` · <span title="${esc(i.espera)}">${espera(i.espera)}</span>` : ""}</small></div><span class="ini">${C.pausada ? "—" : hm(i.inicio_prev)}</span>${mv(i, -1)}${mv(i, 1)}${i.id ? `<button class="xx" data-cancel="${esc(i.id)}" title="${esc(t("q.remove"))}" aria-label="${esc(t("q.remove"))}">${ic("x")}</button>` : ""}</div>`).join("")
        : `<div class="sub" style="margin-top:10px">${t("q.empty")}</div>`}</div>`;
    const OK = {ok: "ok", falhou: "fail", cancelado: ""};
    // what already ran: the jobs of the queue and every splat written to disk (inside or outside the queue), newest first
    const H = [...(C.historico || []).map(j => [j.fim || 0, `<div class="hq"><span class="dot ${j.status === "ok" ? "" : "s"}"></span><div class="nm"><b><a href="${esc(ehref(j))}">${esc(acha(j.g + "/" + j.n)?.titulo || j.n)}</a></b><small>${t("step." + j.etapa)}${j.preset ? " · " + esc(j.preset) : ""}${j.fim && j.inicio ? " · " + dur(j.fim - j.inicio) : ""}</small>${j.erro ? `<small class="err">${esc(j.erro)}</small>` : ""}</div>
      <span class="rs ${OK[j.status] ?? ""}">${j.status === "ok" ? (j.psnr != null ? fmt(j.psnr, 2) + " dB" : t("job.ok")) : t("job." + j.status)}</span><span class="lbl">${rel(j.fim)}</span><span class="lk"><a href="${esc(log(j))}" target="_blank">${t("q.log")}</a></span></div>`]),
      ...(C.cenas || []).filter(s => !s.deleted).flatMap(s => (s.versoes || []).filter(v => v.ply).map(v => [v.t || 0, `<div class="hq"><span class="dot o"></span><div class="nm"><b><a href="${esc(pjHref(s, v.id))}">${esc(s.titulo || s.name)}</a></b><small>${t("q.saved", {v: v.id, mb: fmt(v.mb)})}</small></div>
      <span class="rs">${dB(v) != null ? fmt(dB(v), 2) + " dB" : ""}</span><span class="lbl">${rel(v.t)}</span><span class="lk"><a href="#viewer?${esc(vurl(s, v, "splat"))}">${t("pj.t_viewer")}</a></span></div>`]))].sort((a, b) => b[0] - a[0]).slice(0, 25);
    const hist = `<div class="card"><span class="lbl">${t("q.history")}</span>${H.map(h => h[1]).join("") || `<div class="sub" style="margin-top:10px">${t("q.nohistory")}</div>`}</div>`;
    // training that another window started: the queue waits for the GPU
    const fora = (A?.procs || []).filter(p => !R.some(i => i.pid === p.pid));
    const foraH = fora.length ? `<div class="card"><span class="lbl">${t("q.outside")}</span><div class="sub" style="margin-top:8px;font-size:13px">${t("q.outsidetxt")}</div>${fora.map(p => `<div class="hq"><span class="dot r"></span><div class="nm"><b>${esc(p.nome)}</b><small>PID ${p.pid} · ${rel(Date.parse(p.desde) / 1000)}</small><small class="cmd">${esc(p.cmd)}</small></div><button class="b sm g err" data-encerra="${p.pid}" data-nome="${esc(p.nome)}">${t("q.stop")}</button></div>`).join("")}</div>` : "";
    const g = C.ajustes || {};
    const regras = `<div class="card rgs"><div class="kv"><span class="lbl">${t("q.rules")}</span><a class="lnk" href="#settings?s=rules">${t("q.editrules")}</a></div><dl>
      ${[["rule.gpu", g.gpu_um === false ? "rule.two" : "rule.one"], ["rule.sift", g.sift_gpu ? "rule.ongpu" : "rule.oncpu"], ["rule.order", "rule.always"]].map(([a, b]) => `<div><dt>${t(a)}</dt><dd>${t(b)}</dd></div>`).join("")}</dl></div>`;
    return `<div class="hd"><div><span class="lbl">${T.length ? t("q.summary", {run: R.length, wait: W.length, end: hm(C.fim)}) : t("q.idle")}</span><h1>${t("nav.queue")}</h1></div><div class="r"><button class="b${C.pausada ? " p" : ""}" data-pausa="${C.pausada ? 0 : 1}">${t(C.pausada ? "q.resume" : "q.pause")}</button></div></div>
      ${tl}<div class="fq"><div style="display:flex;flex-direction:column;gap:14px"><div class="tel">${gpuBox()}</div>${run}${foraH}</div>${prox}</div><div class="fq h">${hist}${regras}</div>`;
  }

  // ---- Methods: pipelines (each preset as a chain), plugin catalog, chain editor
  const MT = {aba: localStorage.getItem("sc_mt") || "pipes", cat: null, q: "", ef: "", ed: null, adv: false, cenas: new Set(), msg: null, ia: null, iaOn: false};
  const plg = id => (MT.cat?.plugins || []).find(m => m.id === id);
  const cadeiaTxt = L => (L || []).map(s => (plg(s.plugin)?.nome || s.plugin) + (s.preset ? " · " + s.preset : "")).join(" → ");
  async function carregaMetodos() {  // a server without this API (an older SplatCaster still open) says so instead of showing an empty editor
    let c; try { const r = await fetch("/api/metodos", {cache: "no-store"}); c = r.status === 404 ? {erro: t("pl.oldserver")} : await r.json(); } catch (e) { c = {erro: e.message}; }
    MT.cat = c.plugins ? c : {erro: c.erro || c.error || "?", plugins: [], cadeias: {}};
    render();
    if (MT.cat.plugins.some(m => m.status === "instalando")) setTimeout(carregaMetodos, 3000);
  }
  const itPar = m => (m?.params || []).find(p => p.id === "iters");
  const rot = (p, k = "par.", pt = p.rotulo) => CUR[k + p.id] ?? (lang === "en" ? EN[k + p.id] : null) ?? pt ?? p.id;  // plugin.json labels are pt-BR; en comes from the locale
  const valores = (m, s) => ({...Object.fromEntries((m.params || []).map(p => [p.id, p.padrao])), ...(m.presets?.[s.preset] || {}), ...(s.params || {})});
  const porEtapa = e => (MT.cat?.plugins || []).filter(m => m.etapa === e);
  const passo = id => ({plugin: id, preset: Object.keys(plg(id)?.presets || {})[0]});
  const nomeLivre = b => { const N = new Set((PR?.presets || []).map(x => x.nome)); let s = b, i = 2; while (N.has(s)) s = `${b}_${i++}`; return s; };
  function abreEd(nome) {  // never opens empty: no name = the default preset under a free name; a legacy preset opens as a copy (testes.html keeps the old one)
    const p = (PR?.presets || []).find(x => x.nome === nome), C = MT.cat?.cadeias || {};
    const L = structuredClone(C[p?.nome] || C.baseline || [{plugin: "colmap", preset: "sift"}, {plugin: "lichtfeld", preset: "7k"}]);
    MT.ed = {de: p?.nome || "baseline", nome: p?.etapas ? p.nome : nomeLivre(p ? p.nome + "_v2" : "pipeline_1"), descricao: p?.descricao || "",
      inicio: plg(L[0]?.plugin)?.entrada === "poses" ? "poses" : "fotos", etapas: L};
    const fora = arruma(MT.ed);
    MT.aba = "ed"; MT.ia = null; MT.msg = fora.length ? {ok: false, txt: t("pl.dropped", {l: fora.join(", ")})} : null; localStorage.setItem("sc_mt", "ed");
  }
  function arruma(E) {  // Entrada → [Poses] → Treino → Acabamento*: no click can leave a chain that does not run. Returns the finishing steps it dropped.
    const L = E.etapas, k = L.findIndex(s => plg(s.plugin)?.etapa === "treino");
    const tr = L[k] || passo((plg("brush")?.status === "instalado" && plg("lichtfeld")?.status !== "instalado" ? plg("brush") : plg("lichtfeld") || porEtapa("treino")[0])?.id);
    if (k > 0 && plg(L[k - 1].plugin)?.etapa === "poses") E.mem = L[k - 1];  // remembered while the Poses node is hidden
    E.mem = E.mem || passo((plg("colmap") || porEtapa("poses")[0])?.id);
    const mt = plg(tr.plugin), fora = [];
    let tipo = mt?.saida;
    const acab = k < 0 ? [] : L.slice(k + 1).filter(s => { const m = plg(s.plugin); if (m?.entrada === tipo) { tipo = m.saida; return true; } fora.push(m?.nome || s.plugin); });
    E.etapas = [...(mt?.entrada === "poses" && E.inicio === "fotos" ? [E.mem] : []), tr, ...acab];
    return fora;
  }
  function selo(m) {
    const nc = m.comercial === false ? `<span class="pill no" title="${esc(m.licenca)}">${t("pl.noncom")}</span>` : "";
    return nc + (m.testado === false ? `<span class="pill ex">${t("pl.untested")}</span>` : "");
  }
  function botaoPlugin(m) {
    if (m.status === "instalado") return `<span class="pill ok">${t("pl.installed")}</span>`;
    if (m.status === "instalando") return `<span class="pill ex"><span class="dot r"></span>${t("pl.installing")}</span><button class="b sm" data-cancinst="${esc(m.id)}">${t("pl.cancel")}</button>`;
    if (m.status === "cancelando") return `<span class="pill ex">${t("pl.cancelling")}</span>`;
    if (m.status.startsWith("erro")) return `<button class="b sm" data-inst="${esc(m.id)}" title="${esc(m.status)}">${t("pl.retry")}</button>`;
    if (m.maquina) return `<span class="pill no" title="${esc(t("pl.machinehint"))}">${t("m.noscript")}</span>`;
    if (m.nativo && !m.instalavel) return `<span class="pill no">${t("m.notbuilt")}</span>`;
    return `<button class="b sm p" data-inst="${esc(m.id)}">${t("pl.install")}</button>`;
  }
  // ---- Engines: what is in use, what this computer already has, and the choice: use it, point to it or install it. Nothing downloads without that click
  const faltaMotor = () => S?.build?.faltam || [];
  const nomeMotor = k => t("su." + k);
  let MO = null, tmo = null;
  async function carregaMotores(procura) {
    clearTimeout(tmo);
    try { MO = await P.api("/api/motores" + (procura ? "?procurar=1" : "")); } catch (e) { MO = {erro: e.message}; }
    if (S?.build && MO.faltando) S.build.faltam = MO.faltando;
    render();
    if (rota() === "setup" && (MO.busca?.estado === "procurando" || MT.cat?.plugins.some(m => m.status === "instalando"))) tmo = setTimeout(carregaMotores, 1500);
  }
  function bloqueado() {  // no engines, no queue: says what is missing and why, and offers the page that solves it
    const f = faltaMotor(); if (!f.length) return false;
    if (confirm(t("su.blocked") + "\n\n" + f.map(k => `• ${nomeMotor(k)}: ${t("su." + k + "txt")}`).join("\n") + "\n\n" + t("su.open"))) location.hash = "setup";
    return true;
  }
  const avisoMotor = () => faltaMotor().length && !["setup", "agents"].includes(rota())
    ? `<div class="warn mot"><span>${t("su.banner", {l: faltaMotor().map(nomeMotor).join(", ")})}</span><a class="b sm" href="#setup">${t("su.fix")}</a></div>` : "";
  const serveMotor = k => a => a.id === k || k === "treino" && (a.id === "lichtfeld" || a.id === "brush");
  const achadosOk = k => (MO?.busca?.achados || []).filter(a => serveMotor(k)(a) && !a.erro);
  function cardMotor(k) {
    const uso = Object.entries(MO.em_uso).filter(([id]) => serveMotor(k)({id})), falta = MO.faltando.includes(k), m = plg(k === "treino" ? "brush" : "colmap");
    const cam = c => `<span class="cam" title="${esc(c)}">${esc(c)}</span>`;
    const L = (MO.busca.achados || []).filter(serveMotor(k)), busca = MO.busca.estado === "procurando";
    const nome = id => k === "treino" ? `<b>${id === "brush" ? "Brush" : "LichtFeld Studio"}</b> ` : "";
    return `<div class="card"><div class="kv"><b>${nomeMotor(k)}</b><span class="pill ${falta ? "no" : "ok"}">${t(falta ? "su.missing" : "su.inuse")}</span></div>
      <div class="sub">${t("su." + k + "txt")}</div>
      ${falta ? `${L.map(a => `<div class="ach">${nome(a.id)}${cam(a.caminho)}${a.erro ? `<span class="sub">${esc(a.erro)}</span>` : `<button class="b sm" data-usar="${esc(a.id)}" data-cam="${esc(a.caminho)}">${t("su.use")}</button>`}</div>`).join("")}
        ${L.length ? "" : `<div class="sub">${t(busca ? "su.searching" : "su.notfound")}</div>`}
        <div class="kv"><button class="b sm" data-aponta="${k}">${t("su.point")}</button>${m ? (m.status === "disponivel" ? `<button class="b sm" data-inst="${esc(m.id)}">${t("su.install", {m: k === "treino" ? "Brush" : "COLMAP + ffmpeg", size: P.mb(m.tamanho_mb * 2 ** 20)})}</button>` : botaoPlugin(m)) : ""}</div>
        ${m?.status.startsWith("erro") ? `<div class="warn">${esc(m.status)}</div>` : ""}`
      : uso.map(([id, u]) => `<div class="ach">${nome(id)}${cam(u.caminho)}<span class="sub">${t(u.origem === "splatcaster" ? "su.ours" : "su.machine")}</span></div>`).join("") + `<div class="kv"><button class="b sm" data-aponta="${k}">${t("su.point")}</button></div>`}</div>`;
  }
  function primeiro() {
    if (!S || !MT.cat || !MO) return `<div class="vazio">${t("loading")}</div>`;
    if (MT.cat.erro || MO.erro) return `<div class="vazio">${esc(MT.cat.erro || MO.erro)} <button class="b sm" data-mretry>${t("pl.reload")}</button></div>`;
    const f = MO.faltando, tudoAqui = f.length && f.every(k => achadosOk(k).length), busca = MO.busca.estado === "procurando";
    return `<div class="setup"><h1>${t(f.length ? "su.title" : "su.ready")}</h1><p>${t(f.length ? "su.txt" : "su.readytxt", {p: MO.pasta})}</p>
      <div class="kv">${f.length ? `${tudoAqui ? `<button class="b p" data-usatudo>${t("su.useall")}</button>` : ""}<button class="b" data-procura ${busca ? "disabled" : ""}>${t(busca ? "su.searching" : "su.again")}</button><button class="b g" data-depois>${t("su.later")}</button>` : `<button class="b p" data-novo>${t("new_project")}</button>`}</div>
      ${["colmap", "ffmpeg", "treino"].map(cardMotor).join("")}</div>`;
  }
  async function usaMotor(id, caminho) {
    try { MO = {...MO, ...await P.api("/api/motores/usar", JSON.stringify({id, caminho}))}; S.build.faltam = MO.faltando; } catch (x) { alert(x.message); }
    render(true);
  }
  function pipes() {
    const L = PR.presets || [];
    const pad = L.find(p => p.padrao)?.nome || "baseline";  // no preset marked: the base flags
    const met = p => {
      const c = p.colmap || {}, ex = c.extractor || {}, gpu = ex["FeatureExtraction.use_gpu"] || (c.matcher_flags || {})["FeatureMatching.use_gpu"];
      const onnx = (PR.faltando || {})[p.nome] || [], script = (PR.sem_script || {})[p.nome], baixa = onnx.filter(m => PR.baixando?.[m] && !PR.baixando[m].startsWith("erro")), erro = onnx.map(m => PR.baixando?.[m]).find(x => x?.startsWith("erro"));
      const pills = [gpu ? `<span class="pill ex">${t("m.gpu")}</span>` : "", script ? `<span class="pill no" title="${esc([].concat(script).join("\n"))}">${t("m.noscript")}</span>` : "", onnx.length ? `<span class="pill no" title="${esc(onnx.join("\n"))}">${t(baixa.length ? "m.downloading" : "m.missing")}</span>` : "", p.nome === pad ? `<span class="pill ok">${t("m.default")}</span>` : ""].join("");
      const ft = [p.script ? t("m.script") : ex["FeatureExtraction.type"] || (Object.keys(ex).length ? "SIFT+" : "SIFT"), c.reusa_db ? t("m.reuses") : "", p.lfs?.iters ? `${fmt(p.lfs.iters)} it` : ""].filter(Boolean);
      const cad = MT.cat?.cadeias?.[p.nome];
      const ac = (MT.cat && !MT.cat.erro ? `<button class="b sm g" data-pe="${esc(p.nome)}">${t(p.etapas ? "pl.edit" : "pl.copy")}</button>` : "") + (onnx.length && !baixa.length ? `<button class="b sm" data-onnx="${esc(p.nome)}">${t("m.download")}</button>` : "") + (p.nome !== pad && !p.script ? `<button class="b sm g" data-ppad="${esc(p.nome)}">${t("m.makedefault")}</button>` : "");
      return `<div class="met ${p.nome === pad ? "pad" : ""}"><div class="h"><b>${esc(p.nome)}</b>${pills}</div><div class="ev2">${esc(p.descricao || "")}</div>${cad ? `<div class="cad" title="${esc(cadeiaTxt(cad))}">${esc(cadeiaTxt(cad))}</div>` : ""}${erro ? `<div class="ev2 err">${esc(erro)}</div>` : ""}<div class="ft">${ft.map(x => `<span>${esc(x)}</span>`).join("")}${ac ? `<span class="ac">${ac}</span>` : ""}</div></div>`;
    };
    return `<div class="grupo"><span class="lbl">${t("m.pipeline")}</span><div class="mets">
        <div class="met pad"><div class="h"><b>COLMAP</b><span class="pill ok">CPU</span></div><div class="ev2">${t("m.colmap")}</div></div>
        <div class="met pad"><div class="h"><b>LichtFeld Studio</b><span class="pill ok">GPU</span></div><div class="ev2">${t("m.lfs")}</div><div class="ft"><span>${S?.build?.exe ? t("m.built") : t("m.notbuilt")}</span></div></div></div></div>
      <div class="grupo"><span class="lbl">${t("m.presets")}</span>${L.length ? `<div class="mets">${L.map(met).join("")}</div>` : `<div class="vazio">${t("m.none")}</div>`}</div>${comparacao()}`;
  }
  function catalogo() {
    if (!MT.cat || MT.cat.erro) return MT.cat ? "" : `<div class="vazio">${t("loading")}</div>`;
    const q = MT.q.trim().toLowerCase();
    const L = MT.cat.plugins.filter(m => (!MT.ef || m.etapa === MT.ef) && `${m.nome} ${m.id} ${m.descricao || ""} ${m.paper?.titulo || ""} ${m.paper?.autores || ""} ${m.licenca}`.toLowerCase().includes(q));
    const chip = (v, txt) => `<button class="${MT.ef === v ? "on" : ""}" aria-pressed="${MT.ef === v}" data-ef="${v}">${txt}</button>`;
    const card = m => `<div class="met plc"><div class="h"><b>${esc(m.nome)}</b>${botaoPlugin(m)}</div>
      <div class="tipo"><span class="lbl">${t("pl.st." + m.etapa)}</span><span class="num">${esc(t("pl.t." + m.entrada))} → ${esc(t("pl.t." + m.saida))}</span></div>
      <div class="ev2">${esc(m.descricao || "")}</div>
      ${m.paper?.titulo ? `<div class="ppr">${link(m.paper.url, esc(m.paper.titulo))}<small>${esc([m.paper.autores, m.paper.ano].filter(Boolean).join(" · "))}</small></div>` : ""}
      <div class="ft"><span title="${esc(t("pl.license"))}">${esc(m.licenca)}</span><span>${m.gpu ? "GPU" + (m.vram_gb ? ` ${m.vram_gb} GB` : "") : "CPU"}</span>${m.tamanho_mb ? `<span>${P.mb(m.tamanho_mb * 2 ** 20)}</span>` : ""}${m.repo ? link(m.repo, "repo ↗") : ""}<span class="pls">${selo(m)}</span></div></div>`;
    return `<div class="tb"><form data-mtq class="mtq"><input class="inp" name="q" value="${esc(MT.q)}" placeholder="${esc(t("pl.search"))}" autocomplete="off" aria-label="${esc(t("pl.search"))}"></form>
        <div class="flt" role="group" aria-label="${esc(t("pl.stage"))}">${chip("", t("f.all"))}${["poses", "treino", "acabamento"].map(x => chip(x, t("pl.st." + x))).join("")}</div></div>
      ${L.length ? `<div class="mets">${L.map(card).join("")}</div>` : `<div class="vazio">${t("empty.filter")}</div>`}
      <div class="sub">${t("pl.catnote")}</div>`;
  }
  function campoParam(k, p, v) {
    const n = `p${k}.${p.id}`, a = `name="${esc(n)}" data-pp="${k}" data-id="${esc(p.id)}" data-tipo="${p.tipo}"`;
    const ctl = p.tipo === "bool" ? `<input type="checkbox" ${a}${v ? " checked" : ""}>`
      : p.tipo === "enum" ? `<select class="inp" ${a}>${p.opcoes.map(o => `<option value="${esc(o)}"${o === v ? " selected" : ""}>${esc(o || "—")}</option>`).join("")}</select>`
      : p.tipo === "lista" ? `<textarea class="inp" rows="2" ${a}>${esc((v || []).join("\n"))}</textarea>`
      : p.tipo === "dict" ? `<textarea class="inp mono" rows="3" ${a}>${esc(Object.keys(v || {}).length ? JSON.stringify(v, null, 1) : "")}</textarea>`
      : `<input class="inp" ${p.tipo === "texto" ? "" : `type="number" step="${p.tipo === "int" ? 1 : "any"}"${p.min != null ? ` min="${p.min}"` : ""}${p.max != null ? ` max="${p.max}"` : ""}`} value="${esc(v ?? "")}" ${a}>`;
    const r = `<span title="${esc(rot(p, "parh.", p.ajuda || ""))}">${esc(rot(p))}</span>`;
    return p.tipo === "bool" ? `<label class="pp ck">${ctl}${r}</label>` : `<label class="pp">${r}${ctl}</label>`;
  }
  function editor() {
    if (!MT.cat || MT.cat.erro) return MT.cat ? "" : `<div class="vazio">${t("loading")}</div>`;
    if (!MT.ed) abreEd();
    const E = MT.ed, tr = E.etapas.findIndex(s => plg(s.plugin)?.etapa === "treino");
    const opt = (m, sel) => `<option value="${esc(m.id)}"${sel ? " selected" : ""}>${esc(m.nome)}${m.status === "instalado" ? "" : " · " + esc(t("pl.notinstalled"))}</option>`;
    const no = (s, k) => {
      const m = plg(s.plugin), papel = k < tr ? "poses" : k === tr ? "treino" : "acabamento", antes = plg(E.etapas[k - 1]?.plugin)?.saida;
      const ops = porEtapa(papel).filter(x => papel === "acabamento" ? x.entrada === antes : papel === "treino" ? ["fotos", "poses"].includes(x.entrada) : true);
      return `<i class="seta" aria-hidden="true"></i><div class="nd"><div class="nh"><span class="lbl">${t("pl.st." + papel)}</span>${papel === "acabamento" ? `<button type="button" class="x" data-rm="${k}" aria-label="${esc(t("pl.remove"))}" title="${esc(t("pl.remove"))}">${ic("x")}</button>` : ""}</div>
        <select class="inp" data-np="${k}" aria-label="${esc(t("pl.method"))}">${ops.map(x => opt(x, x.id === s.plugin)).join("")}${m ? "" : `<option selected>${esc(s.plugin)}</option>`}</select>
        ${m && Object.keys(m.presets || {}).length ? `<select class="inp" data-npr="${k}" aria-label="${esc(t("pl.preset"))}"><option value="">${t("pl.defaults")}</option>${Object.keys(m.presets).map(x => `<option${x === s.preset ? " selected" : ""}>${esc(x)}</option>`).join("")}</select>` : ""}
        <div class="tipo"><span class="num">${m ? `${esc(t("pl.t." + m.entrada))} → ${esc(t("pl.t." + m.saida))}` : ""}</span><span class="pls">${m ? selo(m) : ""}</span></div>
        ${m && m.status !== "instalado" ? `<div class="kv">${botaoPlugin(m)}<small class="sub">${esc(m.licenca)}</small></div>` : ""}
        ${s.params && Object.keys(s.params).length && !MT.adv ? `<div class="sub mud">${t("pl.changed", {n: Object.keys(s.params).length})}</div>` : ""}
        ${MT.adv && m ? `<div class="pps">${(m.params || []).map(p => campoParam(k, p, valores(m, s)[p.id])).join("") || `<span class="sub">${t("pl.noparams")}</span>`}</div>` : ""}</div>`;
    };
    const fim = plg(E.etapas.at(-1)?.plugin)?.saida, acs = porEtapa("acabamento").filter(x => x.entrada === fim);
    const add = `<i class="seta" aria-hidden="true"></i><div class="nd add"><div class="nh"><span class="lbl">${t("pl.st.acabamento")}</span></div>${acs.length
      ? `<select class="inp" data-padd aria-label="${esc(t("pl.addfinish"))}"><option value="">+ ${t("pl.addfinish")}</option>${acs.map(x => opt(x)).join("")}</select>`
      : `<div class="sub">${t("pl.nofinish", {tipo: t("pl.t." + (fim || "splat"))})}</div>`}</div>`;
    const falta = E.etapas.map(s => plg(s.plugin)).filter(m => m?.status !== "instalado" && !(m?.id === "lichtfeld" && plg("brush")?.status === "instalado")).map(m => m?.nome || "?");
    const porque = falta.length ? t("pl.needinstall", {l: falta.join(", ")}) : !MT.cenas.size ? t("pl.needscene") : "";
    const ps = (PR?.presets || []).filter(p => MT.cat.cadeias?.[p.nome]), cs = cenas().filter(s => s.frames >= 3);
    return `<form data-ped class="ped">
      <div class="pnome"><label><span class="lbl">${t("pl.from")}</span><select class="inp" data-pde>${ps.map(p => `<option${p.nome === E.de ? " selected" : ""}>${esc(p.nome)}</option>`).join("")}</select></label>
        <label><span class="lbl">${t("pl.name")}</span><input class="inp" name="nome" value="${esc(E.nome)}" autocomplete="off" pattern="[a-z0-9_]{1,40}" title="${esc(t("pl.badname"))}"></label>
        <label style="flex:2"><span class="lbl">${t("pl.desc")}</span><input class="inp" name="descricao" value="${esc(E.descricao)}" autocomplete="off"></label>
        <label class="adv"><input type="checkbox" data-adv${MT.adv ? " checked" : ""}> ${t("pl.adv")}</label></div>
      <div class="cadeia"><div class="nd ini"><div class="nh"><span class="lbl">${t("pl.input")}</span></div>
          <select class="inp" data-pin aria-label="${esc(t("pl.input"))}"><option value="fotos"${E.inicio === "fotos" ? " selected" : ""}>${t("pl.photos")}</option><option value="poses"${E.inicio === "poses" ? " selected" : ""}>${t("pl.scenePoses")}</option></select></div>
        ${E.etapas.map(no).join("")}${add}</div>
      <div class="pbar"><span class="ok0">✓ ${esc(cadeiaTxt(E.etapas))}</span><button type="button" class="b p" data-psave>${t("pl.save")}</button></div>
      ${MT.msg ? `<div class="${MT.msg.ok ? "sub" : "warn"}">${esc(MT.msg.txt)}${MT.msg.fila ? ` <a href="#queue">${t("pl.seequeue")}</a>` : ""}</div>` : ""}
      </form>
      <div class="fq"><div class="card"><span class="lbl">${t("pl.ia")}</span><div class="sub" style="margin-top:6px">${t("pl.iahint")}</div>
        <form data-pia class="askf"><input class="inp" name="q" placeholder="${esc(t("pl.iaph"))}" autocomplete="off"><button class="b p sm"${MT.iaOn ? " disabled" : ""}>${t(MT.iaOn ? "m.thinking" : "pl.iasend")}</button></form>
        ${MT.ia ? `<div class="msg">${(MT.ia.acoes || []).map(a => `<span class="pill ${a.ok ? "ok" : "no"}" title="${esc(a.erro || JSON.stringify(a.args))}">${esc(a.tool)}${a.ok ? "" : " · " + esc(t("pl.failed"))}</span>`).join(" ")}<div>${esc(MT.ia.resposta || "")}</div></div>` : ""}</div>
      <div class="card"><div class="kv"><span class="lbl">${t("pl.scenes")}</span><span class="lbl">${t("pl.nsel", {n: MT.cenas.size})}</span></div>
        <div class="pcs">${cs.map(s => `<button type="button" class="op" role="checkbox" aria-checked="${MT.cenas.has(key(s))}" data-pc="${esc(key(s))}"><span class="cb ${MT.cenas.has(key(s)) ? "on" : ""}"></span>${esc(s.titulo || s.name)}<small>${t("photos", {n: s.frames})}</small></button>`).join("") || `<div class="sub">${t("empty.none")}</div>`}</div>
        <button type="button" class="b p" data-pq style="margin-top:10px;width:100%"${porque ? " disabled" : ""}>${t("pl.enqueue", {n: MT.cenas.size})}</button>
        <div class="sub" style="margin-top:8px">${porque ? esc(porque) : t("pl.queuenote")}</div></div></div>`;
  }
  function metodos() {
    if (!PR) return `<div class="hd"><div><h1>${t("nav.methods")}</h1></div></div><div class="vazio">${t("loading")}</div>`;
    const ab = (k, txt) => `<a href="#methods" role="tab" aria-selected="${MT.aba === k}" data-mt="${k}" class="${MT.aba === k ? "on" : ""}">${txt}</a>`;
    const n = MT.cat?.plugins?.length;
    return `<div class="hd"><div><span class="lbl">${t("m.summary", {n: (PR.presets || []).length})}${n ? " · " + t("pl.nplugins", {n}) : ""}</span><h1>${t("nav.methods")}</h1></div>
        <div class="r mtr"><span class="seg" role="tablist">${ab("pipes", t("pl.tab.pipes"))}${ab("cat", t("pl.tab.cat"))}${ab("ed", t("pl.tab.ed"))}</span>
        <button class="b" data-pnovo>+ ${t("pl.new")}</button><button class="b" data-pedita>${t("m.edit")}</button><button class="b p" data-testar ${(PR.presets || []).length ? "" : "disabled"}>${ic("mais")}${t("m.queuetests")}</button></div></div>
      ${MT.cat?.erro ? `<div class="card warn" role="alert">${esc(MT.cat.erro)} <button class="b sm" data-mretry>${t("pl.reload")}</button></div>` : ""}
      ${MT.aba === "cat" ? catalogo() : MT.aba === "ed" ? editor() : pipes()}`;
  }
  async function recarregaPresets() { try { PR = await P.get("/api/presets"); } catch (e) {} await carregaMetodos(); }
  async function salvaPipe() {
    const E = MT.ed;
    try { await P.api("/api/pipeline", JSON.stringify({nome: E.nome.trim(), descricao: E.descricao.trim(), etapas: E.etapas})); MT.msg = {ok: true, txt: t("pl.saved", {nome: E.nome})}; E.de = E.nome.trim(); await recarregaPresets(); return true; }
    catch (x) { MT.msg = {ok: false, txt: x.message}; render(true); return false; }
  }
  async function enfileiraPipe() {
    if (!await salvaPipe()) return;
    try {
      const r = await P.api("/api/pipeline/fila", JSON.stringify({nome: MT.ed.nome.trim(), cenas: [...MT.cenas].map(k => { const s = acha(k); return [s.group, s.name]; })}));
      const ruins = r.cenas.filter(c => !c.ok);
      MT.msg = {ok: !ruins.length, fila: ruins.length < r.cenas.length, txt: t("pl.queued", {n: r.cenas.length - ruins.length}) + ruins.map(c => `\n${c.n}: ${c.erro}`).join("")};
      if (!ruins.length) MT.cenas.clear();
    } catch (x) { MT.msg = {ok: false, txt: x.message}; }
    render(true); pollFila();
  }
  async function pedeIA(q) {
    if (!q.trim() || MT.iaOn) return;
    MT.iaOn = true; render(true);
    const atual = MT.ed.etapas.length ? `\n${t("pl.iacur")} ${JSON.stringify({nome: MT.ed.nome, etapas: MT.ed.etapas})}` : "";
    try { MT.ia = await P.api("/api/chat", JSON.stringify({historico: [{role: "user", content: `${t("pl.iaprompt")}\n${q}${atual}`}]})); }
    catch (x) { MT.ia = {resposta: x.message, acoes: []}; }
    MT.iaOn = false;
    const salvo = (MT.ia.acoes || []).filter(a => a.ok && a.tool === "save_pipeline").at(-1);
    if (salvo) { const ia = MT.ia; await recarregaPresets(); abreEd(salvo.args.nome); MT.ia = ia; }
    render(true);
  }
  function lePar(el) {  // advanced field -> value of its type; null = left as it was (invalid)
    const tp = el.dataset.tipo, v = el.value;
    if (tp === "bool") return el.checked;
    if (tp === "int" || tp === "float") { const x = tp === "int" ? parseInt(v, 10) : parseFloat(v); return Number.isFinite(x) ? x : null; }
    if (tp === "lista") return v.split("\n").map(x => x.trim()).filter(Boolean);
    if (tp === "dict") { try { return v.trim() ? JSON.parse(v) : {}; } catch (e) { alert(t("pl.badjson")); return null; } }
    return v;
  }
  document.addEventListener("input", e => {
    if (e.target.closest("[data-mtq]")) { MT.q = e.target.value; return render(); }
    if (MT.ed && e.target.closest("[data-ped]") && ["nome", "descricao"].includes(e.target.name)) MT.ed[e.target.name] = e.target.value;
    if (TP.ed && "tpnome" in e.target.dataset) { TP.ed.nome = e.target.value; const b = document.querySelector("[data-tpgo]"), q = tpPorque(pjCena()); if (b) b.disabled = !!q; }
  });
  document.addEventListener("change", e => {
    const el = e.target, d = el.dataset, noTP = !!el.closest("[data-tp]"), E = noTP ? TP.ed : MT.ed;
    if (!E || !el.closest("[data-ped],[data-tp]")) return;
    let fora = [];
    if ("tpit" in d) { const v = parseInt(el.value, 10), ch = d.tpit === "test" ? "it_teste" : "it_final", x = E.etapas[tpTr(E)], era = tpIt()[d.tpit];
      P.api("/api/ajustes", JSON.stringify({[ch]: v})).then(r => { AJ = r; if (x?.params?.iters === era) x.params.iters = v; TP.msg = null; }, err => { TP.msg = {ok: false, txt: tx("aj.notsaved", {e: err.message})}; }).then(pintaTP); return; }
    if ("tpnome" in d) return;
    if ("pde" in d && noTP) { PJ.mod = el.value; abreTP(el.value); return pintaTP(); }
    if ("pde" in d) { abreEd(el.value); return render(true); }
    if ("pin" in d) { E.inicio = el.value; fora = arruma(E); }
    else if ("np" in d) { E.etapas[+d.np] = passo(el.value); fora = arruma(E); }
    else if ("npr" in d) { E.etapas[+d.npr].preset = el.value || undefined; delete E.etapas[+d.npr].params; }
    else if ("padd" in d) { if (!el.value) return; E.etapas.push(passo(el.value)); }
    else if ("pp" in d) { const v = lePar(el); if (v === null) return; const s = E.etapas[+d.pp]; s.params = {...s.params, [d.id]: v}; }
    else if ("adv" in d) MT.adv = el.checked;
    else return;
    const msg = fora.length ? {ok: false, txt: tx("pl.dropped", {l: fora.join(", ")})} : null;
    if (noTP) { TP.msg = msg; return pintaTP(); }
    MT.msg = msg; render(true);
  });
  // Compare: one project, one line per run (project\\runs\\preset) plus its current result
  const CMP = {k: null, R: null}, TS = {c: new Set(), p: new Set()};
  const testaveis = () => cenas().filter(s => !s.externo && s.frames >= 3);
  const cmpK = () => { const q = pq(), k = q.get("g") + "/" + q.get("n"), L = testaveis(); return (L.find(s => key(s) === k) || L.find(s => (s.versoes || []).length) || L[0]); };
  function comparacao() {
    const L = testaveis(), s = cmpK();
    if (!s) return "";
    const R = CMP.k === key(s) ? CMP.R : null, rows = R?.runs || [], frac = x => x.registered != null && x.frames ? x.registered / x.frames : null;
    const melhor = f => { const v = rows.map(f).filter(x => x != null); return v.length > 1 ? Math.max(...v) : null; }, bP = melhor(x => x.psnr), bR = melhor(frac);
    const n = (x, d = 0) => x == null ? "—" : fmt(x, d);
    const linha = x => { const j = x.job, st = j ? j.status : x.sfm === "fail" || x.train === "fail" ? "falhou" : x.train === "ok" ? "ok" : "";
      return `<tr><td class="q"><b>${x.base ? t("m.current") : esc(x.preset)}</b>${x.base ? `<small>${t("m.currentsub")}</small>` : `<small>${[st && t("job." + st), j?.espera && espera(j.espera), x.iters && x.iters !== 7000 && fmt(x.iters) + " it"].filter(Boolean).join(" · ")}</small>`}${x.erro ? `<small class="err">${esc(x.erro)}</small>` : ""}</td>
        <td class="${bR != null && frac(x) === bR ? "best" : ""}">${n(x.registered)}/${n(x.frames)}</td><td>${n(x.points)}</td><td>${n(x.reproj, 2)}</td><td class="${bP != null && x.psnr === bP ? "best" : ""}">${n(x.psnr, 2)}</td><td>${x.ply_mb != null ? fmt(x.ply_mb) + " MB" : "—"}</td><td>${dur(x.sfm_s)}</td><td>${dur(x.train_s)}</td>
        <td class="a">${x.ply ? `<a class="b sm" href="#viewer?${esc(qgn(s))}&m=splat&ply=${esc(encodeURIComponent(x.ply))}">${t("pj.t_viewer")}</a>` : ""}${j?.id ? `<button class="b sm g err" data-cancel="${esc(j.id)}">${t("q.cancel")}</button>` : ""}</td></tr>`; };
    return `<div class="grupo" id="cmp"><div class="kv"><span class="lbl">${t("m.compare")}</span><select class="ord" data-cmp aria-label="${esc(t("col.project"))}">${L.map(x => `<option value="${esc(key(x))}"${x === s ? " selected" : ""}>${esc(x.titulo || x.name)}</option>`).join("")}</select></div>
      ${R?.error ? `<div class="warn">${esc(R.error)}</div>` : !R ? `<div class="vazio">${t("loading")}</div>` : `<div class="tw cmp"><table><thead><tr><th>${t("m.c_run")}</th><th>${t("m.c_reg")}</th><th>${t("m.c_pts")}</th><th>${t("m.c_rep")}</th><th>PSNR</th><th>PLY</th><th>${t("step.colmap")}</th><th>${t("step.lichtfeld")}</th><th></th></tr></thead><tbody>${rows.map(linha).join("")}</tbody></table></div>
        <div class="sub cmpn">${rows.length > 1 ? t("m.best") : t("m.noruns")}</div>`}</div>`;
  }
  async function carregaMet() {
    const s = cmpK();
    const [p, r] = await Promise.all([P.get("/api/presets").catch(() => PR || {presets: []}), s ? P.get(`/api/runs?${qgn(s)}`).catch(x => ({error: x.message})) : null]);
    PR = p; if (s) { CMP.k = key(s); CMP.R = r; }
    render();
  }
  const dlg = (tit, corpo, larg = 560) => { $("ov").onclick = null; $("ov").innerHTML = `<div class="fundo" data-fecha></div><div class="dlg pjd" role="dialog" aria-modal="true" aria-label="${esc(tit)}" style="--dw:${larg}px"><div class="ph"><b class="dt">${esc(tit)}</b><button class="x" data-fecha aria-label="${esc(t("close"))}">${ic("x")}</button></div>${corpo}</div>`; };
  function dlgPresets() {
    dlg(tx("m.edit"), `<p class="sub">${t("m.edithelp")}</p><textarea class="inp pjson" id="pjson" spellcheck="false" aria-label="presets.json">${esc(JSON.stringify(PR?.presets || [], null, 1))}</textarea>
      <div class="warn" id="pjerr" role="alert" hidden></div><div class="act"><button class="b" data-fecha>${t("cancel")}</button><button class="b p" data-psalva>${t("k.save")}</button></div>`, 820);
    $("pjson").focus(); $("pjson").setSelectionRange(0, 0); $("pjson").scrollTop = 0;
  }
  const salvaPresets = async lista => { await P.api("/api/presets", JSON.stringify(lista)); return carregaMet(); };
  function dlgTestes() {
    const s0 = cmpK(); if (!TS.c.size && s0 && pq().get("g")) TS.c.add(key(s0));
    const op = (a, k, tit, d, off) => `<label class="tst"><input type="checkbox" data-ts="${a}" value="${esc(k)}" ${TS[a].has(k) ? "checked" : ""} ${off ? "disabled" : ""}><span><b>${esc(tit)}</b><small>${d}</small></span></label>`;
    dlg(tx("m.queuetests"), `<p class="sub">${t("m.testhelp")}</p><div class="duas"><div><span class="lbl">${t("nav.projects")}</span><div class="lista">${testaveis().map(s => op("c", key(s), s.titulo || s.name, s.registered != null ? t("photos_reg", {reg: fmt(s.registered), n: s.frames}) : t("photos", {n: s.frames}))).join("")}</div></div>
      <div><span class="lbl">${t("m.presets")}</span><div class="lista">${(PR?.presets || []).map(p => op("p", p.nome, p.nome, PR.sem_script?.[p.nome] ? t("m.noscript") : PR.faltando?.[p.nome]?.length ? t("m.waitsonnx") : esc(p.descricao || ""), PR.sem_script?.[p.nome])).join("")}</div></div></div>
      <div class="act"><button class="b" data-fecha>${t("cancel")}</button><button class="b p" data-tsenvia></button></div>`, 820);
    contaTestes();
  }
  function contaTestes() { const n = TS.c.size * TS.p.size, b = document.querySelector("[data-tsenvia]"); b.disabled = !n; b.textContent = n ? tx("m.queuen", {n}) : tx("m.pick"); }

  // ---- Knowledge
  function saber() {
    const L = cenas().filter(s => s.psnr != null).sort((a, b) => b.psnr - a.psnr), best = L[0];
    const win = best ? `<div class="card win"><span class="lbl">${t("k.best")}</span><b class="big">${fmt(best.psnr, 2)}<small style="font-size:18px"> dB</small></b>
      <div class="sub">${esc(best.titulo || best.name)}</div>${best.gerador ? `<div class="kv" style="margin-top:12px"><span>${esc(best.gerador)}</span></div>` : ""}
      ${L[1] ? `<div class="kv" style="margin-top:10px"><span>${t("k.next")}</span><b>${esc(L[1].titulo || L[1].name)} · ${fmt(L[1].psnr, 2)} dB</b></div>` : ""}</div>`
      : `<div class="card"><span class="lbl">${t("k.best")}</span><div class="sub" style="margin-top:8px">${t("k.nobest")}</div></div>`;
    const ests = PL?.estados || [];
    const est = ests.map(e => { const its = e.secoes.flatMap(x => x.itens).filter(i => i.estado !== "descartado"), f = its.filter(i => i.estado === "feito").length;
      return `<a class="esq" href="#plan?s=${encodeURIComponent(e.subprojeto)}"><div class="nm"><b>${esc(e.titulo.replace(/^Estado\s*[—-]\s*/, ""))}</b><small>${esc(e.atualizado || "")}</small></div><div class="pb"><i style="width:${its.length ? Math.round(100 * f / its.length) : 0}%"></i></div><span class="num">${f}/${its.length}</span></a>`; }).join("");
    const docs = (PL?.docs || []).slice(0, 14).map(d => `<a href="#docs?p=${encodeURIComponent(d.p)}"><span>${esc(d.nome)}</span><small>${esc(GRUPO[d.grupo] ? tx(GRUPO[d.grupo]) : d.grupo)}</small></a>`).join("");
    return `${barra([[null, t("nav.knowledge")]], abasK("knowledge"))}
      <div class="sbg">${win}<div class="card" style="grid-column:span 2"><span class="lbl">${t("k.studies")}</span>${PL ? est || `<div class="sub" style="margin-top:8px">${t("k.nostudies")}</div>` : `<div class="sub">${t("loading")}</div>`}</div></div>
      ${perguntar()}<div class="fq">${licoesCard()}${papersCard()}</div>
      <div class="card docs"><div class="kv"><span class="lbl">${t("k.docs")}</span><a class="lbl" href="#docs">${t("k.alldocs")}</a></div>${docs}</div>`;
  }
  const GRUPO = {"*.md": "k.g_root", "*/docs/*.md": "k.g_docs", "*/_trabalho/E*/README.md": "k.g_exp", "newsletter/*.md": "k.g_news", "*/docs/historico/*.md": "k.g_hist"};
  // Plan: the estado.md of each study. The text comes from the file, in the language it was written in.
  const DC = {};  // documents already read: path -> html
  const tam = b => b == null ? "…" : b < 1e6 ? `${fmt(b / 1e3)} kB` : b < 1e9 ? `${fmt(b / 1e6)} MB` : `${fmt(b / 1e9, 1)} GB`;
  const plE = () => { const L = PL?.estados || [], k = pq().get("s") || localStorage.getItem("pl_sub"); return L.find(e => e.subprojeto === k) || L[0]; };
  const PIN = {feito: "ok", rodando: "r", falhou: "x"};
  function plano() {
    const E = plE(), topo = barra([["#knowledge", t("nav.knowledge")], [null, t("k.plan")]], abasK("plan"));
    if (!PL) return topo + `<div class="vazio">${t("loading")}</div>`;
    if (!E) return topo + `<div class="vazio">${t("k.nostudies")}</div>`;
    // escape, then `code` (with the size on disk) and **bold**
    const f = (x, z = true) => esc(x).replace(/`([^`]+)`/g, (_, c) => { const k = c.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&"), d = E.tamanhos[k];
      return `<code title="${d ? esc(d.abs) : ""}">${c}</code>${d && z ? `<span class="tam ${d.existe ? "" : "nao"}">${d.existe ? tam(d.bytes) : t("k.missing")}</span>` : ""}`; }).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
    const sec = (...n) => E.secoes.find(s => n.some(x => s.titulo.toLowerCase().startsWith(x)));
    const st = e => e === "nota" ? "" : `<span class="pst ${PIN[e] || ""}">${t("k.s." + e.replace(" ", "_"))}</span>`;
    const campos = c => Object.keys(c).length ? `<dl class="campos">${Object.entries(c).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${f(v)}</dd>`).join("")}</dl>` : "";
    const itens = (L, vazio) => !L?.length ? `<div class="sub">${vazio}</div>` : L.map(i => Object.keys(i.campos).length
      ? `<details class="pit ${i.estado === "descartado" ? "off" : ""}" data-dk="${esc(i.texto.slice(0, 60))}"><summary><span class="nm">${f(i.texto)}</span>${st(i.estado)}</summary>${campos(i.campos)}</details>` : `<div class="pit ${i.estado === "descartado" ? "off" : ""}"><span class="nm">${f(i.texto)}</span>${st(i.estado)}</div>`).join("");
    const tabela = x => { const io = x.cab.findIndex(c => /onde/i.test(c));
      return `<div class="tw"><table><thead><tr>${x.cab.map(c => `<th>${esc(c)}</th>`).join("")}${io >= 0 ? `<th>${t("k.disk")}</th>` : ""}</tr></thead><tbody>${x.linhas.map(l => { const d = io >= 0 && E.tamanhos[(l[io]?.match(/`([^`]+)`/) || [])[1]];
        return `<tr>${l.map(c => `<td>${f(c, false)}</td>`).join("")}${io >= 0 ? `<td>${d?.existe ? tam(d.bytes) : "—"}</td>` : ""}</tr>`; }).join("")}</tbody></table></div>`; };
    const card = (tit, corpo) => `<section class="card pls"><h2>${tit}</h2>${corpo}</section>`;
    const velho = E.idade_h > 12, px = sec("próximos", "proximos"), et = sec("etapas"), kn = sec("conhecimento"), fer = sec("ferramentas"), G = new Map();
    for (const i of et?.itens || []) G.set(i.grupo, [...(G.get(i.grupo) || []), i]);
    const tent = PL.docs.find(d => d.nome === "tentativas.md" && d.p.startsWith(E.subprojeto + "/"));
    const fixas = ["agora", "em teste", "próximos", "proximos", "etapas", "ferramentas", "conhecimento"];
    const extra = E.secoes.filter(s => !fixas.some(x => s.titulo.toLowerCase().startsWith(x)));
    const saber1 = i => { const m = i.texto.match(/^\*\*([^*]+)\*\*\s*·\s*(.*)$/s), fo = (i.campos.fonte || "").match(/`([^`]+)`/);
      return `<div class="met kn ${i.estado === "descartado" ? "off" : ""}"><div class="h"><b>${esc(m ? m[1] : "")}</b>${i.estado === "nota" ? "" : `<span class="pst ${PIN[i.estado] || ""}">${t("k.v." + i.estado.replace(" ", "_"))}</span>`}</div><div class="sub">${f(m ? m[2] : i.texto, false)}</div>${i.campos.medida ? `<div class="ev2">${f(i.campos.medida, false)}</div>` : ""}${fo ? `<div class="ft"><a href="#docs?p=${encodeURIComponent(E.subprojeto + "/" + fo[1].replace(/\\/g, "/"))}">${t("k.source")}</a></div>` : ""}</div>`; };
    return `${topo}<div class="flt">${PL.estados.map(e => `<button class="${e === E ? "on" : ""}" data-sub="${esc(e.subprojeto)}">${esc(e.subprojeto)}</button>`).join("")}</div>
      <div><h2 class="plt">${esc(E.titulo.replace(/^Estado\s*[—-]\s*/, ""))}</h2><div class="sub">${esc(E.atualizado || "")} ${E.idade_h == null ? "" : `· <span class="${velho ? "velho" : ""}">${t(velho ? "k.stale" : "k.age", {t: rel(Date.now() / 1000 - E.idade_h * 3600)})}</span>`} · <code>${esc(E.arquivo)}</code></div></div>
      ${sec("agora") ? card(t("k.now"), itens(sec("agora").itens, t("k.nothing"))) : ""}
      ${extra.map(s => card(esc(s.titulo), (s.tabela ? tabela(s.tabela) : "") + (s.itens.length ? itens(s.itens) : "") + (s.texto.length ? `<div class="sub ptx">${s.texto.map(x => f(x)).join("<br>")}</div>` : ""))).join("")}
      <div class="fq">${card(t("k.testing"), itens(sec("em teste")?.itens, t("k.nothing")))}${card(t("k.nextsteps"), px?.itens.length ? `<ol class="passos">${px.itens.map(i => `<li>${f(i.texto)}</li>`).join("")}</ol>` : `<div class="sub">${t("k.nothing")}</div>`)}</div>
      ${G.size ? card(t("k.stages"), [...G].map(([g, L]) => { const n = L.filter(i => i.estado === "feito").length; return `<div class="esq"><div class="nm"><b>${esc(g || "")}</b></div><div class="pb"><i style="width:${Math.round(100 * n / L.length)}%"></i></div><span class="num">${n}/${L.length}</span></div>${itens(L)}`; }).join("")) : ""}
      ${kn?.itens.length ? `<section class="grupo"><h2 class="plt">${t("k.known")}</h2><div class="mets kns">${kn.itens.map(saber1).join("")}</div></section>` : ""}
      ${fer?.tabela ? card(t("k.tools"), tabela(fer.tabela)) : ""}
      ${tent ? card(t("k.attempts"), `<article class="md">${DC[tent.p] ?? t("loading")}</article>`) : ""}`;
  }
  function docs() {
    const p = pq().get("p"), L = PL?.docs || [], G = new Map(), d = L.find(x => x.p === p);
    for (const x of L) G.set(x.grupo, [...(G.get(x.grupo) || []), x]);
    return `${barra([["#knowledge", t("nav.knowledge")], [p ? "#docs" : null, t("k.docs")], ...(p ? [[null, esc(d?.nome || p.split("/").pop())]] : [])], abasK("docs"))}
      ${!PL ? `<div class="vazio">${t("loading")}</div>` : `<div class="dcs ${p ? "ab" : ""}"><nav class="dl" aria-label="${esc(t("k.docs"))}">${[...G].map(([g, v]) => `<span class="lbl">${esc(GRUPO[g] ? tx(GRUPO[g]) : g)}</span>${v.map(x => `<a href="#docs?p=${encodeURIComponent(x.p)}"${x.p === p ? ' class="on" aria-current="page"' : ""}>${esc(x.nome)}<small>${esc(x.p.split("/").slice(0, -1).join(" / "))}</small></a>`).join("")}`).join("") || `<div class="sub">${t("k.nodocs")}</div>`}</nav>
        <article class="card md">${p ? `<p class="sub cam">${esc(PL.raiz)}\\${esc(p.replace(/\//g, "\\"))}</p>${DC[p] ?? t("loading")}` : `<div class="sub">${t("k.pickdoc")}</div>`}</article></div>`}`;
  }
  async function abreDoc(p) {
    try {
      const j = await P.get("/api/doc?p=" + encodeURIComponent(p)); if (j.error) throw new Error(j.error);
      const e = document.createElement("template"); e.innerHTML = j.html;
      const abs = u => decodeURIComponent(new URL(u, "http://x/" + p.split("/").map(encodeURIComponent).join("/")).pathname.slice(1)), rel0 = u => u && !/^([a-z]+:|\/|#)/i.test(u);
      for (const i of e.content.querySelectorAll("img")) { const u = i.getAttribute("src"); if (rel0(u)) i.src = "/file?p=" + encodeURIComponent(PL.raiz + "\\" + abs(u).replace(/\//g, "\\")); }  // path relative to the .md
      for (const a of e.content.querySelectorAll("a[href]")) { const u = a.getAttribute("href"); if (rel0(u) && /\.md$/i.test(u.split("#")[0])) a.setAttribute("href", "#docs?p=" + encodeURIComponent(abs(u))); else if (/^https?:/.test(u)) { a.target = "_blank"; a.rel = "noopener"; } else a.removeAttribute("href"); }
      DC[p] = e.innerHTML;
    } catch (x) { DC[p] = `<p class="warn">${esc(p)}: ${esc(x.message)}</p>`; }
    render();
  }
  async function carregaPlano() {
    try { PL = await P.get("/api/plano"); } catch (e) { PL ??= {estados: [], docs: []}; }
    render();
    const E = plE(), p = rota() === "docs" ? pq().get("p") : E && PL.docs.find(d => d.nome === "tentativas.md" && d.p.startsWith(E.subprojeto + "/"))?.p;
    if (p) await abreDoc(p);
  }
  const link = (href, txt) => /^(https?:|\/(?!\/)|[a-z]+\.html|#)/.test(href || "") ? `<a href="${esc(href)}"${/^https?:/.test(href) ? ' target="_blank" rel="noopener"' : ""}>${txt}</a>` : `<span>${txt}</span>`;
  function perguntar() {  // Ask: local search with links; a written answer only when a local model is configured
    const h = AK?.hits || [];
    return `<div class="card ask"><form data-ask class="askf"><input class="inp" name="q" value="${esc(AK?.q || "")}" placeholder="${esc(t("k.askph"))}" autocomplete="off"><button class="b p sm">${t("k.ask")}</button></form>
      ${AK === 0 ? `<div class="sub">${t("loading")}</div>` : AK ? `${AK.resposta ? `<div class="resp">${esc(AK.resposta)}</div>` : ""}${AK.erro_modelo ? `<div class="warn">${t("k.llmerr", {e: AK.erro_modelo})}</div>` : ""}
        ${h.length ? h.map((x, i) => `<div class="hit"><span class="ix">${i + 1}</span><div class="nm"><span class="pill">${t("k.src." + x.tipo.replace(" ", "_"))}</span> ${link(x.href, `<b>${esc(x.titulo)}</b>`)}<small>${esc(x.trecho)}</small></div></div>`).join("") : `<div class="sub">${t("k.nohits")}</div>`}
        <div class="lbl" style="margin-top:10px">${AK.modelo ? t("k.withllm", {m: AK.modelo}) : t("k.nollm")}</div>` : `<div class="lbl">${t("k.askhint")}</div>`}</div>`;
  }
  function licoesCard() {
    const L = LI?.licoes || [], ed = LI?.edita, x = ed && L.find(l => l.id === ed) || {};
    const ops = cenas().filter(s => !s.externo).map(s => `<option value="${esc(key(s))}"${x.g && x.n && key(s) === x.g + "/" + x.n ? " selected" : ""}>${esc(s.titulo || s.name)}</option>`).join("");
    const form = LI?.form ? `<form data-licao class="lf"><input type="hidden" name="lid" value="${esc(x.id || "")}"><textarea class="inp" name="texto" rows="3" required placeholder="${esc(t("k.lessonph"))}">${esc(x.texto || "")}</textarea>
      <select name="proj" class="inp"><option value="">${t("k.noproject")}</option>${ops}</select><input class="inp" name="prova" value="${esc(x.prova || "")}" placeholder="${esc(t("k.evidenceph"))}">
      <div style="display:flex;gap:8px"><button class="b p sm">${t("k.save")}</button><button type="button" class="b sm g" data-lform="0">${t("cancel")}</button></div></form>` : "";
    return `<div class="card"><div class="kv"><span class="lbl">${t("k.lessons")}</span>${LI?.form ? "" : `<button class="b sm" data-lform="1">+ ${t("k.addlesson")}</button>`}</div>${form}
      ${LI ? L.map(l => `<div class="lic1"><div class="nm"><b>${esc(l.texto)}</b><small>${[l.n && link(`#project?g=${encodeURIComponent(l.g)}&n=${encodeURIComponent(l.n)}`, esc(l.n)), l.prova && link(l.prova, t("k.evidence")), esc(l.autor && l.autor !== "app" ? l.autor : ""), rel(l.criado)].filter(Boolean).join(" · ")}</small></div>
        <button class="xx" data-ledit="${esc(l.id)}" title="${esc(t("k.edit"))}" aria-label="${esc(t("k.edit"))}">${ic("lapis")}</button><button class="xx" data-ldel="${esc(l.id)}" title="${esc(t("k.delete"))}" aria-label="${esc(t("k.delete"))}">${ic("x")}</button></div>`).join("") || `<div class="sub">${t("k.nolessons")}</div>` : `<div class="sub">${t("loading")}</div>`}</div>`;
  }
  function papersCard() {
    const L = PA?.papers || [], st = PA?.status || [];
    const um = p => `<div class="pap"><div class="nm">${link(p.url, `<b>${esc(p.titulo)}</b>`)}<small>${[p.id.startsWith("u") ? "" : "arXiv " + esc(p.id), esc(p.data || ""), esc((p.autores || []).slice(0, 2).join(", "))].filter(Boolean).join(" · ")}</small>
      ${p.nota ? `<small class="nt">${esc(p.nota)}</small>` : ""}</div><select class="inp st" data-pst="${esc(p.id)}">${st.map(s => `<option value="${s}"${s === p.status ? " selected" : ""}>${t("k.st." + s)}</option>`).join("")}</select>
      <button class="xx" data-pnota="${esc(p.id)}" title="${esc(t("k.note"))}" aria-label="${esc(t("k.note"))}">${ic("lapis")}</button><button class="xx" data-pdel="${esc(p.id)}" title="${esc(t("k.delete"))}" aria-label="${esc(t("k.delete"))}">${ic("x")}</button></div>`;
    const nv = NV === 0 ? `<div class="sub">${t("loading")}</div>` : NV?.erro ? `<div class="warn">${esc(NV.erro)}</div>` : NV ? `<div class="novos"><span class="lbl">${t("k.newfound", {n: NV.papers.length})}</span>${NV.papers.map(p => `<div class="pap"><div class="nm">${link(p.url, `<b>${esc(p.titulo)}</b>`)}<small>${esc(p.data)} · arXiv ${esc(p.id)}</small></div><button class="b sm" data-padd="${esc(p.id)}">+ ${t("k.watch")}</button></div>`).join("")}</div>` : "";
    return `<div class="card"><div class="kv"><span class="lbl">${t("k.papers")}</span><button class="b sm" data-novos>${t("k.findnew")}</button></div>
      <form data-paper class="askf"><input class="inp" name="ref" placeholder="${esc(t("k.paperph"))}" autocomplete="off"><button class="b sm">${t("k.add")}</button></form>
      ${nv}${PA ? L.map(um).join("") || `<div class="sub">${t("k.nopapers")}</div>` : `<div class="sub">${t("loading")}</div>`}</div>`;
  }

  // ---- Agents (MCP)
  function agentes() {
    if (!AG) return `<div class="hd"><div><h1>${t("nav.agents")}</h1></div></div><div class="vazio">${t("loading")}</div>`;
    const url = AG.url.replace(/:\d+\//, `:${location.port || 80}/`), cfg = JSON.stringify({mcpServers: {splatcaster: {type: "http", url}}}, null, 2);
    const TIPO = {read: ["ok", "a.read"], run: ["ex", "a.run"], stop: ["no", "a.stop"]};
    return `<div class="hd"><div><span class="lbl">${t("a.summary", {url: url.replace(/^https?:\/\//, "")})}</span><h1>${t("nav.agents")}</h1></div></div>
      ${terminalCard()}
      ${MD ? `<div class="fq">${modeloCard()}${chatCard()}</div>` : ""}
      <div class="fq"><div class="card"><span class="lbl">${t("a.connect")}</span><div class="sub" style="margin:8px 0">${t("a.connecttxt")}</div>
        <pre class="cfg" id="mcpcfg">${esc(cfg)}</pre><div style="display:flex;gap:8px;flex-wrap:wrap"><button class="b sm p" data-copia="mcpcfg">${t("a.copy")}</button></div>
        <pre class="cfg" id="mcpcli">claude mcp add --transport http splatcaster ${esc(url)}</pre><button class="b sm" data-copia="mcpcli">${t("a.copy")}</button>
        <div class="lbl" style="margin-top:12px">${t("a.versions", {v: AG.versoes.join(", ")})}</div></div>
      <div class="card"><span class="lbl">${t("a.tools", {n: AG.tools.length})}</span>${AG.tools.map(f => `<div class="rg"><span><b>${esc(f.title)}</b> <small class="lbl">${esc(f.name)}</small></span><span class="pill ${TIPO[f.tipo][0]}">${t(TIPO[f.tipo][1])}</span></div>`).join("")}
        <div class="sub" style="margin-top:10px">${t("a.rules")}</div></div></div>
      <div class="card"><span class="lbl">${t("a.log")}</span>${AG.log.length ? AG.log.map(l => `<div class="hq"><span class="dot ${l.ok ? "" : "s"}"></span><b>${esc(l.tool)}</b><span class="sub">${esc(l.cliente)}</span>
        <span class="rs ${l.ok ? "ok" : "fail"}" title="${esc(l.erro || "")}">${l.ok ? "ok" : esc((l.erro || "").slice(0, 60))}</span><span class="lbl">${esc(JSON.stringify(l.args).slice(0, 80))}</span><span class="lbl">${hm(l.t)}</span></div>`).join("") : `<div class="sub" style="margin-top:10px">${t("a.nolog")}</div>`}</div>`;
  }

  // ---- Terminal: the official Claude Code of this PC, unmodified, in the person's own account (terminal.py)
  const TM = {el: null, x: null, fit: null, vivo: false, fila: Promise.resolve(), erro: ""};  // the terminal element survives the redraws of the page
  function terminalCard() {
    const s = AG.terminal; if (!s) return "";
    const falta = !s.programa ? `<div class="warn">${t("c.noclaude")} <a href="https://code.claude.com/docs/en/setup" target="_blank" rel="noopener">code.claude.com/docs/en/setup</a></div>`
      : !s.pty ? `<div class="warn">${t("c.nopty")}</div><pre class="cfg">python -m pip install pywinpty</pre>` : "";
    return `<div class="card ccard"><div class="cch"><span class="lbl">${t("c.title")}</span>${TM.vivo ? `<button class="b sm" data-tfecha>${t("c.close")}</button>` : ""}</div>
      <div class="sub">${t("c.what")}</div>
      ${falta || (TM.vivo ? `<div id="ccterm"></div>` : `<button class="b p" data-tabre>${t(s.aberto ? "c.back" : "c.open")}</button>`)}
      ${TM.erro ? `<div class="warn">${esc(TM.erro)}</div>` : ""}<div class="sub ccn">${t("c.note")}</div></div>`;
  }
  const carrega = (tag, o) => new Promise((ok, no) => document.head.append(Object.assign(document.createElement(tag), o, {onload: ok, onerror: () => no(new Error(o.src || o.href))})));
  const tpost = (a, d) => P.api("/api/terminal/" + a, JSON.stringify(d || {}));
  function encaixa() {  // after a redraw: puts the terminal back in its slot and keeps the focus
    const c = $("ccterm"); if (!c || !TM.el || c.contains(TM.el)) return;
    c.append(TM.el); TM.fit.fit(); if (TM.foco) TM.x.focus();
  }
  async function abreTerminal() {
    TM.erro = "";
    try {
      if (!window.Terminal) await Promise.all([carrega("link", {rel: "stylesheet", href: "vendor/xterm/xterm.css"}), carrega("script", {src: "vendor/xterm/xterm.js"}), carrega("script", {src: "vendor/xterm/addon-fit.js"})]);
      TM.x?.dispose(); TM.el = document.createElement("div"); TM.el.className = "ccx";
      const x = TM.x = new Terminal({fontFamily: getComputedStyle(document.body).getPropertyValue("--mono"), fontSize: 13, cursorBlink: true, theme: {background: "#050505"}});
      TM.fit = new FitAddon.FitAddon(); x.loadAddon(TM.fit);
      TM.vivo = true; TM.foco = true; render(true); $("ccterm").append(TM.el); x.open(TM.el); TM.fit.fit(); x.focus();
      TM.el.addEventListener("focusin", () => { TM.foco = true; });
      TM.el.addEventListener("keydown", e => e.stopPropagation());  // Ctrl+K and Esc belong to the program in the terminal
      const manda = (a, d) => { TM.fila = TM.fila.then(() => tpost(a, d)).catch(() => {}); };  // one at a time: the keys arrive in order
      x.attachCustomKeyEventHandler(e => {  // Ctrl+V pastes text; Ctrl+C copies when there is a selection, else goes to the program
        if (!e.ctrlKey || e.altKey) return true;
        if (e.key.toLowerCase() === "v") return false;
        if (e.key.toLowerCase() === "c" && x.hasSelection()) { if (e.type === "keydown") { navigator.clipboard.writeText(x.getSelection()).catch(() => {}); x.clearSelection(); e.preventDefault(); } return false; }
        return true;
      });
      await tpost("abrir", {cols: x.cols, rows: x.rows});
      const r = await fetch("/api/terminal/saida", {method: "POST", headers: {"X-Painel": "1"}});
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      x.onData(d => manda("tecla", {d})); x.onResize(({cols, rows}) => manda("tamanho", {cols, rows}));
      manda("tamanho", {cols: x.cols, rows: x.rows});
      for (const rd = r.body.getReader(); ;) { const {done, value} = await rd.read(); if (done) break; x.write(value); }
    } catch (e) { TM.erro = e.message; }
    TM.vivo = false; try { AG = await P.get("/api/agentes"); } catch (e) {} render(true);
  }
  document.addEventListener("pointerdown", e => { TM.foco = !!TM.el?.contains(e.target); }, true);
  addEventListener("resize", () => { if ($("ccterm") && TM.el?.isConnected) TM.fit.fit(); });

  function modeloCard() {  // any OpenAI-compatible server: local (Ollama, LM Studio, llama.cpp, vLLM) or a cloud endpoint
    const pv = MD.provedores.find(p => p.url && MD.url && MD.url.startsWith(p.url))?.id || (MD.url ? "outro" : MD.provedores[0].id);
    return `<div class="card"><span class="lbl">${t("m.title")}</span><div class="sub" style="margin:8px 0">${t("m.txt")}</div>
      <form data-modelo class="lf">
        <label class="lbl">${t("m.provider")}</label><select class="inp" name="prov">${MD.provedores.map(p => `<option value="${esc(p.id)}" data-url="${esc(p.url)}"${p.id === pv ? " selected" : ""}>${esc(p.nome)}</option>`).join("")}</select>
        <label class="lbl">${t("m.url")}</label><input class="inp" name="url" value="${esc(MD.url || MD.provedores.find(p => p.id === pv)?.url || "")}" placeholder="https://…/v1" autocomplete="off">
        <label class="lbl">${t("m.model")}</label><div style="display:flex;gap:8px"><input class="inp" name="model" list="mdlista" value="${esc(MD.model || "")}" placeholder="${esc(t("m.modelph"))}" autocomplete="off" style="flex:1"><button type="button" class="b sm" data-mlista>${t("m.list")}</button></div>
        <datalist id="mdlista">${(MD.lista || []).map(m => `<option value="${esc(m)}">`).join("")}</datalist>
        <label class="lbl">${t("m.key")}</label><input class="inp" name="key" type="password" placeholder="${esc(MD.tem_chave ? t("m.keysaved") : t("m.keyopt"))}" autocomplete="off">
        <label class="mck"><input type="checkbox" name="pode_mudar"${MD.pode_mudar ? " checked" : ""}> ${t("m.canrun")}</label>
        <label class="mck"><input type="checkbox" name="pode_cancelar"${MD.pode_cancelar ? " checked" : ""}> ${t("m.canstop")}</label>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px"><button class="b p sm">${t("k.save")}</button><button type="button" class="b sm" data-mteste>${t("m.test")}</button>
          ${MD.tem_chave ? `<button type="button" class="b sm" data-mchave>${t("m.delkey")}</button>` : ""}</div>
        ${MD.msg ? `<div class="${MD.msg.ok ? "sub" : "warn"}" style="margin-top:8px">${esc(MD.msg.txt)}</div>` : ""}
      </form><div class="sub" style="margin-top:10px">${t("m.keynote")}</div></div>`;
  }
  function chatCard() {
    const acao = a => `<span class="pill ${a.ok ? "ok" : "no"}" title="${esc(a.erro || JSON.stringify(a.args))}">${esc(a.tool)}${a.ok ? "" : " ✕"}</span>`;
    return `<div class="card"><span class="lbl">${t("m.chat")}${MD.model ? " · " + esc(MD.model) : ""}</span>
      <div class="chat">${CH.length ? CH.map(m => `<div class="msg ${m.role === "user" ? "eu" : ""}">${m.acoes?.length ? `<div class="acs">${m.acoes.map(acao).join("")}</div>` : ""}<div>${esc(m.content)}</div></div>`).join("")
        : `<div class="sub">${MD.url ? t("m.chathint") : t("m.nomodel")}</div>`}${CHo ? `<div class="msg"><div class="sub">${t("m.thinking")}</div></div>` : ""}</div>
      <form data-chat class="askf"><input class="inp" name="q" placeholder="${esc(t("m.chatph"))}" autocomplete="off"${MD.url ? "" : " disabled"}><button class="b p sm"${MD.url && !CHo ? "" : " disabled"}>${t("m.send")}</button></form>
      <div class="sub" style="margin-top:8px">${t("m.tools", {n: MD.tools.length})}</div></div>`;
  }

  // ---- Settings. Every control saves at once; the server keeps the values in ajustes.json, and the queue and the trainer read them there
  let AJ = null, AJm = null, AJantes = null;  // answer of /api/ajustes, message, values before "Restore defaults"
  async function salvaAj(d, foco, undo) {
    try { AJ = await P.api("/api/ajustes", JSON.stringify(d)); AJm = {ok: true, txt: t("aj.saved")}; AJantes = undo || null; }
    catch (x) { AJm = {ok: false, txt: t("aj.notsaved", {e: x.message})}; }
    render(true); foco && $(foco)?.focus({preventScroll: true});
  }
  function painelAj() {
    if (!AJ || AJ.erro) return `<div class="card">${t(AJ ? "aj.noload" : "loading")}${AJ ? ` <button class="b sm" data-ajload>${t("aj.retry")}</button>` : ""}</div>`;
    const v = AJ.valores, gpu = A?.gpu, G = x => fmt(x / 1024, 1);
    const linha = (k, ctl, h) => `<div class="aj"><div><label for="aj_${k}">${t("aj." + k)}</label><small id="ajh_${k}">${h || t("aj." + k + "_h")}</small></div>${ctl}</div>`;
    const at = k => `id="aj_${k}" name="${k}" aria-describedby="ajh_${k}"`;
    const liga = k => linha(k, `<input type="checkbox" role="switch" class="swi" ${at(k)}${v[k] ? " checked" : ""}>`);
    const lista = (k, L, h) => linha(k, `<select class="inp" ${at(k)}>${L.some(x => x[0] === v[k]) ? "" : `<option selected value="${esc(v[k])}">${esc(v[k])}</option>`}${L.map(([x, n]) => `<option value="${x}"${x === v[k] ? " selected" : ""}>${esc(n)}</option>`).join("")}</select>`, h);
    const num = (k, val, min, max, step, un, h) => linha(k, `<span class="un"><input class="inp" type="number" required ${at(k)} value="${val}" min="${min}" max="${max}" step="${step}"><span>${un}</span></span>`, h);
    const aviso = x => `<div class="warn">${t(x)}</div>`;
    const th = [2, 4, 6, 8, 12, 16, 24, 32, 64].filter(n => n < AJ.cpu);
    const sec = k => `class="card${pq().get("s") === k ? " alvo" : ""}" id="aj-${k}" tabindex="-1"`;  // from the link: the mark stays after a poll redraw
    return `<form data-ajf onsubmit="return false" class="ajs"><div>
      <section ${sec("rules")} aria-labelledby="ajt_r"><h2 id="ajt_r">${t("aj.rules")}</h2>
        ${liga("gpu_um")}${v.gpu_um ? "" : aviso("aj.gpu_um_w")}
        ${lista("sift_gpu", [[false, "CPU"], [true, "GPU"]])}${v.sift_gpu ? aviso("aj.sift_gpu_w") : ""}
        <div class="aj"><div><b>${t("aj.poses")}</b><small>${t("aj.poses_h")}</small></div><span class="sub">${t("rule.always")}</span></div></section>
      <section ${sec("viewport")} aria-labelledby="ajt_v"><h2 id="ajt_v">${t("aj.viewport")}</h2>
        ${lista("vw_controle", Object.entries(Camera3D.SCHEMES.schemes).map(([k, s]) => [k, s.label.split(" (")[0]]))}
        ${num("vw_fov", v.vw_fov, 20, 100, 1, "°")}
        ${lista("vw_res", [100, 75, 50].map(n => [n, n + " %"]))}
        ${lista("vw_fundo", ["black", "gray", "white"].map(c => [c, t("aj.bg_" + c)]))}</section></div>
      <section ${sec("memory")} aria-labelledby="ajt_m"><h2 id="ajt_m">${t("aj.hardware")}</h2>
        <div class="aj"><div><b>${t("aj.card")}</b><small>${gpu ? t("aj.card_h", {used: G(gpu.mem_mb), total: G(gpu.mem_total_mb)}) : t(A ? "aj.nocard" : "loading")}</small></div><span class="sub">${gpu ? esc(gpu.nome.replace(/^NVIDIA (GeForce )?/, "")) : "—"}</span></div>
        ${lista("threads", [[0, t("aj.allthreads", {n: AJ.cpu})], ...th.map(n => [n, String(n)])])}
        ${num("vram_mb", (v.vram_mb / 1024).toFixed(1), 0, gpu ? (gpu.mem_total_mb / 1024).toFixed(1) : 192, .1, "GB")}
        ${liga("vram_espera")}${v.vram_espera && gpu && v.vram_mb > gpu.mem_total_mb ? aviso("aj.vram_never") : ""}
        ${lista("max_px", [1200, 1600, 2400, 3200, 4096].map(n => [n, n + " px"]))}
        ${liga("cache_ram")}</section></form>`;
  }
  function ajustes() {
    const d = new Date(2026, 11, 14, 1, 12) / 1000;
    return `<div class="hd"><div><h1>${t("nav.settings")}</h1></div><div class="r ajr"><span role="status" class="${AJm?.ok === false ? "err" : "sub"}">${esc(AJm?.txt || "")}</span>
      ${AJantes ? `<button class="b g" data-ajundo id="ajundo">${t("aj.undo")}</button>` : ""}<button class="b" data-ajreset${AJ?.mudados && Object.keys(AJ.mudados).length ? "" : " disabled"}>${t("aj.restore")}</button></div></div>
      ${painelAj()}
      <div class="ajg"><div class="card"><span class="lbl">${t("s.ui")}</span>
        ${Object.entries(LANGS).map(([c, n]) => `<button class="lg2 ${c === lang ? "on" : ""}" data-lang="${c}"><span class="rd ${c === lang ? "on" : ""}"></span><span class="nm"><b>${n}</b><small>${c}${c === "en" ? " · " + t("s.builtin") : ""}</small></span></button>`).join("")}
        <div class="nota">${t("s.addpack")}</div></div>
      <div class="card"><span class="lbl">${t("s.formats")}</span>
        <div class="fm"><span>${t("s.numbers")}</span><b>${fmt(23.67, 2)} dB · ${fmt(1024)}</b><span class="sub">Intl.NumberFormat</span></div>
        <div class="fm"><span>${t("s.dates")}</span><b>${new Intl.DateTimeFormat(lang, {dateStyle: "short", timeStyle: "short"}).format(d * 1000)}</b><span class="sub">Intl.DateTimeFormat</span></div>
        <div class="fm"><span>${t("s.api")}</span><b>${t("s.english")}</b><span class="sub">${t("s.apisub")}</span></div></div>
      <div class="card"><span class="lbl">${t("su.page")}</span><div class="docs" style="margin-top:6px">
        <a href="#setup"><span>${t("su.page")}</span><small>COLMAP · ffmpeg · LichtFeld / Brush</small></a></div></div></div>`;
  }

  // ---- Project: one page for every project (#project?g=&n=&v=). The 4 steps, the viewer, the trainings, the files.
  // Each training says its type; the type picks the viewer. A new type (plugin) only adds an entry to TIPO.
  const pq = () => new URLSearchParams(location.hash.split("?")[1] || "");
  const qgn = s => `g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}`;
  const pjHref = (s, v) => `#project?${qgn(s)}${v ? "&v=" + encodeURIComponent(v) : ""}`;
  const pjCena = () => { const q = pq(); return acha(q.get("g") + "/" + q.get("n")); };
  const pjVer = s => { const vs = s.versoes || []; return vs.find(x => x.id === pq().get("v")) || vs.find(x => x.id === s.padrao) || vs[0]; };
  const tipo = v => v.html ? "a4d" : "splat";
  const dB = v => !v.html && v.psnr > 0 ? v.psnr : null;  // a 4D version has no PSNR (the study writes 0)
  const vurl = (s, v, m) => `${qgn(s)}&v=${encodeURIComponent(v.id)}${v.ply ? "&ply=" + encodeURIComponent(v.ply) : ""}${m ? "&m=" + m : ""}`;
  const TIPO = {
    splat: {cls: "ok", src: (s, v) => `viewer.html?${vurl(s, v, "splat")}&embed=1`,
      ctl: (s, v) => `<a class="b sm" href="#viewer?${esc(vurl(s, v, "splat"))}">${t("pj.full")}</a>${s.sfm === "ok" ? `<a class="b sm g" href="#viewer?${esc(vurl(s, v, "colmap"))}">${t("pj.poses")}</a>` : ""}`},
    // Any4D: the study's own HTML (player and data inside the file), with its own play bar
    a4d: {cls: "no", src: (s, v) => `viewer.html?${vurl(s, v)}&embed=1`,  // the panel player: layers, appearance, camera, record video
      ctl: (s, v) => `<a class="b sm" href="#viewer?${esc(vurl(s, v))}">${t("pj.full")}</a><a class="b sm g" href="${esc(v.html)}" target="_blank">${t("pj.newtab")}</a>`},
  };
  const PJ = {k: null, aba: null, mod: "", sig: {}, csv: {}};
  const pode = s => !s.deleted && (!s.externo || s.treina);  // a study trains here when it has photos or video on disk
  const semCena = () => !S ? `<div class="vazio">${t("loading")}</div>`
    : `<div class="hd"><div><a class="lbl" href="#projects">${t("nav.projects")}</a><h1>${t("pj.notfound")}</h1></div></div><div class="vazio">${t("pj.notfound_sub")}</div>`;
  // Project | Photos | Viewer: the same three tabs on the three screens of a project
  const abasPj = (s, on) => `<nav class="seg pjn" aria-label="${esc(s.titulo || s.name)}">${[["project", "pj.t_project"], ...(s.externo ? [] : [["photos", "pj.s1"]]), ["viewer", "pj.t_viewer"]].map(([k, x]) =>
    `<a href="#${k}?${esc(k === on ? location.hash.split("?")[1] : qgn(s) + (k === "project" && pq().get("v") ? "&v=" + encodeURIComponent(pq().get("v")) : ""))}"${k === on ? ' class="on" aria-current="page"' : ""}>${t(x)}</a>`).join("")}</nav>`;
  // Photos and Viewer run in a frame. The HTML depends only on the address and the title, so a poll never reloads the frame.
  const QUADRO = {photos: ["fotos.html", "pj.s1"], viewer: ["viewer.html", "pj.t_viewer"]};
  const quadro = k => () => {
    const s = pjCena(); if (!s) return semCena();
    const tit = s.titulo || s.name;
    return `${barra([["#projects", t("nav.projects")], ["#project?" + qgn(s), esc(tit)], [null, t(QUADRO[k][1])]], abasPj(s, k))}
      <iframe class="qf" src="${QUADRO[k][0]}?${esc(location.hash.split("?")[1])}" title="${esc(`${tit} · ${t(QUADRO[k][1])}`)}" allow="fullscreen; clipboard-write"></iframe>`;
  };
  function projeto1() {  // the skeleton: changes only with the project or the open training, so polls never reload the viewer
    const s = pjCena(); if (!s) return semCena();
    const v = pjVer(s), T = v && TIPO[tipo(v)];
    const vis = v ? `<div class="vis" id="pjVis"><div class="vtl"><b title="${esc(v.id)}">${esc(v.id)}</b><span class="pill ${T.cls}">${t("type." + tipo(v))}</span>${v.id === s.padrao ? `<span class="pill">${t(s.fixo ? "pj.default_pill" : "pj.latest_pill")}</span>` : ""}${dB(v) != null ? `<span class="pill">${fmt(dB(v), 2)} dB</span>` : ""}${v.nota ? `<small title="${esc(v.nota)}">${esc(v.nota)}</small>` : ""}</div>
        <iframe src="${esc(T.src(s, v))}" title="${esc(v.id)}" allow="fullscreen"></iframe>
        <div class="ctl">${T.ctl(s, v)}<span class="esp"></span><button class="b sm" data-cheia>${t("pj.fullscreen")}</button></div></div>`
      : `<div class="vis" id="pjVis"><div class="vzv" id="pjNovo"></div></div>`;
    return `${barra([["#projects", t("nav.projects")], [null, esc(s.titulo || s.name)]], abasPj(s, "project"))}<div class="pj"><div class="hd" id="pjHd"></div><div class="etapas" id="pjEt"></div><div class="hero">${vis}<div class="card trs" id="pjTr"></div></div><div id="pjAb"></div></div>`;
  }
  function naoPreset(s, p) {  // why a saved recipe cannot run on this project now
    const J = jobs(s), vem = s.poses !== false || J.some(j => j.etapa === "colmap");
    return PR.sem_script?.[p.nome] ? t("pj.noscript") : PR.faltando?.[p.nome]?.length ? t("pj.missing") : J.some(j => j.preset === p.nome) ? t("pj.inqueue")
      : PR.poses?.includes(p.nome) && !vem ? t("pj.needposes") : PR.db?.includes(p.nome) && !s.db ? t("pj.needdb") : "";
  }
  function escolha(s) {  // the model chooser: the default recipe or a method (preset) from Methods
    const copia = s.externo && !s.cena, ok = copia || (s.frames ?? 0) >= 3, J = jobs(s);
    const vem = s.poses !== false || J.some(j => j.etapa === "colmap");
    // why an option cannot run now; every reason is on the card, before the click
    const nao = p => naoPreset(s, p);
    const ops = [{k: "", nome: t("pj.recipe"), d: s.sfm === "ok" ? "LichtFeld" : "COLMAP + LichtFeld", nao: busy(s) || J.length ? t("pj.busy") : ""},
      ...(PR?.presets || []).map(p => ({k: p.nome, nome: p.nome, d: p.descricao || (MT.cat?.cadeias?.[p.nome] ? cadeiaTxt(MT.cat.cadeias[p.nome]) : ""), nao: nao(p), feito: s.rodadas?.[p.nome]}))];
    if (!ops.some(o => o.k === PJ.mod && !o.nao)) PJ.mod = ops.find(o => !o.nao)?.k ?? "";
    const o = ops.find(o => o.k === PJ.mod) || ops[0], pare = !ok || !!o.nao;
    return `<div class="escw"><div class="escolha" role="radiogroup" aria-label="${esc(t("pj.choose"))}">${ops.map(o => `<button class="pjo ${o.k === PJ.mod ? "on" : ""}" role="radio" aria-checked="${o.k === PJ.mod}" data-mod="${esc(o.k)}" ${o.nao ? "disabled" : ""}><b>${esc(o.nome)}</b>${o.feito != null ? `<span class="pill ${o.feito ? "ex" : ""}" title="${esc(o.feito)}">${t(o.feito ? "pj.failed" : "pj.done")}</span>` : ""}<small title="${esc(o.nao || o.d)}">${esc(o.nao || o.d)}</small></button>`).join("")}</div>
      <button class="b p" data-rodar ${pare ? "disabled" : ""}>${ic("mais")}${t("pj.run")}</button>
      ${!ok ? `<p class="sub">${t("pj.need3")} <a href="#photos?${qgn(s)}">${t("pj.open_photos")}</a></p>` : o.feito != null ? `<p class="sub">${t("pj.again")}</p>` : copia ? `<p class="sub">${t("pj.copies")}</p>` : ""}</div>`;
  }
  function pintaEscolha() {  // redraws the chooser where it is open (dialog or empty project) and keeps its scroll
    const s = pjCena(); if (!s) return;
    for (const e of document.querySelectorAll(".escw")) { const y = e.firstElementChild.scrollTop, d = document.createElement("div"); d.innerHTML = escolha(s); const n = d.firstElementChild; e.replaceWith(n); n.firstElementChild.scrollTop = y; }
  }
  function item(s, i) {  // one file of a study group
    const nome = i.nome.split("/").pop(), vv = i.tipo === "html" && (s.versoes || []).find(v => v.html === i.url);
    const lg = `<div class="lg"><a href="${esc(i.url)}" target="_blank" title="${esc(i.nome)}">${esc(nome)}</a><span>${fmt(i.mb, i.mb < 10 ? 1 : 0)} MB · ${rel(i.t)}${i.caminho ? ` · <button class="lnk" data-exp="${esc(i.caminho)}">Explorer</button>` : ""}</span></div>`;
    if (["jpg", "jpeg", "png", "webp", "gif"].includes(i.tipo)) return `<div class="it"><a href="${esc(i.url)}" target="_blank"><img src="${esc(i.url)}" loading="lazy" alt=""></a>${lg}</div>`;
    if (i.tipo === "csv") return `<div class="it csv"><div class="tw" data-csv="${esc(i.url)}">${PJ.csv[i.url] ?? `<span class="sub">${t("loading")}</span>`}</div>${lg}</div>`;
    if (["mp4", "webm"].includes(i.tipo)) return `<div class="it"><video controls loop preload="metadata" src="${esc(i.url)}" ${i.poster ? `poster="${esc(i.poster)}"` : ""}></video>${lg}</div>`;
    return `<div class="it"><div class="ab">${vv ? `<a class="b sm p" href="${esc(pjHref(s, vv.id))}">${t("pj.open_viewer")}</a>` : `<a class="b sm" href="${esc(i.url)}" target="_blank">${t("pj.open", {t: i.tipo})}</a>`}</div>${lg}</div>`;
  }
  function pjParciais(force) {  // the parts that change with polls; each one is rewritten only when its HTML changes
    const s = pjCena(); if (!s || !$("pjHd")) return;
    const set = (id, h) => { const e = $(id); if (e && (force || PJ.sig[id] !== h)) { e.innerHTML = h; PJ.sig[id] = h; } };
    const vs = s.versoes || [], v = pjVer(s), n = vs.length, fr = s.frames, reg = s.registered, p = pode(s);
    const ps = vs.map(dB).filter(x => x != null), melhor = ps.length ? Math.max(...ps) : null, mv = melhor != null && vs.find(x => dB(x) === melhor);
    const trab = jobs(s)[0], rodando = busy(s);
    set("pjHd", `<span class="es ${EST_CL[estado(s)] || ""}">${estTxt(s)}</span>${tagsDe(s).length ? `<span class="tags">${tagsDe(s).map(tg).join("")}</span>` : ""}
      <div class="r">${pjArq(s) ? `<button class="b" data-exp="${esc(pjArq(s))}">${ic("pasta")}${t("pj.folder")}</button>` : ""}${p ? `<button class="b p" data-treino>${ic("mais")}${t("pj.new")}</button>` : ""}</div>`);
    const poses = s.sfm === "ok" ? [`${fmt(reg ?? 0)}/${fmt(fr ?? 0)}`, "COLMAP"] : s.sfm === "fail" ? [t("pj.failed"), t("pj.reg", {reg: fmt(reg ?? 0), n: fmt(fr ?? 0)})]
      : s.sfm === "rodando" ? [t("pj.running"), "COLMAP"] : ["—", t(p ? "pj.notrun" : "pj.outside")];
    const treino = rodando || trab ? [t(rodando ? "pj.running" : "pj.queued"), trab ? t("step." + trab.etapa) + (trab.preset ? " · " + trab.preset : "") : ""]
      : n ? [t("pj.trainings", {n}), mv ? t("pj.best", {id: mv.id, db: fmt(melhor, 2)}) : [...new Set(vs.map(x => t("type." + tipo(x))))].join(" · ")]
      : ["—", t(p ? "pj.choose" : "pj.outside")];
    const pad = vs.find(x => x.id === s.padrao);
    const et = [
      ["pj.s1", fr != null ? fmt(fr) : "—", fr != null ? (s.fora ? t("pj.out", {n: s.fora}) : t(s.kind === "video" ? "pj.frames" : "pj.photos_d")) : t(s.externo && p ? "pj.instudy" : "pj.nophotos"), s.cena ? `#photos?${qgn({group: s.cena.g, name: s.cena.n})}` : !s.externo && `#photos?${qgn(s)}`, fr == null],
      ["pj.s2", ...poses, null, s.sfm !== "ok"],
      ["pj.s3", ...treino, null, !n && !rodando && !trab, p && !n && s.sfm === "ok" && !rodando && !trab],
      ["pj.s4", pad ? pad.id : "—", pad ? t(s.fixo ? "pj.default" : "pj.latest") : t("pj.after"), null, !pad],
    ];
    set("pjEt", et.map(([k, val, d, h, ap, agora], i) => `<${h ? `a href="${esc(h)}"` : "div"} class="card et ${ap ? "ap" : ""} ${agora ? "atual" : ""}"><span class="lbl"><i></i>${i + 1} · ${t(k)}</span><div class="v" title="${esc(val)}">${esc(val)}</div><div class="d" title="${esc(d)}">${esc(d)}</div></${h ? "a" : "div"}>`).join(""));
    const falhas = Object.entries(s.rodadas || {}).filter(([k, e]) => e && !jobs(s).some(j => j.preset === k));
    const linhas = jobs(s).map(j => `<a class="pjt" href="#queue"><b>${esc(j.preset || t("step." + j.etapa))}</b><span class="db"><span class="dot ${j.status === "rodando" ? "r" : "o"}"></span> ${t(j.status === "rodando" ? "pj.running" : "pj.queued")}</span>${j.espera ? `<small title="${esc(j.espera)}">${esc(j.espera)}</small>` : ""}</a>`).join("")
      + falhas.map(([k, e]) => `<div class="pjt"><b>${esc(k)}</b><span class="db"><span class="dot w"></span> ${t("pj.failed")}</span><small title="${esc(e)}">${esc(e)}</small></div>`).join("");
    const hero = $("pjTr")?.parentElement, foco = hero?.querySelector("[data-tp]")?.contains(document.activeElement) && /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName);
    hero?.classList.toggle("tpon", TP.on && p);
    if (TP.on && p) { if (force || !foco) set("pjTr", painelTP(s)); }  // a poll does not rewrite the panel while the user types in it
    else set("pjTr", `<div class="cab"><span class="lbl">${t("pj.list", {n})}</span>${p ? `<button class="b sm" data-treino>${ic("mais")}${t("pj.new")}</button>` : ""}</div>
      ${n > 1 ? `<label class="abre"><span class="lbl">${t("pj.opens")}</span><select class="ord" data-abre><option value="">${t("pj.opens_last")}</option>${vs.map(x => `<option value="${esc(x.id)}"${x.id === s.fixo ? " selected" : ""}>${esc(x.id)}</option>`).join("")}</select></label>` : ""}
      ${linhas && !n ? `<div class="lista">${linhas}</div>` : ""}${n ? `<div class="lista">${linhas}${vs.map(x => `<a class="pjt ${x === v ? "on" : ""}" href="${esc(pjHref(s, x.id))}" data-vid="${esc(x.id)}"><b title="${esc(x.id)}">${esc(x.id)}</b><span class="db ${dB(x) != null && dB(x) === melhor ? "melhor" : ""}">${dB(x) != null ? fmt(dB(x), 2) + " dB" : "—"}</span>${x.gerador ? `<small title="${esc(x.gerador)}">${esc(x.gerador)}</small>` : ""}
        <span class="tg"><span class="pill ${TIPO[tipo(x)].cls}">${t("type." + tipo(x))}</span>${x.id === s.padrao ? `<span class="pill">${t(s.fixo ? "pj.default_pill" : "pj.latest_pill")}</span>` : ""}${x.mb != null ? `<span class="pill">${fmt(x.mb, x.mb < 10 ? 1 : 0)} MB</span>` : ""}</span></a>`).join("")}</div>
        <div class="pe">${t("pj.hint")}</div>` : `<div class="pe" style="border:0;margin:0;padding:0">${t(p ? "pj.hint0" : s.deleted ? "pj.deleted" : "pj.outside_long")}</div>`}`);
    set("pjNovo", `<div><h3>${t("pj.none_t")}</h3><p>${t(p ? "pj.none_p" : s.deleted ? "pj.deleted" : "pj.outside_long")}</p>${p ? escolha(s) : ""}</div>`);
    const G = (s.midias || []).filter(g => g.itens.length);
    const abas = [...G.map((g, i) => ({k: "g" + i + g.grupo, nome: g.grupo, n: g.itens.length, g})), ...(!s.externo && fr ? [{k: "fotos", nome: t("pj.tab_photos"), n: fr}] : [])];
    if (!abas.some(a => a.k === PJ.aba)) PJ.aba = abas[0]?.k;
    const a = abas.find(a => a.k === PJ.aba);
    set("pjAb", !a ? "" : `<div class="abas" role="tablist">${abas.map(x => `<button class="aba ${x === a ? "on" : ""}" role="tab" aria-selected="${x === a}" data-aba="${esc(x.k)}">${esc(x.nome)} <em>${fmt(x.n)}</em></button>`).join("")}</div>
      ${a.k === "fotos" ? `<div class="card pjf"><div><b>${t("photos", {n: fr})}</b><div class="sub">${t("pj.photos_tab")}</div></div><a class="b" href="#photos?${qgn(s)}">${t("pj.open_photos")}</a></div>`
        : `${a.g.nota ? `<p class="sub">${esc(a.g.nota)}</p>` : ""}<div class="gr">${a.g.itens.map(i => item(s, i)).join("")}</div>`}`);
    for (const el of document.querySelectorAll("#pjAb [data-csv]")) if (PJ.csv[el.dataset.csv] == null)
      fetch(el.dataset.csv).then(r => r.ok ? r.text() : Promise.reject(r.status)).then(tx => {
        const L = csv(tx); el.innerHTML = PJ.csv[el.dataset.csv] = !L.length ? "" : `<table><thead><tr>${L[0].map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${L.slice(1).map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
      }).catch(x => { el.innerHTML = `<span class="sub">${esc(String(x))}</span>`; });
  }
  const csv = tx => tx.trim() ? tx.trim().split(/\r?\n/).map(l => [...l.matchAll(/("([^"]|"")*"|[^,]*)(,|$)/g)].slice(0, -1).map(m => m[1].replace(/^"|"$/g, "").replace(/""/g, '"'))) : [];
  // the file that "Open folder" selects in Explorer: the open version, else a study file, else a photo
  const pjArq = s => { const v = pjVer(s), u = v && (v.ply || v.html), p = u && new URL(u, location.href).searchParams.get("p");
    return p || (s.midias || []).flatMap(g => g.itens).find(i => i.caminho)?.caminho || (s.fotos || []).find(f => f.caminho)?.caminho || ""; };
  // ---- training panel: the right column of the project page. Steps in the order they run; the recipe is the same object the Methods editor saves.
  const TP = {on: false, k: null, ed: null, base: "", ab: 3, adv: false, msg: null};
  const tpIt = () => ({test: AJ?.valores?.it_teste ?? 5000, final: AJ?.valores?.it_final ?? 10000});
  const tpSig = E => E.inicio + JSON.stringify(E.etapas);
  const tpSuja = () => !!TP.ed && tpSig(TP.ed) !== TP.base;
  const tpTr = E => E.etapas.findIndex(x => plg(x.plugin)?.etapa === "treino");
  function abreTP(nome) {  // the recipe that the panel starts from: the default recipe or a saved one. A project with poses uses them.
    const s = pjCena(), C = MT.cat?.cadeias || {}, p = (PR?.presets || []).find(x => x.nome === nome);
    const L = structuredClone(C[nome] || C[PR?.padrao] || C.baseline || [{plugin: "colmap", preset: "sift"}, {plugin: "lichtfeld", preset: "7k"}]);
    const E = TP.ed = {de: p ? nome : "", nome: nomeLivre(((p ? nome : "recipe") + "_v2").slice(0, 36)), descricao: p?.descricao || "",
      inicio: plg(L[0]?.plugin)?.entrada === "poses" || (!p && s?.sfm === "ok") ? "poses" : "fotos", etapas: L};
    arruma(E); TP.base = tpSig(E); TP.msg = null; TP.k = s && key(s);
  }
  function tpPorque(s) {  // why Start is disabled. Empty = it can start.
    const E = TP.ed, J = jobs(s), copia = s.externo && !s.cena;
    if (!(copia || (s.frames ?? 0) >= 3)) return t("pj.need3");
    if (!tpSuja()) { const p = (PR?.presets || []).find(x => x.nome === E.de); return p ? naoPreset(s, p) : busy(s) || J.length ? t("pj.busy") : ""; }
    const falta = E.etapas.map(x => plg(x.plugin)).filter(m => m?.status !== "instalado" && !(m?.id === "lichtfeld" && plg("brush")?.status === "instalado")).map(m => m?.nome || "?");
    if (falta.length) return t("pl.needinstall", {l: falta.join(", ")});
    if (E.inicio === "poses" && plg(E.etapas[0]?.plugin)?.entrada === "poses" && !(s.poses !== false || J.some(j => j.etapa === "colmap"))) return t("pj.needposes");
    return /^[a-z0-9_]{1,40}$/.test(E.nome.trim()) ? "" : t("pl.badname");
  }
  function painelTP(s) {
    if (!MT.cat || !PR) return `<div class="tp"><div class="vazio">${t("loading")}</div></div>`;
    if (MT.cat.erro) return `<div class="tp"><div class="warn" role="alert">${esc(MT.cat.erro)} <button class="b sm" data-mretry>${t("pl.reload")}</button></div></div>`;
    if (!TP.ed || TP.k !== key(s)) abreTP("");  // always opens on the default recipe
    const E = TP.ed, k = tpTr(E), tr = E.etapas[k], mt = plg(tr?.plugin), d4 = mt?.saida === "splat4d", suja = tpSuja(), IT = tpIt();
    const fr = s.frames, vem = s.poses !== false || jobs(s).some(j => j.etapa === "colmap"), semPoses = mt?.entrada === "fotos";
    const opt = (m, sel) => `<option value="${esc(m.id)}"${sel ? " selected" : ""}>${esc(m.nome)}${m.status === "instalado" ? "" : " · " + esc(t("pl.notinstalled"))}</option>`;
    const pars = (i, av) => { const x = E.etapas[i], m = plg(x.plugin), V = m ? valores(m, x) : {};
      return (m?.params || []).filter(p => !!p.avancado === av).map(p => campoParam(i, p, V[p.id]).replace('type="checkbox"', 'type="checkbox" class="swi"')).join(""); };
    const metodo = (i, ops) => { const x = E.etapas[i], m = plg(x.plugin), nAv = (m?.params || []).filter(p => p.avancado).length;
      return `<label class="tpl"><span>${t("pl.method")}</span><select class="inp" data-np="${i}">${ops.map(o => opt(o, o.id === x.plugin)).join("")}${m ? "" : `<option selected>${esc(x.plugin)}</option>`}</select></label>
        ${m && Object.keys(m.presets || {}).length ? `<label class="tpl"><span>${t("pl.preset")}</span><select class="inp" data-npr="${i}"><option value="">${t("pl.defaults")}</option>${Object.keys(m.presets).map(o => `<option${o === x.preset ? " selected" : ""}>${esc(o)}</option>`).join("")}</select></label>` : ""}
        ${m?.descricao ? `<p class="tpd">${esc(rot(m, "pld.", m.descricao))}</p>` : ""}
        ${m && m.status !== "instalado" ? `<div class="kv tpi">${botaoPlugin(m)}<small class="sub">${esc(m.licenca)}</small></div>` : ""}
        ${i === k && itPar(m) ? `<div class="tpit" role="radiogroup" aria-label="${esc(t("tp.iterations"))}">${["test", "final"].map(q => `<div class="tpm ${valores(m, x).iters === IT[q] ? "on" : ""}"><button type="button" role="radio" aria-checked="${valores(m, x).iters === IT[q]}" data-tpmodo="${q}"><i></i>${t("tp." + q)}</button><label><input class="inp" type="number" min="100" max="200000" step="100" value="${IT[q]}" data-tpit="${q}" name="tpit_${q}" aria-label="${esc(t("tp." + q) + ": " + t("tp.iterations"))}"><span>${t("tp.iterations")}</span></label></div>`).join("")}</div>` : ""}
        ${m && !(m.params || []).length ? `<p class="tpd">${t("tp.noopts")}</p>` : `<div class="tpp">${pars(i, false)}</div>`}
        ${i === k && m?.nativo === "lichtfeld" ? `<p class="tpd">${t("tp.photow", {n: AJ?.valores?.max_px ?? 1600})} <a href="#settings?s=memory">${t("nav.settings")}</a></p>` : ""}
        ${nAv ? `<button type="button" class="tpa" data-tpadv aria-expanded="${TP.adv}"><span>${ic("desce")}${t("tp.adv")}</span><small>${t("tp.nopt", {n: nAv})}</small></button>${TP.adv ? `<div class="tpp">${pars(i, true)}</div>` : ""}` : ""}`; };
    const ac = E.etapas.slice(k + 1), fim = plg(E.etapas.at(-1)?.plugin)?.saida, acs = porEtapa("acabamento").filter(x => x.entrada === fim);
    const nMud = E.etapas.reduce((a, x) => a + Object.keys(x.params || {}).length, 0);
    const passoH = (n, nome, res, ok, corpo) => `<section class="tps ${TP.ab === n ? "ab" : ""}"><button type="button" class="tph" data-tpab="${n}" aria-expanded="${TP.ab === n}"><span class="n ${ok ? "ok" : ""}">${ok ? ic("ok") : n}</span><span class="tx"><b>${nome}</b><small title="${esc(res)}">${esc(res)}</small></span>${ic("desce")}</button>${TP.ab === n ? `<div class="tpc">${corpo}</div>` : ""}</section>`;
    const porque = tpPorque(s), ps = PR.presets || [];
    return `<div class="tp" data-tp><div class="cab"><h2>${t("tp.title")}</h2><button class="x" data-tpx aria-label="${esc(t("close"))}" title="${esc(t("close"))}">${ic("x")}</button></div>
      <label class="tpl"><span>${t("tp.recipe")}</span><select class="inp" data-pde><option value="">${t("pj.recipe")}</option>${ps.map(p => `<option${p.nome === E.de ? " selected" : ""}>${esc(p.nome)}</option>`).join("")}</select></label>
      <div class="tpcat" role="radiogroup" aria-label="${esc(t("tp.kind"))}"><button type="button" role="radio" aria-checked="${!d4}" class="${d4 ? "" : "on"}" data-tpcat="splat">${t("tp.cat3d")}</button><button type="button" role="radio" aria-checked="${d4}" class="${d4 ? "on" : ""}" data-tpcat="splat4d">${t("tp.cat4d")}</button></div>
      <div class="tpb">
      ${passoH(1, t("pj.s1"), fr != null ? tx("photos", {n: fr}) : tx("pj.nophotos"), (fr ?? 0) >= 3, `<p class="tpd">${(fr ?? 0) >= 3 ? t("tp.photosok") : t("pj.need3")}</p>${!s.externo ? `<a class="b sm" href="#photos?${qgn(s)}">${t("pj.open_photos")}</a>` : ""}`)}
      ${passoH(2, t("pj.s2"), semPoses ? tx("tp.notneeded") : E.inicio === "poses" ? tx("tp.useposes") + (s.registered != null ? ` · ${fmt(s.registered)}/${fmt(fr ?? 0)}` : "") : cadeiaTxt([E.etapas[0]]), !semPoses && E.inicio === "poses" && s.sfm === "ok",
        semPoses ? `<p class="tpd">${t("tp.noposes", {m: esc(mt.nome)})}</p>`
        : `<div class="tpr"><label><input type="radio" name="tpin" data-pin value="poses"${E.inicio === "poses" ? " checked" : ""}${vem ? "" : " disabled"}><span>${t("tp.useposes")}<small>${vem ? (s.registered != null ? t("pj.reg", {reg: fmt(s.registered), n: fmt(fr ?? 0)}) : "") : t("tp.noposesyet")}</small></span></label>
            <label><input type="radio" name="tpin" data-pin value="fotos"${E.inicio === "fotos" ? " checked" : ""}><span>${t("tp.newposes")}<small>${t("tp.newposesd")}</small></span></label></div>
          ${E.inicio === "fotos" && k > 0 ? metodo(0, porEtapa("poses")) : ""}`)}
      ${passoH(3, t("pj.s3"), tr ? cadeiaTxt([tr]) + (Object.keys(tr.params || {}).length ? " · " + tx("pl.changed", {n: Object.keys(tr.params).length}) : "") : "—", false,
        tr ? metodo(k, porEtapa("treino").filter(x => (x.saida === "splat4d") === d4)) : "")}
      ${passoH(4, t("pj.s4"), ac.length ? cadeiaTxt(ac) : tx("tp.nofinish"), false,
        `${ac.map((x, j) => { const i = k + 1 + j, m = plg(x.plugin); return `<div class="tpac"><div class="kv"><b>${esc(m?.nome || x.plugin)}</b><button type="button" class="x" data-rm="${i}" aria-label="${esc(t("pl.remove"))}" title="${esc(t("pl.remove"))}">${ic("x")}</button></div>${metodo(i, porEtapa("acabamento").filter(o => o.entrada === plg(E.etapas[i - 1].plugin)?.saida))}</div>`; }).join("")}
        ${acs.length ? `<select class="inp" data-padd aria-label="${esc(t("pl.addfinish"))}"><option value="">+ ${t("tp.addfinish")}</option>${acs.map(x => opt(x)).join("")}</select>` : `<p class="tpd">${t("pl.nofinish", {tipo: t("pl.t." + (fim || "splat"))})}</p>`}`)}
      </div>
      <div class="tpf">${suja ? `<label class="tpl"><span>${t("tp.saveas")}</span><input class="inp" name="tpnome" data-tpnome value="${esc(E.nome)}" autocomplete="off" pattern="[a-z0-9_]{1,40}" title="${esc(t("pl.badname"))}"></label>` : ""}
        ${TP.msg ? `<div class="${TP.msg.ok ? "sub" : "warn"}" role="status">${esc(TP.msg.txt)}</div>` : ""}
        <div class="tpln"><p class="tpd" id="tpPq" title="${esc(porque || cadeiaTxt(E.etapas))}">${esc(porque || cadeiaTxt(E.etapas) + (nMud ? " · " + tx("pl.changed", {n: nMud}) : ""))}</p><button type="button" class="lnk" data-tpreset>${t("tp.reset")}</button></div>
        <div class="tpbt"><button type="button" class="b" data-tpsave ${suja ? "" : "disabled"}>${t("tp.save")}</button><button type="button" class="b p" data-tpgo ${porque ? `disabled aria-describedby="tpPq"` : ""}>${t("tp.start")}</button></div></div></div>`;
  }
  function pintaTP() {  // redraws the project parts and puts the keyboard focus back on the same control
    const a = document.activeElement, sel = a?.closest?.("[data-tp]") && (a.name ? `[data-tp] [name="${CSS.escape(a.name)}"]${a.type === "radio" ? `[value="${a.value}"]` : ""}` : Object.entries(a.dataset).map(([q, v]) => `[data-${q.replace(/[A-Z]/g, c => "-" + c.toLowerCase())}="${CSS.escape(v)}"]`).join("") && "[data-tp] " + a.tagName + Object.entries(a.dataset).map(([q, v]) => `[data-${q.replace(/[A-Z]/g, c => "-" + c.toLowerCase())}="${CSS.escape(v)}"]`).join(""));
    const y = document.querySelector(".tpb")?.scrollTop;
    pjParciais(true);
    const b = document.querySelector(".tpb"); if (b && y) b.scrollTop = y;
    if (sel) document.querySelector(sel)?.focus({preventScroll: true});
  }
  async function salvaTP() {
    const E = TP.ed, nome = E.nome.trim();
    await P.api("/api/pipeline", JSON.stringify({nome, descricao: E.descricao, etapas: E.etapas}));
    await recarregaPresets(); E.de = nome; TP.base = tpSig(E); PJ.mod = nome;
  }
  async function rodar() {  // sends the chosen recipe (PJ.mod; empty = the default recipe) of the open project to the queue
    const s = pjCena(); if (!s || enviando || bloqueado()) return;
    const q = qgn(s), m = PJ.mod, nome = m || t("pj.recipe"), refaz = m && s.rodadas?.[m] != null;
    const troca = refaz && !s.rodadas[m] ? t("pj.replace_run") : !m && (s.externo ? s.cena?.train : s.train) === "ok" ? t("pj.replace") : "";
    if (troca && !confirm(tx("pj.runconfirm", {m: m || tx("pj.recipe"), p: s.titulo || s.name}) + " " + tx(refaz && !s.rodadas[m] ? "pj.replace_run" : "pj.replace"))) return;  // asks only when a result is lost
    return envia(`${s.titulo || s.name} · ${m || tx("pj.recipe")}`, async () => {
      if (TP.on && tpSuja()) await salvaTP();
      if (m) await P.api(`/api/fila?${q}&etapa=teste&preset=${encodeURIComponent(m)}${refaz ? "&refaz=1" : ""}`);
      else { if (s.sfm !== "ok") await P.api(`/api/fila?${q}&etapa=colmap`); await P.api(`/api/fila?${q}&etapa=lichtfeld`); }
    });
  }

  // ---- render
  const TELA = {projects: projetos, queue: fila, methods: metodos, knowledge: saber, agents: agentes, settings: ajustes, project: projeto1, photos: quadro("photos"), viewer: quadro("viewer"), plan: plano, docs, setup: primeiro};
  let sig = "";
  const campo = e => Object.keys(e.form.dataset)[0] + "." + e.name;
  document.addEventListener("change", async e => {  // which training the project card opens: fixed, or the last edited
    const el = e.target.closest?.("[data-abre]"), s = el && pjCena(); if (s) abreFixa(s, el.value);
  });
  async function abreFixa(s, v) {
    try { await P.api(`/api/abre?${qgn(s)}&v=${encodeURIComponent(v)}`, ""); } catch (x) { alert(x.message); }
    await pollState(); render(true);
  }
  // right click on a training: make it the one the project card opens, or go back to the last edited
  document.addEventListener("contextmenu", e => {
    const a = e.target.closest?.("#pjTr [data-vid]"), s = a && pjCena(); $("ctx")?.remove(); if (!s) return;
    e.preventDefault(); const v = a.dataset.vid, fixo = v === s.fixo;
    document.body.insertAdjacentHTML("beforeend", `<div id="ctx" role="menu" style="left:${Math.min(e.clientX, innerWidth - 230)}px;top:${Math.min(e.clientY, innerHeight - 60)}px"><button role="menuitem" data-ctx="${fixo ? "" : esc(v)}">${t(fixo ? "pj.ctx_unpin" : "pj.ctx_pin")}</button></div>`);
  });
  document.addEventListener("click", e => { const b = e.target.closest?.("[data-ctx]"); $("ctx")?.remove(); if (b) { e.preventDefault(); abreFixa(pjCena(), b.dataset.ctx); } }, true);
  document.addEventListener("keydown", e => { if (e.key === "Escape") $("ctx")?.remove(); });
  document.addEventListener("change", e => { const o = e.target.matches?.("[data-modelo] [name=prov]") && e.target.selectedOptions[0]; if (o) e.target.form.url.value = o.dataset.url; });
  function render(force) {
    const r = rota(), html = avisoMotor() + TELA[r](), ag = agora(), s = r + html + ag;
    // project: a forced redraw keeps the skeleton (and the viewer) when it did not change; the parts update below
    if ((!force || r === "project" || r in QUADRO) && s === sig) { if (r === "project") pjParciais(force); return selbar(); }
    sig = s; PJ.sig = {};
    // a background redraw (poll, data load) keeps what the user typed and where the caret was; a user action (force) does not
    const ae = document.activeElement, foco = !force && ae?.form && $("main").contains(ae) && campo(ae), car = foco && [ae.selectionStart, ae.selectionEnd];
    const vals = force ? new Map() : new Map([...$("main").querySelectorAll("form [name]")].map(e => [campo(e), e.type === "checkbox" ? e.checked : e.value]));
    const y = $("main").scrollTop, yl = $("main").querySelector(".dl")?.scrollTop, det = new Set([...$("main").querySelectorAll("details[open][data-dk]")].map(d => d.dataset.dk));
    $("main").innerHTML = html; $("agora").innerHTML = ag; $("main").scrollTop = y; if (yl) $("main").querySelector(".dl")?.scrollTo(0, yl);
    for (const d of $("main").querySelectorAll("details[data-dk]")) d.open = det.has(d.dataset.dk);
    for (const e of $("main").querySelectorAll("form [name]")) if (vals.has(campo(e))) e[e.type === "checkbox" ? "checked" : "value"] = vals.get(campo(e));
    if (foco) { const e = [...$("main").querySelectorAll("form [name]")].find(e => campo(e) === foco); e?.focus(); try { e?.setSelectionRange(...car); } catch (x) {} }
    if (r === "project") pjParciais(true);
    if (r === "agents") encaixa();
    selbar();
  }
  function tudo() { moldura(); status(); render(true); }

  let nS = 0, uS = 0;
  async function pollState() {  // /api/state takes ~3 s: an older answer that arrives late must not undo a newer one
    const k = ++nS;
    const s0 = S;
    try { const r = await Promise.all([P.get("/api/state"), P.get("/api/tags"), rota() === "agents" ? P.get("/api/agentes") : AG]); if (k < uS) return; uS = k; [S, TG, AG] = r; } catch (e) {}
    if (!location.hash && faltaMotor().length) location.hash = "setup";  // only when the app opens without a page: "later" goes to #projects and stays there
    if (!s0 && S) { moldura(); if (rota() === "methods") carregaMet(); }  // the title and the comparison need the project list
    render();
  }
  // Queueing: a modal veil from the click until the new state is on screen, so a second click cannot queue again
  const CORPO = `<path d="M794.59,131.28c-9.96,1.25-30.59,2.01-46.08,1.7-15.09-3.18-35.45,6.11-45.48,20.75-2.54,3.44-7.09,11.15-10.18,17.21-3.79,9.85-16.24,15.9-27.81,13.51-3.6-.74-5.76-4.76-4.22-8.41l19.62-46.6,22.85-54.68c3.21-7.69,9.6-13,18.36-13h101.12c3.74-.12,6.86,2.64,6.97,6.17.12,3.71-2.44,6.44-6.43,6.59l-59.61,2.32c-8.98.24-18.01,7.85-20.16,16.99-2.37,6.58,1.12,15.83,7.79,20.67,4.39,3.18,9.87,4.9,15.48,4.79l29.12-.55c1.8-.1,3.99.79,4.9,1.99,1.04,1.21,1.32,3.7.61,5.56-.69,2.43-3.75,4.66-6.84,4.98"/><circle cx="730.7" cy="20.9" r="20.9"/>`;
  // FI logo, the ring spins around the F like a hula hoop: same motion as the reel intro (3D circle seen from the side), in a loop
  function bambole(el) {
    el.innerHTML = `<svg class="cfi" viewBox="538 -8 386 220" aria-hidden="true"><clipPath id="cfiC">${CORPO}</clipPath><path class="an"/><g class="co">${CORPO}</g><g clip-path="url(#cfiC)"><path class="fo"/></g><path class="an"/></svg>`;
    const [tras, frente] = el.querySelectorAll(".an"), folga = el.querySelector(".fo"), gira = [el.querySelector(".co"), ...el.querySelectorAll("clipPath>*")];
    const A = 143.6, C = [731.1, 119.8], E1 = [.9711, .2385, 0], E2 = [-.0691, .2813, .9571], N = 120, TAU = 2 * Math.PI;
    const quadro = (env, fi, queda) => {  // env 0 = the logo at rest
      const c = Math.cos(fi), s = Math.sin(fi), x = Math.cos(fi + .9), y = Math.sin(fi + .9), g = .25 * env, cg = Math.cos(g), sg = Math.sin(g);
      const roda = v => { const k = (x * v[0] + y * v[1]) * (1 - cg); return [v[0] * cg + y * v[2] * sg + x * k, v[1] * cg - x * v[2] * sg + y * k, v[2] * cg + (x * v[1] - y * v[0]) * sg]; };  // tilt of the ring plane
      const a = roda(E1), b = roda(E2), o = .26 * A * env, dx = C[0] + o * (c * E1[0] + s * E2[0]), dy = C[1] + o * (c * E1[1] + s * E2[1]) + .05 * A * env * Math.sin(2 * fi) - queda * A;
      const ini = Math.atan2(-a[2], b[2]);  // z = 0 here; the next half turn is in front
      const arco = k => "M" + Array.from({length: N / 2 + 1}, (_, i) => { const t = ini + k * Math.PI + i / N * TAU, u = Math.cos(t), v = Math.sin(t); return (dx + A * (u * a[0] + v * b[0])).toFixed(1) + " " + (dy + A * (u * a[1] + v * b[1])).toFixed(1); }).join("L");
      const f = arco(0), t = arco(1);
      tras.setAttribute("d", env ? t : t + f); frente.setAttribute("d", env ? f : ""); folga.setAttribute("d", env ? f : "");
      for (const e of gira) e.setAttribute("transform", `rotate(${(5.5 * env * c).toFixed(2)} 670.6 184.7)`);  // the hip goes against the ring, the foot stays
    };
    if (matchMedia("(prefers-reduced-motion:reduce)").matches) return quadro(0, 0, 0);
    let t0 = null;
    const passo = t => {
      if (!el.isConnected || !$("carr").open) return;
      t0 ??= t; const s = (t - t0) / 1000, q = Math.min(s / .4, 1);
      quadro(1, Math.PI + TAU * 1.3 * s, .9 * (1 - q * q * (3 - 2 * q)));
      requestAnimationFrame(passo);
    };
    quadro(1, Math.PI, .9); requestAnimationFrame(passo);
  }
  let enviando = false;
  async function envia(titulo, fn) {
    if (enviando) return;
    enviando = true;
    const d = $("carr");
    $("carrT").textContent = titulo; $("carrD").textContent = t("pj.sending");
    d.oncancel = e => e.preventDefault();
    d.showModal(); bambole($("carrS"));
    let erro = null;
    try { await fn(); fecha(); $("carrD").textContent = t("pj.sent"); await pollState(); } catch (x) { erro = x; }
    d.close(); enviando = false;
    if (erro) { alert(erro.message); pollState(); }
  }
  async function pollAgora() { try { A = await P.get("/api/agora"); } catch (e) { A = null; } status(); }
  let tc = null;
  async function pollFila() {  // /api/controle costs ~3 s on the server: only when Queue or the Now column is visible
    clearTimeout(tc);
    if (document.visibilityState === "visible" && ["projects", "queue"].includes(rota()) && innerWidth > 760 || rota() === "queue")
      try { C = await P.get("/api/controle"); render(); } catch (e) {}
    tc = setTimeout(pollFila, 8000);
  }
  async function carregaAj() {
    try { AJ = await P.get("/api/ajustes"); if (!AJ.valores) throw 0; } catch (e) { AJ = {erro: true}; }
    render(true);
  }
  async function abreRota() {
    AJm = AJantes = null;
    tudo();
    if (rota() === "settings") {
      await carregaAj();
      const s = /^(rules|memory|viewport)$/.test(pq().get("s")) && $("aj-" + pq().get("s"));  // link from another page: go to the section once, mark it
      if (s) { s.scrollIntoView({block: "start"}); s.focus({preventScroll: true}); }
    }
    if (rota() === "knowledge" && !PL) { try { PL = await P.get("/api/plano"); } catch (e) { PL = {estados: [], docs: []}; } render(); }
    if (rota() === "knowledge") carregaSaber();
    if (rota() === "agents") { try { [AG, MD] = await Promise.all([P.get("/api/agentes"), P.get("/api/modelo")]); } catch (e) {} render(); }
    if (rota() === "project" && !PR) { try { PR = await P.get("/api/presets"); } catch (e) {} render(); }
    if (rota() === "project" && !AJ?.valores) { try { AJ = await P.get("/api/ajustes"); } catch (e) {} pjParciais(true); }
    if (rota() === "methods") carregaMet().then(() => pq().get("g") && $("cmp")?.scrollIntoView());
    if (["plan", "docs"].includes(rota())) { const s = pq().get("s"); if (s) localStorage.setItem("pl_sub", s); carregaPlano(); }
    if (["methods", "queue", "project", "setup"].includes(rota()) && !MT.cat) carregaMetodos();
    if (rota() === "setup") await carregaMotores(!MO && faltaMotor().length > 0);
    if (rota() === "queue") pollFila();
  }
  addEventListener("hashchange", () => {
    const k = rota() === "project" && pq().get("g") + "/" + pq().get("n");
    if (k !== PJ.k) { PJ.k = k; PJ.aba = null; PJ.mod = ""; TP.on = false; TP.ed = null; }  // another project: first tab, default recipe
    $("main").scrollTop = 0; scrollTo(0, 0); abreRota();
  });

  // ---- tags
  async function salvaTags() { TG = await P.api("/api/tags", JSON.stringify(TG)); render(true); }
  const fecha = () => { $("ov").innerHTML = ""; };
  const larga = () => !$("pjson") || $("pjson").value === $("pjson").defaultValue || confirm(tx("m.discard"));  // the preset editor asks before it loses typed text
  function popTags() {
    const L = [...sel].filter(acha), d = {};
    for (const x of Object.keys(TG.tags)) { const c = L.filter(k => (TG.of[k] || []).includes(x)).length; d[x] = c === 0 ? "" : c === L.length ? "on" : "meio"; }
    const desenha = (q = "") => {
      const novo = q.trim() && !TG.tags[q.trim()];
      $("ptl").innerHTML = (novo ? `<div class="op cria" data-cria>${ic("mais")}${t("tags.create")} <b>“${esc(q.trim())}”</b></div>` : "")
        + Object.keys(TG.tags).filter(x => x.toLowerCase().includes(q.toLowerCase())).map(x => `<div class="op" data-op="${esc(x)}"><span class="cb ${d[x]}"></span><i style="background:${esc(TG.tags[x])}"></i>${esc(x)}</div>`).join("");
    };
    $("ov").innerHTML = `<div class="fundo" data-fecha></div><div class="pop" role="dialog"><div class="ph"><b>${t("tags.of", {n: L.length})}</b><button class="x" data-fecha aria-label="${esc(t("close"))}">${ic("x")}</button></div>
      <input class="inp" id="ptq" placeholder="${esc(t("tags.find"))}" autocomplete="off"><div id="ptl"></div>
      <div class="pf"><button data-gtags>${t("tags.manage")}</button><button class="b sm p" id="pta">${t("apply")}</button></div></div>`;
    desenha(); $("ptq").focus();
    $("ptq").oninput = e => desenha(e.target.value);
    $("ptq").onkeydown = e => { if (e.key === "Enter") $("ptl").querySelector("[data-cria]")?.click(); };
    $("ptl").onclick = e => {
      if (e.target.closest("[data-cria]")) { const n = $("ptq").value.trim(); TG.tags[n] = COR[Object.keys(TG.tags).length % (COR.length - 1)]; d[n] = "on"; $("ptq").value = ""; return desenha(); }
      const o = e.target.closest("[data-op]"); if (o) { d[o.dataset.op] = d[o.dataset.op] === "on" ? "" : "on"; desenha($("ptq").value); }
    };
    $("pta").onclick = async () => {
      for (const k of L) { const cur = new Set(TG.of[k] || []); for (const [x, v] of Object.entries(d)) { if (v === "on") cur.add(x); else if (v === "") cur.delete(x); } TG.of[k] = [...cur]; }
      fecha(); try { await salvaTags(); } catch (x) { alert(x.message); }
    };
  }
  function dlgTags() {
    let cor = COR[0];
    const cont = x => Object.values(TG.of).filter(v => v.includes(x)).length;
    const desenha = () => {
      $("ov").innerHTML = `<div class="fundo" data-fecha></div><div class="dlg" role="dialog"><div class="ph"><b style="font:500 20px var(--display)">${t("tags.title")}</b><button class="x" data-fecha aria-label="${esc(t("close"))}">${ic("x")}</button></div>
        <div class="nova"><input class="inp" id="tgn" placeholder="${esc(t("tags.new"))}" style="flex:1"><span class="cores">${COR.map(c => `<i style="background:${c}" class="${c === cor ? "on" : ""}" data-cor="${c}"></i>`).join("")}</span><button class="b sm p" id="tgc">${t("tags.createbtn")}</button></div>
        ${Object.entries(TG.tags).map(([x, c]) => `<div class="tl"><i style="background:${esc(c)};cursor:pointer" data-recor="${esc(x)}" title="${esc(t("tags.color"))}"></i><b>${esc(x)}</b><small>${t("tags.count", {n: cont(x)})}</small>
          <span class="ac"><button data-ren="${esc(x)}">${t("tags.rename")}</button><button class="del" data-apaga="${esc(x)}">${t("tags.delete")}</button></span></div>`).join("") || `<div class="sub" style="padding:8px 6px">${t("tags.none")}</div>`}
        <div class="nota">${t("tags.note")}</div></div>`;
      $("tgc").onclick = async () => { const n = $("tgn").value.trim().slice(0, 40); if (!n || TG.tags[n]) return; TG.tags[n] = cor; await salvaTags(); desenha(); };
      $("tgn").onkeydown = e => { if (e.key === "Enter") $("tgc").click(); };
    };
    desenha();
    $("ov").onclick = async e => {
      const b = e.target.closest("[data-cor],[data-recor],[data-ren],[data-apaga]"); if (!b) return;
      if (b.dataset.cor) { cor = b.dataset.cor; return desenha(); }
      if (b.dataset.recor) { const x = b.dataset.recor; TG.tags[x] = COR[(COR.indexOf(TG.tags[x]) + 1) % COR.length]; }
      if (b.dataset.ren) { const x = b.dataset.ren, n = prompt(t("tags.renameto"), x)?.trim().slice(0, 40); if (!n || n === x || TG.tags[n]) return;
        TG.tags[n] = TG.tags[x]; delete TG.tags[x]; for (const k in TG.of) TG.of[k] = TG.of[k].map(v => v === x ? n : v); if (V.tag === x) V.tag = n; }
      if (b.dataset.apaga) { const x = b.dataset.apaga; if (!confirm(t("tags.confirmdel", {tag: x}))) return; delete TG.tags[x]; }
      try { await salvaTags(); } catch (x) { alert(x.message); } desenha();
    };
  }

  // ---- clicks
  document.addEventListener("click", async e => {
    const el = e.target;
    if (el.closest("[data-fecha]")) { if (!larga()) return; $("ov").onclick = null; return fecha(); }
    if (el.closest("[data-pedita]")) return dlgPresets();
    if (el.closest("[data-testar]")) return dlgTestes();
    const sb = el.closest("[data-sub]"); if (sb) return location.hash = "plan?s=" + encodeURIComponent(sb.dataset.sub);
    if (el.closest("[data-psalva]")) {
      const erro = x => { $("pjerr").hidden = false; $("pjerr").textContent = x; };
      let L; try { L = JSON.parse($("pjson").value); } catch (x) { return erro(tx("m.badjson", {e: x.message})); }
      try { await salvaPresets(L); } catch (x) { return erro(x.message); }
      return fecha();
    }
    const ox = el.closest("[data-onnx]");
    if (ox) { const k = ox.dataset.onnx; if (!confirm(tx("m.dlconfirm", {p: k, list: (PR.faltando[k] || []).join("\n")}))) return;
      try { await P.api("/api/modelos/baixar?preset=" + encodeURIComponent(k)); } catch (x) { alert(x.message); } return carregaMet(); }
    const pp = el.closest("[data-ppad]");
    if (pp) { const k = pp.dataset.ppad; if (!confirm(tx("m.defconfirm", {p: k}))) return;
      try { await salvaPresets(PR.presets.map(({padrao, ...p}) => p.nome === k && k !== "baseline" ? {...p, padrao: true} : p)); } catch (x) { alert(x.message); } return; }
    if (el.closest("[data-tsenvia]")) {
      const L = [...TS.c].map(acha).filter(Boolean), M = [...TS.p], n = L.length * M.length; if (!n || enviando) return;
      return envia(tx("m.queuen", {n}), async () => {
        const erros = [];
        for (const s of L) for (const m of M) try { await P.api(`/api/fila?${qgn(s)}&etapa=teste&preset=${encodeURIComponent(m)}`); } catch (x) { erros.push(`${s.titulo || s.name} · ${m}: ${x.message}`); }
        TS.c.clear(); TS.p.clear(); carregaMet();
        if (erros.length) { fecha(); throw new Error(tx("m.notqueued") + "\n" + erros.join("\n")); }
      });
    }
    const cx = el.closest("[data-cx]");
    if (cx) { e.preventDefault(); const k = cx.closest("[data-k]").dataset.k;
      const K = filtrados().map(key), a = K.indexOf(ancora), b = K.indexOf(k);
      if (e.shiftKey && a >= 0) for (const x of K.slice(Math.min(a, b), Math.max(a, b) + 1)) sel.add(x); else sel.has(k) ? sel.delete(k) : sel.add(k);
      ancora = k; getSelection()?.removeAllRanges(); return render(true); }
    const f = el.closest("[data-f]"); if (f) { V.f = f.dataset.f; guarda(); return render(true); }
    const tgb = el.closest("[data-tag]"); if (tgb) { V.tag = V.tag === tgb.dataset.tag ? "" : tgb.dataset.tag; guarda(); return render(true); }
    const vw = el.closest("[data-view]"); if (vw) { e.preventDefault(); V.view = vw.dataset.view; guarda(); return render(true); }
    if (el.closest("[data-gtags]")) { $("ov").onclick = null; return dlgTags(); }
    if (el.closest("[data-ptags]")) { $("ov").onclick = null; return popTags(); }
    if (el.closest("[data-todas]")) { filtrados().forEach(s => sel.add(key(s))); return render(true); }
    if (el.closest("[data-limpa]")) { sel.clear(); return render(true); }
    if (el.closest("[data-novo]")) return abreNovo();
    if (el.closest("[data-treino]")) { TP.on = true; pjParciais(true); return document.querySelector("[data-tp] [data-pde]")?.focus(); }
    const md = el.closest("[data-mod]");
    if (md) { PJ.mod = md.dataset.mod; return pintaEscolha(); }
    const ab = el.closest("[data-aba]"); if (ab) { PJ.aba = ab.dataset.aba; return pjParciais(true); }
    const xp = el.closest("[data-exp]");
    if (xp) { try { await P.api("/api/explorer?p=" + encodeURIComponent(xp.dataset.exp)); } catch (x) { alert(x.message); } return; }
    const ch = el.closest("[data-cheia]");
    if (ch) { ch.textContent = t($("pjVis").classList.toggle("cheia") ? "pj.exitfull" : "pj.fullscreen"); return; }
    if (el.closest("[data-rodar]")) return rodar();
    if (el.closest("[data-tpx]")) { TP.on = false; return pjParciais(true); }
    const tab = el.closest("[data-tpab]"); if (tab) { TP.ab = TP.ab === +tab.dataset.tpab ? 0 : +tab.dataset.tpab; return pintaTP(); }
    if (el.closest("[data-tpadv]")) { TP.adv = !TP.adv; return pintaTP(); }
    const tc = el.closest("[data-tpcat]");
    if (tc) { const E = TP.ed, k = tpTr(E), L = porEtapa("treino").filter(m => m.saida === tc.dataset.tpcat);
      if (plg(E.etapas[k]?.plugin)?.saida !== tc.dataset.tpcat && L.length) { E.etapas[k] = passo((L.find(m => m.status === "instalado") || L[0]).id); const fora = arruma(E); TP.msg = fora.length ? {ok: false, txt: tx("pl.dropped", {l: fora.join(", ")})} : null; TP.ab = 3; }
      return pintaTP(); }
    const tm = el.closest("[data-tpmodo]");
    if (tm) { const x = TP.ed.etapas[tpTr(TP.ed)]; x.params = {...x.params, iters: tpIt()[tm.dataset.tpmodo]}; return pintaTP(); }
    if (el.closest("[data-tpsave]")) { try { await salvaTP(); TP.msg = {ok: true, txt: tx("pl.saved", {nome: TP.ed.nome})}; } catch (x) { TP.msg = {ok: false, txt: x.message}; } return pintaTP(); }
    if (el.closest("[data-tpgo]")) { const s = pjCena(); if (!s || tpPorque(s)) return; PJ.mod = tpSuja() ? TP.ed.nome.trim() : TP.ed.de; await rodar(); return pintaTP(); }
    if (el.closest("[data-tpreset]")) { if (!confirm(tx("tp.resetconfirm"))) return;
      try { AJ = await P.api("/api/ajustes", JSON.stringify({it_teste: null, it_final: null})); } catch (x) { alert(x.message); }
      abreTP(""); PJ.mod = ""; return pintaTP(); }
    const row = el.closest("[data-href]"); if (row && !el.closest("a,button")) return location.href = row.dataset.href;
    const lg = el.closest("[data-lang]"); if (lg) { localStorage.setItem("sc_lang", lg.dataset.lang); return location.reload(); }
    const lf = el.closest("[data-lform]"); if (lf) { LI = {...LI, form: lf.dataset.lform === "1", edita: null}; return render(true); }
    const le = el.closest("[data-ledit]"); if (le) { LI = {...LI, form: true, edita: le.dataset.ledit}; return render(true); }
    const ld = el.closest("[data-ldel]"); if (ld) { if (!confirm(t("k.confirmdel"))) return; try { await P.api("/api/licoes/apagar?id=" + encodeURIComponent(ld.dataset.ldel)); } catch (x) { alert(x.message); } return carregaSaber(); }
    const pd = el.closest("[data-pdel]"); if (pd) { if (!confirm(t("k.confirmdel"))) return; try { await P.api("/api/papers/apagar?id=" + encodeURIComponent(pd.dataset.pdel)); } catch (x) { alert(x.message); } return carregaSaber(); }
    const pn = el.closest("[data-pnota]");
    if (pn) { const p = PA.papers.find(x => x.id === pn.dataset.pnota), nota = prompt(t("k.note"), p?.nota || ""); if (nota == null) return;
      try { await P.api("/api/papers", JSON.stringify({id: pn.dataset.pnota, nota})); } catch (x) { alert(x.message); } return carregaSaber(); }
    if (el.closest("[data-novos]")) { NV = 0; render(true); try { NV = await P.get("/api/papers/novos"); } catch (x) { NV = {erro: x.message, papers: []}; } return render(true); }
    const pa = el.closest("[data-padd]");
    if (pa) { pa.disabled = true; try { await P.api("/api/papers", JSON.stringify({ref: pa.dataset.padd})); NV.papers = NV.papers.filter(p => p.id !== pa.dataset.padd); } catch (x) { alert(x.message); } return carregaSaber(); }
    if (el.closest("[data-tabre]")) return abreTerminal();
    if (el.closest("[data-tfecha]")) return tpost("fechar").catch(x => alert(x.message));
    if (el.closest("[data-mteste]")) {
      const f = el.closest("form"); if (!await salvaModelo(f)) return;
      MD = {...MD, msg: {ok: true, txt: t("loading")}}; render(true);
      try { const r = await P.api("/api/modelo/teste", "{}"); MD = {...MD, msg: {ok: true, txt: t("m.testok", {ms: r.ms, r: r.resposta})}}; }
      catch (x) { MD = {...MD, msg: {ok: false, txt: x.message}}; }
      return render(true);
    }
    if (el.closest("[data-mlista]")) {
      const f = el.closest("form"); if (!await salvaModelo(f)) return;
      try { MD = {...MD, lista: (await P.get("/api/modelo/lista")).modelos, msg: {ok: true, txt: t("m.listed")}}; } catch (x) { MD = {...MD, msg: {ok: false, txt: x.message}}; }
      return render(true);
    }
    if (el.closest("[data-mchave]")) return salvaModelo(el.closest("form"), {apagar_chave: true});
    const cp = el.closest("[data-copia]");
    if (cp) { await navigator.clipboard.writeText($(cp.dataset.copia).textContent).catch(() => {}); cp.textContent = t("a.copied"); return; }
    if (el.closest("[data-ajload]")) return carregaAj();
    if (el.closest("[data-ajreset]")) { const a = AJ.mudados; return salvaAj(Object.fromEntries(Object.keys(a).map(k => [k, null])), "ajundo", a); }
    if (el.closest("[data-ajundo]")) return salvaAj(AJantes);
    const pz = el.closest("[data-pausa]");
    if (pz) { try { await P.api(`/api/fila/pausa?on=${pz.dataset.pausa}`); } catch (x) { alert(x.message); } pollAgora(); return pollFila(); }
    const mt = el.closest("[data-mt]"); if (mt) { e.preventDefault(); MT.aba = mt.dataset.mt; localStorage.setItem("sc_mt", MT.aba); return render(true); }
    const ef = el.closest("[data-ef]"); if (ef) { MT.ef = ef.dataset.ef; return render(true); }
    const pe = el.closest("[data-pe]"); if (pe) { abreEd(pe.dataset.pe); return render(true); }
    if (el.closest("[data-pnovo]")) { if (!MT.cat || MT.cat.erro) return; abreEd(); return render(true); }
    if (el.closest("[data-mretry]")) { MT.cat = null; render(true); if (rota() === "setup") carregaMotores(); return carregaMetodos(); }
    const us = el.closest("[data-usar]"); if (us) return usaMotor(us.dataset.usar, us.dataset.cam);
    if (el.closest("[data-usatudo]")) { for (const k of MO.faltando) { const a = achadosOk(k)[0]; if (a) await usaMotor(a.id, a.caminho); } return; }
    if (el.closest("[data-procura]")) return carregaMotores(true);
    const ci = el.closest("[data-cancinst]");
    if (ci) { ci.disabled = true; try { await P.api(`/api/plugins/cancelar?id=${encodeURIComponent(ci.dataset.cancinst)}`); } catch (x) { alert(x.message); } await carregaMetodos(); return rota() === "setup" ? carregaMotores() : undefined; }
    if (el.closest("[data-depois]")) {  // "not now" also stops any download in progress
      const cat = await P.api("/api/metodos").catch(() => ({}));
      for (const m of cat.plugins || []) if (m.status === "instalando") try { await P.api(`/api/plugins/cancelar?id=${encodeURIComponent(m.id)}`); } catch (x) {}
      MT.cat = null; location.hash = "projects"; return; }
    const apt = el.closest("[data-aponta]");
    if (apt) { const k = apt.dataset.aponta, c = window.splatcaster ? await window.splatcaster.escolhe(nomeMotor(k)) : prompt(t("su.path", {m: nomeMotor(k)}));  // the browser has no file path: only the app has the picker
      return c ? usaMotor(k, c) : undefined; }
    const ins = el.closest("[data-inst]");
    if (ins) { const m = plg(ins.dataset.inst);
      if (!confirm(t("pl.confirm", {nome: m.nome, lic: m.licenca, size: m.tamanho_mb ? P.mb(m.tamanho_mb * 2 ** 20) + (m.disco_mb ? t("pl.disk", {d: P.mb(m.disco_mb * 2 ** 20)}) : "") : "—"}) + (m.comercial === false ? "\n" + t("pl.noncomwarn") : ""))) return;
      try { await P.api(`/api/plugins/instalar?id=${encodeURIComponent(m.id)}&ok=1`); } catch (x) { alert(x.message); } await carregaMetodos(); return rota() === "setup" ? carregaMotores() : undefined; }
    const rm = el.closest("[data-rm]"); if (rm) { const E = rm.closest("[data-tp]") ? TP.ed : MT.ed; E.etapas.splice(+rm.dataset.rm, 1); arruma(E); MT.msg = TP.msg = null; return E === TP.ed ? pintaTP() : render(true); }
    const pc = el.closest("[data-pc]"); if (pc) { const k = pc.dataset.pc; MT.cenas.has(k) ? MT.cenas.delete(k) : MT.cenas.add(k); return render(true); }
    if (el.closest("[data-psave]")) return salvaPipe();
    if (el.closest("[data-pq]")) { if (!bloqueado() && confirm(t("pl.enqconfirm", {n: MT.cenas.size, nome: MT.ed.nome}))) enfileiraPipe(); return; }
    const mvb = el.closest("[data-mover]");
    if (mvb) { const L = [...document.querySelectorAll(".jq[data-jid]")].map(r => r.dataset.jid), k = L.indexOf(mvb.dataset.mover), d = +mvb.dataset.d;
      [L[k], L[k + d]] = [L[k + d], L[k]]; return ordena(L); }
    const en = el.closest("[data-encerra]");
    if (en) { if (!confirm(t("q.confirmstop", {name: en.dataset.nome, pid: en.dataset.encerra}))) return; try { await P.api("/api/proc/encerrar?pid=" + en.dataset.encerra, ""); } catch (x) { alert(x.message); } await pollAgora(); return pollFila(); }
    const cn = el.closest("[data-cancel]");
    if (cn) { if (!confirm(t("q.confirmcancel"))) return; try { await P.cancelar(cn.dataset.cancel); } catch (x) { alert(x.message); } return rota() === "methods" ? carregaMet() : pollFila(); }
    if (el.closest("[data-scancel]")) {
      const J = [...sel].map(acha).filter(Boolean).flatMap(jobs); if (!J.length || !confirm(tx("sel.cancelconfirm", {n: J.length}))) return;
      for (const j of J) try { await P.cancelar(j.id); } catch (x) { alert(x.message); }
      pollFila(); return pollState();
    }
    const rn = el.closest("[data-run]");
    if (rn) {
      if (bloqueado()) return;
      const et = rn.dataset.run, L = [...sel].map(acha).filter(s => s && roda(s, et));
      if (enviando || !L.length || !confirm(tx("sel.runconfirm_" + et, {n: L.length, list: L.map(s => s.titulo || s.name).join(", ")}))) return;
      return envia(t("sel.n", {n: L.length}), async () => {
        const erros = [];
        for (const s of L) {
          try { await P.fila(s, et); } catch (x) { erros.push(`${s.name}: ${x.message}`); } }
        sel.clear(); if (erros.length) throw new Error(erros.join("\n"));
      });
    }
    if (el.closest("[data-del]")) {
      const L = [...sel].map(acha).filter(s => s && livre(s));
      if (!L.length || !confirm(tx("sel.delconfirm", {n: L.length, gb: gb(L.reduce((a, s) => a + (s.mb || 0), 0)), list: L.map(s => `${s.titulo || s.name} (${gb(s.mb)})`).join("\n")}))) return;
      const erros = []; let livres = 0;
      for (const s of L) try { const r = await P.api(`/api/delete?g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}`); livres += r.freed_mb || 0; if (r.errors?.length) erros.push(`${s.name}: ${r.errors.join(", ")}`); } catch (x) { erros.push(`${s.name}: ${x.message}`); }
      alert(tx("sel.freed", {gb: gb(livres)}) + (erros.length ? "\n\n" + tx("sel.delerrors") + "\n" + erros.join("\n") : ""));
      sel.clear(); return pollState();
    }
  });
  async function carregaSaber() {
    const [l, p] = await Promise.all([P.get("/api/licoes").catch(() => ({licoes: []})), P.get("/api/papers").catch(() => ({papers: [], status: []}))]);
    LI = {...LI, ...l}; PA = p; render();  // not forced: an open form keeps what was typed
  }
  async function pergunta(q) {
    if (!q.trim()) return;
    if (rota() !== "knowledge") location.hash = "knowledge";
    AK = 0; render(true);
    try { AK = await P.get("/api/ask?q=" + encodeURIComponent(q)); } catch (x) { AK = {q, hits: [], erro_modelo: x.message}; }
    render(true);
  }
  document.addEventListener("submit", async e => {
    const f = e.target; e.preventDefault();
    if (f.matches("[data-ask]")) return pergunta(f.q.value);
    if (f.matches("[data-pia]")) return pedeIA(f.q.value);
    if (f.matches("[data-mtq],[data-ped]")) return;
    if (f.matches("[data-modelo]")) return salvaModelo(f);
    if (f.matches("[data-chat]")) {
      const q = f.q.value.trim(); if (!q || CHo) return;
      CH.push({role: "user", content: q}); CHo = true; render(true);
      try { const r = await P.api("/api/chat", JSON.stringify({historico: CH.map(({role, content}) => ({role, content}))})); CH.push({role: "assistant", content: r.resposta || "…", acoes: r.acoes}); }
      catch (x) { CH.push({role: "assistant", content: x.message, acoes: []}); }
      CHo = false; try { AG = await P.get("/api/agentes"); } catch (x) {} render(true); $("main").querySelector(".chat")?.lastElementChild?.scrollIntoView({block: "nearest"});
      return pollFila();
    }
    if (f.matches("[data-licao]")) {
      const [g, ...n] = (f.proj.value || "").split("/");
      try { await P.api("/api/licoes", JSON.stringify({id: f.lid.value || undefined, texto: f.texto.value, prova: f.prova.value, g: g || null, n: n.join("/") || null})); LI = {...LI, form: false, edita: null}; render(true); }
      catch (x) { return alert(x.message); }
      return carregaSaber();
    }
    if (f.matches("[data-paper]")) { f.querySelector("button").disabled = true; f.querySelector("button").textContent = t("loading"); try { await P.api("/api/papers", JSON.stringify({ref: f.ref.value})); } catch (x) { f.querySelector("button").disabled = false; f.querySelector("button").textContent = t("k.add"); return alert(x.message); } return carregaSaber(); }
  });
  const formModelo = f => ({url: f.url.value, model: f.model.value, key: f.key.value || undefined, pode_mudar: f.pode_mudar.checked, pode_cancelar: f.pode_cancelar.checked});
  async function salvaModelo(f, extra) {  // saves; returns false and shows the error when it fails
    try { MD = {...MD, ...await P.api("/api/modelo", JSON.stringify({...formModelo(f), ...extra})), msg: {ok: true, txt: t("m.saved")}}; MD = {...MD, ...await P.get("/api/modelo")}; render(true); return true; }
    catch (x) { MD = {...MD, msg: {ok: false, txt: x.message}}; render(true); return false; }
  }
  async function ordena(ids) { try { await P.api("/api/fila/ordem", JSON.stringify({ids})); } catch (x) { alert(x.message); } return pollFila(); }
  let arr = null;  // queue row being dragged
  document.addEventListener("dragstart", e => { const r = e.target.closest?.(".jq[data-jid]"); if (r) { arr = r; r.classList.add("arr"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", r.dataset.jid); } });
  document.addEventListener("dragover", e => { const r = arr && e.target.closest?.(".jq[data-jid]"); if (!r || r === arr) return;
    e.preventDefault(); const b = r.getBoundingClientRect(); r.parentNode.insertBefore(arr, e.clientY > b.top + b.height / 2 ? r.nextSibling : r); });
  document.addEventListener("dragend", () => { if (!arr) return; arr.classList.remove("arr"); arr = null; ordena([...document.querySelectorAll(".jq[data-jid]")].map(r => r.dataset.jid)); });
  document.addEventListener("change", e => {
    const el = e.target; if (!el.form || !("ajf" in el.form.dataset) || !el.name || !el.reportValidity()) return;
    const k = el.name, tipo = typeof AJ.fabrica[k];
    salvaAj({[k]: el.type === "checkbox" ? el.checked : k === "vram_mb" ? Math.round(el.value * 1024) : tipo === "boolean" ? el.value === "true" : tipo === "number" ? Math.round(el.value) : el.value}, el.id);
  });
  document.addEventListener("change", async e => {
    const s = e.target.closest("[data-pst]"); if (!s) return;
    try { await P.api("/api/papers", JSON.stringify({id: s.dataset.pst, status: s.value})); } catch (x) { alert(x.message); } carregaSaber();
  });
  document.addEventListener("change", e => {
    const d = e.target.dataset || {};
    if ("cmp" in d) { const s = acha(e.target.value); history.replaceState(null, "", "#methods?" + qgn(s)); CMP.R = null; render(true); carregaMet(); }
    if (d.ts) { TS[d.ts][e.target.checked ? "add" : "delete"](e.target.value); contaTestes(); }
  });
  document.addEventListener("change", e => { const k = {ord: "ord", grp: "grp"}[e.target.id]; if (k) { V[k] = e.target.value; guarda(); render(true); } });
  $("q").addEventListener("keydown", e => { if (e.key === "Enter" && e.target.value.trim().startsWith("?")) { pergunta(e.target.value.trim().slice(1)); e.target.value = ""; V.q = ""; } });
  $("q").addEventListener("input", e => { if (e.target.value.startsWith("?")) return; V.q = e.target.value.trim().toLowerCase(); if (rota() !== "projects") location.hash = "projects"; else render(true); });
  addEventListener("keydown", e => {
    if (e.key === "Escape") { if (!larga()) return; fecha(); $("pjVis")?.classList.remove("cheia"); if (sel.size) { sel.clear(); render(true); } }
    if (e.key === "k" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $("q").focus(); }
    if (e.altKey && !e.ctrlKey && /^[1-6]$/.test(e.key)) { e.preventDefault(); location.hash = [...ROTAS.map(x => x[0]), "settings"][e.key - 1]; }
    if (e.key.toLowerCase() === "f" && !e.ctrlKey && !e.altKey && !e.metaKey && !e.target.closest?.("input,textarea,select,dialog,[contenteditable]")) location.hash = "queue";
  });

  // ---- new project: drop photos anywhere on Projects, or the + button
  let npF = [];
  const slug = s => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 60);
  function npAtualiza() {
    const ok = !!slug($("npNome").value.trim()), mb = npF.reduce((a, f) => a + f.size, 0);
    $("npRes").textContent = npF.length ? t("np.files", {n: npF.length, size: P.mb(mb)}) : "";
    $("npOk").disabled = !ok; $("npOk").textContent = npF.length ? t("np.createsend", {n: npF.length}) : t("np.create");
  }
  function npAdd(files) {
    const {fotos} = P.separa(files); npF = npF.concat(fotos);
    if (!$("npNome").value.trim() && fotos[0]?.webkitRelativePath) $("npNome").value = fotos[0].webkitRelativePath.split("/")[0];
    npAtualiza();
  }
  function abreNovo() {
    npF = []; $("npNome").value = ""; $("npT").textContent = t("new_project"); $("npL").textContent = t("np.name");
    $("zona").textContent = t("np.drop"); $("npCanc").textContent = t("cancel"); npAtualiza(); $("np").showModal(); $("npNome").focus();
  }
  $("npNome").oninput = npAtualiza;
  $("npCanc").onclick = () => $("np").close();
  $("zona").onclick = () => $("npArq").click();
  $("npArq").onchange = e => { npAdd([...e.target.files]); e.target.value = ""; };
  $("np").addEventListener("dragover", e => { e.preventDefault(); $("zona").classList.add("on"); });
  $("np").addEventListener("drop", async e => { e.preventDefault(); e.stopPropagation(); $("zona").classList.remove("on"); npAdd(await P.doDrop(e.dataTransfer)); });
  $("npOk").onclick = async () => {
    $("npOk").disabled = $("npCanc").disabled = true;
    try {
      const r = await P.api("/api/novo", JSON.stringify({titulo: $("npNome").value.trim()}));
      const erros = npF.length ? await P.enviar(r.g, r.n, npF, (f, n) => { $("npRes").textContent = t("np.sending", {f, n}); }) : [];
      if (erros.length) alert(erros.slice(0, 8).join("\n"));
      $("np").close(); location.hash = `project?g=${encodeURIComponent(r.g)}&n=${encodeURIComponent(r.n)}`;
    } catch (x) { alert(x.message); $("npCanc").disabled = false; npAtualiza(); }
  };
  const temArq = e => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
  // photos dropped on a project (its card, row or page) go into it; anywhere else they start a new project
  const aceita = s => s && ["photos", "video"].includes(s.kind) && livre(s) ? s : null;
  const alvo = e => { const c = e.target.closest?.("#main [data-k]"); return c ? {el: c, s: aceita(acha(c.dataset.k))} : rota() === "project" ? {el: $("main"), s: aceita(pjCena())} : {}; };
  const semAlvo = () => document.querySelectorAll(".alvo").forEach(x => x.classList.remove("alvo"));
  addEventListener("dragover", e => { if (!temArq(e) || $("np").open) return; e.preventDefault(); semAlvo(); const a = alvo(e);
    a.s && a.el.classList.add("alvo"); e.dataTransfer.dropEffect = a.el && !a.s ? "none" : "copy"; document.body.classList.toggle("arrastando", !a.el); });
  addEventListener("dragleave", e => { if (!e.relatedTarget) { semAlvo(); document.body.classList.remove("arrastando"); } });
  addEventListener("drop", async e => {
    if (!temArq(e) || $("np").open) return;
    e.preventDefault(); semAlvo(); document.body.classList.remove("arrastando");
    const a = alvo(e), files = await P.doDrop(e.dataTransfer);
    if (!a.el) { abreNovo(); return npAdd(files); }
    const {fotos} = P.separa(files); if (!a.s || !fotos.length) return;
    envia(tx("proj.adding", {n: fotos.length, p: a.s.titulo || a.s.name}), async () => {
      const erros = await P.enviar(a.s.group, a.s.name, fotos, (f, n) => { $("carrD").textContent = tx("np.sending", {f, n}); });
      if (erros.length) throw new Error(erros.slice(0, 8).join("\n"));
    });
  });

  abreRota();
  pollState(); setInterval(() => { if (!$("ov").innerHTML) pollState(); }, 5000);
  pollAgora(); setInterval(pollAgora, 10000);
  const vivo = r => document.visibilityState === "visible" && !$("ov").innerHTML && r.includes(rota());
  setInterval(() => { if (vivo(["methods"])) carregaMet(); }, 10000);
  setInterval(() => { if (vivo(["plan", "docs"])) carregaPlano(); }, 20000);
  pollFila();
})();
