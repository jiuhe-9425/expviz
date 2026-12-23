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
    [int]$Attempts = 2,
    [switch]$DryRun,
    [switch]$NotesOnly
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
$asciiName = 'expviz-' + $Tag + '.zip'
$zipSize = (Get-Item -LiteralPath $Zip).Length
$zipMB = [math]::Round($zipSize / 1MB, 1)
# 交付包自己的 sha256 —— 正文里的校验值必须**来自文件本身**，不能手写（包一重打手写值就作废了）
$localSha = (Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash.ToLower()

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

$uploadBase = ($rel.upload_url -replace '\{.*\}$', '')

# 正文里的 {{SHA256}} 占位符：用交付包的实际哈希填上（校验值只有一个来源 = 文件本身）
if ($notes.Contains('{{SHA256}}')) {
    $notes = $notes.Replace('{{SHA256}}', $localSha)
    Say '（正文里的 {{SHA256}} 已用交付包的实际 sha256 填入）'
}

# Release 正文必须和 notes 文件一致 —— 正文里写的文件名要和实际挂着的附件名对得上。
# （附件名是探针验出来的，正文里的文件名是手写的：两个来源，必须在这里对齐。）
if ($rel.body -ne $notes) {
    $payload = @{ name = $Name; body = $notes } | ConvertTo-Json -Depth 5
    $bytes = [Text.Encoding]::UTF8.GetBytes($payload)
    $rel = Invoke-RestMethod -Method Patch -Uri "$Api/repos/$Owner/$Repo/releases/$($rel.id)" `
           -Headers $headers -Body $bytes -ContentType 'application/json; charset=utf-8' -TimeoutSec 60
    Say ('Release 正文已同步到 notes 文件（' + $rel.body.Length + ' 字）')
} else {
    Say 'Release 正文已经和 notes 文件一致，不用改。'
}

if ($NotesOnly) {
    Say ('Release   : ' + $rel.html_url)
    exit 0
}

# --------------------------------------------------------------------- 附件工具
function Get-ReleaseAssets {
    $r = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/releases/$($rel.id)/assets" `
         -Headers $headers -TimeoutSec 60
    if ($null -eq $r) { return @() }
    return @($r)
}

# 找一份「已经完整落库」的附件（state=uploaded 且大小对得上）
function Find-CompleteAsset([string]$WantName, [long]$WantSize) {
    foreach ($a in @(Get-ReleaseAssets)) {
        if (-not $a -or -not $a.id) { continue }
        if ($a.name -ne $WantName) { continue }
        if ($a.state -and $a.state -ne 'uploaded') { continue }
        if ([long]$a.size -ne $WantSize) { continue }
        return $a
    }
    return $null
}

# 清掉残留：半截的（state != uploaded）、同名同号的、以及探针垃圾
function Clear-StaleAssets {
    foreach ($a in @(Get-ReleaseAssets)) {
        if (-not $a -or -not $a.id) { continue }
        $kill = $false
        if ($a.state -and $a.state -ne 'uploaded') { $kill = $true }
        elseif ($a.name -like '*probe*') { $kill = $true }
        elseif ($a.name -like '*.uploading') { $kill = $true }
        elseif ($a.name -like '*.old') { $kill = $true }
        # 注意：**同名**的正式附件不在这里删。
        # 它要留到新的那份传好、验过 digest 之后才换掉 —— 全程 Release 上都有一个能下载的附件。
        if ($kill) {
            Say ('  清理残留附件：' + $a.name + '  (state=' + $a.state + ', ' + [math]::Round($a.size / 1MB, 1) + ' MB)')
            try {
                Invoke-RestMethod -Method Delete -Uri $a.url -Headers $headers -TimeoutSec 60 | Out-Null
            } catch {
                Say ('  删除失败：' + $_.Exception.Message)
            }
        }
    }
}

# 按 id 回读附件（服务器自己算的 sha256 就在 digest 字段里 —— 这是字节级的证据）
function Get-AssetById([int]$Id) {
    try {
        return Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/releases/assets/$Id" `
               -Headers $headers -TimeoutSec 60
    } catch { return $null }
}

function Delete-Asset([int]$Id) {
    try {
        Invoke-RestMethod -Method Delete -Uri "$Api/repos/$Owner/$Repo/releases/assets/$Id" `
               -Headers $headers -TimeoutSec 60 | Out-Null
        Say ('    已删除附件 id=' + $Id)
    } catch {
        Say ('    删除附件失败：' + $_.Exception.Message)
    }
}

# 改附件名（GitHub 的 update-a-release-asset 接口），成功返回新附件对象
function Rename-Asset([int]$Id, [string]$NewName) {
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes((@{ name = $NewName } | ConvertTo-Json))
        $a = Invoke-RestMethod -Method Patch -Uri "$Api/repos/$Owner/$Repo/releases/assets/$Id" `
               -Headers $headers -Body $bytes -ContentType 'application/json; charset=utf-8' -TimeoutSec 60
        if ($a.name -eq $NewName) { return $a }
        Say ('    改完名服务器给的是「' + $a.name + '」，与预期不符。')
        return $null
    } catch {
        Say ('    改名失败：' + $_.Exception.Message)
        return $null
    }
}

# 流式上传一个文件，返回 @{ok; asset; bytes; seconds; error}
function Send-Asset([string]$UploadUrl, [string]$Path, [string]$Label) {
    $size = (Get-Item -LiteralPath $Path).Length
    $mb = [math]::Round($size / 1MB, 1)
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $fs = $null
    $sent = 0
    try {
        $fs = [IO.File]::OpenRead($Path)
        $req = [Net.HttpWebRequest]::Create($UploadUrl)
        $req.Method = 'POST'
        $req.ContentType = 'application/octet-stream'
        $req.Accept = 'application/vnd.github+json'
        $req.UserAgent = 'expviz-release-publisher'
        $req.Headers.Add('Authorization', ('Bearer ' + $token))
        $req.ContentLength = $size
        $req.AllowWriteStreamBuffering = $false      # 真·边读边传，不在内存里攒一份
        $req.Timeout = 3600000
        $req.ReadWriteTimeout = 180000      # 单次 socket 读写 3 分钟没动静 = 线路已死，立刻换一次
        $req.KeepAlive = $true
        $req.Proxy = $null                            # 直连
        try { [Net.ServicePointManager]::Expect100Continue = $false } catch { }
        try { $req.ServicePoint.SetTcpKeepAlive($true) } catch { }

        $rs = $req.GetRequestStream()
        $buf = New-Object byte[] 262144
        $mark = 0
        while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) {
            $rs.Write($buf, 0, $n)
            $sent += $n
            if (($sent - $mark) -ge 26214400) {       # 每 25MB 报一次，带速率和剩余时间
                $mark = $sent
                $sec = [math]::Round($sw.Elapsed.TotalSeconds, 0)
                $rate = 0
                if ($sec -gt 0) { $rate = [math]::Round(($sent / 1MB) / $sec, 2) }
                $eta = 0
                if ($rate -gt 0) { $eta = [math]::Round((($size - $sent) / 1MB) / $rate, 0) }
                Say ('    已传 ' + [math]::Round($sent / 1MB, 0) + ' / ' + $mb + ' MB   ' + $sec + 's   ' + $rate + ' MB/s   剩约 ' + $eta + 's')
            }
        }
        $rs.Close()
        $sec = [math]::Round($sw.Elapsed.TotalSeconds, 0)
        $resp = $req.GetResponse()
        $rd = New-Object IO.StreamReader($resp.GetResponseStream())
        $body = $rd.ReadToEnd()
        $rd.Close(); $resp.Close()
        $asset = $body | ConvertFrom-Json
        Say ('    传输完成，用时 ' + $sec + 's')
        return @{ ok = $true; asset = $asset; bytes = $sent; seconds = $sec }
    } catch {
        $sec = [math]::Round($sw.Elapsed.TotalSeconds, 0)
        $msg = $_.Exception.Message
        if ($_.Exception.InnerException) { $msg = $msg + '  ←  ' + $_.Exception.InnerException.Message }
        $rate = 0
        if ($sec -gt 0) { $rate = [math]::Round(($sent / 1MB) / $sec, 2) }
        Say ('    传输中断：' + $msg)
        Say ('    断点：已传 ' + [math]::Round($sent / 1MB, 1) + ' MB / ' + $mb + ' MB，用时 ' + $sec + 's，' + $rate + ' MB/s')
        return @{ ok = $false; bytes = $sent; seconds = $sec; error = $msg }
    } finally {
        if ($fs) { try { $fs.Close() } catch { } }
    }
}

# --------------------------------------------------------------------- 2) 传附件
Say ''
Say '清理 Release 上的残留附件……'
Clear-StaleAssets

# 2a) 探针：先用一个小文件把「中文附件名到底能不能原样存下来」验掉，
#     免得 345MB 传完 5 分钟才发现名字被吃掉。
$probeName = $assetName + '.probe'
$probePath = Join-Path $env:TEMP ('expviz-probe-' + [Guid]::NewGuid().ToString('N') + '.bin')
$useChinese = $true
try {
    [IO.File]::WriteAllBytes($probePath, [byte[]](1, 2, 3, 4, 5, 6, 7, 8))
    Say ''
    Say ('探针上传：验证中文附件名（' + $probeName + '）……')
    $probeUrl = $uploadBase + '?name=' + [uri]::EscapeDataString($probeName)
    $pr = Send-Asset -UploadUrl $probeUrl -Path $probePath -Label $probeName
    if ($pr.ok -and $pr.asset.name -eq $probeName) {
        Say ('    ✅ 中文名能原样保存 → 大文件就用中文名：' + $assetName)
    } else {
        $seen = ''
        if ($pr.ok) { $seen = $pr.asset.name } else { $seen = '（上传失败）' }
        Say ('    ⚠ 服务器把名字改成了「' + $seen + '」→ 大文件改用 ASCII 名：' + $asciiName)
        $useChinese = $false
    }
} catch {
    Say ('    ⚠ 探针没能跑通（' + $_.Exception.Message + '）→ 大文件改用 ASCII 名：' + $asciiName)
    $useChinese = $false
} finally {
    try { if (Test-Path -LiteralPath $probePath) { Remove-Item -LiteralPath $probePath -Force } } catch { }
}

# 2b) 传大文件
#
# 换手顺序很重要 —— **全程 Release 上都有一个能下载的附件**：
#   1. 新文件先传到临时名 `<正式名>.uploading`
#   2. 回读服务器算的 digest，和本地 SHA256 比对（字节级证明）
#   3. 把旧的正式附件挪到 `<正式名>.old`
#   4. 把新附件改名成正式名
#   5. 才删掉 `.old`
#   任何一步失败，旧附件都还能用（改名失败还会挪回去）。
$nameToUse = $asciiName
if ($useChinese) { $nameToUse = $assetName }
$tempName = $nameToUse + '.uploading'
$oldName = $nameToUse + '.old'

# 本地包的 sha256 在文件头那段已经算好了（$localSha），传完拿它和服务器回的 digest 对比

$done = $false
$finalAsset = $null
$useTemp = $true
for ($i = 1; $i -le $Attempts -and -not $done; $i++) {
    Say ''
    Say ('── 正式上传 尝试 ' + $i + ' / ' + $Attempts + ' （附件名：' + $nameToUse + '）──')
    Clear-StaleAssets
    $target = $nameToUse
    if ($useTemp) { $target = $tempName }
    $uploadUrl = $uploadBase + '?name=' + [uri]::EscapeDataString($target)
    $r = Send-Asset -UploadUrl $uploadUrl -Path $Zip -Label $target
    if ($r.ok) {
        $up = $r.asset
    } else {
        # 传的过程中断了，但服务器可能其实已经收全了
        $chk = Find-CompleteAsset -WantName $target -WantSize $zipSize
        if (-not $chk) {
            Say '    5 秒后重试……'
            Start-Sleep -Seconds 5
            continue
        }
        Say '    服务器那边其实已经收全了，按成功处理。'
        $up = $chk
    }

    # 字节级验证：服务器自己算的 sha256
    $upd = Get-AssetById $up.id
    if ($upd -and $upd.digest) {
        $remote = ($upd.digest -replace '^sha256:', '').ToLower()
        if ($remote -ne $localSha) {
            Say ('    digest 对不上（服务器 ' + $remote.Substring(0, 16) + '… / 本地 ' + $localSha.Substring(0, 16) + '…）')
            Say '    这次传的不完整，作废重来。'
            Delete-Asset $up.id
            continue
        }
        Say ('    digest 一致：sha256:' + $remote.Substring(0, 16) + '…  字节完整')
    } else {
        Say ('    服务器没给 digest，退回按 size 核对：' + $up.size + ' / ' + $zipSize)
        if ([long]$up.size -ne $zipSize) {
            Say '    大小对不上，作废重来。'
            Delete-Asset $up.id
            continue
        }
    }

    if (-not $useTemp) {
        $finalAsset = $upd
        if (-not $finalAsset) { $finalAsset = $up }
        $done = $true
        break
    }

    # 旧附件先挪开（不删！）—— 万一换名失败还能挪回去
    $moved = @()
    foreach ($a in @(Get-ReleaseAssets)) {
        if ($a -and $a.id -and $a.name -eq $nameToUse) {
            Say ('    把旧附件挪到 ' + $oldName + '（先不删）')
            if (Rename-Asset -Id $a.id -NewName $oldName) { $moved += $a.id }
        }
    }
    $renamed = Rename-Asset -Id $up.id -NewName $nameToUse
    if ($renamed) {
        foreach ($id in $moved) { Delete-Asset $id }
        $finalAsset = $renamed
        $done = $true
        break
    }
    # 换名失败：旧附件挪回去，这次传的上传件删掉，改用正式名直接重传
    Say '    换名失败，把旧附件挪回去……'
    foreach ($id in $moved) { Rename-Asset -Id $id -NewName $nameToUse | Out-Null }
    Delete-Asset $up.id
    $useTemp = $false
    Start-Sleep -Seconds 3
}

# --------------------------------------------------------------------- 3) 收尾
if (-not $done) {
    Say ''
    Say '❌ 附件没能挂上去。'
    Say ('   常见原因：345MB 的单次长连接在部分网络下会被中途掐断。')
    Say ('   换网络/换时段重跑本脚本通常就好了；脚本会自动清掉半截附件再传。')
    exit 1
}

try {
    $final = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/releases/$($rel.id)" -Headers $headers -TimeoutSec 60
    Say ''
    Say ('附件      : ' + (($final.assets | ForEach-Object { $_.name + ' (' + [math]::Round($_.size / 1MB, 1) + ' MB)' }) -join ', '))
    Say ('正式发布  : ' + (-not $final.draft))
    Say ('Release   : ' + $final.html_url)
    Say ('下载地址  : ' + $finalAsset.browser_download_url)
} catch {
    Say ('Release   : https://github.com/' + $Owner + '/' + $Repo + '/releases/tag/' + $Tag)
}

Say ''
Say '[完成] 别忘了回 GitHub 把这个 token 删掉：https://github.com/settings/tokens'
exit 0
