@echo off
:: ============================================================
:: WPS Office 完全卸载一键启动
:: 依次运行：
::   1. 01_uninstall_main.ps1  （需要管理员权限，处理 HKLM）
::   2. 02_registry_deep_clean.py （普通用户权限，处理 HKCU）
:: ============================================================

setlocal enabledelayedexpansion

:: ── 0. 检测管理员权限 / 自动提权 ─────────────────────────
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] 未以管理员身份运行，正在请求提权...
    powershell -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

:: ── 1. 切换到脚本目录 ─────────────────────────────────────
cd /d "%~dp0"
echo.
echo ============================================================
echo   WPS Office 完全卸载套件
echo   工作目录: %~dp0
echo ============================================================

:: ── 2. 运行 PowerShell 主卸载脚本（HKLM / 系统级） ───────
echo.
echo [步骤 1/2] 运行 PowerShell 主卸载脚本（HKLM、进程、服务）...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp001_uninstall_main.ps1"
if %errorlevel% neq 0 (
    echo [WARN] PowerShell 脚本返回非零退出码 %errorlevel%，继续执行...
)

:: ── 3. 查找 Python 解释器 ─────────────────────────────────
echo.
echo [步骤 2/2] 查找 Python 解释器...
set PYTHON_CMD=

:: 优先用 py 启动器
py --version >nul 2>&1
if %errorlevel% equ 0 (
    set PYTHON_CMD=py
    goto :run_python
)

:: 尝试 python
python --version >nul 2>&1
if %errorlevel% equ 0 (
    set PYTHON_CMD=python
    goto :run_python
)

:: 尝试 python3
python3 --version >nul 2>&1
if %errorlevel% equ 0 (
    set PYTHON_CMD=python3
    goto :run_python
)

:: 查找常见安装路径
for %%P in (
    "C:\Python313\python.exe"
    "C:\Python312\python.exe"
    "C:\Python311\python.exe"
    "C:\Python310\python.exe"
    "C:\Python39\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"
    "%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe"
) do (
    if exist "%%~P" (
        set PYTHON_CMD=%%~P
        goto :run_python
    )
)

echo [ERROR] 未找到 Python 解释器！
echo         请安装 Python 3.x 后重试，或手动运行：
echo         python "%~dp002_registry_deep_clean.py"
echo.
pause
goto :end

:: ── 4. 运行 Python 注册表清理脚本（HKCU） ────────────────
:run_python
echo 使用 Python: %PYTHON_CMD%
echo.
%PYTHON_CMD% "%~dp002_registry_deep_clean.py"

:end
echo.
echo ============================================================
echo   全部步骤完成！建议重启电脑以彻底生效。
echo ============================================================
echo.
pause
