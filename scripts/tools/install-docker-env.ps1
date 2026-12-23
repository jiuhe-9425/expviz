#Requires -Version 5.1
<#
.SYNOPSIS
    在本机装好「WSL 2 + Docker Desktop」，为构建 expviz 镜像做准备。

.DESCRIPTION
    这个脚本需要**管理员权限**（启用可选功能、装 Docker Desktop 都要提权）。
    脚本会自己提权重跑：直接双击或在普通 PowerShell 里执行都行，
    弹出的 UAC 窗口点「是」即可。

    它做两件事：
      1. 启用 WSL 与「虚拟机平台」两个 Windows 可选功能（这一步之后**必须重启**）
      2. 安装 Docker Desktop（winget 静默安装）

    重启之后用 scripts\tools\docker-build-verify.ps1 构建并验收镜像。

    全程留痕：日志写在脚本同目录的 install-docker-env.log。

.NOTES
    家庭版 Windows 也能用 Docker Desktop —— 走 WSL 2 后端，不需要 Hyper-V。
#>
[CmdletBinding()]
param(
    [switch]$SkipDesktop
)

$ErrorActionPreference = 'Stop'
$LogPath = Join-Path $PSScriptRoot 'install-docker-env.log'

function Write-Log {
    param([string]$Message, [string]$Level = 'INFO')
    $line = '[{0}] [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Message
    Write-Host $line
    Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
}

# ---------------------------------------------------------------- 提权
function Test-Admin {
    # 注意：不能直接用 [WindowsIdentity]::GetCurrent().IsInRole() ——
    # 有的 .NET 版本里 WindowsIdentity 直接继承 ClaimsIdentity，根本没有这个方法
    # （调用会报「不包含名为 IsInRole 的方法」）。
    # WindowsPrincipal 才是各版本都有的那个。
    try {
        $wi = [System.Security.Principal.WindowsIdentity]::GetCurrent()
        $wp = New-Object -TypeName System.Security.Principal.WindowsPrincipal -ArgumentList $wi
        return $wp.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
    }
    catch {
        # 兜底：查完整性级别 SID（高完整性 = S-1-16-12288）
        try {
            $wi = [System.Security.Principal.WindowsIdentity]::GetCurrent()
            $sids = @($wi.Groups) | ForEach-Object { $_.Value }
            return @($sids | Where-Object { $_ -like 'S-1-16-12288' }).Count -gt 0
        }
        catch { return $false }
    }
}

$isAdmin = Test-Admin
if (-not $isAdmin) {
    Write-Log '需要管理员权限，正在重新以管理员身份启动……' 'WARN'
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"")
    if ($SkipDesktop) { $argList += '-SkipDesktop' }
    try {
        # 不加 -Wait：提权后的窗口要留在桌面上给用户看结果，
        # 这里只负责把它拉起来，然后本进程立刻退出（由日志文件反映进度）。
        Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $argList
    }
    catch {
        Write-Log "提权失败（UAC 被拒绝？）：$($_.Exception.Message)" 'ERROR'
    }
    exit 0
}

Set-Content -LiteralPath $LogPath -Value '' -Encoding UTF8
# winget 的输出是 UTF-8，而 PS 5.1 默认按 ANSI 码页读子进程输出 → 日志里全是「閫傜敤浜?」这种乱码。
# 把控制台输出编码改成 UTF-8，子进程输出才读得对。
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8
Write-Log '开始安装 WSL 2 + Docker Desktop'
Write-Log ("系统：" + (Get-CimInstance Win32_OperatingSystem).Caption)
Write-Log ("管理员权限：$isAdmin")

# ---------------------------------------------------------------- 1. 可选功能
function Enable-Feature {
    param([string]$Name, [string]$Label)
    Write-Log "启用可选功能：$Label（$Name）"
    try {
        $r = Enable-WindowsOptionalFeature -Online -FeatureName $Name -All -NoRestart -ErrorAction Stop
        if ($r.RestartNeeded) {
            Write-Log "  $Label 已启用 —— **需要重启**" 'WARN'
            return $true
        }
        Write-Log "  $Label 已启用（无需单独重启）"
        return $false
    }
    catch {
        Write-Log "  启用 $Label 失败：$($_.Exception.Message)" 'ERROR'
        return $false
    }
}

$needReboot = $false
$needReboot = (Enable-Feature -Name 'Microsoft-Windows-Subsystem-Linux' -Label '适用于 Linux 的 Windows 子系统') -or $needReboot
$needReboot = (Enable-Feature -Name 'VirtualMachinePlatform' -Label '虚拟机平台') -or $needReboot

# ---------------------------------------------------------------- 2. WSL 内核/应用
Write-Log '安装 WSL（winget 包 Microsoft.WSL）'
$wslOut = & winget install --id Microsoft.WSL --source winget --accept-package-agreements `
    --accept-source-agreements --disable-interactivity 2>&1 | Out-String
Write-Log ("winget 输出：" + ($wslOut -replace "`r`n", ' ').Trim())

# ---------------------------------------------------------------- 3. Docker Desktop
if ($SkipDesktop) {
    Write-Log '按要求跳过 Docker Desktop 安装'
}
else {
    Write-Log '安装 Docker Desktop（winget，体积较大，请耐心等待）'
    $dockerOut = & winget install --id Docker.DockerDesktop --source winget `
        --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | Out-String
    Write-Log ("winget 输出：" + ($dockerOut -replace "`r`n", ' ').Trim())
}

# ---------------------------------------------------------------- 4. 现状
Write-Log '--- 安装后现状 ---'
$wslStatus = & wsl --status 2>&1 | Out-String
Write-Log ("wsl --status：" + ($wslStatus -replace "`r`n", ' | ').Trim())
if (Test-Path -LiteralPath 'C:\Program Files\Docker\Docker\Docker Desktop.exe') {
    Write-Log 'Docker Desktop 已安装：C:\Program Files\Docker\Docker\Docker Desktop.exe'
}
else {
    Write-Log 'Docker Desktop 没找到（可能安装失败，见上面的 winget 输出）' 'WARN'
}

Write-Log '--- 结论 ---'
if ($needReboot) {
    Write-Log '**必须重启一次**，然后运行：powershell -ExecutionPolicy Bypass -File scripts\tools\docker-build-verify.ps1' 'WARN'
}
else {
    Write-Log '无需重启即可直接构建镜像：powershell -ExecutionPolicy Bypass -File scripts\tools\docker-build-verify.ps1'
}
Write-Log '完成'
Read-Host '按回车键关闭本窗口'
