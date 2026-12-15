// Baixa o que vai dentro do instalador deste sistema (Python portátil + dependências, micromamba), conferindo o sha256.
//   node prepara.mjs      grava em recursos/<sistema>-<arquitetura>
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const PY = "https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.12.16+20261211-";
const MM = "https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-0/micromamba-";
const ALVOS = {
  "win-x64": { py: ["x86_64-pc-windows-msvc-install_only_stripped.tar.gz", "7e10570ab4d0c7b21560f86ddf8b2214f4192a9ec4428c57b8250adab68755cd"],
    mm: ["win-64.exe", "f8b4284bd4eb1134122eaf93b3ea6c7be567e596de5829e1a6f478e34e41974a"], exe: "python/python.exe", nome: "micromamba.exe" },
  "mac-arm64": { py: ["aarch64-apple-darwin-install_only_stripped.tar.gz", "3bd0bed8be496ce15ab7cd4e6d0426a43d72c238c3e101a618f078b8204ce937"],
    mm: ["osx-arm64", "c547639f5caf742236641c362746abb4a3505774753ecd08fe341643670c4c01"], exe: "python/bin/python3", nome: "micromamba" },
};
const alvo = `${{ win32: "win", darwin: "mac" }[process.platform]}-${process.arch}`, A = ALVOS[alvo];
if (!A) throw Error(`sem build para ${alvo}`);
const aqui = import.meta.dirname, dst = path.join(aqui, "recursos", alvo), req = path.join(aqui, "..", "requirements.txt");
const selo = JSON.stringify(A) + fs.readFileSync(req, "utf8"), feito = path.join(aqui, "recursos", alvo + ".ok");
if (fs.existsSync(feito) && fs.readFileSync(feito, "utf8") === selo) { console.log("recursos prontos:", dst); process.exit(); }

async function baixa(url, sha, arq) {
  console.log("baixando", url);
  const r = await fetch(url);
  if (!r.ok) throw Error(`${r.status} ${url}`);
  const b = Buffer.from(await r.arrayBuffer()), h = createHash("sha256").update(b).digest("hex");
  if (h !== sha) throw Error(`sha256 não confere em ${url}: ${h}`);
  fs.writeFileSync(arq, b);
}
fs.rmSync(dst, { recursive: true, force: true });
fs.mkdirSync(dst, { recursive: true });
await baixa(PY + A.py[0], A.py[1], path.join(dst, "py.tgz"));
execFileSync(process.platform === "win32" ? "C:\\Windows\\System32\\tar.exe" : "tar", ["-xzf", "py.tgz"], { cwd: dst, stdio: "inherit" });  // no Git Bash o tar do PATH lê "C:" como servidor
fs.rmSync(path.join(dst, "py.tgz"));
await baixa(MM + A.mm[0], A.mm[1], path.join(dst, A.nome));
fs.chmodSync(path.join(dst, A.nome), 0o755);
execFileSync(path.join(dst, A.exe), ["-I", "-m", "pip", "install", "--no-cache-dir", "--no-compile", "--only-binary", ":all:", "-r", req], { stdio: "inherit" });
fs.writeFileSync(feito, selo);
console.log("recursos prontos:", dst);
