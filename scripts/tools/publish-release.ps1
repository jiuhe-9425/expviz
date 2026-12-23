# ============================================================
#  发布 GitHub Release，并把交付包挂成附件
#
#  脚本做三件事：
#    1) 建 Release（tag 一并创建，draft=false = 直接发布，不是草稿）
#    2) 把交付包作为附件传上去
#    3) 打印 Release 地址
#
#  token 从哪来：
#    - 已经有：先设好 $env:GITHUB_TOKEN 再跑
#    - 没有：脚本会安全地提示你输入（不回显、不进命令历史）
#    token 只在**这个进程**里用完即弃，不会写进任何文件。
#
#  用法：
#    powershell -ExecutionPolicy Bypass -File scripts\tools\publish-release.ps1 `
#        -Owner jiuhe-9425 -Repo expviz -Tag v1.0 `
#        -Zip "F:\expviz\dist\实验数据可视化工具-v1.0.zip"
#
#  注意：本文件必须是 UTF-8 **with BOM**（PS 5.1 按 ANSI 读无 BOM → 中文全乱码），
#        行尾 CRLF。
# ============================================================

param(
    [string]$Owner = '',
    [string]$Repo = 'expviz',
    [string]$Tag = 'v1.0',
    [string]$Name = '',
    [string]$Zip = '',
    [string]$NotesFile = '',
    [string]$Branch = 'main',
    [string]$Api = 'https://api.github.com',
    [switch]$DryRun
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$ErrorActionPreference = 'Stop'
trap {
    Write-Host ('出错：' + $_.Exception.Message)
    Write-Host ('位置：第 ' + $_.InvocationInfo.ScriptLineNumber + ' 行')
    exit 1
}

function Say([string]$m) { Write-Host $m }

# --------------------------------------------------------------------- 参数
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent (Split-Path -Parent $here)

if (-not $Zip) {
    $guess = Join-Path $root 'dist\实验数据可视化工具-v1.0.zip'
    if (Test-Path -LiteralPath $guess) { $Zip = $guess }
}
if (-not $NotesFile) {
    $guess = Join-Path $here 'release-notes-v1.0.md'
    if (Test-Path -LiteralPath $guess) { $NotesFile = $guess }
}
if (-not $Name) { $Name = "实验数据可视化工具 $Tag" }

if (-not $Owner) { Write-Host '缺少 -Owner（GitHub 用户名）'; exit 1 }
if (-not (Test-Path -LiteralPath $Zip)) {
    Write-Host ('找不到交付包：' + $Zip); exit 1
}
if (-not (Test-Path -LiteralPath $NotesFile)) {
    Write-Host ('找不到 Release 说明文件：' + $NotesFile); exit 1
}

$assetName = Split-Path -Leaf $Zip
$zipMB = [math]::Round((Get-Item -LiteralPath $Zip).Length / 1MB, 1)

Say '============================================================'
Say ' 发布 GitHub Release'
Say '============================================================'
Say ('仓库    : ' + $Owner + '/' + $Repo)
Say ('标签    : ' + $Tag + '   （不存在会自动创建，指向 ' + $Branch + '）')
Say ('附件    : ' + $assetName + '  (' + $zipMB + ' MB)')
Say ('说明文件: ' + $NotesFile)
Say ''

if ($DryRun) {
    Say '[dry-run] 不会发出任何请求。正式跑请去掉 -DryRun。'
    exit 0
}

# --------------------------------------------------------------------- token
$token = $env:GITHUB_TOKEN
if ([string]::IsNullOrEmpty($token)) {
    Write-Host '请输入 GitHub token（不会回显；需要 repo 权限）。'
    Write-Host '生成地址：https://github.com/settings/tokens/new'
    $sec = Read-Host 'token' -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    $token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    if ([string]::IsNullOrEmpty($token)) { Write-Host '没拿到 token，放弃。'; exit 1 }
}

# 身份校验：顺便确认这个 token 真的属于 $Owner
try {
    $me = Invoke-RestMethod -Method Get -Uri "$Api/user" -Headers @{
        Authorization = "Bearer $token"; Accept = 'application/vnd.github+json' } -TimeoutSec 30
    Say ('token 身份: ' + $me.login)
    if ($me.login -ne $Owner) {
        Say ('⚠ token 属于 ' + $me.login + '，和 -Owner（' + $Owner + '）不一致，继续会传到别的账号下。')
        $ok = Read-Host '确认继续？(y/N)'
        if ($ok -ne 'y') { Say '已取消。'; exit 1 }
    }
} catch {
    Write-Host ('token 无效或网络不通：' + $_.Exception.Message); exit 1
}

$headers = @{
    Authorization = "Bearer $token"; Accept = 'application/vnd.github+json'
    'X-GitHub-Api-Version' = '2022-11-28'
}
$notes = [IO.File]::ReadAllText($NotesFile, [Text.Encoding]::UTF8)

# --------------------------------------------------------------------- 1) 建 Release
$rel = $null
try {
    $existing = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/releases" -Headers $headers -TimeoutSec 60
    $rel = $existing | Where-Object { $_.tag_name -eq $Tag } | Select-Object -First 1
} catch { Write-Host ('读现有 Release 失败（继续尝试新建）：' + $_.Exception.Message) }

if ($rel) {
    Say ('已存在同标签的 Release（id=' + $rel.id + '），改为往它上面挂附件。')
} else {
    $payload = @{
        tag_name         = $Tag
        name             = $Name
        body             = $notes
        draft            = $false
        prerelease       = $false
        target_commitish = $Branch
    } | ConvertTo-Json -Depth 5
    $bytes = [Text.Encoding]::UTF8.GetBytes($payload)
    try {
        $rel = Invoke-RestMethod -Method Post -Uri "$Api/repos/$Owner/$Repo/releases" `
               -Headers $headers -Body $bytes -ContentType 'application/json; charset=utf-8' -TimeoutSec 120
    } catch {
        Write-Host ('建 Release 失败：' + $_.Exception.Message); exit 1
    }
    Say ('Release 已创建，id=' + $rel.id)
}

# 已经是草稿的话，改成正式发布（存成 Draft 的话别人是看不到的）
if ($rel.draft) {
    Say '这个 Release 之前存成了草稿，正在改成正式发布……'
    $bytes = [Text.Encoding]::UTF8.GetBytes((@{ draft = $false } | ConvertTo-Json))
    $rel = Invoke-RestMethod -Method Patch -Uri "$Api/repos/$Owner/$Repo/releases/$($rel.id)" `
           -Headers $headers -Body $bytes -ContentType 'application/json; charset=utf-8' -TimeoutSec 60
}

# --------------------------------------------------------------------- 2) 传附件
# 同一个 Release 上已经有同名附件的话，先删掉再传（重跑脚本用）
try {
    $old = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/releases/$($rel.id)/assets" -Headers $headers -TimeoutSec 60
    foreach ($a in $old) {
        if ($a.name -eq $assetName) {
            Say ('已存在同名附件，正在删除后重传：' + $a.name)
            Invoke-RestMethod -Method Delete -Uri $a.url -Headers $headers -TimeoutSec 60 | Out-Null
        }
    }
} catch { }

$uploadUrl = ($rel.upload_url -replace '\{.*\}$', '') + '?name=' + [uri]::EscapeDataString($assetName)

# 传附件用 .NET 的 HttpWebRequest **流式**上传，不用 curl。
#
# 为什么不用 curl --config -（把认证头从 stdin 喂进去）：
#   本机实测 curl 8.23.0 的「从 stdin 读配置」根本不工作 ——
#   哪怕直写干净的字节（68 65 61 64 65 72 = "header"），它照样报
#       curl: <stdin>:1 config file option '﻿header' is unknown
#   而同样内容写成**配置文件**喂给它就完全正常。
#   （curl 配 `--config <文件>` 没问题，只有 `-` 这种形式有问题。）
#
# 为什么不用 Invoke-WebRequest -InFile：它会把整个文件读进内存（345MB），
#   而且 PS 5.1 对大 body 的处理不太稳。
#
# 为什么不用 curl 命令行带认证头：token 会出现在**进程命令行**里，
#   同一台机器上的别的程序在任务管理器里能直接看到。
#
# 现在这样：token 只存在于本进程的内存（请求头对象），
#   文件用 FileStream 边读边传，不落盘、不进命令行、不经任何管道。
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }

Say ('开始上传 ' + $zipMB + ' MB（大文件，请别关窗口）……')
$fs = [IO.File]::OpenRead($Zip)
$req = [Net.HttpWebRequest]::Create($uploadUrl)
$req.Method = 'POST'
$req.ContentType = 'application/octet-stream'
$req.Accept = 'application/vnd.github+json'
$req.UserAgent = 'expviz-release-publisher'
$req.Headers.Add('Authorization', "Bearer $token")
$req.ContentLength = $fs.Length
$req.Timeout = 3600000
$req.ReadWriteTimeout = 3600000
$req.Proxy = $null              # 直连（和推送脚本那条已验证可行的路径保持一致）
$sent = 0
$lastPrint = 0
try {
    $rs = $req.GetRequestStream()
    $buf = New-Object byte[] 1048576
    while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) {
        $rs.Write($buf, 0, $n)
        $sent += $n
        if (($sent - $lastPrint) -ge 52428800) {      # 每 50MB 报一次
            $lastPrint = $sent
            Write-Host ('    已传 ' + [math]::Round($sent / 1MB, 0) + ' / ' + $zipMB + ' MB')
        }
    }
    $rs.Close()
} catch {
    Write-Host ('上传失败：' + $_.Exception.Message)
    Write-Host '换个网络再试一次即可（脚本会删掉半截附件再传）；或在浏览器里手动挂附件。'
    try { $fs.Close() } catch { }
    exit 1
} finally {
    try { $fs.Close() } catch { }
}
try {
    $resp = $req.GetResponse()
    $rd = New-Object IO.StreamReader($resp.GetResponseStream())
    $body = $rd.ReadToEnd()
    $rd.Close(); $resp.Close()
    Say ('上传完成：' + $body)
} catch {
    Write-Host ('上传未确认成功：' + $_.Exception.Message)
    Write-Host '（请到 Release 页面看附件在不在）'
}

# --------------------------------------------------------------------- 3) 收尾
try {
    $final = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/releases/$($rel.id)" -Headers $headers -TimeoutSec 60
    Say ('附件      : ' + (($final.assets | ForEach-Object { $_.name + ' (' + [math]::Round($_.size / 1MB, 1) + ' MB)' }) -join ', '))
    Say ('正式发布  : ' + (-not $final.draft))
    Say ('Release   : ' + $final.html_url)
} catch {
    Say ('Release   : https://github.com/' + $Owner + '/' + $Repo + '/releases/tag/' + $Tag)
}

Say ''
Say '[完成] 别忘了回 GitHub 把这个 token 删掉：https://github.com/settings/tokens'
exit 0
