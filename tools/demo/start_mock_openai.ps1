param(
    [string]$PythonExe = $env:PYTHON_EXE,
    [int]$Port = 18888
)

$ErrorActionPreference = "Stop"

$demoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Resolve-Path (Join-Path $demoDir "..\..")

if (-not $PythonExe) {
    $candidates = @(
        (Join-Path $repoRoot "backend\.venv\Scripts\python.exe"),
        (Join-Path $repoRoot ".venv\Scripts\python.exe")
    )
    if ($env:VIRTUAL_ENV) {
        $candidates = @((Join-Path $env:VIRTUAL_ENV "Scripts\python.exe")) + $candidates
    }
    foreach ($cand in $candidates) {
        if (Test-Path -LiteralPath $cand) {
            $PythonExe = $cand
            break
        }
    }
    if (-not $PythonExe) {
        $cmd = Get-Command python -ErrorAction SilentlyContinue
        if ($cmd) {
            $PythonExe = $cmd.Source
        }
    }
}

if (-not $PythonExe -or -not (Test-Path -LiteralPath $PythonExe)) {
    throw "未找到可用 Python 解释器。请先激活项目虚拟环境，或通过 -PythonExe 参数 / PYTHON_EXE 环境变量指定解释器路径。"
}

$env:MOCK_OPENAI_PORT = "$Port"
Write-Host "使用解释器: $PythonExe" -ForegroundColor DarkGray
Write-Host "正在启动本地 OpenAI 兼容测试服务 (http://127.0.0.1:$Port)..." -ForegroundColor Cyan
& $PythonExe (Join-Path $demoDir "mock_openai_server.py")
