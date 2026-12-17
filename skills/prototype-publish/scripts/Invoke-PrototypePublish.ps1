param(
  [ValidateSet('Configure','InstallRuntime','Check','Initialize','Publish','SyncLinks','RefreshCatalog')][string]$Action = 'Check',
  [string]$ServerAddress,
  [int]$SshPort = 22,
  [string]$Username,
  [Security.SecureString]$Password,
  [int]$WebPort = 8080,
  [string]$RemoteRoot = '/var/www/_tmp/prototypes',
  [string]$BaseUrl,
  [string]$OutputDirectory,
  [ValidateSet('Auto','Prd','Html','Docs')][string]$Mode = 'Auto',
  [string]$EntryPath,
  [switch]$LinksPending,
  [string]$TrustFingerprint,
  [string]$ConfigDirectory = (Join-Path $env:LOCALAPPDATA 'Requirement-AI-Toolkit')
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw '配置凭据需要 Windows 当前用户加密。' }
$configPath = Join-Path $ConfigDirectory 'server.json'
$python = Join-Path $ConfigDirectory 'runtime/Scripts/python.exe'
$worker = Join-Path $PSScriptRoot 'prototype_publish.py'
function Sync-DocumentLinks([bool]$Pending) {
  if (-not $OutputDirectory -or $Mode -in 'Html','Docs' -or $EntryPath -or (Test-Path -LiteralPath $OutputDirectory -PathType Leaf)) { return }
  if (-not (Test-Path -LiteralPath (Join-Path $OutputDirectory '03-html-design-manifest.json') -PathType Leaf)) { return }
  $linkPython = if (Test-Path -LiteralPath $python) { $python } else { (Get-Command python -ErrorAction Stop).Source }
  $linkArgs = @('-X', 'utf8', (Join-Path $PSScriptRoot 'document_links.py'), '--root', $OutputDirectory)
  if ($Pending) { $linkArgs += '--pending' }
  & $linkPython @linkArgs
  if ($LASTEXITCODE -ne 0) { throw '文档原型链接同步失败，请检查本地交付目录。' }
}
if ($Action -eq 'SyncLinks') {
  if (-not $OutputDirectory) { throw 'SyncLinks 需要 OutputDirectory。' }
  Sync-DocumentLinks $LinksPending.IsPresent
  return
}
# Publish validates the pushed source before modifying Markdown blocks.
# Use SyncLinks -LinksPending explicitly when beginning a prototype change.
if ($Action -eq 'Configure') {
  if (-not $ServerAddress -or -not $Username) { throw '需要 ServerAddress 和 Username。' }
  if ($SshPort -lt 1 -or $SshPort -gt 65535 -or $WebPort -lt 1024 -or $WebPort -gt 65535) { throw 'SSH 端口需为 1–65535，网站端口需为 1024–65535。' }
  if ($ServerAddress -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.:-]*$' -or $Username -notmatch '^[a-z_][a-z0-9_-]*[$]?$') { throw '服务器地址或 Linux 用户名格式不正确。' }
  if ($RemoteRoot -notmatch '^/(?:[a-zA-Z0-9_-]+/)+[a-zA-Z0-9_-]+$') { throw 'RemoteRoot 需要专用绝对目录（至少两层，不含空格或 ..）。' }
  if (-not $BaseUrl) {
    $urlHost = if ($ServerAddress.Contains(':')) { "[$ServerAddress]" } else { $ServerAddress }
    $BaseUrl = "http://${urlHost}:$WebPort/_tmp/prototypes"
  }
  $uri = [Uri]$BaseUrl
  if (-not $uri.IsAbsoluteUri -or $uri.Scheme -ne 'http' -or $uri.UserInfo -or $uri.Query -or $uri.Fragment -or $BaseUrl -cnotmatch '^http://[^/?#]+(?:/[A-Za-z0-9_-]+)*/?$') { throw 'BaseUrl 需要 HTTP 地址，可含仅由字母、数字、下划线或连字符组成的路径段，不含账号、查询参数或片段。' }
  if (-not $Password) { $Password = Read-Host 'SSH 密码' -AsSecureString }
  if ($Password.Length -eq 0) { throw '密码不能为空。' }
  New-Item -ItemType Directory -Force -Path $ConfigDirectory | Out-Null
  $config = [ordered]@{ schemaVersion=1; host=$ServerAddress; sshPort=$SshPort; username=$Username; encryptedPassword=($Password | ConvertFrom-SecureString); webPort=$WebPort; remoteRoot=$RemoteRoot; baseUrl=$BaseUrl.TrimEnd('/') }
  $temporary = "$configPath.$([Guid]::NewGuid().ToString('N')).tmp"
  $config | ConvertTo-Json | Set-Content -LiteralPath $temporary -Encoding UTF8
  Move-Item -LiteralPath $temporary -Destination $configPath -Force
  Write-Output "已保存服务器配置：$configPath（密码仅当前 Windows 用户可解密）"
  return
}
if ($Action -eq 'InstallRuntime') {
  New-Item -ItemType Directory -Force -Path $ConfigDirectory | Out-Null
  if (-not (Test-Path -LiteralPath $python)) {
    & python -m venv (Join-Path $ConfigDirectory 'runtime')
    if ($LASTEXITCODE -ne 0) { throw '创建 Python 虚拟环境失败，需要可用的 Python 3.10+。' }
  }
  & $python -m pip install -r (Join-Path $PSScriptRoot 'publish-requirements.txt')
  if ($LASTEXITCODE -ne 0) { throw '安装发布依赖失败。' }
  return
}
function Require-ServerConfiguration([string]$Reason) {
  throw "服务器配置未就绪（$Reason），本次未发布。请先运行 -Action Configure，填写 ServerAddress（服务器地址）、Username（发布账号），并确认 SshPort、WebPort、RemoteRoot 和 BaseUrl；密码在安全提示中输入。随后按需运行 -Action InstallRuntime，再运行 -Action Check，连接检查通过后重试原发布命令。已就绪服务器无需 Initialize。"
}
if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) {
  Require-ServerConfiguration '尚未配置服务器'
}
try { $config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json }
catch { Require-ServerConfiguration '配置文件无法读取或不是有效 JSON' }
$requiredFields = @('host','sshPort','username','encryptedPassword','webPort','remoteRoot','baseUrl')
$missing = @($requiredFields | Where-Object { [string]::IsNullOrWhiteSpace([string]$config.$_) })
if ($missing.Count -gt 0) { Require-ServerConfiguration ("缺少配置项：" + ($missing -join ', ')) }
if (-not (Test-Path -LiteralPath $python)) { throw '尚未安装发布运行时，请先运行 InstallRuntime。' }
if ($Action -eq 'Publish') {
  if (-not $OutputDirectory) { throw 'Publish 需要 OutputDirectory。' }
  if ($Mode -eq 'Docs' -and ($EntryPath -or -not (Test-Path -LiteralPath $OutputDirectory -PathType Container))) {
    throw 'Docs 需要指定文档文件夹，不接受单个文件或 EntryPath。'
  }
  if (Test-Path -LiteralPath $OutputDirectory -PathType Leaf) {
    if ($EntryPath) { throw '指定单个 HTML 文件时不要同时指定 EntryPath。' }
    $EntryPath = Split-Path -Leaf $OutputDirectory
    $OutputDirectory = Split-Path -Parent ([IO.Path]::GetFullPath($OutputDirectory))
  }
}
$secure = ConvertTo-SecureString $config.encryptedPassword
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
  $request = @{ action=$Action.ToLowerInvariant(); config=$config; password=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer); configDirectory=$ConfigDirectory; outputDirectory=$OutputDirectory; trustFingerprint=$TrustFingerprint; mode=$Mode.ToLowerInvariant(); entryPath=$EntryPath }
  $request.config.PSObject.Properties.Remove('encryptedPassword')
  $start = New-Object Diagnostics.ProcessStartInfo
  $start.FileName = $python
  $start.Arguments = '"' + $worker + '"'
  $start.UseShellExecute = $false
  $start.CreateNoWindow = $true
  $start.RedirectStandardInput = $true
  $start.StandardInputEncoding = New-Object Text.UTF8Encoding($false)
  $start.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
  $process = [Diagnostics.Process]::Start($start)
  $process.StandardInput.WriteLine(($request | ConvertTo-Json -Depth 8 -Compress))
  $process.StandardInput.Close()
  $process.WaitForExit()
  if ($process.ExitCode -ne 0) { throw '远程操作失败，详见上方诊断；本次更新未发布。' }
} finally {
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
  $request = $null
  $secure.Dispose()
}
