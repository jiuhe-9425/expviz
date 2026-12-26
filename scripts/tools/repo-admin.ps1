# ============================================================
#  仓库元信息：设置 homepage + 打标签
#
#  两件事：
#    1) -SetHomepage     把仓库首页链接指向 Releases 页（下载入口）
#    2) -CreateTag      在**最新提交**上打一个轻量标签（补丁版）
#
#  为什么不在已发布的标签上改来改去：
#    v1.0 已经发出去，标签指向哪个 commit 是**公开可查的事实**。
#    改写它等于让「同一个 v1.0」在不同时间指向不同的代码，
#    谁 clone 过就再也对不上了。所以补丁版走**新标签**，老标签不动。
#
#  用法：
#    $env:GITHUB_TOKEN = 'ghp_...'
#    powershell -ExecutionPolicy Bypass -File scripts\tools\repo-admin.ps1 `
#        -Owner jiuhe-9425 -Repo expviz -SetHomepage -CreateTag v1.0.1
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
    [switch]$SetHomepage,
    [string]$HomepageUrl = '',
    [string]$CreateTag = '',
    [string]$Branch = 'main'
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
if (-not $SetHomepage -and -not $CreateTag) {
    Write-Host '至少要指定一个动作：-SetHomepage 或 -CreateTag <标签名>'
    exit 1
}

Say '============================================================'
Say ' 仓库元信息'
Say '============================================================'
Say ('仓库    : ' + $Owner + '/' + $Repo)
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

# --------------------------------------------------------------------- 1) homepage
if ($SetHomepage) {
    if (-not $HomepageUrl) {
        $HomepageUrl = "https://github.com/$Owner/$Repo/releases/latest"
    }
    Say ('设置 homepage = ' + $HomepageUrl)
    try {
        $body = [Text.Encoding]::UTF8.GetBytes((@{ homepage = $HomepageUrl } | ConvertTo-Json))
        $r = Invoke-RestMethod -Method Patch -Uri "$Api/repos/$Owner/$Repo" -Headers $headers `
               -Body $body -ContentType 'application/json; charset=utf-8' -TimeoutSec 60
    } catch {
        Write-Host ('设置失败：' + $_.Exception.Message); exit 1
    }
    # 回读：不能「改了就说成功」
    $chk = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo" -Headers $headers -TimeoutSec 60
    if ($chk.homepage -ne $HomepageUrl) {
        Write-Host ('回读不一致：' + $chk.homepage); exit 1
    }
    Say ('  ✅ homepage 已生效：' + $chk.homepage)
}

# --------------------------------------------------------------------- 2) 标签
if ($CreateTag) {
    if ($CreateTag -notmatch '^[A-Za-z0-9._-]+$') {
        Write-Host ('标签名不合法：' + $CreateTag); exit 1
    }
    Say ''
    Say ('打标签 ' + $CreateTag + ' → ' + $Branch + ' 的最新提交')

    # 已经存在的标签**绝不改写** —— 已发布标签指向的 commit 是公开事实
    $existing = $null
    try {
        $existing = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/git/ref/tags/$CreateTag" `
                    -Headers $headers -TimeoutSec 30
    } catch { $existing = $null }

    $head = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/commits/$Branch" -Headers $headers -TimeoutSec 60
    $headSha = $head.sha
    Say ('  最新提交 = ' + $headSha)

    if ($existing) {
        if ($existing.object.sha -eq $headSha) {
            Say ('  标签已存在且指向同一个提交，无需重打 ✓')
        } else {
            Write-Host ('  ❌ 标签 ' + $CreateTag + ' 已存在，指向 ' + $existing.object.sha)
            Write-Host '     已发布的标签不改写 —— 请换一个新标签名。'
            exit 1
        }
    } else {
        $body = [Text.Encoding]::UTF8.GetBytes((@{ ref = 'refs/tags/' + $CreateTag; sha = $headSha } | ConvertTo-Json))
        try {
            $created = Invoke-RestMethod -Method Post -Uri "$Api/repos/$Owner/$Repo/git/refs" -Headers $headers `
                       -Body $body -ContentType 'application/json; charset=utf-8' -TimeoutSec 60
        } catch {
            Write-Host ('创建标签失败：' + $_.Exception.Message); exit 1
        }
        $chk = Invoke-RestMethod -Method Get -Uri "$Api/repos/$Owner/$Repo/git/ref/tags/$CreateTag" -Headers $headers -TimeoutSec 30
        if ($chk.object.sha -ne $headSha) {
            Write-Host ('回读不一致：' + $chk.object.sha); exit 1
        }
        Say ('  ✅ 标签已创建：' + $CreateTag + ' → ' + $headSha)
        Say ('     https://github.com/' + $Owner + '/' + $Repo + '/tree/' + $CreateTag)
    }
}

Say ''
Say '（标签推送会触发 CI：镜像构建 + 推送镜像任务。没有 Docker Hub 凭据时推送任务会自动跳过，整个工作流应该是绿的。）'
exit 0
