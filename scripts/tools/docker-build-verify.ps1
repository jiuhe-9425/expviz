#Requires -Version 5.1
<#
.SYNOPSIS
    构建 expviz 镜像并做完整验收（对应交付说明里那几条命令）。

.DESCRIPTION
    依次做四件事，每一件的结果都写进日志：

      1. docker build -t expviz:1.0 .
      2. 检查镜像体积 ≤ 1GB（需求四）
      3. docker compose up -d → 浏览器健康检查 /_stcore/health 必须返回 200
      4. docker compose down（收尾，别把容器留在后台占着 8501 端口）

    前提：WSL 2 与 Docker Desktop 已经装好（scripts\tools\install-docker-env.ps1），
    且 Docker 引擎已经在运行（脚本会帮你把 Docker Desktop 拉起来）。

.NOTES
    体积口径：docker images 报的是虚拟大小（Virtual Size）。
    镜像层是叠加的，<1GB 这个指标看虚拟大小即可。
#>
[CmdletBinding()]
param(
    [string]$Image = 'expviz:1.0',
    [switch]$KeepUp,
    [switch]$NoPause
)

$ErrorActionPreference = 'Stop'
$LogPath = Join-Path $PSScriptRoot 'docker-build-verify.log'
$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

function Write-Log {
    param([string]$Message, [string]$Level = 'INFO')
    $line = '[{0}] [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Message
    Write-Host $line
    Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
}

Set-Content -LiteralPath $LogPath -Value '' -Encoding UTF8
Set-Location -LiteralPath $RepoRoot
Write-Log "仓库目录：$RepoRoot"

# 原生命令（docker）往 stderr 写东西时，PS 5.1 会把它包成 ErrorRecord；
# 一旦 $ErrorActionPreference = 'Stop'，脚本会被自己的日志输出打断。
# 这里改成靠**退出码**判断成败 —— 这是驱动外部工具时唯一靠得住的做法。
$ErrorActionPreference = 'Continue'

# ---------------------------------------------------------------- 1. Docker 在不在
$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) {
    Write-Log '找不到 docker 命令：Docker Desktop 还没装好，先跑 install-docker-env.ps1' 'ERROR'
    exit 1
}
$verOut = & docker --version 2>&1 | Out-String
Write-Log ('docker 版本：' + $verOut.Trim())

# ---------------------------------------------------------------- 2. WSL 在不在
$wslStatus = & wsl --status 2>&1 | Out-String
Write-Log ('wsl --status：' + ($wslStatus -replace "`r`n", ' | ').Trim())
$wslVersion = & wsl --version 2>&1 | Out-String
Write-Log ('wsl --version：' + ($wslVersion -replace "`r`n", ' | ').Trim())

# ---------------------------------------------------------------- 3. 引擎起没起
Write-Log '等待 Docker 引擎就绪……'
$desktopExe = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
$started = $false
$engineReady = $false
for ($i = 0; $i -lt 60; $i++) {
    $null = & docker info 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Log "Docker 引擎已就绪（等了 $i 秒）"
        $engineReady = $true
        break
    }
    if (-not $started -and (Test-Path -LiteralPath $desktopExe)) {
        Write-Log '拉起 Docker Desktop……'
        Start-Process -FilePath $desktopExe
        $started = $true
    }
    Start-Sleep -Seconds 5
}
if (-not $engineReady) {
    Write-Log 'Docker 引擎 5 分钟内没就绪，请检查 Docker Desktop 是否正常启动' 'ERROR'
    exit 1
}

# ---------------------------------------------------------------- 3. 构建
Write-Log "开始构建镜像 $Image （第一次要拉基础镜像 + 装依赖，可能要几分钟）"
$build = Start-Process -FilePath 'docker' -ArgumentList @('build', '-t', $Image, '.') `
    -NoNewWindow -Wait -PassThru -RedirectStandardOutput "$env:TEMP\expviz_build_out.txt" `
    -RedirectStandardError "$env:TEMP\expviz_build_err.txt"
$buildOut = Get-Content -LiteralPath "$env:TEMP\expviz_build_out.txt" -Raw -ErrorAction SilentlyContinue
$buildErr = Get-Content -LiteralPath "$env:TEMP\expviz_build_err.txt" -Raw -ErrorAction SilentlyContinue
Write-Log ("构建退出码：" + $build.ExitCode)
if ($buildOut) { Add-Content -LiteralPath $LogPath -Value $buildOut -Encoding UTF8 }
if ($build.ExitCode -ne 0) {
    Write-Log '构建失败，日志尾部：' 'ERROR'
    if ($buildErr) { Write-Log ($buildErr.Substring([Math]::Max(0, $buildErr.Length - 2000))) 'ERROR' }
    exit 1
}
Write-Log '构建成功'

# ---------------------------------------------------------------- 4. 体积
# 用 inspect 拿**精确字节数**：`docker images` 的 Size 列是四舍五入后的
# "1.12GB"，拿它做门限判断会在边界上翻车。
$rawSize = (& docker image inspect $Image --format '{{.Size}}' 2>&1 | Out-String).Trim()
$bytes = 0
[void][int64]::TryParse($rawSize, [ref]$bytes)
$diskLine = (& docker images $Image 2>&1 | Out-String)
Write-Log ('docker images：' + (($diskLine -split "`n") | Where-Object { $_ -match 'expviz' } | Select-Object -First 1))
if ($bytes -gt 0) {
    Write-Log ("镜像体积（解压后 / 虚拟大小）：{0:N1} MiB（{1:N0} MB）" -f ($bytes / 1MB), ($bytes / 1000000))
    Write-Log ("镜像体积（磁盘占用）：" + (($diskLine -split "`n") | Where-Object { $_ -match 'expviz' } | Select-Object -First 1))
    if ($bytes -gt 1GB) {
        Write-Log ("镜像超过 1GB（门限 {0:N0} MB），与需求四不符" -f (1GB / 1000000)) 'ERROR'
    }
    else {
        Write-Log ("体积符合需求四：{0:N1} MiB ≤ 1024 MiB" -f ($bytes / 1MB))
    }
}

# ---------------------------------------------------------------- 5. 起容器 + 健康检查
Write-Log 'docker compose up -d'
& docker compose up -d *>> $LogPath
if ($LASTEXITCODE -ne 0) {
    Write-Log 'docker compose up 失败' 'ERROR'
    exit 1
}

$ok = $false
$code = 0
for ($i = 0; $i -lt 60; $i++) {
    try {
        $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8501/_stcore/health' -UseBasicParsing -TimeoutSec 5
        $code = $r.StatusCode
        if ($code -eq 200) { $ok = $true; break }
    }
    catch {
        if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode }
        else { $code = 0 }
    }
    Start-Sleep -Seconds 3
}
if ($ok) {
    Write-Log '健康检查通过：GET /_stcore/health 返回 200'
}
else {
    Write-Log "健康检查失败：GET /_stcore/health 返回 $code" 'ERROR'
    & docker compose logs --tail 100 *>> $LogPath
}

try {
    # 变量名不能叫 $home —— PowerShell 里 $HOME 是**只读**的自动变量，
    # 赋值会直接报「Cannot overwrite variable HOME」。
    $homeResp = Invoke-WebRequest -Uri 'http://127.0.0.1:8501/' -UseBasicParsing -TimeoutSec 10
    Write-Log ("首页状态码：" + $homeResp.StatusCode)
}
catch {
    Write-Log ("首页访问失败：" + $_.Exception.Message) 'WARN'
}

# 容器里中文能不能显示：看字体文件在不在
# （用目录列举而不是 fc-list —— slim 镜像里未必装了 fontconfig 的 fc-list，
#   查不到 fc-list 不等于没有字体）
$fontFiles = & docker compose exec -T expviz ls /usr/share/fonts/opentype/noto 2>&1 | Out-String
if ($fontFiles -match 'NotoSansCJK') {
    Write-Log '容器内已装上 Noto Sans CJK 字体，中文不会显示成方框'
}
else {
    Write-Log '容器内没查到 Noto Sans CJK 字体（中文可能显示成方框）' 'WARN'
}
$fcList = & docker compose exec -T expviz sh -c 'fc-list 2>/dev/null | head -5' 2>&1 | Out-String
if ($fcList -match 'Noto') {
    Write-Log ('容器内字体清单（fc-list）：' + ($fcList -replace "`r`n", ' | ').Trim())
}

# 容器里真跑一遍 app 的代码：字体解析 + 数据 → 清洗 → 出图。
# 只看端口通不通是不够的 —— 图上中文是不是方框、裁剪后依赖还够不够用，
# 都得在容器**里面**跑一遍 app 自己的代码才知道。
$probePath = Join-Path $PSScriptRoot 'container_probe.py'
if (Test-Path -LiteralPath $probePath) {
    $mount = $probePath -replace '\\', '/'
    $probeOut = & docker run --rm -v "${mount}:/probe.py:ro" $Image python /probe.py 2>&1 | Out-String
    Write-Log ('容器内探针输出：' + (($probeOut -split "`n") | Where-Object { $_ -match 'FONTS\||PNG\||SVG\||CODE\||ALL_OK' } | ForEach-Object { $_.Trim() }) -join ' | ')
    if ($probeOut -match 'ALL_OK') {
        Write-Log '容器内探针通过：字体解析正常，app 能在镜像里读数据→清洗→出图'
    }
    else {
        Write-Log '容器内探针失败（字体缺失或出图报错），详见上面的输出' 'ERROR'
    }
}
else {
    Write-Log '没找到 container_probe.py，跳过容器内探针' 'WARN'
}

# ---------------------------------------------------------------- 6. 收尾
if ($KeepUp) {
    Write-Log '按要求保留容器运行（docker compose down 已被跳过）'
}
else {
    Write-Log 'docker compose down'
    & docker compose down *>> $LogPath
}
Write-Log '完成。完整日志：' + $LogPath
if (-not $NoPause) {
    Read-Host '按回车键关闭本窗口'
}
