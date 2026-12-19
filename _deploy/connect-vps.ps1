[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Server,
    [switch]$Prepare
)

$ErrorActionPreference = 'Stop'

$Server = $Server.Trim().Trim('[', ']').ToLowerInvariant()
$address = $null
if (-not [Net.IPAddress]::TryParse($Server, [ref]$address) -and
    $Server -cnotmatch '^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$') {
    throw 'Enter the VPS IP address or host name.'
}

$ssh = (Get-Command ssh.exe -CommandType Application).Source
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $hostHash = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($Server))).Replace('-', '').Substring(0, 24)
} finally {
    $sha.Dispose()
}
$sshDirectory = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.ssh'
$key = Join-Path $sshDirectory "coincock-$hostHash"

if ($Prepare) {
    if (-not (Test-Path -LiteralPath $key)) {
        [IO.Directory]::CreateDirectory($sshDirectory) | Out-Null
        $start = [Diagnostics.ProcessStartInfo]::new()
        $start.FileName = (Get-Command ssh-keygen.exe -CommandType Application).Source
        $start.Arguments = '-q -t ed25519 -N "" -f "' + $key + '"'
        $start.UseShellExecute = $false
        $process = [Diagnostics.Process]::Start($start)
        try {
            $process.WaitForExit()
            if ($process.ExitCode -ne 0) { throw 'SSH key generation failed.' }
        } finally {
            $process.Dispose()
        }
    }
    $publicKey = (Get-Content -Raw -Encoding utf8 -LiteralPath "$key.pub").Trim()
    if ($publicKey -cnotmatch '^ssh-ed25519 ([A-Za-z0-9+/]+={0,2})(?: [^\r\n]*)?$') {
        throw 'The local Ed25519 public key is malformed.'
    }
    Write-Output ("bash coincock-install.sh --ssh-public-key 'ssh-ed25519 " + $Matches[1] + "'")
    exit 0
}

if (-not (Test-Path -LiteralPath $key -PathType Leaf)) {
    throw 'Run this script with -Prepare before installing Coincock on this VPS.'
}
& $ssh -o BatchMode=yes -o IdentitiesOnly=yes -i $key -l coincock-ops -- $Server
exit $LASTEXITCODE
