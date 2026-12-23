function Read-EnvMap {
    param([string]$EnvPath)
    $map = @{}
    if (-not (Test-Path -LiteralPath $EnvPath)) { return $map }
    foreach ($line in Get-Content -LiteralPath $EnvPath -Encoding UTF8) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
        $idx = $trimmed.IndexOf("=")
        if ($idx -gt 0) {
            $k = $trimmed.Substring(0, $idx).Trim()
            $v = $trimmed.Substring($idx + 1).Trim()
            if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
                $v = $v.Substring(1, $v.Length - 2)
            }
            $map[$k] = $v
        }
    }
    return $map
}

function Resolve-UtcDateTimeOffset {
    param($Value)
    if ($null -eq $Value) {
        throw "时间值为空"
    }
    if ($Value -is [DateTimeOffset]) {
        return $Value.ToUniversalTime()
    }
    if ($Value -is [DateTime]) {
        $dt = [DateTime]$Value
        if ($dt.Kind -eq [DateTimeKind]::Unspecified) {
            $dt = [DateTime]::SpecifyKind($dt, [DateTimeKind]::Utc)
        }
        return ([DateTimeOffset]$dt).ToUniversalTime()
    }
    return [DateTimeOffset]::Parse(
        [string]$Value,
        [System.Globalization.CultureInfo]::InvariantCulture,
        [System.Globalization.DateTimeStyles]::RoundtripKind
    ).ToUniversalTime()
}

function Get-ProcessIdentityInfo {
    param(
        [int]$ProcessId,
        [string[]]$MatchTokens = @()
    )
    $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
    if (-not $cim -or -not $cim.CreationDate) {
        return $null
    }
    $utcStart = Resolve-UtcDateTimeOffset $cim.CreationDate
    return [ordered]@{
        pid             = [int]$ProcessId
        start_time_utc  = $utcStart.ToString("o")
        executable_path = [string]$cim.ExecutablePath
        match_tokens    = @($MatchTokens)
    }
}

function Resolve-ServiceListenIdentity {
    param(
        [int]$StarterPid,
        [int]$Port,
        [string[]]$MatchTokens = @()
    )
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $conn) {
        throw "端口 $Port 未处于监听状态，无法确认服务身份。"
    }
    $listenPid = [int]$conn.OwningProcess
    $listenCim = Get-CimInstance Win32_Process -Filter "ProcessId = $listenPid" -ErrorAction SilentlyContinue
    if (-not $listenCim) {
        throw "无法读取监听端口 $Port 的进程信息（PID=$listenPid）。"
    }

    if ($listenPid -ne $StarterPid) {
        # 沿父子关系追溯（最多 3 跳，覆盖 venv stub 或守护父进程场景）
        $matchedParent = $false
        $cur = $listenCim
        for ($depth = 0; $depth -lt 3; $depth++) {
            $parentId = [int]$cur.ParentProcessId
            if ($parentId -eq $StarterPid) {
                $matchedParent = $true
                break
            }
            if ($parentId -le 0) { break }
            $cur = Get-CimInstance Win32_Process -Filter "ProcessId = $parentId" -ErrorAction SilentlyContinue
            if (-not $cur) { break }
        }
        if (-not $matchedParent) {
            throw "归属核验失败：端口 $Port 的监听进程 PID=$listenPid（父PID=$($listenCim.ParentProcessId)）并非本次启动进程 PID=$StarterPid 派生。"
        }
    }

    $cmdLine = [string]$listenCim.CommandLine
    foreach ($token in @($MatchTokens)) {
        if ($token -and ($cmdLine.ToLowerInvariant().IndexOf(([string]$token).ToLowerInvariant()) -lt 0)) {
            throw "特征核验失败：端口 $Port 监听进程 PID=$listenPid 的命令行未包含演示特征「$token」。"
        }
    }

    $info = Get-ProcessIdentityInfo -ProcessId $listenPid -MatchTokens $MatchTokens
    if (-not $info) {
        throw "无法采集监听进程 PID=$listenPid 的身份信息。"
    }
    return $info
}

function Test-DemoProcessIdentity {
    param($Record)

    if (-not $Record -or -not $Record.pid -or -not $Record.start_time_utc -or -not $Record.executable_path) {
        return @{
            Valid   = $false
            Missing = $false
            Reason  = "记录缺少可核验的进程身份字段（PID/启动时间/程序路径）"
        }
    }

    $targetPid = [int]$Record.pid
    $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $targetPid" -ErrorAction SilentlyContinue
    if (-not $cim) {
        return @{
            Valid   = $false
            Missing = $true
            Reason  = "过期编号：PID=$targetPid 对应进程已不存在"
        }
    }

    if (-not $cim.CreationDate) {
        return @{
            Valid   = $false
            Missing = $false
            Reason  = "身份不匹配：无法读取 PID=$targetPid 的启动时间"
        }
    }

    try {
        $expectedTime = Resolve-UtcDateTimeOffset $Record.start_time_utc
        $actualTime = Resolve-UtcDateTimeOffset $cim.CreationDate
        if ([Math]::Abs(($actualTime - $expectedTime).TotalSeconds) -gt 2) {
            return @{
                Valid   = $false
                Missing = $false
                Reason  = "身份不匹配：PID=$targetPid 启动时间不一致（预期 $($expectedTime.ToString('yyyy-MM-dd HH:mm:ss'))，实际 $($actualTime.ToString('yyyy-MM-dd HH:mm:ss'))），可能已被其他进程复用"
            }
        }
    } catch {
        return @{
            Valid   = $false
            Missing = $false
            Reason  = "身份不匹配：PID=$targetPid 启动时间格式校验失败"
        }
    }

    $actualExe = [string]$cim.ExecutablePath
    $expectedExe = [string]$Record.executable_path
    if (-not $actualExe -or ($actualExe.ToLowerInvariant() -ne $expectedExe.ToLowerInvariant())) {
        return @{
            Valid   = $false
            Missing = $false
            Reason  = "身份不匹配：PID=$targetPid 程序路径不一致（预期 $expectedExe，实际 $actualExe）"
        }
    }

    $cmdLine = [string]$cim.CommandLine
    foreach ($token in @($Record.match_tokens)) {
        if ($token -and ($cmdLine.ToLowerInvariant().IndexOf(([string]$token).ToLowerInvariant()) -lt 0)) {
            return @{
                Valid   = $false
                Missing = $false
                Reason  = "身份不匹配：PID=$targetPid 命令行未包含演示特征「$token」"
            }
        }
    }

    return @{
        Valid   = $true
        Missing = $false
        Reason  = "身份核验通过"
        Process = $cim
    }
}
