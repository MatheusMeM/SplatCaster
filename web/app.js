// Moldura de programa do SplatCaster: barra lateral, barra de título, barra de status e "Abrir" (Ctrl+K).
// Entra em todas as páginas depois do comum.js; a página continua igual por dentro.
(() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const svg = d => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
  const IC = {
    cenas: svg('<rect x="3" y="3" width="7.5" height="7.5" rx="1"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1"/>'),
    splat: svg('<circle cx="12" cy="12" r="3.2"/><ellipse cx="12" cy="12" rx="9" ry="4.2"/><ellipse cx="12" cy="12" rx="4.2" ry="9"/>'),
    plano: svg('<path d="M5 4h14v16H5z"/><path d="M8.5 9h7M8.5 12.5h7M8.5 16h4"/>'),
    testes: svg('<path d="M9 3v6.5L4 19a1.5 1.5 0 0 0 1.3 2h13.4A1.5 1.5 0 0 0 20 19l-5-9.5V3"/><path d="M8 3h8M7 15h10"/>'),
    fila: svg('<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="19" cy="18" r="1.6"/>'),
    docs: svg('<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>'),
    abrir: svg('<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>'),
  };
  const ultimo = () => { try { return localStorage.getItem("app_ultimo_splat"); } catch (e) { return null; } };
  // a moldura das páginas de detalhe aponta para as telas do index (SplatCaster); nome no idioma escolhido lá
  const pt = (localStorage.getItem("sc_lang") || "en") === "pt-BR", w = (en, p) => pt ? p : en;
  const ITENS = [
    {id: "cenas", nome: w("Projects", "Projetos"), href: "./#projects", tecla: "1", ativo: p => p.endsWith("/fotos.html") || p.endsWith("/classic.html")},
    {id: "splat", nome: "Splat", href: () => ultimo() || "./", tecla: "2", ativo: p => p.endsWith("/viewer.html"), dica: w("last splat opened", "último splat aberto")},
    {id: "fila", nome: w("Queue", "Fila"), href: "./#queue", tecla: "3", ativo: p => p.endsWith("/controle.html")},
    {id: "testes", nome: w("Methods", "Métodos"), href: "./#methods", tecla: "4", ativo: p => p.endsWith("/testes.html")},
    {id: "plano", nome: w("Knowledge", "Saber"), href: "./#knowledge", tecla: "5", ativo: p => p.endsWith("/plano.html")},
  ];
  const href = it => typeof it.href === "function" ? it.href() : it.href;
  const visor = location.pathname.endsWith("/viewer.html");

  function monta() {
    if (new URLSearchParams(location.search).has("embed")) return;  // visualizador dentro da página de projeto: sem moldura
    document.body.classList.add("app");
    if (visor) {
      document.body.classList.add("vw");
      try { localStorage.setItem("app_ultimo_splat", location.pathname.slice(1) + location.search); } catch (e) {}
      largura();
    }
    const p = location.pathname;
    const rail = document.createElement("nav");
    rail.className = "rail"; rail.setAttribute("aria-label", "seções");
    rail.innerHTML = `<a class="logo" href="./" title="SplatCaster"><img src="icone.svg" alt="SplatCaster"></a>` +
      ITENS.map(it => `<a class="it ${it.ativo(p) ? "on" : ""}" data-it="${it.id}" href="${esc(href(it))}" title="${esc(it.nome)}${it.dica ? " · " + it.dica : ""} · Alt+${it.tecla}">${IC[it.id]}<span>${esc(it.nome)}</span></a>`).join("") +
      `<span class="sp"></span><button class="it" id="appAbrir" title="Abrir cena ou splat pelo nome · Ctrl+K">${IC.abrir}<span>Abrir</span></button>`;
    const tit = document.createElement("header");
    tit.className = "appbar";
    const PAG = {"classic.html": "Cenas", "fotos.html": "Fotos do projeto", "viewer.html": "Splat", "plano.html": "Plano", "testes.html": "Testes", "controle.html": "Atividade"};
    const pag = PAG[p.split("/").pop() || "/"] || PAG["/"];
    tit.innerHTML = `<span class="bc"><b>SplatCaster</b>${pag ? `<i>/</i>${esc(pag)}` : ""}</span>
      <span class="wm">SplatCaster</span>
      <span class="ac"><button class="kbd" id="appAbrir2" title="Abrir cena ou splat pelo nome">Abrir <kbd>Ctrl</kbd><kbd>K</kbd></button></span>`;
    const st = document.createElement("footer");
    st.className = "statusbar";
    st.innerHTML = `<span class="s" id="sbSrv"><i class="dot"></i>servidor</span><span class="s" id="sbGpu">GPU –</span>
      <span class="s"><span class="mini"><i id="sbVramB"></i></span><span id="sbVram">VRAM –</span></span><span class="s" id="sbTemp">–</span>
      <span class="s" id="sbProc">–</span><span class="s" id="sbFila">fila –</span><span class="grow"></span><span class="s" id="sbUpd"></span>`;
    document.body.prepend(rail, tit);
    document.body.append(st);
    const upd = document.getElementById("upd"); // as páginas escrevem a hora da última leitura aqui
    if (upd) document.getElementById("sbUpd").append(upd);
    for (const b of ["appAbrir", "appAbrir2"]) document.getElementById(b).onclick = abrir;
    addEventListener("hashchange", () => rail.querySelectorAll(".it[data-it]").forEach(a => a.classList.toggle("on", ITENS.find(i => i.id === a.dataset.it).ativo(location.pathname))));
    status(); setInterval(status, 10000);
  }

  // ---- visualizador: arrastar a borda da barra lateral muda a largura (guardada); duplo clique volta ao padrão
  function largura() {
    const PADRAO = 400, MIN = 300, raiz = document.documentElement;
    const lim = w => Math.round(Math.max(MIN, Math.min(w, innerWidth - 360)));
    const aplica = w => { raiz.style.setProperty("--pw", lim(w) + "px"); dispatchEvent(new Event("resize")); };
    let w = PADRAO;
    try { w = +localStorage.getItem("vw_largura") || PADRAO; } catch (e) {}
    raiz.style.setProperty("--pw", lim(w) + "px");
    const h = document.createElement("div");
    h.id = "pwH"; h.title = "Arraste para mudar a largura · duplo clique volta a " + PADRAO + " px";
    document.body.append(h);
    h.onpointerdown = e => {
      h.setPointerCapture(e.pointerId); h.classList.add("on"); document.body.classList.add("pw-arrasta");
      h.onpointermove = m => aplica(innerWidth - m.clientX);
      h.onpointerup = () => {
        h.onpointermove = null; h.classList.remove("on"); document.body.classList.remove("pw-arrasta");
        try { localStorage.setItem("vw_largura", parseInt(getComputedStyle(raiz).getPropertyValue("--pw"))); } catch (x) {}
      };
    };
    h.ondblclick = () => { aplica(PADRAO); try { localStorage.setItem("vw_largura", PADRAO); } catch (x) {} };
    addEventListener("resize", () => { const v = parseInt(getComputedStyle(raiz).getPropertyValue("--pw")); if (v !== lim(v)) raiz.style.setProperty("--pw", lim(v) + "px"); });
  }

  // ---- barra de status: GPU, temperatura (aviso a partir de 85 °C), processos e fila
  async function status() {
    try {
      const a = await (await fetch("/api/agora", {cache: "no-store"})).json(), g = a.gpu;
      document.getElementById("sbSrv").className = "s ok";
      document.getElementById("sbGpu").innerHTML = g ? `${esc(g.nome.replace(/NVIDIA GeForce |Laptop GPU/g, "").trim())} <b>${g.uso}%</b>` : "GPU sem leitura";
      const vr = g ? g.mem_mb / g.mem_total_mb : 0;
      document.getElementById("sbVram").textContent = g ? `${(g.mem_mb / 1024).toFixed(1)}/${(g.mem_total_mb / 1024).toFixed(0)} GB` : "VRAM –";
      document.getElementById("sbVramB").style.width = Math.round(100 * vr) + "%";
      const t = document.getElementById("sbTemp");
      t.textContent = g ? `${g.temp} °C` : "–"; t.className = "s " + (g && g.temp >= 85 ? "quente" : "");
      t.title = g && g.temp >= 85 ? "GPU quente. Não começar outro treino." : "temperatura da GPU";
      const pr = a.procs || [];
      const pe = document.getElementById("sbProc");
      pe.textContent = (a.trava ? "trava · " : "") + (pr.length ? pr.map(x => x.nome.replace(/\.exe$/i, "")).join(" · ") : a.trava ? "sem processo" : "GPU livre de treino");
      pe.title = pr.map(x => `${x.nome} (PID ${x.pid}) ${x.cmd}`).join("\n");
      const dup = pr.length - new Set(pr.map(x => x.cmd)).size; // mesmo comando duas vezes = treino disparado em dobro
      pe.className = "s " + (dup ? "quente" : pr.length ? "ativo" : "");
      if (dup) { pe.textContent = `${dup + 1}× o mesmo treino`; pe.title = "Dois processos com o mesmo comando na GPU. Parar um deles.\n" + pe.title; }
      document.getElementById("sbFila").innerHTML = `fila <b>${a.fila_rodando}</b> rodando · <b>${a.fila_espera}</b> esperando`;
    } catch (e) {
      document.getElementById("sbSrv").className = "s off";
    }
  }

  // ---- Abrir (Ctrl+K): toda cena e todo splat pelo nome, mais as seções
  let dlg, itens = [], sel = 0;
  async function abrir() {
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.className = "pal";
      dlg.innerHTML = `<input id="palQ" placeholder="Nome da cena, do splat ou da seção" autocomplete="off" spellcheck="false"><div id="palL" role="listbox"></div>
        <div class="pf"><span><kbd>↑</kbd><kbd>↓</kbd> escolher</span><span><kbd>Enter</kbd> abrir</span><span><kbd>Esc</kbd> fechar</span></div>`;
      document.body.append(dlg);
      dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });
      const q = dlg.querySelector("#palQ");
      q.oninput = () => { sel = 0; lista(); };
      q.onkeydown = e => {
        const n = dlg.querySelectorAll(".pi").length;
        if (e.key === "ArrowDown") { sel = Math.min(n - 1, sel + 1); lista(); e.preventDefault(); }
        else if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); lista(); e.preventDefault(); }
        else if (e.key === "Enter") { const a = dlg.querySelectorAll(".pi")[sel]; if (a) location.href = a.getAttribute("href"); }
      };
    }
    dlg.showModal();
    const q = dlg.querySelector("#palQ"); q.value = ""; q.focus(); sel = 0;
    itens = ITENS.map(it => ({tipo: "seção", nome: it.nome, sub: "Alt+" + it.tecla, href: href(it)}));
    lista();
    try {
      const d = await (await fetch("/api/state", {cache: "no-store"})).json();
      const cenas = d.scenes.filter(s => !s.deleted).sort((a, b) => (b.recente || 0) - (a.recente || 0));
      for (const s of cenas) {
        const qs = `g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}`, nm = s.titulo || s.name;
        for (const v of s.versoes || [])
          itens.push({tipo: v.html ? "Any4D" : "splat", nome: `${nm} · ${v.id}`, sub: `${v.mb} MB${v.psnr != null ? " · " + (+v.psnr).toFixed(2) + " dB" : ""}${v.id === s.padrao ? " · padrão" : ""}`,
            href: `viewer.html?${qs}&m=splat&v=${encodeURIComponent(v.id)}${v.ply ? "&ply=" + encodeURIComponent(v.ply) : ""}`});
        if (s.midias) itens.push({tipo: "imagens", nome: nm, sub: `${s.midias.reduce((a, g) => a + g.itens.length, 0)} arquivos`, href: `./#project?${qs}`});
        if (!s.externo) itens.push({tipo: "fotos", nome: nm, sub: `${s.group} · ${s.frames ?? "–"} fotos`, href: `fotos.html?${qs}`});
      }
      lista();
    } catch (e) {}
  }
  function lista() {
    const t = dlg.querySelector("#palQ").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const L = itens.filter(i => t.every(w => (i.nome + " " + i.tipo + " " + i.sub).toLowerCase().includes(w))).slice(0, 60);
    sel = Math.min(sel, Math.max(0, L.length - 1));
    dlg.querySelector("#palL").innerHTML = L.length ? L.map((i, k) => `<a class="pi ${k === sel ? "on" : ""}" role="option" href="${esc(i.href)}"><span class="tp">${esc(i.tipo)}</span><b>${esc(i.nome)}</b><small>${esc(i.sub)}</small></a>`).join("")
      : `<div class="pv">Nada com esse nome.</div>`;
    dlg.querySelector(".pi.on")?.scrollIntoView({block: "nearest"});
  }

  // ---- teclado: Ctrl+K abre; Alt+1..6 troca de seção (os números sozinhos ficam para o visualizador)
  addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); abrir(); return; }
    if (e.altKey && !e.ctrlKey && /^[1-6]$/.test(e.key)) { const it = ITENS.find(i => i.tecla === e.key); if (it) { e.preventDefault(); location.href = href(it); } }
  });

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", monta); else monta();
})();
