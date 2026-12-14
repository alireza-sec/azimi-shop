# Run once as Administrator to allow the local Wi-Fi preview.
param(
    [string]$InterfaceAlias = 'Wi-Fi',
    [ValidateRange(1024, 65535)][int]$Port = 8000
)
$ErrorActionPreference = 'Stop'
$shopRuleName = "AzimiShopWifiPreview-$Port"
$shopExistingRule = Get-NetFirewallRule -Name $shopRuleName -ErrorAction SilentlyContinue
if (-not $shopExistingRule) {
    New-NetFirewallRule -Name $shopRuleName -DisplayName "Azimi Shop Wi-Fi Preview ($Port)" `
        -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
        -RemoteAddress LocalSubnet -InterfaceAlias $InterfaceAlias -Profile Public,Private `
        -Description 'Shop development preview from devices on the local Wi-Fi subnet only.'
}
