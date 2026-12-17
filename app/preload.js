// A página só ganha isto do sistema: a janela de escolher um programa já instalado, que devolve o caminho.
const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("splatcaster", { escolhe: nome => ipcRenderer.invoke("escolhe", nome) });
