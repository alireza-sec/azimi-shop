param(
    [string]$InterfaceAlias = 'Wi-Fi',
    [ValidateRange(1024, 65535)][int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
$shopNetwork = Get-NetIPConfiguration -InterfaceAlias $InterfaceAlias
$shopAddress = $shopNetwork.IPv4Address.IPAddress |
    Where-Object { $_ -notlike '169.254.*' } |
    Select-Object -First 1
if (-not $shopAddress) {
    throw "No IPv4 address found on $InterfaceAlias. Connect to Wi-Fi first."
}

$shopPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $shopPython)) {
    throw 'The project Python environment is missing. Create .venv and install requirements.txt first.'
}

$shopPreviousHosts = $env:DJANGO_ALLOWED_HOSTS
try {
    $env:DJANGO_ALLOWED_HOSTS = (@('127.0.0.1', 'localhost', 'testserver', $shopAddress) +
        @($shopPreviousHosts -split ',' | Where-Object { $_ })) -join ','
    Write-Host "Open http://${shopAddress}:$Port/ on your phone connected to the same Wi-Fi."
    Write-Host 'Keep this terminal running. Press Ctrl+C to stop sharing the shop.'
    & $shopPython (Join-Path $PSScriptRoot 'manage.py') runserver "${shopAddress}:$Port"
} finally {
    $env:DJANGO_ALLOWED_HOSTS = $shopPreviousHosts
}
