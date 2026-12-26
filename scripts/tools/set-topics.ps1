# ============================================================
#  给 GitHub 仓库设置 Topics（仓库标签）
#
#  Topics 决定这个仓库能被谁搜到 —— 搜「scientific-plotting」「no-code」
#  「excel 画图」的人，靠的就是这一栏。所以标签只写**真实成立**的：
#  没用 altair 就不标 altair，不支持网页版就不标 web-app。
#
#  用法：
#    $env:GITHUB_TOKEN = 'ghp_...'
#    powershell -ExecutionPolicy Bypass -File scripts\tools\set-topics.ps1 `
#        -Owner jiuhe-9425 -Repo expviz
#
#  token 只从环境变量读（或交互式输入），**不进命令行、不落盘**。
#
#  注意：本文件必须是 UTF-8 **with BOM**（PS 5.1 按 ANSI 读无 BOM → 中文全乱码），
#        行尾 CRLF。
# ============================================================

param(
    [string]$Owner = '',
    [string]$Repo = 'expviz',
    [string]$Api = 'https://api.github.com',
    [string[]]$Topics = @(
        # --- 它是什么（这些是 GitHub 上真正有人在搜的标签，量最大的几个）---
        'data-visualization',
        'data-analysis',
        'scientific-visualization',
        'data-cleaning',
        'plotting',
        # --- 用什么做的（app 真实依赖的）---
        'python',
        'streamlit',
        'matplotlib',
        'pandas',
        # --- 吃什么进去 ---
        'csv',
        'excel',
        # --- 形态与卖点 ---
        'no-code',
        'local-first',
        'offline-first',
        'privacy',
        'self-hosted',
        'docker',
        'i18n',
        # --- 给谁用 ---
        'education',
        'mit-license'
    )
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

if (-not $Owner) { Write-Host '缺少 -Owner（GitHub 用户名）'; exit 1 }

# GitHub 的规矩：最多 20 个，只能用小写字母、数字和连字符
if ($Topics.Count -gt 20) {
    Write-Host ('主题最多 20 个，现在有 ' + $Topics.Count + ' 个。')
    exit 1
}
$bad = @($Topics | Where-Object { $_ -notmatch '^[a-z0-9][a-z0-9-]*$' })
if ($bad.Count -gt 0) {
    Write-Host ('主题里只能用小写字母、数字和连字符，下面这些不合法：' + ($bad -join ', '))
    exit 1
}

Say '============================================================'
Say ' 设置仓库 Topics'
Say '============================================================'
Say ('仓库    : ' + $Owner + '/' + $Repo)
Say ('主题    : ' + $Topics.Count + ' 个')
foreach ($t in $Topics) { Say ('  - ' + $t) }
Say ''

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

$headers = @{
    Authorization = "Bearer $token"; Accept = 'application/vnd.github+json'
    'X-GitHub-Api-Version' = '2022-11-28'
}

try {
    $me = Invoke-RestMethod -Method Get -Uri "$Api/user" -Headers $headers -TimeoutSec 30
    Say ('token 身份: ' + $me.login)
    if ($me.login -ne $Owner) {
        Say ('⚠ token 属于 ' + $me.login + '，和 -Owner（' + $Owner + '）不一致。')
        $ok = Read-Host '确认继续？(y/N)'
        if ($ok -ne 'y') { Say '已取消。'; exit 1 }
    }
} catch {
    Write-Host ('token 无效或网络不通：' + $_.Exception.Message); exit 1
}

# PUT /repos/{owner}/{repo}/topics —— 整组替换
try {
    $body = [Text.Encoding]::UTF8.GetBytes((@{ names = $Topics } | ConvertTo-Json -Depth 3))
    $r = Invoke-RestMethod -Method Put -Uri "$Api/repos/$Owner/$Repo/topics" `
           -Headers $headers -Body $body -ContentType 'application/json; charset=utf-8' -TimeoutSec 60
} catch {
    Write-Host ('设置失败：' + $_.Exception.Message); exit 1
}

Say ''
Say ('已设置 ' + @($r.names).Count + ' 个主题：' + (@($r.names) -join ', '))
Say ('仓库地址：https://github.com/' + $Owner + '/' + $Repo)
exit 0
