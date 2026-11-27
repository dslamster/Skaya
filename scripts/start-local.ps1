param(
    [Parameter(Mandatory = $true)][string]$MariaBin,
    [ValidateSet('database', 'backend', 'frontend')][string]$Component = 'backend',
    [string]$NodeDirectory = ''
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
switch ($Component) {
    'database' {
        $dataPath = Join-Path $projectRoot 'local-data/mariadb'
        if (-not (Test-Path -LiteralPath $dataPath)) {
            & (Join-Path $MariaBin 'mariadb-install-db.exe') "--datadir=$dataPath" '--port=3317'
            if ($LASTEXITCODE -ne 0) { throw 'Database initialization failed' }
        }
        & (Join-Path $MariaBin 'mariadbd.exe') '--no-defaults' "--datadir=$dataPath" '--port=3317' '--bind-address=127.0.0.1' '--console'
    }
    'backend' {
        $env:DJANGO_DEBUG = '1'
        $env:DB_NAME = 'skaya_sandbox'
        $env:DB_HOST = '127.0.0.1'
        $env:DB_USER = 'root'
        $env:DB_PORT = '3317'
        $env:DB_PASSWORD = ''
        $env:SKAYA_ENV_FILE = ''
        & (Join-Path $MariaBin 'mariadb.exe') '--host=127.0.0.1' '--port=3317' '--user=root' '-e' 'CREATE DATABASE IF NOT EXISTS skaya_sandbox CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci'
        if ($LASTEXITCODE -ne 0) { throw 'Start the sandbox database first' }
        & '.venv/Scripts/python.exe' backend/manage.py migrate --noinput
        if ($LASTEXITCODE -ne 0) { throw 'Migration failed' }
        & '.venv/Scripts/python.exe' backend/manage.py runserver 127.0.0.1:8000 --noreload
    }
    'frontend' {
        if ($NodeDirectory) { $env:PATH = $NodeDirectory + ';' + $env:PATH }
        Set-Location -LiteralPath (Join-Path $projectRoot 'frontend')
        & npm.cmd run dev
    }
}
