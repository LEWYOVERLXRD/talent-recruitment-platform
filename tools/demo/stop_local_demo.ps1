param(
    [switch]$Silent,
    [string]$PersistDir = "",
    [string]$MysqladminExe = "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqladmin.exe",
    [string]$EnvFile = ""
)

$ErrorActionPreference = "Stop"

$demoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $demoDir "demo_process_utils.ps1")

$repoRoot = (Resolve-Path (Join-Path $demoDir "..\..")).Path
if (-not $PersistDir) {
    $PersistDir = if ($env:THESIS_DEMO_PERSIST_DIR) {
        $env:THESIS_DEMO_PERSIST_DIR
    } else {
        Join-Path $repoRoot ".local\thesis_demo_persistent"
    }
}
if (-not $EnvFile) {
    $EnvFile = Join-Path $repoRoot "backend\.env"
}

$pidsFile = Join-Path $PersistDir "pids.json"
$logsDir = Join-Path $PersistDir "logs"
$logFile = Join-Path $logsDir "launcher.log"

function Write-StopLog {
    param([string]$Message, [string]$Level = "STOP")
    if (Test-Path -LiteralPath $logsDir) {
        Add-Content -LiteralPath $logFile -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')][$Level] $Message" -Encoding UTF8
    }
    if ($Level -eq "WARN") {
        Write-Host $Message -ForegroundColor Yellow
    } else {
        Write-Host $Message -ForegroundColor Cyan
    }
}

function Wait-ProcessExit {
    param([int]$ProcessId, [int]$TimeoutSec = 20)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (-not (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) {
            return $true
        }
        Start-Sleep -Milliseconds 300
    }
    return (-not [bool](Get-Process -Id $ProcessId -ErrorAction SilentlyContinue))
}

function Stop-MysqlGracefully {
    param($Record, [int]$Port, [string]$EnvPath)
    if (-not (Test-Path -LiteralPath $MysqladminExe)) {
        throw "未找到 mysqladmin.exe：$MysqladminExe，无法执行独立演示 MySQL 正常关闭流程。"
    }
    $envMap = Read-EnvMap $EnvPath
    $dbUser = if ($envMap["DB_USER"]) { $envMap["DB_USER"] } else { "root" }
    $dbPass = [string]$envMap["DB_PASSWORD"]

    $tmpCnf = Join-Path ([System.IO.Path]::GetTempPath()) ("thesis_mysqladmin_" + [guid]::NewGuid().ToString("N") + ".cnf")
    try {
        $cnfLines = @(
            "[client]",
            "user=$dbUser",
            "password=$dbPass"
        )
        Set-Content -LiteralPath $tmpCnf -Value $cnfLines -Encoding ASCII
        & $MysqladminExe "--defaults-extra-file=$tmpCnf" --protocol=tcp -h 127.0.0.1 -P $Port shutdown 2>&1 | Out-Null
    } finally {
        Remove-Item -LiteralPath $tmpCnf -Force -ErrorAction SilentlyContinue
    }

    if (-not (Wait-ProcessExit -ProcessId ([int]$Record.pid) -TimeoutSec 25)) {
        throw "独立演示 MySQL (PID=$($Record.pid)) 执行正常关闭后未在 25 秒内退出，保留记录待排查。"
    }
}

if (-not (Test-Path -LiteralPath $pidsFile)) {
    Write-StopLog "未发现运行中的演示实例记录（$pidsFile 不存在），无需停止。"
    if (-not $Silent) {
        try {
            Add-Type -AssemblyName System.Windows.Forms
            [System.Windows.Forms.MessageBox]::Show("当前没有正在运行的本地演示实例。`n数据库与上传文件已安全保留。", "停止智能招聘平台", [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information) | Out-Null
        } catch {}
    }
    exit 0
}

$state = Get-Content -LiteralPath $pidsFile -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $state.services) {
    Write-StopLog "进程记录格式缺少 services 身份信息，为安全起见跳过停止并保留记录供核查。" "WARN"
    exit 1
}

$order = @(
    @{ Key = "frontend"; Name = "Vue 前端服务";     Port = if ($state.ports) { [int]$state.ports.frontend } else { 5173 } },
    @{ Key = "backend";  Name = "FastAPI 后端服务"; Port = if ($state.ports) { [int]$state.ports.backend } else { 8000 } },
    @{ Key = "mock";     Name = "本地模拟模型服务"; Port = if ($state.ports) { [int]$state.ports.mock } else { 18888 } },
    @{ Key = "mysql";    Name = "独立演示 MySQL";   Port = if ($state.ports) { [int]$state.ports.mysql } else { 33068 } }
)

$stoppedList = @()
$skippedList = @()
$failedList = @()
$remainingServices = [ordered]@{}

foreach ($item in $order) {
    $rec = $state.services.($item.Key)
    if (-not $rec) { continue }

    $check = Test-DemoProcessIdentity $rec
    if (-not $check.Valid) {
        Write-StopLog "跳过 $($item.Name)：$($check.Reason)" "WARN"
        $skippedList += "$($item.Name)：$($check.Reason)"
        continue
    }

    try {
        if ($item.Key -eq "mysql") {
            Stop-MysqlGracefully -Record $rec -Port $item.Port -EnvPath $EnvFile
            Write-StopLog "已通过 mysqladmin shutdown 正常关闭 $($item.Name) (PID=$($rec.pid)) 并确认实际退出。"
        } else {
            & taskkill /PID $rec.pid /T /F 2>&1 | Out-Null
            if (-not (Wait-ProcessExit -ProcessId ([int]$rec.pid) -TimeoutSec 10)) {
                throw "$($item.Name) (PID=$($rec.pid)) 未能在 10 秒内退出。"
            }
            Write-StopLog "已关闭 $($item.Name) (PID=$($rec.pid)) 并确认退出。"
        }
        $stoppedList += "$($item.Name) (PID=$($rec.pid))"
    } catch {
        Write-StopLog "关闭 $($item.Name) 失败：$($_.Exception.Message)" "WARN"
        $failedList += "$($item.Name)：$($_.Exception.Message)"
        $remainingServices[$item.Key] = $rec
    }
}

if ($remainingServices.Count -eq 0) {
    Remove-Item -LiteralPath $pidsFile -Force -ErrorAction SilentlyContinue
    Write-StopLog "已完成清理记录；独立数据库与上传文件均已完整保留。"
} else {
    $updated = [ordered]@{
        started_at  = $state.started_at
        persist_dir = $state.persist_dir
        ports       = $state.ports
        services    = $remainingServices
    }
    $updated | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $pidsFile -Encoding UTF8
    Write-StopLog "部分进程未能确认退出，已保留对应身份记录供核查。" "WARN"
}

if (-not $Silent) {
    $summary = @("已停止：$($stoppedList.Count) 个演示进程。")
    if ($skippedList.Count -gt 0) { $summary += "已跳过（过期或身份不匹配）：`n- " + ($skippedList -join "`n- ") }
    if ($failedList.Count -gt 0) { $summary += "关闭异常：`n- " + ($failedList -join "`n- ") }
    $summary += "`n独立演示数据库与上传文件已安全保留在：`n$PersistDir"
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show(($summary -join "`n"), "停止智能招聘平台", [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information) | Out-Null
    } catch {}
}
exit 0
