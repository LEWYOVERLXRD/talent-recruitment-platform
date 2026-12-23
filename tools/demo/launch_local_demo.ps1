param(
    [switch]$NoBrowser,
    [string]$PersistDir = "",
    [string]$PythonExe = "",
    [string]$MysqldExe = "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe",
    [string]$EnvFile = "",
    [int]$MySqlPort = 33068,
    [int]$MockPort = 18888,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173
)

$ErrorActionPreference = "Stop"

$demoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $demoDir "demo_process_utils.ps1")

$repoRoot = (Resolve-Path (Join-Path $demoDir "..\..")).Path
$backendDir = Join-Path $repoRoot "backend"
$frontendDir = Join-Path $repoRoot "frontend"
if (-not $PersistDir) {
    $PersistDir = if ($env:THESIS_DEMO_PERSIST_DIR) {
        $env:THESIS_DEMO_PERSIST_DIR
    } else {
        Join-Path $repoRoot ".local\thesis_demo_persistent"
    }
}
if (-not $PythonExe) {
    if ($env:THESIS_DEMO_PYTHON_EXE) {
        $PythonExe = $env:THESIS_DEMO_PYTHON_EXE
    } else {
        $candidates = @()
        if ($env:VIRTUAL_ENV) { $candidates += (Join-Path $env:VIRTUAL_ENV "Scripts\python.exe") }
        $candidates += @(
            (Join-Path $repoRoot ".venv\Scripts\python.exe"),
            (Join-Path $backendDir ".venv\Scripts\python.exe")
        )
        foreach ($cand in $candidates) {
            if (Test-Path -LiteralPath $cand) { $PythonExe = $cand; break }
        }
        if (-not $PythonExe) {
            $cmd = Get-Command python -ErrorAction SilentlyContinue
            if ($cmd) { $PythonExe = $cmd.Source }
        }
    }
}
if (-not $EnvFile) {
    $EnvFile = Join-Path $backendDir ".env"
}

$logsDir = Join-Path $PersistDir "logs"
$mysqlDataDir = Join-Path $PersistDir "mysql\data"
$pidsFile = Join-Path $PersistDir "pids.json"
$logFile = Join-Path $logsDir "launcher.log"

New-Item -ItemType Directory -Force -Path $logsDir | Out-Null

function Write-Log {
    param([string]$Message, [string]$Level = "INFO")
    $line = "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')][$Level] $Message"
    Add-Content -LiteralPath $logFile -Value $line -Encoding UTF8
    if ($Level -eq "ERROR") {
        Write-Host $Message -ForegroundColor Red
    } elseif ($Level -eq "WARN") {
        Write-Host $Message -ForegroundColor Yellow
    } else {
        Write-Host $Message -ForegroundColor Cyan
    }
}

function Show-ErrorPopup {
    param([string]$Title, [string]$Body)
    Write-Log "$Title`: $Body" "ERROR"
    if (-not $NoBrowser) {
        try {
            Add-Type -AssemblyName System.Windows.Forms
            [System.Windows.Forms.MessageBox]::Show("$Body`n`n日志位置：$logFile", $Title, [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Error) | Out-Null
        } catch {}
    }
}

function Get-ListenConn {
    param([int]$Port)
    return (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1)
}

function Test-HttpOk {
    param([string]$Url)
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400)
    } catch {
        return $false
    }
}

function Wait-ForCondition {
    param([scriptblock]$Check, [int]$TimeoutSec, [string]$Desc)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (& $Check) { return $true }
        Start-Sleep -Milliseconds 400
    }
    throw "等待「$Desc」就绪超时（超过 ${TimeoutSec} 秒）。"
}

function Start-Detached {
    param([string]$CommandLine, [string]$WorkingDir)
    $startup = New-CimInstance -ClassName Win32_ProcessStartup -Property @{ ShowWindow = [uint16]0 } -ClientOnly
    $res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine = $CommandLine
        CurrentDirectory = $WorkingDir
        ProcessStartupInformation = $startup
    }
    if ($res.ReturnValue -ne 0 -or -not $res.ProcessId) {
        throw "拉起独立后台进程失败（ReturnValue=$($res.ReturnValue)）：$CommandLine"
    }
    return [int]$res.ProcessId
}

function Test-OwnedPortService {
    param([int]$Port, $Record, [string]$HttpUrl = "")
    $conn = Get-ListenConn $Port
    if (-not $conn) { return $false }
    $check = Test-DemoProcessIdentity $Record
    if (-not $check.Valid) { return $false }
    if ([int]$conn.OwningProcess -ne [int]$Record.pid) { return $false }
    if ($HttpUrl -and -not (Test-HttpOk $HttpUrl)) { return $false }
    return $true
}

try {
    Write-Log "=== 开始检查《智能招聘平台》本地演示环境 ==="

    if (-not (Test-Path -LiteralPath $PythonExe)) {
        Show-ErrorPopup "缺少 Python 3.11 环境" "未找到 Python 3.11 虚拟环境：$PythonExe"
        exit 1
    }
    if (-not (Test-Path -LiteralPath $MysqldExe)) {
        Show-ErrorPopup "缺少 MySQL 8 服务程序" "未找到 mysqld.exe：$MysqldExe"
        exit 1
    }
    if (-not (Test-Path -LiteralPath (Join-Path $frontendDir "node_modules\vite\bin\vite.js"))) {
        Show-ErrorPopup "缺少前端依赖" "未找到前端依赖（node_modules\vite），请先在 frontend 目录执行 npm ci。"
        exit 1
    }
    if (-not (Test-Path -LiteralPath $EnvFile)) {
        Show-ErrorPopup "缺少后端配置" "未找到 $EnvFile，请先完成首次演示库配置。"
        exit 1
    }
    if (-not (Test-Path -LiteralPath (Join-Path $mysqlDataDir "mysql"))) {
        Show-ErrorPopup "缺少持久演示数据库" "未找到已初始化的演示数据目录：$mysqlDataDir"
        exit 1
    }

    $servicesMeta = @(
        @{ Key = "mysql";    Label = "独立演示 MySQL";       Port = $MySqlPort;    Url = "" },
        @{ Key = "mock";     Label = "本地模拟模型服务";     Port = $MockPort;     Url = "http://127.0.0.1:$MockPort/health" },
        @{ Key = "backend";  Label = "FastAPI 后端服务";     Port = $BackendPort;  Url = "http://127.0.0.1:$BackendPort/docs" },
        @{ Key = "frontend"; Label = "Vue 前端服务";         Port = $FrontendPort; Url = "http://127.0.0.1:$FrontendPort/" }
    )

    $saved = $null
    if (Test-Path -LiteralPath $pidsFile) {
        try {
            $saved = Get-Content -LiteralPath $pidsFile -Raw -Encoding UTF8 | ConvertFrom-Json
        } catch {
            $saved = $null
        }
    }

    # 严格核对归属后才能复用已有实例，避免把其他项目占用的端口当成本演示已就绪
    $allOwnedAlive = $true
    if (-not $saved -or -not $saved.services) {
        $allOwnedAlive = $false
    } else {
        foreach ($svc in $servicesMeta) {
            $rec = $saved.services.($svc.Key)
            if (-not (Test-OwnedPortService -Port $svc.Port -Record $rec -HttpUrl $svc.Url)) {
                $allOwnedAlive = $false
                break
            }
        }
    }

    if ($allOwnedAlive) {
        Write-Log "已核验 4 个服务进程归属与运行状态均匹配本演示实例，直接复用并打开登录页。"
        if (-not $NoBrowser) {
            Start-Process "http://127.0.0.1:$FrontendPort/login" | Out-Null
        }
        exit 0
    }

    # 检查每个端口：若被非本演示身份的进程占用，立刻明确报错中止，不复用也不误杀
    $reused = @{}
    foreach ($svc in $servicesMeta) {
        $conn = Get-ListenConn $svc.Port
        if ($conn) {
            $rec = if ($saved -and $saved.services) { $saved.services.($svc.Key) } else { $null }
            $check = Test-DemoProcessIdentity $rec
            if ($check.Valid -and ([int]$conn.OwningProcess -eq [int]$rec.pid)) {
                Write-Log "$($svc.Label) ($($svc.Port)) 归属核验通过，继续复用 PID=$($rec.pid)。"
                $reused[$svc.Key] = $rec
            } else {
                $ownerPid = [int]$conn.OwningProcess
                $proc = Get-Process -Id $ownerPid -ErrorAction SilentlyContinue
                $pname = if ($proc) { $proc.ProcessName } else { "未知进程" }
                Show-ErrorPopup "端口 $($svc.Port) 被其他项目占用" "$($svc.Label) 所需端口 $($svc.Port) 已被其他进程 $pname (PID=$ownerPid) 占用，不属于本演示实例，拒绝复用或关闭。请先释放端口后重试。"
                exit 1
            }
        }
    }

    $newServices = [ordered]@{}

    # 1. 启动隔离持久 MySQL
    if ($reused.ContainsKey("mysql")) {
        $newServices["mysql"] = $reused["mysql"]
    } else {
        Write-Log "1/4 正在启动独立演示 MySQL 数据库 (127.0.0.1:$MySqlPort)..."
        $mysqlErr = Join-Path $logsDir "mysql.error.log"
        $mysqlTokens = @($mysqlDataDir, "--port=$MySqlPort")
        $cmdMysql = "`"$MysqldExe`" --no-defaults --datadir=`"$mysqlDataDir`" --port=$MySqlPort --bind-address=127.0.0.1 --log-error=`"$mysqlErr`""
        $starterMysql = Start-Detached -CommandLine $cmdMysql -WorkingDir $PersistDir
        Wait-ForCondition { [bool](Get-ListenConn $MySqlPort) } 25 "独立演示 MySQL ($MySqlPort)" | Out-Null
        $newServices["mysql"] = Resolve-ServiceListenIdentity -StarterPid $starterMysql -Port $MySqlPort -MatchTokens $mysqlTokens
    }

    # 2. 启动本地 OpenAI 兼容模拟模型服务
    if ($reused.ContainsKey("mock")) {
        $newServices["mock"] = $reused["mock"]
    } else {
        Write-Log "2/4 正在启动本地 OpenAI 兼容模拟服务 (127.0.0.1:$MockPort)..."
        $mockScript = Join-Path $demoDir "mock_openai_server.py"
        $mockTokens = @($mockScript, "MOCK_OPENAI_PORT']='$MockPort'")
        $cmdMock = "`"$PythonExe`" -c `"import os, runpy; os.environ['MOCK_OPENAI_PORT']='$MockPort'; runpy.run_path(r'$mockScript', run_name='__main__')`""
        $starterMock = Start-Detached -CommandLine $cmdMock -WorkingDir $repoRoot
        Wait-ForCondition { Test-HttpOk "http://127.0.0.1:$MockPort/health" } 20 "本地模拟模型服务 ($MockPort)" | Out-Null
        $newServices["mock"] = Resolve-ServiceListenIdentity -StarterPid $starterMock -Port $MockPort -MatchTokens $mockTokens
    }

    # 3. 启动 FastAPI 后端
    if ($reused.ContainsKey("backend")) {
        $newServices["backend"] = $reused["backend"]
    } else {
        Write-Log "3/4 正在启动 FastAPI 后端服务 (127.0.0.1:$BackendPort)..."
        $beTokens = @("uvicorn", "app.main:app", "--port $BackendPort")
        $cmdBe = "`"$PythonExe`" -m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort"
        $starterBe = Start-Detached -CommandLine $cmdBe -WorkingDir $backendDir
        Wait-ForCondition { Test-HttpOk "http://127.0.0.1:$BackendPort/docs" } 30 "FastAPI 后端服务 ($BackendPort)" | Out-Null
        $newServices["backend"] = Resolve-ServiceListenIdentity -StarterPid $starterBe -Port $BackendPort -MatchTokens $beTokens
    }

    # 4. 启动 Vue 前端
    if ($reused.ContainsKey("frontend")) {
        $newServices["frontend"] = $reused["frontend"]
    } else {
        Write-Log "4/4 正在启动 Vue 前端服务 (127.0.0.1:$FrontendPort)..."
        $nodeCmd = Get-Command node.exe -ErrorAction SilentlyContinue
        if (-not $nodeCmd) {
            throw "未找到 Node.js (node.exe)，无法启动前端开发服务。"
        }
        $viteJs = Join-Path $frontendDir "node_modules\vite\bin\vite.js"
        $feTokens = @($viteJs, "--port $FrontendPort")
        $cmdFe = "`"$($nodeCmd.Source)`" `"$viteJs`" --host 127.0.0.1 --port $FrontendPort"
        $starterFe = Start-Detached -CommandLine $cmdFe -WorkingDir $frontendDir
        Wait-ForCondition { Test-HttpOk "http://127.0.0.1:$FrontendPort/" } 25 "Vue 前端服务 ($FrontendPort)" | Out-Null
        $newServices["frontend"] = Resolve-ServiceListenIdentity -StarterPid $starterFe -Port $FrontendPort -MatchTokens $feTokens
    }

    $stateObj = [ordered]@{
        started_at  = (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
        persist_dir = $PersistDir
        ports       = [ordered]@{
            mysql    = $MySqlPort
            mock     = $MockPort
            backend  = $BackendPort
            frontend = $FrontendPort
        }
        services    = $newServices
    }
    $stateObj | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $pidsFile -Encoding UTF8

    Write-Log "全部演示服务已就绪！访问地址：http://127.0.0.1:$FrontendPort/login"
    if (-not $NoBrowser) {
        Start-Process "http://127.0.0.1:$FrontendPort/login" | Out-Null
    }
    exit 0
} catch {
    Show-ErrorPopup "智能招聘平台启动失败" "$($_.Exception.Message)"
    exit 1
}
