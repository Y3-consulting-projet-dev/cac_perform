# Mode test de CAC PERFORM sur le réseau local du cabinet, en une commande.
#
#   powershell -ExecutionPolicy Bypass -File scripts\lancer_mode_test.ps1
#
# Options :
#   -Port 8080                       port d'écoute (défaut 8080)
#   -Compte "Prénom;Nom;e-mail"      compte en plus, dans la base de test seulement (répétable)
#   -NouveauMotDePasse               nouveau mot de passe de test commun à tous les comptes
#   -Reinitialiser                   efface la base de test et recrée tout
#   -SansCompilation                 réutilise le client déjà compilé (clients\dist-test)
#
# Ce que fait le script : vérifie MongoDB et waitress, compile le client Vue
# (adresses relatives), prépare la base de test cac_perform_recette (données
# FICTIVES, comptes recopiés de cac_perform sans les mots de passe), affiche
# l'adresse à donner aux collègues, puis démarre le serveur (Ctrl+C pour arrêter).
# La base de travail cac_perform n'est jamais modifiée. Aucun envoi de courrier.
param(
    [int]$Port = 8080,
    [string[]]$Compte = @(),
    [switch]$NouveauMotDePasse,
    [switch]$Reinitialiser,
    [switch]$SansCompilation
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'

$racine = Split-Path -Parent $PSScriptRoot
$dossierApi = Join-Path $racine 'api'
$dossierClient = Join-Path $racine 'clients'
$python = Join-Path $dossierApi 'virtualenv\Scripts\python.exe'

function Arreter([string]$message) {
    Write-Host ""
    Write-Host "ARRÊT : $message" -ForegroundColor Red
    exit 1
}

Write-Host "=== CAC PERFORM - mode test (réseau local, données fictives) ===" -ForegroundColor Cyan

# 1. Prérequis
if (-not (Test-Path $python)) { Arreter "environnement Python introuvable ($python)." }
$mongo = Get-Service -Name 'MongoDB' -ErrorAction SilentlyContinue
if (-not $mongo -or $mongo.Status -ne 'Running') { Arreter "le service Windows MongoDB n'est pas démarré." }
& $python -c "import waitress" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installation de waitress..."
    & $python -m pip install "waitress==3.0.2"
    if ($LASTEXITCODE -ne 0) { Arreter "installation de waitress impossible." }
}

# 2. Client Vue compilé avec des adresses relatives (même adresse que l'API)
if (-not $SansCompilation) {
    if (-not (Test-Path (Join-Path $dossierClient 'node_modules'))) { Arreter "dépendances du client absentes : lancez « npm install » dans clients\." }
    Write-Host "Compilation du client..."
    Push-Location $dossierClient
    try {
        $env:VITE_API_V1 = '/api/v1'
        $env:VITE_API_BASE_URL = '/cors'
        & npx.cmd vite build --outDir dist-test --emptyOutDir --logLevel warn
        if ($LASTEXITCODE -ne 0) { Arreter "la compilation du client a échoué." }
    } finally {
        Remove-Item Env:\VITE_API_V1, Env:\VITE_API_BASE_URL -ErrorAction SilentlyContinue
        Pop-Location
    }
}

# 3. Base de test : comptes et données fictives
$argsDonnees = @('-X', 'utf8', 'donnees_mode_test.py')
foreach ($c in $Compte) { $argsDonnees += @('--compte', $c) }
if ($NouveauMotDePasse) { $argsDonnees += '--nouveau-mot-de-passe' }
if ($Reinitialiser) { $argsDonnees += '--reinitialiser' }
Push-Location $dossierApi
$preference = $ErrorActionPreference
try {
    # Windows PowerShell 5.1 : les journaux Python (stderr) ne doivent pas être pris pour des erreurs.
    $ErrorActionPreference = 'Continue'
    & $python @argsDonnees 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch '^(INFO|WARNING|DEBUG):' } |
        ForEach-Object { Write-Host $_ }
    $code = $LASTEXITCODE
} finally { $ErrorActionPreference = $preference; Pop-Location }
if ($code -ne 0) { Arreter "la préparation de la base de test a échoué." }

# 4. Adresse à donner aux collègues
$ip = (Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -ne $null } | Select-Object -First 1).IPv4Address.IPAddress
$regle = Get-NetFirewallPortFilter -Protocol TCP -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -eq "$Port" } |
    Get-NetFirewallRule -ErrorAction SilentlyContinue | Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' }

Write-Host ""
Write-Host "======================================================================" -ForegroundColor Green
if ($ip) {
    Write-Host "  Adresse à donner aux collègues : http://${ip}:$Port" -ForegroundColor Green
} else {
    Write-Host "  Adresse IP du poste introuvable (pas de connexion réseau ?)." -ForegroundColor Yellow
}
Write-Host "  Sur ce poste : http://127.0.0.1:$Port"
Write-Host "  Arrêt du serveur : Ctrl+C. Gardez ce poste allumé, sans mise en veille."
Write-Host "======================================================================" -ForegroundColor Green
if (-not $regle) {
    Write-Host ""
    Write-Host "Pare-feu : aucune règle n'autorise le port $Port en entrée. Les collègues ne pourront pas se connecter." -ForegroundColor Yellow
    Write-Host "Dans un PowerShell « Exécuter en tant qu'administrateur » :" -ForegroundColor Yellow
    Write-Host "  New-NetFirewallRule -DisplayName 'CAC PERFORM - mode test' -Direction Inbound -Protocol TCP -LocalPort $Port -RemoteAddress LocalSubnet -Action Allow -Profile Private,Public"
    Write-Host "Sans droits administrateur : voir docs\MODE_TEST_RESEAU.md (demande au service informatique)." -ForegroundColor Yellow
}
Write-Host ""

# 5. Serveur (waitress), au premier plan
Push-Location $dossierApi
try {
    $ErrorActionPreference = 'Continue'
    & $python -X utf8 serveur_mode_test.py --port $Port
} finally { Pop-Location }
