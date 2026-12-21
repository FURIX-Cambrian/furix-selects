# FURIX SELECTS · 更新器（Windows）
# 「更新选片台.cmd」直接运行本文件；launcher.ps1 也会加载本文件的函数做启动自动检查。
#
# 可选环境变量（测试 / 排障用）：
#   FURIX_UPDATE_BASE        覆盖更新源地址（默认 GitHub 最新 Release 的固定资产目录）
#   FURIX_NO_UI=1            不弹窗，只输出文字
#   FURIX_UPDATE_YES=1       不询问，直接更新
#   FURIX_NO_RESTART=1       更新完成后不自动启动选片台
#   FURIX_NO_UPDATE_CHECK=1  启动器跳过更新检查（由 launcher.ps1 读取）

$script:FurixUpdateDefaultBase = 'https://github.com/FURIX-Cambrian/furix-selects/releases/latest/download'

function Get-FurixUpdateBase {
  if ($env:FURIX_UPDATE_BASE) { return $env:FURIX_UPDATE_BASE.Trim().TrimEnd('/') }
  return $script:FurixUpdateDefaultBase
}

function Get-FurixLocalVersion {
  param([string]$Root)
  $versionFile = Join-Path $Root 'VERSION'
  if (Test-Path -LiteralPath $versionFile) {
    try {
      $text = (Get-Content -LiteralPath $versionFile -Raw -ErrorAction Stop).Trim()
      $text = $text.TrimStart('v', 'V')
      if ($text) { return $text }
    } catch { }
  }
  # 旧版还没有 VERSION 文件：从首页页脚读版本号
  $index = Join-Path $Root 'index.html'
  if (Test-Path -LiteralPath $index) {
    try {
      $html = Get-Content -LiteralPath $index -Raw -Encoding UTF8 -ErrorAction Stop
      $m = [regex]::Match($html, 'FURIX SELECTS[^\r\n<]*?v(\d+(?:\.\d+)+)')
      if ($m.Success) { return $m.Groups[1].Value }
    } catch { }
  }
  return ''
}

function Compare-FurixVersion {
  # 返回 1（左大）/ 0（相等）/ -1（左小）/ $null（格式不合法）
  param([string]$Left, [string]$Right)
  $l = ($Left -replace '^[vV]', '').Trim()
  $r = ($Right -replace '^[vV]', '').Trim()
  if ($l -notmatch '^\d+(\.\d+)*$' -or $r -notmatch '^\d+(\.\d+)*$') { return $null }
  $la = $l.Split('.')
  $ra = $r.Split('.')
  $n = [Math]::Max($la.Count, $ra.Count)
  for ($i = 0; $i -lt $n; $i++) {
    $lv = 0
    $rv = 0
    if ($i -lt $la.Count) { $lv = [int]$la[$i] }
    if ($i -lt $ra.Count) { $rv = [int]$ra[$i] }
    if ($lv -gt $rv) { return 1 }
    if ($lv -lt $rv) { return -1 }
  }
  return 0
}

function Test-FurixNewer {
  param([string]$Remote, [string]$Local)
  $cleanLocal = ($Local -replace '^[vV]', '').Trim()
  $cleanRemote = ($Remote -replace '^[vV]', '').Trim()
  $cmp = Compare-FurixVersion -Left $cleanRemote -Right $cleanLocal
  if ($null -eq $cmp) {
    # 本机读不到版本号（旧版）时，只要远端版本号合法就更新
    if ([string]::IsNullOrWhiteSpace($cleanLocal) -and ($cleanRemote -match '^\d+(\.\d+)*$')) { return $true }
    return $false
  }
  return ($cmp -gt 0)
}

function Get-FurixRemoteRelease {
  try {
    $base = Get-FurixUpdateBase
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
    $response = Invoke-WebRequest -Uri ($base + '/version.txt') -UseBasicParsing -TimeoutSec 4 -ErrorAction Stop
    $text = $response.Content
    if ($text -is [byte[]]) { $text = [Text.Encoding]::UTF8.GetString($text) }
    $version = ([string]$text -replace '\s', '').TrimStart('v', 'V')
    if ($version -notmatch '^\d+(\.\d+)*$') { return $null }
    return [pscustomobject]@{
      Version = $version
      ZipUrl = $base + '/FURIX.zip'
      Base = $base
    }
  } catch {
    return $null
  }
}

function Test-FurixUpdateAvailable {
  param([string]$Root)
  $remote = Get-FurixRemoteRelease
  if (-not $remote) { return $null }
  $local = Get-FurixLocalVersion -Root $Root
  if (-not (Test-FurixNewer -Remote $remote.Version -Local $local)) { return $null }
  return [pscustomobject]@{
    Local = $local
    Version = $remote.Version
    ZipUrl = $remote.ZipUrl
  }
}

function Show-FurixMessage {
  param(
    [string]$Message,
    [ValidateSet('Info', 'Warning', 'Error')]
    [string]$Kind = 'Info'
  )
  if ($env:FURIX_NO_UI) {
    Write-Output $Message
    return
  }
  try {
    Add-Type -AssemblyName System.Windows.Forms
    $icon = [System.Windows.Forms.MessageBoxIcon]::Information
    if ($Kind -eq 'Warning') { $icon = [System.Windows.Forms.MessageBoxIcon]::Warning }
    if ($Kind -eq 'Error') { $icon = [System.Windows.Forms.MessageBoxIcon]::Error }
    [System.Windows.Forms.MessageBox]::Show($Message, 'FURIX SELECTS', [System.Windows.Forms.MessageBoxButtons]::OK, $icon) | Out-Null
  } catch {
    Write-Output $Message
  }
}

function Confirm-FurixUpdate {
  param([string]$Message)
  if ($env:FURIX_UPDATE_YES -eq '1') { return $true }
  if ($env:FURIX_NO_UI) {
    Write-Output $Message
    return $false
  }
  try {
    Add-Type -AssemblyName System.Windows.Forms
    $answer = [System.Windows.Forms.MessageBox]::Show($Message, 'FURIX SELECTS', [System.Windows.Forms.MessageBoxButtons]::YesNo, [System.Windows.Forms.MessageBoxIcon]::Question)
    return ($answer -eq [System.Windows.Forms.DialogResult]::Yes)
  } catch {
    Write-Output $Message
    return $false
  }
}

function Stop-FurixServer {
  param([string]$Root)
  $statePath = Join-Path $Root '.server.json'
  if (-not (Test-Path -LiteralPath $statePath)) { return }
  try {
    $info = Get-Content -LiteralPath $statePath -Raw -ErrorAction Stop | ConvertFrom-Json
    if ($info.pid) {
      $serverPid = [int]$info.pid
      $proc = Get-CimInstance Win32_Process -Filter ("ProcessId = " + $serverPid) -ErrorAction SilentlyContinue
      if ($proc -and $proc.CommandLine -and $proc.CommandLine -match 'http\.server') {
        Stop-Process -Id $serverPid -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 300
      }
    }
  } catch { }
  Remove-Item -LiteralPath $statePath -Force -ErrorAction SilentlyContinue
}

function Invoke-FurixUpdate {
  param(
    [string]$Root,
    [string]$ZipUrl,
    [string]$Version
  )
  $tmp = $null
  try {
    $ProgressPreference = 'SilentlyContinue'
    $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('furix-update-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $tmp -Force -ErrorAction Stop | Out-Null
    $zip = Join-Path $tmp 'FURIX.zip'
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
    Invoke-WebRequest -Uri $ZipUrl -OutFile $zip -UseBasicParsing -TimeoutSec 120 -ErrorAction Stop
    $unpack = Join-Path $tmp 'unpacked'
    Expand-Archive -LiteralPath $zip -DestinationPath $unpack -Force -ErrorAction Stop

    # 在解压结果里找真正能跑的那一层（index.html + js/app.js）
    $source = $null
    foreach ($found in (Get-ChildItem -LiteralPath $unpack -Recurse -Filter 'index.html' -File -ErrorAction SilentlyContinue)) {
      if (Test-Path -LiteralPath (Join-Path $found.DirectoryName 'js\app.js')) {
        $source = $found.DirectoryName
        break
      }
    }
    if (-not $source) { throw '更新包里找不到 index.html / js/app.js' }

    $packedVersionFile = Join-Path $source 'VERSION'
    if ((Test-Path -LiteralPath $packedVersionFile) -and $Version) {
      $packed = (Get-Content -LiteralPath $packedVersionFile -Raw -ErrorAction Stop).Trim().TrimStart('v', 'V')
      if ($packed -and ($packed -ne $Version)) { throw ('更新包版本不一致：' + $packed + ' ≠ ' + $Version) }
    }

    Stop-FurixServer -Root $Root

    # 用 robocopy 合并覆盖：只覆盖包里的文件，不删除安装目录里任何别的东西（.git、项目文件等）
    $robocopy = Join-Path $env:SystemRoot 'System32\robocopy.exe'
    if (-not (Test-Path -LiteralPath $robocopy)) { $robocopy = 'robocopy.exe' }
    & $robocopy $source $Root /E /IS /IT /R:2 /W:1 /NP /NFL /NDL /NJH /NJS | Out-Null
    $code = $LASTEXITCODE
    if ($code -ge 8) { throw ('复制更新文件失败（robocopy 代码 ' + $code + '）') }
    return $true
  } catch {
    Write-Output ('更新失败：' + $_.Exception.Message)
    return $false
  } finally {
    if ($tmp -and (Test-Path -LiteralPath $tmp)) {
      Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
  }
}

function Invoke-FurixUpdaterMain {
  $root = $PSScriptRoot
  $local = Get-FurixLocalVersion -Root $root
  $localLabel = '未知'
  if ($local) { $localLabel = 'v' + $local }

  $remote = Get-FurixRemoteRelease
  if (-not $remote) {
    Show-FurixMessage -Message ('检查更新失败：没联网，或 GitHub 暂时打不开。' + "`n`n" + '当前版本 ' + $localLabel + '，程序文件没有改动。') -Kind Warning
    exit 1
  }

  if (-not (Test-FurixNewer -Remote $remote.Version -Local $local)) {
    Show-FurixMessage -Message ('当前已是最新版本 ' + $localLabel + '。') -Kind Info
    exit 0
  }

  $question = '发现新版本 v' + $remote.Version + '（当前 ' + $localLabel + '）。' + "`n`n" + '是否现在更新？更新时会短暂关闭选片台，照片和项目文件不受影响。'
  if (-not (Confirm-FurixUpdate -Message $question)) {
    Write-Output '已取消更新。'
    exit 0
  }

  Write-Output ('正在下载 v' + $remote.Version + ' ...')
  if (-not (Invoke-FurixUpdate -Root $root -ZipUrl $remote.ZipUrl -Version $remote.Version)) {
    Show-FurixMessage -Message '更新失败，程序文件保持原样。请检查网络后再试一次。' -Kind Error
    exit 1
  }

  Show-FurixMessage -Message ('已更新到 v' + $remote.Version + '。') -Kind Info

  if (-not $env:FURIX_NO_RESTART) {
    $entry = Join-Path $root '启动选片台.cmd'
    if (Test-Path -LiteralPath $entry) {
      Start-Process -FilePath $entry
    } else {
      Start-Process -FilePath (Join-Path $root 'launcher.ps1')
    }
  }
  exit 0
}

# 被 launcher.ps1 点源加载时只提供函数，不执行主流程
if ($MyInvocation.InvocationName -ne '.') {
  Invoke-FurixUpdaterMain
}
