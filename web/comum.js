// Funções do painel usadas por index.html e projeto.html
window.Painel = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const LABEL = {ok: "ok", rodando: "rodando", fail: "parcial", pendente: "pendente", apagada: "apagada", na_fila: "na fila", falhou: "falhou", cancelado: "cancelado"};
  const pill = s => `<span class="st ${s}">${LABEL[s] || s}</span>`;
  const ETAPA = {colmap: "COLMAP", lichtfeld: "LichtFeld", teste: "Teste"};
  const EXT = /\.(jpe?g|png|heic|heif|tiff?|webp)$/i;

  async function api(path, body) {  // POST: o servidor exige o cabeçalho X-Painel
    const r = await fetch(path, {method: "POST", headers: {"X-Painel": "1"}, body: body ?? ""});
    const j = await r.json().catch(() => ({error: `HTTP ${r.status}`}));
    if (!r.ok || j.error) throw new Error(j.error || `HTTP ${r.status}`);
    return j;
  }
  const get = async path => (await fetch(path, {cache: "no-store"})).json();

  // arrastar pasta inteira: percorre subpastas
  async function doDrop(dt) {
    const out = [], entries = [...dt.items].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
    if (!entries.length) return [...dt.files];
    const walk = async e => {
      if (e.isFile) return out.push(await new Promise((ok, no) => e.file(ok, no)));
      const rd = e.createReader();
      for (let lote; (lote = await new Promise((ok, no) => rd.readEntries(ok, no))).length;) for (const x of lote) await walk(x);
    };
    for (const e of entries) await walk(e);
    return out;
  }
  const separa = files => ({fotos: files.filter(f => EXT.test(f.name)), outros: files.filter(f => !EXT.test(f.name))});

  // 4 envios em paralelo; onProg(feitos, total, bytesFeitos, bytesTotal)
  async function enviar(g, n, fotos, onProg) {
    const tot = fotos.reduce((a, f) => a + f.size, 0), erros = [];
    let i = 0, feitos = 0, bytes = 0;
    const um = async () => {
      while (i < fotos.length) {
        const f = fotos[i++];
        try { await api(`/api/upload?g=${encodeURIComponent(g)}&n=${encodeURIComponent(n)}&arquivo=${encodeURIComponent(f.name)}`, f); }
        catch (e) { erros.push(`${f.name}: ${e.message}`); }
        feitos++; bytes += f.size; onProg && onProg(feitos, fotos.length, bytes, tot);
      }
    };
    await Promise.all([um(), um(), um(), um()]);
    return erros;
  }

  // botão de fila: confirma quando vai jogar fora um resultado pronto
  async function rodar(s, etapa) {
    const refaz = etapa === "colmap" ? ["ok", "fail"].includes(s.sfm) : ["ok", "fail"].includes(s.train);
    const msg = etapa === "colmap"
      ? `Rodar o COLMAP de novo em ${s.name}?\n\nApaga o modelo 3D${s.ply ? " e o splat" : ""} atuais e refaz com as ${s.frames} fotos que estão dentro.`
      : `Treinar ${s.name} de novo?\n\nApaga o splat atual${s.psnr ? ` (PSNR ${s.psnr})` : ""} e treina outra vez.`;
    if (refaz && !confirm(msg)) return false;
    await api(`/api/fila?g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}&etapa=${etapa}`);
    dispatchEvent(new Event("painel-fila"));
    return true;
  }
  const cancelar = id => api(`/api/fila/cancelar?id=${encodeURIComponent(id)}`);
  // COLMAP e, em seguida, LichtFeld da mesma cena (o LichtFeld espera o COLMAP terminar)
  async function rodarTudo(s) {
    if (s.sfm === "ok" && !confirm(`Refazer ${s.name} do zero?\n\nApaga o modelo 3D${s.ply ? " e o splat" : ""} atuais, roda o COLMAP com as ${s.frames} fotos que estão dentro e treina no LichtFeld em seguida.`)) return false;
    const q = `g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}`;
    await api(`/api/fila?${q}&etapa=colmap`);
    await api(`/api/fila?${q}&etapa=lichtfeld`);
    dispatchEvent(new Event("painel-fila"));
    return true;
  }
  // apaga do disco, sem lixeira
  async function apagarFotos(s, nomes, oque) {
    const orig = s.group === "projetos" ? "Em projetos criados no painel esta é a cópia na pasta de dados; os arquivos que você arrastou continuam onde estavam." : "As fotos e vídeos originais no Drive não são tocados.";
    if (!confirm(`Apagar do disco ${oque}?\n\n${nomes.length} foto${nomes.length > 1 ? "s" : ""} de ${s.titulo || s.name}. Não dá para desfazer.\n${orig}`)) return null;
    return api(`/api/fotos/apagar?g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}`, JSON.stringify({nomes}));
  }
  const hora = t => t ? new Date(t * 1000).toLocaleTimeString("pt-BR", {hour: "2-digit", minute: "2-digit"}) : "–";
  const resta = s => s == null ? "–" : s < 90 ? `${Math.max(1, Math.round(s))} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${String(Math.round(s % 3600 / 60)).padStart(2, "0")}`;

  const dur = s => s < 60 ? `${Math.round(s)} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
  function jobTxt(j) {
    if (!j) return "";
    if (j.status === "rodando") return `${ETAPA[j.etapa]}${j.preset ? " " + j.preset : ""} rodando há ${dur(Date.now() / 1000 - j.inicio)}`;
    return `${ETAPA[j.etapa]}${j.preset ? " " + j.preset : ""} na fila${j.pos > 1 ? ` (${j.pos}º)` : ""}${j.espera ? ` · ${j.espera}` : ""}`;
  }
  const qualidade = p => p == null ? "" : p >= 20 ? "boa" : p >= 15 ? "média" : "fraca";
  const mb = b => b > 2 ** 30 ? (b / 2 ** 30).toFixed(1) + " GB" : Math.round(b / 2 ** 20) + " MB";

  // fila na lateral: botão fixo + gaveta; a página continua usável com ela aberta
  function gaveta() {
    const FX = {lichtfeld: "LichtFeld · GPU", colmap: "COLMAP · painel", colmap_lote: "COLMAP · lote", teste: "Teste · COLMAP e GPU"};
    document.body.insertAdjacentHTML("beforeend", `<button class="gv-btn" id="gvBtn" aria-controls="gaveta" aria-expanded="false" title="fila de processamento (F)"><span class="dot"></span>Fila <b id="gvN">–</b><span id="gvFim"></span></button>
      <aside id="gaveta" aria-label="Fila de processamento"><div class="gv-h"><div class="eyebrow">Fila</div><button class="lnk" id="gvX">fechar</button></div>
      <div id="gvC"><div class="gv-fim"><span>carregando</span></div></div>
      <div class="gv-f"><a class="btn sm ghost" href="controle.html">Controle completo</a></div></aside>`);
    const $ = id => document.getElementById(id), link = i => `${i.etapa === "teste" ? "testes" : "projeto"}.html?g=${encodeURIComponent(i.g)}&n=${encodeURIComponent(i.n)}`;
    let aberta = false, timer = null;
    try { aberta = localStorage.getItem("gv") === "1"; } catch (e) {}
    function render(C) {
      const F = C.faixas, T = Object.values(F).flat(), R = T.filter(i => i.status === "rodando"), lanes = Object.keys(F).filter(k => F[k].some(i => i.status !== "rodando"));
      $("gvN").textContent = T.length || "vazia";
      $("gvFim").textContent = T.length ? "· " + hora(C.fim) : "";
      $("gvBtn").classList.toggle("ativo", R.length > 0);
      if (!aberta) return;
      $("gvC").innerHTML = (T.length ? `<div class="gv-fim"><b>Tudo pronto às <em>${hora(C.fim)}</em></b><span>faltam ${resta(C.fim - C.agora)} · ${R.length} rodando · ${T.length - R.length} na fila</span></div>`
        : `<div class="gv-fim"><b>Fila vazia</b><span>nada rodando agora</span></div>`)
        + (R.length ? `<div class="gv-sec"><span>Agora</span></div>` + R.map(i => `<div class="gv-run">
          <div class="gv-n"><span class="lbl">${FX[i.etapa === "teste" ? "teste" : i.etapa === "lichtfeld" ? "lichtfeld" : i.origem === "lote" ? "colmap_lote" : "colmap"]}</span>${i.id ? `<button class="lnk" data-gv-cancel="${i.id}">parar</button>` : `<span class="lbl">lote</span>`}</div>
          <a href="${link(i)}">${esc(i.titulo)}</a><div class="bar"><i style="width:${Math.round((i.frac || 0) * 100)}%"></i></div>
          <div class="gv-n"><span>${esc(i.passo || "começando")}</span><span>até <b>${hora(i.fim)}</b> · ${resta(i.resta)}</span></div></div>`).join("") : "")
        + lanes.map(k => { const L = F[k].filter(i => i.status !== "rodando");
          return `<div class="gv-sec"><span>A seguir · ${FX[k]}</span><span>entrega ${hora(F[k][F[k].length - 1].fim)}</span></div>` + L.map((i, n) => `<div class="gv-it">
            <span class="pos">${n + 1}</span><span style="min-width:0"><a href="${link(i)}">${esc(i.titulo)}</a><span class="sub">${ETAPA[i.etapa]} · ${hora(i.inicio_prev)}–${hora(i.fim)}${i.espera ? " · " + esc(i.espera) : ""}</span></span>
            <span class="t">${i.id ? `<button class="lnk" data-gv-cancel="${i.id}">tirar</button>` : `<span class="lbl">lote</span>`}</span></div>`).join(""); }).join("");
    }
    async function carrega() {
      clearTimeout(timer);
      try { if (document.visibilityState === "visible") { const C = await get("/api/controle"); if (!C.error) render(C); } } catch (e) {}
      timer = setTimeout(carrega, aberta ? 8000 : 30000);  // ponytail: /api/controle custa ~3 s no servidor; fechada só atualiza o botão
    }
    const abre = v => { aberta = v; document.body.classList.toggle("gv-on", v); $("gvBtn").setAttribute("aria-expanded", v); try { localStorage.setItem("gv", v ? "1" : "0"); } catch (e) {} if (v) carrega(); };
    $("gvBtn").onclick = () => abre(true);
    $("gvX").onclick = () => abre(false);
    addEventListener("keydown", e => {
      if (e.target.closest?.("input,textarea,select,dialog") || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "f" || e.key === "F") abre(!aberta);
      else if (e.key === "Escape" && aberta) { abre(false); e.preventDefault(); }
    });
    $("gaveta").addEventListener("click", async e => {
      const c = e.target.closest("[data-gv-cancel]"); if (!c) return;
      if (!confirm("Tirar este passo da fila (ou parar, se já está rodando)?")) return;
      try { await cancelar(c.dataset.gvCancel); } catch (x) { alert(x.message); }
      dispatchEvent(new Event("painel-mudou")); carrega();
    });
    addEventListener("painel-fila", carrega);  // a página avisa quando pôs algo na fila
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") carrega(); });
    abre(aberta); if (!aberta) carrega();
    return {abre, carrega};
  }

  // botão data-exp="<caminho>": mostra o arquivo selecionado no Explorer (o servidor só aceita arquivo que o painel serve)
  document.addEventListener("click", async e => {
    const b = e.target.closest("[data-exp]"); if (!b) return;
    e.preventDefault(); const t = b.textContent;
    try { await api(`/api/explorer?p=${encodeURIComponent(b.dataset.exp)}`); b.textContent = "aberto"; } catch (x) { b.textContent = "não abriu"; b.title = x.message; }
    setTimeout(() => b.textContent = t, 2500);
  });

  return {esc, LABEL, pill, ETAPA, api, get, doDrop, separa, enviar, rodar, rodarTudo, apagarFotos, cancelar, dur, jobTxt, qualidade, mb, hora, resta, gaveta};
})();
