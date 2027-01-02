# Essai complet de l'installateur sur un Windows propre (GitHub Actions), repris de Foulée :
# installation silencieuse, relance automatique, interface, première personne, mise à jour par-dessus
# l'application ouverte, puis désinstallation (les données restent).
#
#   pwsh -File packaging\smoke-test.ps1 [-Setup build\out\Pecule-Setup-x.exe]

param([string]$Setup = "")

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
# Accents corrects entre Python et PowerShell
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$Root = Split-Path -Parent $PSScriptRoot
if (-not $Setup) { $Setup = (Get-ChildItem (Join-Path $Root "build\out") -Filter "Pecule-Setup-*.exe" | Select-Object -First 1).FullName }
$Expected = [regex]::Match((Split-Path $Setup -Leaf), 'Pecule-Setup-(.+)\.exe').Groups[1].Value
$Dir = Join-Path $env:LOCALAPPDATA "Programs\Pecule"
$Python = Join-Path $Dir "python\python.exe"
$Base = Join-Path $env:LOCALAPPDATA "Pecule"
$Logs = Join-Path $env:RUNNER_TEMP "pecule-essai"
$RunKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$Headers = @{ "X-Pecule" = "1" }
New-Item -ItemType Directory -Force $Logs | Out-Null
# Hors du dépôt : « python -m pecule » doit trouver la copie installée, pas le code source d'ici
Set-Location $Logs
$script:Step = 0

function Ok($text) { Write-Host "  OK  $text" -ForegroundColor Green }
function Step($text) { $script:Step++; Write-Host "`n[$script:Step] $text" -ForegroundColor Cyan }
function Fail($text) {
    Write-Host "::error title=Essai de l'installateur::$text"
    foreach ($file in @((Join-Path $Base "pecule.log"), (Join-Path $Logs "installation-1.log"), (Join-Path $Logs "installation-2.log"))) {
        if (Test-Path $file) { Write-Host "`n--- $file"; Get-Content $file -Tail 60 }
    }
    throw $text
}

# Attend la fin du processus lui-même, pas celle de ce qu'il lance (l'installateur relance Rubaro)
function Run-Wait($file, [string[]]$arguments) {
    $process = Start-Process $file -ArgumentList $arguments -PassThru
    $null = $process.Handle  # sans ça, le code de sortie se perd
    $process.WaitForExit()
    return $process.ExitCode
}

function Install($name) {
    $log = Join-Path $Logs "$name.log"
    $code = Run-Wait $Setup @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$log`"")
    if ($code -ne 0) { Fail "installation ($name) : code $code" }
}

function App-Info {
    $file = Join-Path $Base "instance.json"
    if (-not (Test-Path $file)) { return $null }
    try { return Get-Content $file -Raw | ConvertFrom-Json } catch { return $null }
}

function Wait-App($notPid, $seconds = 90) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) {
        $info = App-Info
        if ($info -and $info.pid -ne $notPid) {
            try {
                $page = Invoke-WebRequest "http://127.0.0.1:$($info.port)/" -TimeoutSec 5 -UseBasicParsing
                if ($page.StatusCode -eq 200) { return $info }
            } catch { }
        }
        Start-Sleep -Milliseconds 500
    }
    Fail "l'application ne répond pas (attendu : un nouveau processus)"
}

Step "Installation silencieuse de $(Split-Path $Setup -Leaf)"
Install "installation-1"
foreach ($file in @("python\Pecule.exe", "python\python.exe", "Pecule.ico", "unins000.exe")) {
    if (-not (Test-Path (Join-Path $Dir $file))) { Fail "fichier manquant : $file" }
}
Ok "programme dans $Dir"
$Version = (& $Python -m pecule --version).Trim()
if ($Version -ne "Rubaro $Expected") { Fail "version : « $Version » au lieu de « Rubaro $Expected »" }
Ok $Version
$Packaged = (& $Python -c "from pecule import config; print(config.est_installe(), config.dossier_donnees())").Trim()
if ($Packaged -ne "True $Base") { Fail "mode installé : $Packaged" }
Ok "données dans $Base"
$Startup = (Get-ItemProperty $RunKey -Name Pecule -ErrorAction SilentlyContinue).Pecule
if (-not $Startup -or $Startup -notlike "*Pecule.exe*--at-login*") { Fail "lancement à l'ouverture de session absent : $Startup" }
Ok "lancement à l'ouverture de session : $Startup"
if (-not (Test-Path (Join-Path ([Environment]::GetFolderPath("Desktop")) "Rubaro.lnk"))) { Fail "raccourci du Bureau absent" }
Ok "raccourci sur le Bureau"

Step "Relance automatique après l'installation silencieuse"
$first = Wait-App 0
if ($first.port -ne 8771) { Fail "port $($first.port) au lieu de 8771" }
Ok "interface sur http://127.0.0.1:8771/ (processus $($first.pid))"
$appProcess = Get-Process -Id $first.pid
if ($appProcess.Path -ne (Join-Path $Dir "python\Pecule.exe")) { Fail "processus inattendu : $($appProcess.Path)" }
Ok "processus Pecule.exe"
$url = "http://127.0.0.1:$($first.port)"
$moi = Invoke-RestMethod "$url/api/moi"
if (-not $moi.installation) { Fail "une base neuve devrait être en mode installation" }
$null = Invoke-RestMethod "$url/api/personnes" -Method Post -Headers $Headers -ContentType "application/json; charset=utf-8" `
    -Body '{"nom": "Personne A", "logins": [], "ce_pc": true}'
$maj = Invoke-RestMethod "$url/api/mises-a-jour"
if ($maj.mode -ne "exe" -or $maj.installee -ne $Expected) { Fail "mises à jour : mode=$($maj.mode) installée=$($maj.installee)" }
Ok "première personne créée ; mises à jour par GitHub (canal $($maj.canal))"

Step "Claude Desktop : le connecteur répond"
# lancé comme Claude Desktop le ferait : le python.exe installé, « -m pecule --mcp », sur la vraie base
$mcp = & $Python (Join-Path $PSScriptRoot "mcp_check.py") $Python 2>&1
if ($LASTEXITCODE -ne 0) { Write-Host ($mcp | Out-String); Fail "connecteur Claude" }
Ok ($mcp | Select-Object -Last 1)

Step "Lecture des PDF : le Python installé lit un PDF"
$pdf = & $Python (Join-Path $PSScriptRoot "pdf_check.py") 2>&1
if ($LASTEXITCODE -ne 0) { Write-Host ($pdf | Out-String); Fail "lecture des PDF" }
Ok ($pdf | Select-Object -Last 1)

Step "Mise à jour par-dessus l'application ouverte"
$Bureau = [Environment]::GetFolderPath("Desktop")
Copy-Item (Join-Path $Bureau "Rubaro.lnk") (Join-Path $Bureau "Pécule.lnk")   # le raccourci d'avant le changement de nom
Install "installation-2"
if (Test-Path (Join-Path $Bureau "Pécule.lnk")) { Fail "l'ancien raccourci Pécule est resté sur le Bureau" }
if (-not (Test-Path (Join-Path $Bureau "Rubaro.lnk"))) { Fail "raccourci Rubaro absent après la mise à jour" }
Ok "ancien raccourci remplacé"
$second = Wait-App $first.pid
if (Get-Process -Id $first.pid -ErrorAction SilentlyContinue) { Fail "l'ancienne application tourne encore" }
Ok "ancienne application fermée, nouvelle relancée (processus $($second.pid))"
$moi = Invoke-RestMethod "http://127.0.0.1:$($second.port)/api/moi"
if ($moi.nom -ne "Personne A") { Fail "la base a perdu sa première personne : $($moi | ConvertTo-Json -Compress)" }
Ok "données conservées"
if (-not (Get-ItemProperty $RunKey -Name Pecule -ErrorAction SilentlyContinue)) { Fail "la mise à jour a perdu le lancement à l'ouverture de session" }
Ok "réglages conservés"

Step "Désinstallation silencieuse"
$uninstallCode = Run-Wait (Join-Path $Dir "unins000.exe") @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
$end = (Get-Date).AddSeconds(90)
while ((Test-Path (Join-Path $Dir "python")) -and (Get-Date) -lt $end) { Start-Sleep -Milliseconds 500 }
if (Test-Path (Join-Path $Dir "python")) { Fail "le programme est encore là après désinstallation" }
Ok "programme retiré (code $uninstallCode)"
if (Get-Process -Id $second.pid -ErrorAction SilentlyContinue) { Fail "l'application tourne encore" }
Ok "application fermée"
# Le désinstallateur se relance depuis un dossier temporaire (code -1 ici) : il retire la valeur à la toute fin
$end = (Get-Date).AddSeconds(60)
while ((Get-ItemProperty $RunKey -Name Pecule -ErrorAction SilentlyContinue) -and (Get-Date) -lt $end) { Start-Sleep -Milliseconds 500 }
if (Get-ItemProperty $RunKey -Name Pecule -ErrorAction SilentlyContinue) { Fail "lancement à l'ouverture de session encore présent" }
Ok "lancement à l'ouverture de session retiré"
if (-not (Test-Path (Join-Path $Base "pecule.db"))) { Fail "les données auraient dû être conservées" }
Ok "données conservées dans $Base"

$size = [math]::Round((Get-Item $Setup).Length / 1MB, 1)
Write-Host "::notice title=Installateur::$(Split-Path $Setup -Leaf) ($size Mo) : installation, relance, mise à jour et désinstallation OK"
Write-Host "`nEssai réussi." -ForegroundColor Green
