$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path 'dist/TukushiNote.exe').Path
$originalAppData = $env:APPDATA
$originalTrace = $env:TUKUSHI_CI_CLOSE_TRACE
$testAppData = Join-Path $env:RUNNER_TEMP ('tukushi-smoke-' + [guid]::NewGuid().ToString('N'))
$trace = Join-Path $testAppData 'close-trace.txt'
$notesFile = Join-Path $testAppData 'TukushiNote/notes.json'
$launcher = $null
$windowProcess = $null

function Find-NotebookWindow {
    # A one-file PyInstaller EXE launches a child that owns the Tk window.
    Get-Process -Name TukushiNote -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -eq $exe -and $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -eq 'つくしノート'
    } | Select-Object -First 1
}

try {
    $null = New-Item -ItemType Directory -Path $testAppData
    $env:APPDATA = $testAppData
    $env:TUKUSHI_CI_CLOSE_TRACE = $trace
    $launcher = Start-Process -FilePath $exe -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(60)
    do {
        if ($launcher.HasExited) {
            throw "Packaged app exited before opening a window: $($launcher.ExitCode)"
        }
        $windowProcess = Find-NotebookWindow
        if ($windowProcess) { break }
        Start-Sleep -Milliseconds 300
    } while ([DateTime]::UtcNow -lt $deadline)

    if (-not $windowProcess) { throw 'Notebook window did not open within 60 seconds.' }
    Write-Host "launcher=$($launcher.Id) windowOwner=$($windowProcess.Id) hwnd=$($windowProcess.MainWindowHandle)"
    $requested = $windowProcess.CloseMainWindow()
    Write-Host "CloseMainWindow returned $requested"
    if (-not $requested) { throw 'Could not request a normal window close.' }
    if (-not $launcher.WaitForExit(20000)) { throw 'Packaged app did not close within 20 seconds.' }
    if ($launcher.ExitCode -ne 0) { throw "Packaged app exited with $($launcher.ExitCode)." }

    if (-not (Test-Path -LiteralPath $notesFile -PathType Leaf)) { throw 'No notes file was saved on close.' }
    $saved = Get-Content -LiteralPath $notesFile -Raw | ConvertFrom-Json
    if (-not $saved.notes) { throw 'No sample note was saved on close.' }
    Write-Output 'Packaged app opened and closed, and saved sample notes to isolated AppData.'
} catch {
    Write-Host "Before cleanup: notesFileExists=$(Test-Path -LiteralPath $notesFile -PathType Leaf)"
    if ($launcher) { Write-Host "launcher=$($launcher.Id) exited=$($launcher.HasExited)" }
    if ($windowProcess) { Write-Host "windowOwner=$($windowProcess.Id) exited=$($windowProcess.HasExited)" }
    try {
        Get-CimInstance Win32_Process -Filter "Name = 'TukushiNote.exe'" |
            Select-Object ProcessId, ParentProcessId | Format-Table -AutoSize | Out-Host
        if (Test-Path -LiteralPath $trace) { Get-Content -LiteralPath $trace | Out-Host }
        $stackFile = Join-Path $testAppData 'close-stack.txt'
        if (Test-Path -LiteralPath $stackFile) {
            Write-Host "close-stack.txt bytes=$((Get-Item -LiteralPath $stackFile).Length)"
            Get-Content -LiteralPath $stackFile | Out-Host
        } else {
            Write-Host 'close-stack.txt missing'
        }
        Get-Process -Name TukushiNote -ErrorAction SilentlyContinue |
            Select-Object Id, MainWindowHandle, MainWindowTitle, Responding | Format-List | Out-Host
        $logFile = Join-Path $testAppData 'TukushiNote/app.log'
        if (Test-Path -LiteralPath $logFile) { Get-Content -LiteralPath $logFile -Tail 40 | Out-Host }
    } catch {
        Write-Warning "Could not collect all diagnostics: $_"
    }
    throw
} finally {
    if ($launcher -and -not $launcher.HasExited) {
        $launcher.Kill($true)
        $null = $launcher.WaitForExit(5000)
    }
    $env:APPDATA = $originalAppData
    $env:TUKUSHI_CI_CLOSE_TRACE = $originalTrace
}
