# SplatCaster: instalação, rodar uma vez.
#   1. pystray, pillow_heif, markdown e pywinpty (terminal da página Agents) via pip no Python escolhido (padrão C:\Python313).
#      Outra máquina: .\instala.ps1 -Py C:\Python314\python.exe  (caminhos locais em splatcaster.json)
#   2. <pasta do SplatCaster>\painel.ico, gerado pelo próprio painel.pyw.
#   3. Atalho "SplatCaster.lnk" na área de trabalho -> pythonw.exe <pasta do SplatCaster>\painel.pyw
# Não cria tarefa no Agendador: "Iniciar com o Windows" se liga pela bandeja, com o comando mostrado antes.
param([string]$Py = 'C:\Python313\python.exe')
$ErrorActionPreference = 'Stop'
$py  = $Py
$pyw = Join-Path (Split-Path $Py) 'pythonw.exe'
$dir = $PSScriptRoot

& $py -m pip install pystray pillow_heif markdown pywinpty
if ($LASTEXITCODE -ne 0) { throw 'pip falhou' }

& $py "$dir\painel.pyw" --ico
if ($LASTEXITCODE -ne 0) { throw 'não gerou painel.ico' }

$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'SplatCaster.lnk'
$sh = New-Object -ComObject WScript.Shell
$a = $sh.CreateShortcut($lnk)
$a.TargetPath = $pyw
$a.Arguments = "`"$dir\painel.pyw`""
$a.WorkingDirectory = $dir
$a.IconLocation = "$dir\painel.ico,0"
$a.Description = 'SplatCaster: COLMAP, LichtFeld e testes'
$a.Save()
& $py "$dir\painel.pyw" --id $lnk  # mesma identidade da janela: fixar o atalho ou a janela dá no mesmo pin
if ($LASTEXITCODE -ne 0) { throw 'não gravou a identidade no atalho' }
"Atalho criado: $lnk"
