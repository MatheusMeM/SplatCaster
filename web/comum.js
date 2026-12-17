// Funções usadas por index.html e fotos.html
window.Painel = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const T = (k, v) => (window.SC || parent.SC).tx(k, v);  // textos: web/locales, carregados por splatcaster.js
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

  // refazer joga fora um resultado pronto: pergunta antes. etapa: colmap | lichtfeld | tudo
  function confirma(s, etapa) {
    const refaz = ["ok", "fail"].includes(etapa === "lichtfeld" ? s.train : s.sfm);
    return !refaz || confirm(T(`c.redo_${etapa}`, {p: s.titulo || s.name, n: s.frames ?? 0}));
  }
  async function fila(s, etapa) {  // "tudo": o LichtFeld espera o COLMAP da mesma cena terminar
    for (const e of etapa === "tudo" ? ["colmap", "lichtfeld"] : [etapa])
      await api(`/api/fila?g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}&etapa=${e}`);
  }
  const cancelar = id => api(`/api/fila/cancelar?id=${encodeURIComponent(id)}`);
  // apaga do disco, sem lixeira
  async function apagarFotos(s, nomes) {
    if (!confirm(T("c.delphotos", {n: nomes.length, p: s.titulo || s.name}) + "\n\n" + T(s.group === "projetos" ? "c.delcopy" : "c.deldrive"))) return null;
    return api(`/api/fotos/apagar?g=${encodeURIComponent(s.group)}&n=${encodeURIComponent(s.name)}`, JSON.stringify({nomes}));
  }
  const dur = s => s < 60 ? `${Math.round(s)} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
  const mb = b => b > 2 ** 30 ? (b / 2 ** 30).toFixed(1) + " GB" : Math.round(b / 2 ** 20) + " MB";

  return {esc, api, get, doDrop, separa, enviar, confirma, fila, apagarFotos, cancelar, dur, mb};
})();
