// Ponte painel <-> player Any4D. O servidor anexa este script ao fim do HTML do estudo só quando o visualizador
// do painel pede (/file?...&ponte=1); o arquivo em Any4D\ fica intacto. A ponte esconde a barra e o painel do
// player e mexe nos mesmos controles (ids) que eles usavam; o painel só desenha o estado que ela manda.
// Depende dos ids da barra do template (visualizador_template_v04) e de window.__any4d. Renomear lá quebra aqui.
(() => {
  if (parent === window) return;
  const $ = id => document.getElementById(id);
  // versão antiga sem as camadas separadas (com um select "modo"): fica com a barra dela, como antes
  if (!["play", "tempo", "vmom", "vfun", "vtr", "vse", "vref"].every(id => $(id))) return;
  const CHK = ["vmom", "vfun", "vtr", "vse", "vref", "vfrustum", "vpainel", "v2x", "seguir", "orbita"];
  const VAL = ["vel", "cauda", "tponto", "tlinha", "fundo", "esquema", "res", "vcor"];  // vcor: cor da estação (foto ou MoGe-3), só no E15 v04 em diante
  const EVT = { fundo: "change", esquema: "change", vpainel: "change", v2x: "change", vcor: "change" };  // estes o player ouve por evento; o resto ele lê a cada quadro
  const BOT = ["socena", "ref", "png", "gravar"];
  const tocando = () => $("play").textContent.trim() === "Pausar";
  const gravando = () => !!$("gravar")?.classList.contains("rec");
  // versões mais velhas (j00) publicam __any4d sem mostrado e tempo, e o setTempo delas não troca o texto do play
  const mostrado = () => A.mostrado ?? +(/\((\d+)\//.exec($("qd")?.textContent || "")?.[1] || 1) - 1;
  const tempo = () => A.tempo ?? +$("tempo").value;
  const vai = t => { A.setTempo(t); $("play").textContent = "Tocar"; };
  const manda = (m, tr) => parent.postMessage(m, "*", tr);  // origem do quadro é opaca (CSP sandbox): "*" e o painel confere e.source
  let A, M, volta = null, modo = 0, tAnt = -1;  // 0 repetir, 1 vai e volta, 2 uma vez. Padrão do painel: repetir, mesmo em HTML que abre com a caixa marcada
  if ($("vaivolta")) $("vaivolta").checked = false;

  function estado() {
    const s = { a4d: "estado", q: mostrado(), M, fps: A.INFO.fps, quadro: A.INFO.quadros[mostrado()], toc: tocando(), modo, grav: gravando(), proj: A.cam?.projection, ctl: {} };
    for (const id of CHK) if ($(id)) s.ctl[id] = $(id).checked;
    for (const id of VAL) if ($(id)) s.ctl[id] = $(id).value;
    return s;
  }
  let ult = "", fq = -2, fr = "", ft = 0;
  function fotos() {
    if (!$("vpainel")?.checked || performance.now() - ft < 100) return;
    const lr = $("leg_ref")?.textContent || "";
    for (const [id, leg, mudou] of [["img_atual", A.INFO.quadros[mostrado()], mostrado() !== fq], ["img_ref", lr.replace(/\D+/g, ""), lr !== fr]]) {
      const cv = $(id);
      if (!mudou || !cv?.width || !leg) continue;
      createImageBitmap(cv, { resizeWidth: 360, resizeQuality: "medium" }).then(b => manda({ a4d: "foto", id, leg, b }, [b])).catch(() => {});
    }
    fq = mostrado(); fr = lr; ft = performance.now();
  }
  function laco() {
    if (volta && --volta.n <= 0) { vai(volta.t); if (volta.toc) $("play").click(); volta = null; }
    // "uma vez": o player só conhece repetir e vai e volta; a ponte para no último quadro antes de ele voltar ao 1
    // (o passo do laço é no máximo 1 momento, então ele nunca pula de antes de M-1 para depois de M)
    if (modo === 2 && tocando() && !gravando() && tempo() > M - 1) vai(M);
    // "repetir": no player sozinho o filme trava no fim (o cache de 48 momentos descarta o momento 1 antes de
    // mostrar). A ponte leva ao 1 e segue tocando. Com menos de 60 quadros por segundo o passo passa de meio
    // momento e o tempo pode parar antes de M - 0,5: tempo parado no último momento também conta como fim.
    const tp = tempo();
    if (modo === 0 && tocando() && !gravando() && (tp > M - 0.5 || tp > M - 1 && tp === tAnt)) { vai(1); $("play").click(); }
    tAnt = tp;
    const s = estado(), j = JSON.stringify(s);
    if (j !== ult) { ult = j; manda(s); }
    fotos();
    requestAnimationFrame(laco);
  }
  const tam = () => { const r = ($("c") || document.querySelector("canvas")).getBoundingClientRect(); return { w: r.width, h: r.height }; };

  addEventListener("message", e => {
    const c = e.data;
    if (e.source !== parent || c?.a4d !== "cmd" || !A) return;
    const el = $(c.id);
    if (c.op === "set" && el && (CHK.includes(c.id) || VAL.includes(c.id))) {
      if (el.type === "checkbox") el.checked = !!c.v; else el.value = c.v;
      if (EVT[c.id]) el.dispatchEvent(new Event(EVT[c.id]));
    } else if (c.op === "click" && el && BOT.includes(c.id)) el.click();
    else if (c.op === "play") { if (!tocando() && modo === 2 && tempo() > M - 1) vai(1); $("play").click(); }
    else if (c.op === "ir") vai(Math.min(M, Math.max(1, +c.t)));
    else if (c.op === "passo") vai(Math.min(M, Math.max(1, Math.round(tempo()) + Math.sign(c.d))));
    else if (c.op === "modo" && [0, 1, 2].includes(c.v)) {
      // saindo do vai e volta na volta, o player seguiria andando para trás (dir = -1 só vira no quadro 1):
      // um quadro tocando a partir do 1 faz o laço dele pôr dir = 1 (tempo abaixo de 1 quebra o desenho dele);
      // dois quadros depois a ponte devolve o tempo e o play/pausa de antes
      if (modo === 1 && c.v !== 1) { volta = { t: tempo(), toc: tocando(), n: 2 }; vai(1); $("play").click(); }
      modo = c.v; if ($("vaivolta")) $("vaivolta").checked = modo === 1;
    }
    else if (c.op === "vista" && A.vistaPronta && A.INFO.vistas?.[c.i]) A.vistaPronta(c.i);  // vistas prontas do próprio estudo
    else if (c.op === "cam" && ["fit", "prev_view", "view", "toggle_projection"].includes(c.nome)) { A.ctl.act(c.nome, c.arg, tam()); A.desenha(); }
  });
  // com o foco no 3D, as teclas do player vão para o painel (as setas continuam girando a câmera)
  addEventListener("keydown", e => {
    if (e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey || e.target.closest?.("input,select,textarea")) return;
    const code = { " ": "Space", l: "KeyL", L: "KeyL", ",": "Comma", ".": "Period" }[e.key];  // pela tecla, não pela posição: vale no ABNT
    if (code) { e.preventDefault(); manda({ a4d: "tecla", code }); }
  });

  // o script principal do player é módulo (roda depois deste): espera ele publicar window.__any4d
  const t0 = performance.now();
  (function espera() {
    A = window.__any4d;
    if (!A?.setTempo || !A.INFO) return performance.now() - t0 < 120000 ? setTimeout(espera, 100) : undefined;
    M = A.INFO.M || +$("tempo").max;
    const st = document.createElement("style");
    st.textContent = "#barra,#titulo,#painel,.cam3d-bar{display:none!important}";
    document.head.append(st);
    const op = id => $(id) ? [...$(id).options].map(o => [o.value, o.text]) : null;
    manda({ a4d: "pronto", titulo: A.INFO.titulo, opcoes: { esquema: op("esquema"), res: op("res") }, vistas: (A.vistaPronta && A.INFO.vistas || []).map(v => v.nome) });
    requestAnimationFrame(laco);
  })();
})();
