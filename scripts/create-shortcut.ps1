# ============================================================
#  创建桌面快捷方式（Windows）
#
#  由 launcher.py 调用，**隐藏窗口**运行（-WindowStyle Hidden），
#  因此用户不会看到 PowerShell 窗口弹出。
#
#  参数一律走环境变量传入，不走命令行参数 ——
#  中文路径经命令行传递有被 ANSI 编码吃掉的风险（B1 / B4）。
#
#  注意：本文件必须是 UTF-8 **with BOM**，
#  否则 PS 5.1 会按 ANSI(936) 读，中文注释和报错信息全乱码（B2）。
#  打包脚本会自动补 BOM。
# ============================================================

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$ErrorActionPreference = 'Stop'
trap {
    Write-Host ('出错：' + $_.Exception.Message)
    Write-Host ('位置：第 ' + $_.InvocationInfo.ScriptLineNumber + ' 行')
    exit 1
}

$lnkPath    = $env:EXPVIZ_LNK_PATH
$pythonw    = $env:EXPVIZ_PYTHONW
$launcher   = $env:EXPVIZ_LAUNCHER
$workdir    = $env:EXPVIZ_WORKDIR
$icon       = $env:EXPVIZ_ICON

if ([string]::IsNullOrEmpty($lnkPath)) {
    Write-Host '缺少环境变量 EXPVIZ_LNK_PATH'
    exit 1
}
if ([string]::IsNullOrEmpty($pythonw) -or -not (Test-Path -LiteralPath $pythonw)) {
    Write-Host ('找不到 pythonw.exe：' + $pythonw)
    exit 1
}
if ([string]::IsNullOrEmpty($launcher) -or -not (Test-Path -LiteralPath $launcher)) {
    Write-Host ('找不到 launcher.py：' + $launcher)
    exit 1
}

$shell = New-Object -ComObject WScript.Shell
$sc = $shell.CreateShortcut($lnkPath)

# 目标：pythonw.exe（无控制台窗口），参数带 --silent（不再弹任何提问）
$sc.TargetPath = $pythonw
$sc.Arguments = '"' + $launcher + '" --silent'
if (-not [string]::IsNullOrEmpty($workdir)) {
    $sc.WorkingDirectory = $workdir
}
$sc.Description = '实验数据可视化工具'
$sc.WindowStyle = 7

# 图标存在才设置（指向不存在的文件会让图标变成默认空白）
if (-not [string]::IsNullOrEmpty($icon) -and (Test-Path -LiteralPath $icon)) {
    $sc.IconLocation = $icon + ',0'
}

$sc.Save()

# 回读验证：不能「保存了就说成功」
if (-not (Test-Path -LiteralPath $lnkPath)) {
    Write-Host ('快捷方式未生成：' + $lnkPath)
    exit 1
}
$check = $shell.CreateShortcut($lnkPath)
if ($check.TargetPath -ne $pythonw) {
    Write-Host '快捷方式回读校验失败：目标路径不一致'
    exit 1
}

Write-Host ('OK ' + $lnkPath)
exit 0
