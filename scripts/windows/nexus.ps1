# Instala a NEXUS AI no Windows, sem precisar digitar comandos. Chamado por "Instalar-NEXUS.cmd".
# Os atalhos que ele cria abrem o aplicativo, scripts/desktop.py, sem esta janela.
param(
    # Responde sim às perguntas e não espera uma tecla no fim. Usado no teste automático.
    [switch]$Yes,
    [switch]$NoShortcuts
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$App = Join-Path $Root ".venv\Scripts\pythonw.exe"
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
    foreach ($item in @(@("NEXUS AI", ""), @("NEXUS AI (demonstração)", " --demo"))) {
        $link = $shell.CreateShortcut((Join-Path $desktop "$($item[0]).lnk"))
        $link.TargetPath = $App
        $link.Arguments = "-m scripts.desktop$($item[1])"
        $link.WorkingDirectory = $Root
        $link.IconLocation = Join-Path $PSScriptRoot "nexus.ico"
        $link.Save()
    }
    Write-Host "Criei dois atalhos na área de trabalho: NEXUS AI e NEXUS AI (demonstração)."
}

$code = 0
try {
    $Host.UI.RawUI.WindowTitle = "NEXUS AI"
    if (-not (Test-Installed)) { Install-Nexus }
    if (-not $NoShortcuts) { New-Shortcuts }
    Write-Host "`nPronto. Abra a NEXUS pelo atalho. A demonstração não precisa de conta nem de IA."
}
catch {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Red
    $code = 1
}
if (-not $Yes) { Read-Host "`nAperte Enter para fechar" | Out-Null }
exit $code
