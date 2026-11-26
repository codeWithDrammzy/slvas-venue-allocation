<#
.SYNOPSIS
    One-command offline demo setup for SLVAS. Safe to run more than once.
.DESCRIPTION
    Creates .venv if needed, installs requirements, migrates, seeds demo data,
    creates the admin superuser only if none exists, and generates the active
    smart timetable. Then prints the URL and demo logins.
#>

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$venvDir = Join-Path $repoRoot '.venv'
$pythonExe = Join-Path $venvDir 'Scripts\python.exe'

if (-not (Test-Path $pythonExe)) {
    Write-Host 'Creating virtual environment...'
    & python -m venv $venvDir
    if ($LASTEXITCODE -ne 0) { throw 'python -m venv failed. Install Python 3.10+ and retry.' }
}

Write-Host 'Installing requirements...'
& $pythonExe -m pip install --disable-pip-version-check -r (Join-Path $repoRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'pip install failed.' }

# Demo-only environment: the app runs without a .env file.
$env:DJANGO_DEBUG = 'True'
$env:DJANGO_SECRET_KEY = 'slvas-demo-only-key-change-this-before-deployment-9f1c7b2a4e6d8f0b'
$env:DJANGO_ALLOWED_HOSTS = 'localhost,127.0.0.1,testserver'

Write-Host 'Applying migrations...'
& $pythonExe manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { throw 'migrate failed.' }

Write-Host 'Seeding demo data (idempotent)...'
& $pythonExe manage.py seed_demo_data
if ($LASTEXITCODE -ne 0) { throw 'seed_demo_data failed.' }

$adminOutput = & $pythonExe manage.py shell -c "from accounts.models import User; print(User.objects.filter(role='admin').exists())"
if ($LASTEXITCODE -ne 0) { throw 'Admin existence check failed.' }
# Django's shell banner is also printed to stdout; the flag is the last line.
$adminExists = ($adminOutput | Select-Object -Last 1).Trim()
if ($adminExists -ne 'True') {
    Write-Host 'Creating demo admin...'
    & $pythonExe manage.py shell -c "from accounts.models import User; User.objects.create_superuser('admin', 'admin@example.edu', 'Admin123!')"
    if ($LASTEXITCODE -ne 0) { throw 'Admin creation failed.' }
}

Write-Host 'Generating the active smart timetable...'
& $pythonExe manage.py generate_timetable --algorithm smart
if ($LASTEXITCODE -ne 0) { throw 'generate_timetable failed.' }

Write-Host ''
Write-Host 'SLVAS demo is ready.'
Write-Host 'Start the server:  .\.venv\Scripts\python.exe manage.py runserver'
Write-Host 'Open:             http://127.0.0.1:8000/'
Write-Host 'Public timetable: http://127.0.0.1:8000/public/'
Write-Host 'Admin:            admin / Admin123!'
Write-Host 'Lecturer:         lecturer1 / Lecturer123!'
Write-Host 'Change these demo passwords before any real deployment.'
