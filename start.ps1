# 启动与演示脚本
#
# 用法（在项目根目录打开 PowerShell）：
#   .\start.ps1            # 启动依赖 + 后端 + 前端
#   .\start.ps1 -SkipDocker # 跳过 docker compose
#
# 关闭：直接按 Ctrl+C 或关闭窗口；容器用 docker compose down 停止。

param(
    [switch]$SkipDocker
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host ''
Write-Host '  知序 ZhiXu · 一键启动' -ForegroundColor Cyan
Write-Host '  ----------------------------------------' -ForegroundColor DarkGray

# 1. 依赖服务
if (-not $SkipDocker) {
    Write-Host '[1/3] 启动 PostgreSQL 与 Qdrant ...' -ForegroundColor Yellow
    docker compose -f (Join-Path $root 'docker-compose.yml') --env-file (Join-Path $root '.env') up -d
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  docker compose 启动失败，请确认 Docker Desktop 已运行。' -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host '[1/3] 已跳过 docker compose' -ForegroundColor DarkGray
}

# 2. 后端
$backend = Join-Path $root 'backend'
$venvPython = Join-Path $backend '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    Write-Host '  未找到虚拟环境，请先在 backend 目录执行：' -ForegroundColor Red
    Write-Host '    python -m venv .venv' -ForegroundColor DarkGray
    Write-Host '    .\.venv\Scripts\python.exe -m pip install -r requirements.txt' -ForegroundColor DarkGray
    exit 1
}

Write-Host '[2/3] 启动后端 http://127.0.0.1:8000 ...' -ForegroundColor Yellow
$backendProc = Start-Process -FilePath $venvPython `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--reload', '--port', '8000' `
    -WorkingDirectory $backend -PassThru -WindowStyle Hidden

# 3. 前端
$frontend = Join-Path $root 'frontend'
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Host '  首次运行，正在安装前端依赖 ...' -ForegroundColor Yellow
    Push-Location $frontend
    npm install
    Pop-Location
}

Write-Host '[3/3] 启动前端 http://localhost:5173 ...' -ForegroundColor Yellow
$frontendProc = Start-Process -FilePath 'cmd.exe' `
    -ArgumentList '/c', 'npm run dev' `
    -WorkingDirectory $frontend -PassThru

Write-Host ''
Write-Host '  已启动，等待几秒后访问：' -ForegroundColor Green
Write-Host '   前端   http://localhost:5173' -ForegroundColor White
Write-Host '   接口   http://127.0.0.1:8000/docs' -ForegroundColor White
Write-Host '   Qdrant http://localhost:6333/dashboard' -ForegroundColor White
Write-Host ''
Write-Host '  演示账号 demo@zhixu.ai / demo123456' -ForegroundColor DarkGray
Write-Host '  按 Enter 停止本脚本启动的进程（容器保留）。' -ForegroundColor DarkGray
Read-Host

Stop-Process -Id $frontendProc.Id -Force -ErrorAction SilentlyContinue
Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
Write-Host '已停止后端与前端。容器可用 docker compose down 关闭。' -ForegroundColor DarkGray
