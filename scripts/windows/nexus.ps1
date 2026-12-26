# Instala e abre a NEXUS AI no Windows, sem precisar digitar comandos.
# Chamado por "Instalar-NEXUS.cmd" e pelos atalhos que ele cria.
param(
    [ValidateSet("install", "open", "demo")][string]$Action = "install",
    # Responde sim às perguntas e não espera uma tecla no fim. Usado no teste automático.
    [switch]$Yes,
    [switch]$NoShortcuts
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Marker = Join-Path $Root ".venv\nexus-installed"
$MinimumNode = [version]"22.22.2"
Set-Location -LiteralPath $Root

function Test-Quiet([string]$Command) {
    # O cmd descarta a saída: no PowerShell 5.1, o erro de um programa viraria uma exceção.
    cmd.exe /d /c "$Command >nul 2>nul"
    return $LASTEXITCODE -eq 0
}

function Update-SessionPath {
    $parts = "Machine", "User" | ForEach-Object { [Environment]::GetEnvironmentVariable("Path", $_) }
    $env:Path = (@($parts) + $env:Path) -join ";"
}

function Test-Node {
    if (-not (Test-Quiet "node --version")) { return $false }
    return [version]((& node --version).TrimStart("v") -replace "-.*$") -ge $MinimumNode
}

function Get-Uv {
    if (Test-Quiet "uv --version") { return , @("uv") }
    if (Test-Quiet "python -m uv --version") { return , @("python", "-m", "uv") }
    return $null
}

function Install-Program([string]$Name, [string]$Id, [string]$Site) {
    if (-not (Test-Quiet "winget --version")) {
        throw "Falta o programa $Name. Instale por $Site e tente de novo."
    }
    if (-not $Yes) {
        $answer = Read-Host "Falta o programa $Name. Posso instalar agora? (S/N)"
        if ($answer -notmatch "^\s*[sSyY]") { throw "Sem o $Name não dá para continuar. Ele fica em $Site" }
    }
    $arguments = @("install", "--id", $Id, "--exact", "--source", "winget")
    if ($Yes) { $arguments += "--accept-source-agreements", "--accept-package-agreements", "--disable-interactivity" }
    & winget @arguments | Out-Host
    Update-SessionPath
}

function Get-Fingerprint {
    $files = "uv.lock", "package-lock.json" | ForEach-Object { Join-Path $Root $_ }
    return ($files | ForEach-Object { (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash }) -join "`n"
}

function Test-Installed {
    if (-not ((Test-Path -LiteralPath $Python) -and (Test-Path -LiteralPath $Marker))) { return $false }
    if (-not (Test-Path -LiteralPath (Join-Path $Root "node_modules\next"))) { return $false }
    return ((Get-Content -LiteralPath $Marker) -join "`n") -eq (Get-Fingerprint)
}

function Install-Nexus {
    if (-not (Test-Node)) {
        Install-Program "Node.js" "OpenJS.NodeJS.LTS" "https://nodejs.org"
        if (-not (Test-Node)) { throw "O Node.js precisa ser o $MinimumNode ou mais recente. Reinicie o computador e tente de novo." }
    }
    $uv = Get-Uv
    if ($null -eq $uv) {
        Install-Program "uv" "astral-sh.uv" "https://docs.astral.sh/uv"
        $uv = Get-Uv
        if ($null -eq $uv) { throw "O uv foi instalado, mas ainda não aparece. Reinicie o computador e tente de novo." }
    }
    Write-Host "`nInstalando as partes em Python..."
    $rest = @($uv | Select-Object -Skip 1) + @("sync", "--locked")
    & $uv[0] @rest
    if ($LASTEXITCODE -ne 0) { throw "A instalação das partes em Python falhou. Veja a mensagem acima." }
    Write-Host "`nInstalando a interface..."
    & npm.cmd install --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw "A instalação da interface falhou. Veja a mensagem acima." }
    Set-Content -LiteralPath $Marker -Value (Get-Fingerprint) -Encoding ascii
}

function New-Shortcuts {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shell = New-Object -ComObject WScript.Shell
    foreach ($item in @(@("NEXUS AI", "open"), @("NEXUS AI (demonstração)", "demo"))) {
        $link = $shell.CreateShortcut((Join-Path $desktop "$($item[0]).lnk"))
        $link.TargetPath = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
        $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action $($item[1])"
        $link.WorkingDirectory = $Root
        $link.IconLocation = Join-Path $PSScriptRoot "nexus.ico"
        $link.Save()
    }
    Write-Host "Criei dois atalhos na área de trabalho: NEXUS AI e NEXUS AI (demonstração)."
}

function Get-Running {
    # Devolve "open" ou "demo", conforme o que já está aberto neste computador.
    try {
        $options = Invoke-RestMethod "http://127.0.0.1:8000/api/v1/auth/options" -TimeoutSec 3
        if ($options.demo) { return "demo" }
        return "open"
    }
    catch { return $null }
}

function Open-Nexus {
    $running = Get-Running
    if ($running -eq $Action) {
        Write-Host "A NEXUS já está aberta. Abrindo o navegador."
        Start-Process "http://localhost:3000"
        return
    }
    if ($running) { throw "A outra versão da NEXUS está aberta. Feche a janela dela e tente de novo." }
    if (-not (Test-Installed)) { Install-Nexus }
    Write-Host "`nAbrindo a NEXUS. Deixe esta janela aberta enquanto usa. Para fechar, aperte Ctrl+C.`n"
    $arguments = @("-m", "scripts.dev", "--open")
    if ($Action -eq "demo") { $arguments += "--demo" }
    & $Python @arguments
    if ($LASTEXITCODE -ne 0) { throw "A NEXUS parou. Veja a mensagem acima." }
}

$code = 0
try {
    $Host.UI.RawUI.WindowTitle = "NEXUS AI"
    if ($Action -eq "install") {
        if (-not (Test-Installed)) { Install-Nexus }
        if (-not $NoShortcuts) { New-Shortcuts }
        Write-Host "`nPronto. Abra a NEXUS pelo atalho. A demonstração não precisa de conta nem de IA."
    }
    else { Open-Nexus }
}
catch {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Red
    $code = 1
}
if (-not $Yes -and ($code -ne 0 -or $Action -eq "install")) { Read-Host "`nAperte Enter para fechar" | Out-Null }
exit $code
