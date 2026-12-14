/* camera3d.js — câmera 3D orbital com controles de mouse/teclado no estilo SOLIDWORKS, Blender, TouchDesigner e Unreal.
 * Arquivo único, zero imports. Funciona como <script> clássico (window.Camera3D),
 * <script type="module"> (efeito colateral: globalThis.Camera3D) e require() no Node.
 * Mesma matemática e esquemas de camera3d.py. Esquema padrão: SOLIDWORKS.
 *
 *   const { Camera, Controller, attach, toThree, threePicker } = Camera3D;
 *   const cam = new Camera({ up: 'y', projection: 'ortho' });
 *   const ctl = new Controller(cam, 'solidworks', { pick, bounds: [[0,0,0],[1,1,1]] });
 *   attach(canvas, ctl, () => render());           // ponteiro, roda e teclado
 *   cam.viewMatrix(); cam.projectionMatrix(aspect, near, far);   // coluna-maior, WebGL
 */
(function (root) {
  'use strict';
  /*SCHEMES_BEGIN (gerado por build.py a partir de schemes.json — não editar aqui)*/
  const SCHEMES = {"version":1,"default":"solidworks","conventions":{"drag_sign":"dx > 0 = mouse para a direita, dy > 0 = mouse para baixo (pixels de tela). O modelo acompanha o mouse no orbit.","orbit_step_arg":"[x, y] em múltiplos de stepDeg, no mesmo sentido de um arrasto do mouse","pan_step_arg":"[x, y] em múltiplos de panStepPx","zoom_factor":"factor > 1 aproxima (zoom in); a distância é dividida por factor","keys":"KeyboardEvent.code (ArrowLeft, KeyZ, Digit1, Numpad1, Home, Space ...)","mods":"subconjunto ordenado de alt+ctrl+shift; vazio = nenhum modificador","src":"official_doc | user_config | measured_com | inferred | html_fallback"},"schemes":{"solidworks":{"label":"SOLIDWORKS 2024 (padrão)","up":"y","projection":"ortho","fovDeg":30,"orbit":"free","degPerPx":0.4,"stepDeg":15,"panStepPx":32,"wheelForward":"out","zoomPerNotch":1.2,"zoomToCursor":true,"dragZoomPerPx":0.005,"pickPivot":true,"fitOnView":true,"notes":{"fitOnView":"user_config — Zoom to fit when changing to standard views = on","degPerPx":"inferred — valor medido do Blender (0.4 °/px); medição COM do SW pendente (research/tools/sw_measure2.py)","stepDeg":"user_config — HKCU View Rotate Increment = 15","wheelForward":"inferred — doc oficial não diz; TriMech: rolar para você aproxima; Reverse wheel zoom = off","zoomPerNotch":"inferred — medição pendente","zoomToCursor":"official_doc — 'zoom to the position of the pointer'; Zoom About Screen Center = off (user_config)","projection":"inferred — SW abre peças em ortográfica","orbit":"official_doc — rotação livre (pode inclinar o horizonte); 'Rotate about scene floor' = off (user_config)","pickPivot":"official_doc — clique do meio em vértice/aresta/face e arraste: gira em torno da entidade. Aresta = eixo (inferred); face = ponto clicado (inferred)"},"bindings":[{"in":"drag:middle","mods":"","do":"orbit","src":"official_doc"},{"in":"click:middle","mods":"","do":"pick_pivot","src":"official_doc"},{"in":"drag:middle","mods":"ctrl","do":"pan","src":"official_doc"},{"in":"drag:middle","mods":"shift","do":"zoom_drag","src":"official_doc"},{"in":"drag:middle","mods":"alt","do":"roll","src":"official_doc"},{"in":"dblclick:middle","mods":"","do":"fit","src":"inferred"},{"in":"wheel","mods":"","do":"zoom_wheel","src":"official_doc"},{"in":"wheel","mods":"shift","do":"zoom_wheel","arg":3,"src":"official_doc"},{"in":"key:ArrowLeft","mods":"","do":"orbit_step","arg":[-1,0],"src":"official_doc"},{"in":"key:ArrowRight","mods":"","do":"orbit_step","arg":[1,0],"src":"official_doc"},{"in":"key:ArrowUp","mods":"","do":"orbit_step","arg":[0,-1],"src":"official_doc"},{"in":"key:ArrowDown","mods":"","do":"orbit_step","arg":[0,1],"src":"official_doc"},{"in":"key:ArrowLeft","mods":"shift","do":"orbit_step","arg":[-1,0],"deg":90,"src":"official_doc"},{"in":"key:ArrowRight","mods":"shift","do":"orbit_step","arg":[1,0],"deg":90,"src":"official_doc"},{"in":"key:ArrowUp","mods":"shift","do":"orbit_step","arg":[0,-1],"deg":90,"src":"official_doc"},{"in":"key:ArrowDown","mods":"shift","do":"orbit_step","arg":[0,1],"deg":90,"src":"official_doc"},{"in":"key:ArrowLeft","mods":"alt","do":"roll_step","arg":-1,"src":"official_doc"},{"in":"key:ArrowRight","mods":"alt","do":"roll_step","arg":1,"src":"official_doc"},{"in":"key:ArrowLeft","mods":"ctrl","do":"pan_step","arg":[-1,0],"src":"official_doc"},{"in":"key:ArrowRight","mods":"ctrl","do":"pan_step","arg":[1,0],"src":"official_doc"},{"in":"key:ArrowUp","mods":"ctrl","do":"pan_step","arg":[0,-1],"src":"official_doc"},{"in":"key:ArrowDown","mods":"ctrl","do":"pan_step","arg":[0,1],"src":"official_doc"},{"in":"key:KeyZ","mods":"","do":"zoom_step","arg":-1,"src":"official_doc"},{"in":"key:KeyZ","mods":"shift","do":"zoom_step","arg":1,"src":"official_doc"},{"in":"key:KeyF","mods":"","do":"fit","src":"official_doc"},{"in":"key:KeyZ","mods":"ctrl+shift","do":"prev_view","src":"inferred"},{"in":"key:Digit1","mods":"ctrl","do":"view","arg":"front","src":"inferred"},{"in":"key:Digit2","mods":"ctrl","do":"view","arg":"back","src":"inferred"},{"in":"key:Digit3","mods":"ctrl","do":"view","arg":"left","src":"inferred"},{"in":"key:Digit4","mods":"ctrl","do":"view","arg":"right","src":"inferred"},{"in":"key:Digit5","mods":"ctrl","do":"view","arg":"top","src":"inferred"},{"in":"key:Digit6","mods":"ctrl","do":"view","arg":"bottom","src":"inferred"},{"in":"key:Digit7","mods":"ctrl","do":"view","arg":"iso","src":"inferred"},{"in":"key:Digit8","mods":"ctrl","do":"normal_to","src":"inferred"},{"in":"key:Digit1","mods":"","do":"view","arg":"front","src":"html_fallback"},{"in":"key:Digit2","mods":"","do":"view","arg":"back","src":"html_fallback"},{"in":"key:Digit3","mods":"","do":"view","arg":"left","src":"html_fallback"},{"in":"key:Digit4","mods":"","do":"view","arg":"right","src":"html_fallback"},{"in":"key:Digit5","mods":"","do":"view","arg":"top","src":"html_fallback"},{"in":"key:Digit6","mods":"","do":"view","arg":"bottom","src":"html_fallback"},{"in":"key:Digit7","mods":"","do":"view","arg":"iso","src":"html_fallback"},{"in":"key:Digit8","mods":"","do":"normal_to","src":"html_fallback"},{"in":"key:KeyP","mods":"","do":"toggle_projection","src":"html_fallback"}]},"sw_visualize":{"label":"SOLIDWORKS Visualize 2024 (modo CAD)","up":"y","projection":"persp","fovDeg":40,"orbit":"turntable","degPerPx":0.4,"stepDeg":15,"panStepPx":32,"wheelForward":"out","zoomPerNotch":1.2,"zoomToCursor":true,"dragZoomPerPx":0.005,"pickPivot":false,"notes":{"mode":"user_config — ViewportNavigationMode=SWXCad","orbit":"inferred — câmera com look-at; turntable provável","numbers":"inferred — sem medição"},"bindings":[{"in":"drag:middle","mods":"","do":"orbit","src":"official_doc"},{"in":"drag:middle","mods":"ctrl","do":"pan","src":"official_doc"},{"in":"drag:middle","mods":"shift","do":"zoom_drag","src":"official_doc"},{"in":"drag:middle","mods":"alt","do":"roll","src":"official_doc"},{"in":"drag:left","mods":"alt","do":"orbit","src":"official_doc"},{"in":"drag:right","mods":"alt","do":"zoom_drag","src":"official_doc"},{"in":"click:right","mods":"alt+ctrl","do":"pick_center","src":"official_doc"},{"in":"wheel","mods":"","do":"zoom_wheel","src":"official_doc"},{"in":"wheel","mods":"alt","do":"fov_wheel","src":"official_doc"},{"in":"wheel","mods":"alt+ctrl","do":"roll_wheel","src":"official_doc"},{"in":"key:ArrowLeft","mods":"","do":"orbit_step","arg":[-1,0],"src":"official_doc"},{"in":"key:ArrowRight","mods":"","do":"orbit_step","arg":[1,0],"src":"official_doc"},{"in":"key:ArrowUp","mods":"","do":"orbit_step","arg":[0,-1],"src":"official_doc"},{"in":"key:ArrowDown","mods":"","do":"orbit_step","arg":[0,1],"src":"official_doc"},{"in":"key:ArrowLeft","mods":"shift","do":"orbit_step","arg":[-1,0],"deg":90,"src":"official_doc"},{"in":"key:ArrowRight","mods":"shift","do":"orbit_step","arg":[1,0],"deg":90,"src":"official_doc"},{"in":"key:ArrowLeft","mods":"ctrl","do":"pan_step","arg":[-1,0],"src":"official_doc"},{"in":"key:ArrowRight","mods":"ctrl","do":"pan_step","arg":[1,0],"src":"official_doc"},{"in":"key:ArrowLeft","mods":"alt","do":"roll_step","arg":-1,"src":"official_doc"},{"in":"key:ArrowRight","mods":"alt","do":"roll_step","arg":1,"src":"official_doc"},{"in":"key:KeyZ","mods":"","do":"zoom_step","arg":-1,"src":"official_doc"},{"in":"key:KeyZ","mods":"shift","do":"zoom_step","arg":1,"src":"official_doc"},{"in":"key:KeyF","mods":"","do":"fit","src":"official_doc"}]},"blender":{"label":"Blender 4.5 (keymap padrão)","up":"z","projection":"persp","fovDeg":39.6,"orbit":"turntable","degPerPx":0.4,"stepDeg":15,"panStepPx":32,"wheelForward":"in","zoomPerNotch":1.2,"zoomToCursor":false,"dragZoomPerPx":0.005,"pickPivot":false,"notes":{"degPerPx":"official_doc (código-fonte 4.5.2) — 0.0069813 rad/px / UI scale","zoomPerNotch":"official_doc (código-fonte) — dist *= 1.2 por passo","fovDeg":"inferred — lente 50 mm, sensor 36 mm"},"bindings":[{"in":"drag:middle","mods":"","do":"orbit","src":"user_config"},{"in":"drag:middle","mods":"shift","do":"pan","src":"user_config"},{"in":"drag:middle","mods":"ctrl","do":"zoom_drag","src":"user_config"},{"in":"drag:middle","mods":"ctrl+shift","do":"dolly_drag","src":"user_config"},{"in":"click:middle","mods":"alt","do":"pick_center","src":"user_config"},{"in":"wheel","mods":"","do":"zoom_wheel","src":"user_config"},{"in":"key:NumpadAdd","mods":"","do":"zoom_step","arg":1,"src":"user_config"},{"in":"key:NumpadSubtract","mods":"","do":"zoom_step","arg":-1,"src":"user_config"},{"in":"key:Equal","mods":"ctrl","do":"zoom_step","arg":1,"src":"user_config"},{"in":"key:Minus","mods":"ctrl","do":"zoom_step","arg":-1,"src":"user_config"},{"in":"key:Home","mods":"","do":"fit","src":"user_config"},{"in":"key:NumpadDecimal","mods":"","do":"fit","src":"user_config"},{"in":"key:Numpad1","mods":"","do":"view","arg":"front","src":"user_config"},{"in":"key:Numpad3","mods":"","do":"view","arg":"right","src":"user_config"},{"in":"key:Numpad7","mods":"","do":"view","arg":"top","src":"user_config"},{"in":"key:Numpad1","mods":"ctrl","do":"view","arg":"back","src":"user_config"},{"in":"key:Numpad3","mods":"ctrl","do":"view","arg":"left","src":"user_config"},{"in":"key:Numpad7","mods":"ctrl","do":"view","arg":"bottom","src":"user_config"},{"in":"key:Numpad5","mods":"","do":"toggle_projection","src":"user_config"},{"in":"key:Numpad4","mods":"","do":"orbit_step","arg":[-1,0],"src":"user_config"},{"in":"key:Numpad6","mods":"","do":"orbit_step","arg":[1,0],"src":"user_config"},{"in":"key:Numpad8","mods":"","do":"orbit_step","arg":[0,-1],"src":"user_config"},{"in":"key:Numpad2","mods":"","do":"orbit_step","arg":[0,1],"src":"user_config"},{"in":"key:Numpad9","mods":"","do":"orbit_step","arg":[1,0],"deg":180,"src":"user_config"},{"in":"key:Numpad4","mods":"ctrl","do":"pan_step","arg":[-1,0],"src":"user_config"},{"in":"key:Numpad6","mods":"ctrl","do":"pan_step","arg":[1,0],"src":"user_config"},{"in":"key:Numpad8","mods":"ctrl","do":"pan_step","arg":[0,-1],"src":"user_config"},{"in":"key:Numpad2","mods":"ctrl","do":"pan_step","arg":[0,1],"src":"user_config"},{"in":"key:Numpad4","mods":"shift","do":"roll_step","arg":-1,"src":"user_config"},{"in":"key:Numpad6","mods":"shift","do":"roll_step","arg":1,"src":"user_config"}]},"touchdesigner":{"label":"TouchDesigner 2025 (Geometry Viewer, modo Viewport)","up":"y","projection":"persp","fovDeg":45,"orbit":"turntable","degPerPx":0.4,"stepDeg":15,"panStepPx":32,"wheelForward":"in","zoomPerNotch":1.2,"zoomToCursor":true,"dragZoomPerPx":0.005,"pickPivot":false,"notes":{"orbit":"inferred — modelo de tumble do viewer não documentado","numbers":"inferred — sem medição","keys":"official_doc — teclas h/f/t/r/l são do componente de paleta cameraViewport"},"bindings":[{"in":"drag:left","mods":"","do":"orbit","src":"official_doc"},{"in":"drag:middle","mods":"","do":"zoom_drag","src":"official_doc"},{"in":"drag:right","mods":"","do":"pan","src":"official_doc"},{"in":"wheel","mods":"","do":"zoom_wheel","src":"official_doc"},{"in":"key:KeyH","mods":"","do":"view","arg":"front","src":"official_doc"},{"in":"key:KeyF","mods":"","do":"fit","src":"official_doc"},{"in":"key:KeyT","mods":"","do":"view","arg":"top","src":"official_doc"},{"in":"key:KeyR","mods":"","do":"view","arg":"right","src":"official_doc"},{"in":"key:KeyL","mods":"","do":"view","arg":"left","src":"official_doc"}]},"unreal":{"label":"Unreal Engine 5.6 (navegação Maya com Alt)","up":"z","projection":"persp","fovDeg":90,"orbit":"turntable","degPerPx":0.4,"stepDeg":15,"panStepPx":32,"wheelForward":"in","zoomPerNotch":1.2,"zoomToCursor":false,"dragZoomPerPx":0.005,"pickPivot":false,"notes":{"zoom":"official_doc (código-fonte) — roda em perspectiva é dolly linear de 96 uu por passo; aqui aproximado por fator","views":"inferred — Unreal é mão esquerda; vistas Alt+H/J/K mapeadas para as vistas destra equivalentes","fly":"official_doc — RMB + WASD não implementado nesta biblioteca"},"bindings":[{"in":"drag:left","mods":"alt","do":"orbit","src":"official_doc"},{"in":"drag:middle","mods":"alt","do":"pan","src":"official_doc"},{"in":"drag:right","mods":"alt","do":"zoom_drag","src":"official_doc"},{"in":"drag:middle","mods":"","do":"pan","src":"official_doc"},{"in":"wheel","mods":"","do":"zoom_wheel","src":"official_doc"},{"in":"key:KeyF","mods":"","do":"fit","src":"official_doc"},{"in":"key:KeyH","mods":"alt","do":"view","arg":"front","src":"official_doc"},{"in":"key:KeyH","mods":"alt+shift","do":"view","arg":"back","src":"official_doc"},{"in":"key:KeyJ","mods":"alt","do":"view","arg":"top","src":"official_doc"},{"in":"key:KeyJ","mods":"alt+shift","do":"view","arg":"bottom","src":"official_doc"},{"in":"key:KeyK","mods":"alt","do":"view","arg":"left","src":"official_doc"},{"in":"key:KeyK","mods":"alt+shift","do":"view","arg":"right","src":"official_doc"},{"in":"key:KeyG","mods":"alt","do":"toggle_projection","src":"official_doc"}]}}};
  /*SCHEMES_END*/

  // ---------- vetores e quatérnios (arrays; quatérnio = [w, x, y, z]) ----------
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const length = (a) => Math.sqrt(dot(a, a));
  const norm = (a) => { const n = length(a); return n > 1e-12 ? mul(a, 1 / n) : [0, 0, 0]; };
  const rad = (d) => d * Math.PI / 180, deg = (r) => r * 180 / Math.PI;

  const qmul = ([aw, ax, ay, az], [bw, bx, by, bz]) => [
    aw * bw - ax * bx - ay * by - az * bz,
    aw * bx + ax * bw + ay * bz - az * by,
    aw * by - ax * bz + ay * bw + az * bx,
    aw * bz + ax * by - ay * bx + az * bw];
  const qaxis = (axis, ang) => { const [x, y, z] = norm(axis), s = Math.sin(ang / 2); return [Math.cos(ang / 2), x * s, y * s, z * s]; };
  const qrot = ([w, x, y, z], v) => { const u = [x, y, z], t = mul(cross(u, v), 2); return add(add(v, mul(t, w)), cross(u, t)); };
  const qnorm = (q) => { const n = Math.hypot(...q); return q.map((c) => c / n); };

  function qfromBasis(x, y, z) { // colunas da matriz de rotação
    const tr = x[0] + y[1] + z[2];
    let s;
    if (tr > 0) { s = Math.sqrt(tr + 1) * 2; return qnorm([s / 4, (y[2] - z[1]) / s, (z[0] - x[2]) / s, (x[1] - y[0]) / s]); }
    if (x[0] > y[1] && x[0] > z[2]) { s = Math.sqrt(1 + x[0] - y[1] - z[2]) * 2; return qnorm([(y[2] - z[1]) / s, s / 4, (y[0] + x[1]) / s, (z[0] + x[2]) / s]); }
    if (y[1] > z[2]) { s = Math.sqrt(1 + y[1] - x[0] - z[2]) * 2; return qnorm([(z[0] - x[2]) / s, (y[0] + x[1]) / s, s / 4, (z[1] + y[2]) / s]); }
    s = Math.sqrt(1 + z[2] - x[0] - y[1]) * 2; return qnorm([(x[1] - y[0]) / s, (z[0] + x[2]) / s, (z[1] + y[2]) / s, s / 4]);
  }

  // Vistas padrão no referencial Y-up: [direção alvo->olho, cima da tela]. SOLIDWORKS: frente = +Z.
  const VIEWS = {
    front: [[0, 0, 1], [0, 1, 0]], back: [[0, 0, -1], [0, 1, 0]],
    left: [[-1, 0, 0], [0, 1, 0]], right: [[1, 0, 0], [0, 1, 0]],
    top: [[0, 1, 0], [0, 0, -1]], bottom: [[0, -1, 0], [0, 0, 1]],
    iso: [[1, 1, 1], [0, 1, 0]],
  };
  const yupTo = (up, v) => (up === 'z' ? [v[0], -v[2], v[1]] : v.slice());

  /** Olho = target + q·(0,0,dist). Olha para -Z local; +Y local = cima da tela.
   *  Orto e perspectiva compartilham dist: altura visível = 2·dist·tan(fov/2). */
  class Camera {
    constructor({ up = 'y', projection = 'persp', fovDeg = 45 } = {}) {
      this.up = up;
      this.worldUp = up === 'z' ? [0, 0, 1] : [0, 1, 0];
      this.projection = projection;
      this.fov = rad(fovDeg);
      this.target = [0, 0, 0];
      this.dist = 5;
      this.q = [1, 0, 0, 0];
      this.view('iso');
    }
    right() { return qrot(this.q, [1, 0, 0]); }
    screenUp() { return qrot(this.q, [0, 1, 0]); }
    back() { return qrot(this.q, [0, 0, 1]); }
    forward() { return mul(this.back(), -1); }
    eye() { return add(this.target, mul(this.back(), this.dist)); }
    visibleH() { return 2 * this.dist * Math.tan(this.fov / 2); }
    state() { return [this.target.slice(), this.dist, this.q.slice(), this.projection, this.fov]; }
    setState(s) { [this.target, this.dist, this.q, this.projection, this.fov] = s; }

    look(eyeDir, up) {
      const z = norm(eyeDir);
      let x = norm(cross(up, z));
      if (length(x) < 1e-9) x = norm(cross(Math.abs(z[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0], z));
      this.q = qfromBasis(x, cross(z, x), z);
    }
    view(name) { const [d, u] = VIEWS[name]; this.look(yupTo(this.up, d), yupTo(this.up, u)); }

    /** Gira câmera (orientação e posição) em torno da reta point + t·axis. */
    rotate(axis, ang, point) {
      const r = qaxis(axis, ang);
      this.q = qnorm(qmul(r, this.q));
      this.target = add(point, qrot(r, sub(this.target, point)));
    }

    /** Arrasto (dx, dy) px; o modelo acompanha o mouse. pivot = [ponto, eixo|null] ou null. */
    orbit(dx, dy, degPerPx, model = 'free', pivot = null) {
      const s = rad(degPerPx);
      const [point, axis] = pivot || [this.target, null];
      if (axis) { // aresta escolhida: gira só em torno dela
        const ax = dot(axis, this.right()), ay = -dot(axis, this.screenUp()), n = Math.hypot(ax, ay);
        const ang = n > 1e-6 ? (dx * -ay / n + dy * ax / n) * s : dx * s;
        this.rotate(axis, -ang, point);
        return;
      }
      this.rotate(model === 'turntable' ? this.worldUp : this.screenUp(), -dx * s, point);
      this.rotate(this.right(), -dy * s, point);
    }
    /** deg > 0 gira o modelo no sentido horário na tela. */
    roll(d, point = null) { this.rotate(this.forward(), -rad(d), point || this.target); }
    /** O ponto na profundidade do alvo segue o cursor. */
    pan(dx, dy, viewportH) {
      const wpp = this.visibleH() / viewportH;
      this.target = add(this.target, add(mul(this.right(), -dx * wpp), mul(this.screenUp(), dy * wpp)));
    }
    /** factor > 1 aproxima. ndc = [x, y] em -1..1 (y para cima): mantém o ponto sob o cursor. */
    zoom(factor, ndc = null, aspect = 1) {
      if (ndc) {
        const hh = this.visibleH() / 2;
        const c = add(this.target, add(mul(this.right(), ndc[0] * hh * aspect), mul(this.screenUp(), ndc[1] * hh)));
        this.target = add(c, mul(sub(this.target, c), 1 / factor));
      }
      this.dist = Math.max(this.dist / factor, 1e-9);
    }
    dolly(amount) { this.target = add(this.target, mul(this.forward(), amount * this.dist)); }
    setFov(fovDeg) {
      const h = this.visibleH();
      this.fov = rad(Math.min(Math.max(fovDeg, 1), 170));
      this.dist = h / (2 * Math.tan(this.fov / 2));
    }
    fit(bmin, bmax, aspect = 1) {
      if (!(aspect > 0 && isFinite(aspect))) aspect = 1;
      this.target = mul(add(bmin, bmax), 0.5);
      const r = Math.max(length(sub(bmax, bmin)) / 2, 1e-9);
      const half = aspect >= 1 ? this.fov / 2 : Math.atan(Math.tan(this.fov / 2) * aspect);
      this.dist = r / Math.sin(half);
    }
    normalTo(normal) {
      const n = norm(normal);
      const up = Math.abs(dot(n, this.worldUp)) < 0.99 ? this.worldUp : this.screenUp();
      this.look(n, sub(up, mul(n, dot(up, n))));
    }
    nearestView() {
      const b = this.back();
      return ['front', 'back', 'left', 'right', 'top', 'bottom']
        .reduce((best, k) => (dot(yupTo(this.up, VIEWS[k][0]), b) > dot(yupTo(this.up, VIEWS[best][0]), b) ? k : best));
    }
    /** Mundo -> câmera, 4x4 coluna-maior. */
    viewMatrix() {
      const x = this.right(), y = this.screenUp(), z = this.back(), e = this.eye();
      return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, e), -dot(y, e), -dot(z, e), 1];
    }
    /** 4x4 coluna-maior, profundidade OpenGL. */
    projectionMatrix(aspect, near, far) {
      if (this.projection === 'ortho') {
        const t = this.visibleH() / 2, r = t * aspect;
        return [1 / r, 0, 0, 0, 0, 1 / t, 0, 0, 0, 0, -2 / (far - near), 0, 0, 0, -(far + near) / (far - near), 1];
      }
      const f = 1 / Math.tan(this.fov / 2);
      return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0];
    }
  }

  const STEP_ACTIONS = new Set(['orbit_step', 'pan_step', 'roll_step', 'zoom_step', 'view', 'fit', 'normal_to', 'toggle_projection', 'pick_center']);

  /** Eventos em pixels (origem no canto superior esquerdo) -> operações de câmera.
   *  pick(ndcX, ndcY) -> null | {point, kind: 'vertex'|'edge'|'face', dir, normal}. */
  class Controller {
    constructor(cam, scheme = 'solidworks', { pick = null, bounds = null } = {}) {
      this.cam = cam;
      this.s = typeof scheme === 'string' ? SCHEMES.schemes[scheme] : scheme;
      this.pick = pick;
      this.bounds = bounds;
      this.pivot = null;
      this.normal = null;
      this.history = [];
      this._btn = null;
      this._lastClick = [null, 0, 0, 0];
    }
    find(inp, mods) {
      mods = mods.split('+').filter(Boolean).sort().join('+');
      return this.s.bindings.find((b) => b.in === inp && b.mods === mods) || null;
    }
    push() { this.history = this.history.concat([this.cam.state()]).slice(-10); }
    static ndc(x, y, w, h) { return [2 * x / w - 1, 1 - 2 * y / h]; }

    down(button, x, y, mods) { this._btn = { button, x0: x, y0: y, x, y, mods, b: undefined }; }
    move(x, y, w, h) {
      const d = this._btn;
      if (!d) return false;
      if (d.b === undefined) {
        if (Math.hypot(x - d.x0, y - d.y0) < Controller.CLICK_PX) return false;
        d.b = this.find('drag:' + d.button, d.mods);
        if (d.b) this.push();
      }
      const dx = x - d.x, dy = y - d.y;
      d.x = x; d.y = y;
      if (d.b) this.run(d.b, { dx, dy, x, y, w, h });
      return !!d.b;
    }
    up(button, x, y, mods, w, h) {
      const d = this._btn;
      this._btn = null;
      if (!d || d.b !== undefined) return false;
      let now = performance.now() / 1000, kind = 'click';
      const [lb, lt, lx, ly] = this._lastClick;
      if (lb === button && now - lt < Controller.DBL_S && Math.hypot(x - lx, y - ly) < 2 * Controller.CLICK_PX) { kind = 'dblclick'; now = 0; }
      this._lastClick = [button, now, x, y];
      const b = this.find(kind + ':' + button, d.mods);
      if (b) this.run(b, { x, y, w, h });
      return !!b;
    }
    /** notches > 0 = roda para frente (afastando do usuário). */
    wheel(notches, x, y, mods, w, h) {
      const b = this.find('wheel', mods);
      if (b) this.run(b, { notches, x, y, w, h });
      return !!b;
    }
    key(code, mods, x, y, w, h) {
      const b = this.find('key:' + code, mods);
      if (b) this.run(b, { x, y, w, h });
      return !!b;
    }

    run(b, { dx = 0, dy = 0, notches = 0, x = null, y = null, w = null, h = null } = {}) {
      const c = this.cam, s = this.s, act = b.do, arg = b.arg;
      const aspect = w && h ? w / h : 1;
      const ndc = x !== null && x !== undefined && w ? Controller.ndc(x, y, w, h) : null;
      const fitBounds = () => { if (s.fitOnView && this.bounds) c.fit(this.bounds[0], this.bounds[1], aspect); };
      if (STEP_ACTIONS.has(act)) this.push();
      switch (act) {
        case 'orbit': c.orbit(dx, dy, s.degPerPx, s.orbit, this.pivot); break;
        case 'orbit_step': { const d = b.deg ?? s.stepDeg; c.orbit(arg[0] * d, arg[1] * d, 1, s.orbit, this.pivot); break; }
        case 'pan': c.pan(dx, dy, h || 1); break;
        case 'pan_step': c.pan(arg[0] * s.panStepPx, arg[1] * s.panStepPx, h || 600); break;
        case 'roll': c.roll(dx * s.degPerPx, this.pivot ? this.pivot[0] : null); break;
        case 'roll_step': c.roll(arg * s.stepDeg, this.pivot ? this.pivot[0] : null); break;
        case 'roll_wheel': c.roll(notches * s.stepDeg / 3); break;
        case 'zoom_drag': c.zoom(Math.exp(-dy * s.dragZoomPerPx)); break;
        case 'dolly_drag': c.dolly(-dy * s.dragZoomPerPx); break;
        case 'zoom_wheel': {
          const sign = s.wheelForward === 'in' ? 1 : -1;
          c.zoom(s.zoomPerNotch ** (notches * sign * (arg || 1)), s.zoomToCursor ? ndc : null, aspect);
          break;
        }
        case 'zoom_step': c.zoom(s.zoomPerNotch ** arg); break;
        case 'fov_wheel': {
          const sign = s.wheelForward === 'in' ? 1 : -1;
          c.setFov(deg(c.fov) / s.zoomPerNotch ** (notches * sign));
          break;
        }
        case 'fit': if (this.bounds) c.fit(this.bounds[0], this.bounds[1], aspect); break;
        case 'view': c.view(arg); fitBounds(); break;
        case 'normal_to': {
          let n = this.normal;
          if (!n && this.pick && ndc) { const hit = this.pick(ndc[0], ndc[1]); n = hit && hit.normal; }
          if (n) c.normalTo(n); else c.view(c.nearestView());
          fitBounds();
          break;
        }
        case 'toggle_projection': c.projection = c.projection === 'ortho' ? 'persp' : 'ortho'; break;
        case 'prev_view': if (this.history.length) c.setState(this.history.pop()); break;
        case 'pick_center': {
          const hit = this.pick && ndc ? this.pick(ndc[0], ndc[1]) : null;
          if (hit) c.target = hit.point.slice();
          break;
        }
        case 'pick_pivot': {
          const hit = this.pick && ndc ? this.pick(ndc[0], ndc[1]) : null;
          if (!hit) { this.pivot = this.normal = null; break; } // clique no vazio volta ao pivô padrão
          this.pivot = [hit.point.slice(), hit.kind === 'edge' && hit.dir ? hit.dir.slice() : null];
          this.normal = hit.normal ? hit.normal.slice() : null;
          break;
        }
      }
    }
  }
  Controller.CLICK_PX = 4;
  Controller.DBL_S = 0.4;

  const BUTTONS = ['left', 'middle', 'right'];
  const modsOf = (e) => [e.altKey && 'alt', e.ctrlKey && 'ctrl', e.shiftKey && 'shift'].filter(Boolean).join('+');

  /** Liga ponteiro, roda e teclado de um <canvas> (ou qualquer elemento) ao Controller.
   *  Teclado: o elemento recebe tabIndex e foco no clique. Devolve função que desliga tudo. */
  function attach(el, ctl, onChange = () => {}) {
    if (el.tabIndex < 0) el.tabIndex = 0;
    el.style.touchAction = 'none';
    el.style.outline = 'none';
    const box = () => el.getBoundingClientRect();
    const local = (e) => { const r = box(); return [e.clientX - r.left, e.clientY - r.top, r.width, r.height]; };
    let last = [0, 0];
    const on = {
      pointerdown(e) {
        el.focus({ preventScroll: true });
        try { el.setPointerCapture(e.pointerId); } catch (_) { /* evento sintético */ }
        const [x, y] = local(e);
        ctl.down(BUTTONS[e.button] || 'left', x, y, modsOf(e));
        if (e.button === 1) e.preventDefault(); // sem autoscroll do botão do meio
      },
      pointermove(e) { const [x, y, w, h] = local(e); last = [x, y]; if (ctl.move(x, y, w, h)) onChange(); },
      pointerup(e) { const [x, y, w, h] = local(e); if (ctl.up(BUTTONS[e.button] || 'left', x, y, modsOf(e), w, h)) onChange(); },
      mousedown(e) { if (e.button === 1) e.preventDefault(); },
      auxclick(e) { if (e.button === 1) e.preventDefault(); },
      contextmenu(e) { if (ctl.s.bindings.some((b) => b.in.endsWith(':right'))) e.preventDefault(); },
      wheel(e) {
        const [x, y, w, h] = local(e);
        const notches = -Math.sign(e.deltaY); // deltaY < 0 = roda para frente
        e.preventDefault(); // viewport 3D nunca rola nem dá zoom na página
        if (notches && ctl.wheel(notches, x, y, modsOf(e), w, h)) onChange();
      },
      keydown(e) {
        const r = box();
        if (ctl.key(e.code, modsOf(e), last[0], last[1], r.width, r.height)) { e.preventDefault(); onChange(); }
      },
    };
    for (const [k, f] of Object.entries(on)) el.addEventListener(k, f, { passive: false });
    return () => { for (const [k, f] of Object.entries(on)) el.removeEventListener(k, f); };
  }

  /** Copia a câmera para Three.js sem importar a lib: cams = {persp, ortho}; devolve a câmera ativa. */
  function toThree(cam, cams, aspect) {
    const t = cam.projection === 'ortho' ? cams.ortho : cams.persp;
    const e = cam.eye(), [w, x, y, z] = cam.q;
    t.position.set(e[0], e[1], e[2]);
    t.quaternion.set(x, y, z, w);
    t.up.set(...cam.screenUp());
    if (cam.projection === 'ortho') {
      const hh = cam.visibleH() / 2;
      Object.assign(t, { left: -hh * aspect, right: hh * aspect, top: hh, bottom: -hh });
    } else {
      Object.assign(t, { fov: deg(cam.fov), aspect });
    }
    t.near = Math.max(cam.dist * 1e-3, 1e-4);
    t.far = cam.dist * 1e3;
    if (cam.projection === 'ortho') t.near = -t.far; // ortho enxerga atrás do alvo também
    t.updateProjectionMatrix();
    t.updateMatrixWorld();
    return t;
  }

  /** pick() para Three.js: vértice/aresta (EdgesGeometry, quinas > edgeDeg) ou face sob o cursor.
   *  ponytail: oclusão só compara profundidade com o raycast da face; arestas atrás de outra malha
   *  sem face sob o cursor podem ser escolhidas. Trocar por buffer de id se isso incomodar. */
  function threePicker(THREE, getCamera, objects, { tolPx = 8, edgeDeg = 30, viewport = () => [1, 1] } = {}) {
    const ray = new THREE.Raycaster(), cache = new WeakMap();
    const edgesOf = (mesh) => {
      if (!cache.has(mesh)) cache.set(mesh, new THREE.EdgesGeometry(mesh.geometry, edgeDeg).attributes.position.array);
      return cache.get(mesh);
    };
    return function pick(nx, ny) {
      const camera = getCamera(), [vw, vh] = viewport();
      ray.setFromCamera(new THREE.Vector2(nx, ny), camera);
      const hit = ray.intersectObjects(objects, true).find((h) => h.object.isMesh && h.face) || null; // ignora linhas/pontos
      const toPx = (v) => { const p = v.clone().project(camera); return [(p.x - nx) * vw / 2, (p.y - ny) * vh / 2, p]; };
      let best = null;
      for (const obj of objects) obj.traverse((mesh) => {
        if (!mesh.isMesh) return;
        const arr = edgesOf(mesh);
        for (let i = 0; i < arr.length; i += 6) {
          const a = new THREE.Vector3(arr[i], arr[i + 1], arr[i + 2]).applyMatrix4(mesh.matrixWorld);
          const b = new THREE.Vector3(arr[i + 3], arr[i + 4], arr[i + 5]).applyMatrix4(mesh.matrixWorld);
          const [ax, ay, pa] = toPx(a), [bx, by, pb] = toPx(b);
          if (Math.abs(pa.z) > 1 || Math.abs(pb.z) > 1) continue;
          const ex = bx - ax, ey = by - ay, l2 = ex * ex + ey * ey || 1e-12;
          const t = Math.min(1, Math.max(0, -(ax * ex + ay * ey) / l2));
          const d = Math.hypot(ax + ex * t, ay + ey * t);
          if (d > tolPx || (best && d >= best.d)) continue;
          const p = a.clone().lerp(b, t);
          if (hit && p.distanceTo(ray.ray.origin) > hit.distance * 1.001 + 1e-6 && hit.point.distanceTo(p) > 1e-3 * hit.distance) continue;
          const da = Math.hypot(ax, ay), db = Math.hypot(bx, by);
          if (Math.min(da, db) <= tolPx) {
            const v = da < db ? a : b;
            best = { d, kind: 'vertex', point: v.toArray(), dir: null, normal: hit ? faceNormal(hit) : null };
          } else {
            best = { d, kind: 'edge', point: p.toArray(), dir: b.clone().sub(a).normalize().toArray(), normal: hit ? faceNormal(hit) : null };
          }
        }
      });
      if (best) return best;
      return hit ? { kind: 'face', point: hit.point.toArray(), dir: null, normal: faceNormal(hit) } : null;
    };
    function faceNormal(hit) {
      if (!hit.face) return null;
      return hit.face.normal.clone().transformDirection(hit.object.matrixWorld).toArray();
    }
  }

  const api = { SCHEMES, Camera, Controller, attach, toThree, threePicker, VIEWS };
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.Camera3D = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
