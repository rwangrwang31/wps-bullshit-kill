#Requires -RunAsAdministrator
<#
.SYNOPSIS
    WPS Office 完全卸载脚本 - 第一阶段
    负责：进程终止 / DLL反注册 / 目录删除 / 官方卸载程序 / HKLM注册表 / 服务 / 计划任务
.NOTES
    必须以管理员身份运行
    配合 02_registry_deep_clean.py 使用才能彻底清除 HKCU 残留
#>

$ErrorActionPreference = "SilentlyContinue"
$Host.UI.RawUI.WindowTitle = "WPS Complete Uninstall - Stage 1"

Write-Host "=============================================" -ForegroundColor Green
Write-Host "  WPS Office 完全卸载 - 阶段1" -ForegroundColor Green
Write-Host "  处理：进程/DLL/目录/系统注册表/服务/任务" -ForegroundColor Green
Write-Host "=============================================" -ForegroundColor Green

# ─────────────────────────────────────────
# STEP 1: 检测安装路径
# ─────────────────────────────────────────
Write-Host "`n[1/9] 检测WPS安装路径..." -ForegroundColor Cyan

# 常见安装路径列表（含各种用户名/分区情况）
$installDirs = @()
$userProfiles  = @(
    $env:LOCALAPPDATA,
    $env:APPDATA,
    "C:\Users\$env:USERNAME\AppData\Local",
    "C:\Users\$env:USERNAME\AppData\Roaming",
    "D:\Users\$env:USERNAME\AppData\Local",
    "D:\Users\$env:USERNAME\AppData\Roaming"
)
foreach ($p in $userProfiles) {
    $candidate = Join-Path $p "Kingsoft"
    if (Test-Path $candidate) { $installDirs += $candidate }
}
# 程序文件目录
foreach ($pf in @("C:\Program Files\Kingsoft","C:\Program Files (x86)\Kingsoft","D:\Program Files\Kingsoft","D:\Program Files (x86)\Kingsoft")) {
    if (Test-Path $pf) { $installDirs += $pf }
}

$installDirs = $installDirs | Sort-Object -Unique
if ($installDirs.Count -gt 0) {
    Write-Host "  找到安装目录:" -ForegroundColor Yellow
    $installDirs | ForEach-Object { Write-Host "    $_" }
} else {
    Write-Host "  未找到标准安装目录（可能已手动删除）" -ForegroundColor Gray
}

# ─────────────────────────────────────────
# STEP 2: 终止所有WPS进程
# ─────────────────────────────────────────
Write-Host "`n[2/9] 终止WPS进程..." -ForegroundColor Cyan
$processList = @(
    "wps","et","wpp","wpspdf","wpscloudsvr","wpsupdate",
    "ksolaunch","wpsnotify","KDCoreApp","LeSearch",
    "wpsclouddisk","wpscloudlaunch","wpscenter","wpscloudid",
    "qingviewer","wpsimgviewer","wpspicture","ksoqing",
    "WpsImg","photolaunch","kspicture","ksobak",
    "wpscloudsvr","WPSCloud","wpsassist"
)
$killed = 0
foreach ($p in $processList) {
    $proc = Get-Process -Name $p -ErrorAction SilentlyContinue
    if ($proc) {
        Stop-Process -Name $p -Force -ErrorAction SilentlyContinue
        Write-Host "  已终止: $p (PID $($proc.Id -join ','))"
        $killed++
    }
}
Write-Host "  共终止 $killed 个进程"
Start-Sleep 2

# ─────────────────────────────────────────
# STEP 3: 运行官方卸载程序（如果存在）
# ─────────────────────────────────────────
Write-Host "`n[3/9] 查找并运行官方卸载程序..." -ForegroundColor Cyan
$uninstallers = @()
foreach ($dir in $installDirs) {
    $found = Get-ChildItem $dir -Recurse -Filter "uninst*.exe" -ErrorAction SilentlyContinue | Select-Object -First 3
    $uninstallers += $found
}
# 也从注册表查
$regUninstPaths = @(
    "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
    "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
    "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall"
)
foreach ($rp in $regUninstPaths) {
    Get-ChildItem $rp -ErrorAction SilentlyContinue | ForEach-Object {
        $disp = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).DisplayName
        $uninst = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).UninstallString
        if ($disp -like "*WPS*" -or $disp -like "*Kingsoft*") {
            Write-Host "  发现卸载条目: $disp"
            if ($uninst) {
                Write-Host "    卸载命令: $uninst" -ForegroundColor Yellow
                # 静默卸载（各版本参数不同，先尝试）
                $exePath = ($uninst -split '"')[1]
                if (-not $exePath) { $exePath = $uninst.Trim() }
                if (Test-Path $exePath) {
                    Write-Host "    正在静默卸载，请稍候..." -ForegroundColor Yellow
                    Start-Process $exePath -ArgumentList "/S /SILENT /VERYSILENT /norestart" -Wait -ErrorAction SilentlyContinue
                    Write-Host "    卸载完成" -ForegroundColor Green
                }
            }
        }
    }
}

# ─────────────────────────────────────────
# STEP 4: 反注册 Shell Extension DLLs
# ─────────────────────────────────────────
Write-Host "`n[4/9] 反注册 Shell Extension DLLs..." -ForegroundColor Cyan
$dllPatterns = @(
    "kdesktopshellext*.dll","kwpsshellext*.dll","kwpswinappext*.dll",
    "qingnse*.dll","qingshellext*.dll","ksoqing*.dll"
)
$unregged = 0
foreach ($dir in $installDirs) {
    foreach ($pattern in $dllPatterns) {
        Get-ChildItem $dir -Recurse -Filter $pattern -ErrorAction SilentlyContinue | ForEach-Object {
            $result = regsvr32 /s /u "$($_.FullName)" 2>&1
            Write-Host "  Unregistered: $($_.Name)"
            $unregged++
        }
    }
}
Write-Host "  共反注册 $unregged 个DLL"

# ─────────────────────────────────────────
# STEP 5: 删除 wpscloudsvr 服务
# ─────────────────────────────────────────
Write-Host "`n[5/9] 删除WPS相关服务..." -ForegroundColor Cyan
$services = @("wpscloudsvr","WpsSvc","ksosvr")
foreach ($svc in $services) {
    $s = Get-Service $svc -ErrorAction SilentlyContinue
    if ($s) {
        Stop-Service $svc -Force -ErrorAction SilentlyContinue
        sc.exe delete $svc | Out-Null
        Write-Host "  已删除服务: $svc"
    }
}

# ─────────────────────────────────────────
# STEP 6: 删除计划任务
# ─────────────────────────────────────────
Write-Host "`n[6/9] 删除WPS计划任务..." -ForegroundColor Cyan
# 遍历所有用户的计划任务
$taskPatterns = @("*WPS*","*Kingsoft*","*kso*")
foreach ($pattern in $taskPatterns) {
    Get-ScheduledTask -TaskName $pattern -ErrorAction SilentlyContinue | ForEach-Object {
        Unregister-ScheduledTask -TaskName $_.TaskName -Confirm:$false -ErrorAction SilentlyContinue
        Write-Host "  已删除任务: $($_.TaskName)"
    }
}

# ─────────────────────────────────────────
# STEP 7: 清理 HKLM 注册表
# ─────────────────────────────────────────
Write-Host "`n[7/9] 清理 HKLM 注册表..." -ForegroundColor Cyan

# 主键
$hklmKeys = @(
    "HKLM:\SOFTWARE\Kingsoft",
    "HKLM:\SOFTWARE\WOW6432Node\Kingsoft",
    "HKLM:\SOFTWARE\Classes\Kingsoft.WPS.Document",
    "HKLM:\SOFTWARE\Classes\Kingsoft.ET.Document"
)
foreach ($k in $hklmKeys) {
    if (Test-Path $k) {
        Remove-Item $k -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "  已删除: $k"
    }
}

# HKLM Classes ProgIDs
$hklmClassBad = Get-ChildItem "HKLM:\SOFTWARE\Classes" -ErrorAction SilentlyContinue | Where-Object {
    $_.PSChildName -match "(?i)^(WPS\.|KWPS\.|kso|qing|WPP\.|ET\.[A-Z]|kpdf|Kingsoft)"
}
foreach ($k in $hklmClassBad) {
    Remove-Item $k.PSPath -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "  已删除 HKLM\Classes: $($k.PSChildName)"
}

# HKLM RegisteredApplications
$ra = "HKLM:\SOFTWARE\RegisteredApplications"
Get-Item $ra -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Property | ForEach-Object {
    $v = (Get-ItemProperty $ra -Name $_ -ErrorAction SilentlyContinue).$_
    if ($_ -match "(?i)(wps|kingsoft|qing|kso)" -or $v -match "(?i)(wps|kingsoft|qing|kso)") {
        Remove-ItemProperty -Path $ra -Name $_ -Force -ErrorAction SilentlyContinue
        Write-Host "  已删除 RegisteredApp(HKLM): $_"
    }
}

# HKLM Shell Extensions Approved
$approved = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Shell Extensions\Approved"
if (Test-Path $approved) {
    Get-Item $approved -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Property | ForEach-Object {
        $v = (Get-ItemProperty $approved -Name $_ -ErrorAction SilentlyContinue).$_
        if ($v -match "(?i)(wps|kingsoft|qing|kso)") {
            Remove-ItemProperty -Path $approved -Name $_ -Force -ErrorAction SilentlyContinue
            Write-Host "  已删除 Approved ShellExt: $_ ($v)"
        }
    }
}

# HKLM App Paths
$appPaths = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
Get-ChildItem $appPaths -ErrorAction SilentlyContinue | Where-Object {
    $_.PSChildName -match "(?i)(wps|et\.exe|wpp\.exe|wpsofd|ksoqing)"
} | ForEach-Object {
    Remove-Item $_.PSPath -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "  已删除 App Path(HKLM): $($_.PSChildName)"
}

# HKLM Run / RunOnce 中的WPS自启动
foreach ($runKey in @("HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
                      "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce")) {
    if (Test-Path $runKey) {
        Get-Item $runKey | Select-Object -ExpandProperty Property | ForEach-Object {
            $v = (Get-ItemProperty $runKey -Name $_ -ErrorAction SilentlyContinue).$_
            if ($_ -match "(?i)(wps|kingsoft)" -or $v -match "(?i)(wps|kingsoft)") {
                Remove-ItemProperty -Path $runKey -Name $_ -Force -ErrorAction SilentlyContinue
                Write-Host "  已删除 Run(HKLM): $_"
            }
        }
    }
}

# Explorer NameSpace（WPS云盘侧边栏）
foreach ($ns in @(
    "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\Desktop\NameSpace",
    "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\MyComputer\NameSpace"
)) {
    Get-ChildItem $ns -ErrorAction SilentlyContinue | ForEach-Object {
        $v = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue)."(default)"
        if ($v -match "(?i)(wps|kingsoft)") {
            Remove-Item $_.PSPath -Recurse -Force -ErrorAction SilentlyContinue
            Write-Host "  已删除 NameSpace(HKLM): $($_.PSChildName)"
        }
    }
}

# ─────────────────────────────────────────
# STEP 8: 删除安装目录（含 takeown 强制接管）
# ─────────────────────────────────────────
Write-Host "`n[8/9] 删除安装目录..." -ForegroundColor Cyan
foreach ($dir in $installDirs) {
    if (Test-Path $dir) {
        Write-Host "  处理: $dir"
        # 取得所有权
        takeown /F "$dir" /R /D Y 2>&1 | Out-Null
        icacls "$dir" /grant "$env:USERNAME`:F" /T /C 2>&1 | Out-Null
        # 先尝试直接删
        Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path $dir) {
            # 逐文件删
            Get-ChildItem $dir -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
                Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue
            }
            Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
        }
        if (Test-Path $dir) {
            Write-Host "  [警告] 仍有残留（可能有进程锁定），重启后再次运行脚本" -ForegroundColor Yellow
        } else {
            Write-Host "  已完全删除: $dir" -ForegroundColor Green
        }
    }
}

# ─────────────────────────────────────────
# STEP 9: HKCU 基础清理（Run、NameSpace等）
# ─────────────────────────────────────────
Write-Host "`n[9/9] HKCU 基础清理..." -ForegroundColor Cyan

# HKCU Run
$hkcuRun = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
if (Test-Path $hkcuRun) {
    Get-Item $hkcuRun | Select-Object -ExpandProperty Property | ForEach-Object {
        $v = (Get-ItemProperty $hkcuRun -Name $_ -ErrorAction SilentlyContinue).$_
        if ($_ -match "(?i)(wps|kingsoft)" -or $v -match "(?i)(wps|kingsoft)") {
            Remove-ItemProperty -Path $hkcuRun -Name $_ -Force -ErrorAction SilentlyContinue
            Write-Host "  已删除 Run(HKCU): $_"
        }
    }
}

# HKCU NameSpace
foreach ($ns in @(
    "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Desktop\NameSpace",
    "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\MyComputer\NameSpace"
)) {
    Get-ChildItem $ns -ErrorAction SilentlyContinue | ForEach-Object {
        $v = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue)."(default)"
        if ($v -match "(?i)(wps|kingsoft)") {
            Remove-Item $_.PSPath -Recurse -Force -ErrorAction SilentlyContinue
            Write-Host "  已删除 NameSpace(HKCU): $($_.PSChildName)"
        }
    }
}

Write-Host "`n=============================================" -ForegroundColor Green
Write-Host "  阶段1 完成！" -ForegroundColor Green
Write-Host "  接下来请运行 02_registry_deep_clean.py" -ForegroundColor Yellow
Write-Host "  （需要Python 3.x，无需安装第三方库）" -ForegroundColor Yellow
Write-Host "=============================================" -ForegroundColor Green
Write-Host "按Enter继续..."
[Console]::ReadLine() | Out-Null
