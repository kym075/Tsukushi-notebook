$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path 'dist/TukushiNote.exe').Path
$originalAppData = $env:APPDATA
$originalReadyFile = $env:TUKUSHI_SMOKE_READY_FILE
$testAppData = Join-Path $env:RUNNER_TEMP ('tukushi-smoke-' + [guid]::NewGuid().ToString('N'))
$readyFile = Join-Path $testAppData 'ready'
$launcher = $null
$windowProcess = $null

function Find-NotebookWindow {
    # A one-file PyInstaller EXE launches a child that owns the Tk window.
    Get-Process -Name TukushiNote -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -eq $exe -and $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -eq 'つくしノート'
    } | Select-Object -First 1
}

try {
    $env:APPDATA = $testAppData
    $env:TUKUSHI_SMOKE_READY_FILE = $readyFile
    $launcher = Start-Process -FilePath $exe -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(60)
    do {
        if ($launcher.HasExited) {
            throw "Packaged app exited before it was ready: $($launcher.ExitCode)"
        }
        if (Test-Path -LiteralPath $readyFile -PathType Leaf) {
            $windowProcess = Find-NotebookWindow
            if ($windowProcess) { break }
        }
        Start-Sleep -Milliseconds 300
    } while ([DateTime]::UtcNow -lt $deadline)

    if (-not $windowProcess) { throw 'Notebook did not signal readiness with a visible window within 60 seconds.' }
    if (-not $windowProcess.CloseMainWindow()) { throw 'Could not request a normal window close.' }
    if (-not $launcher.WaitForExit(20000)) { throw 'Packaged app did not close within 20 seconds.' }
    if ($launcher.ExitCode -ne 0) { throw "Packaged app exited with $($launcher.ExitCode)." }

    $notesFile = Join-Path $testAppData 'TukushiNote/notes.json'
    if (-not (Test-Path -LiteralPath $notesFile -PathType Leaf)) { throw 'No notes file was saved on close.' }
    $saved = Get-Content -LiteralPath $notesFile -Raw | ConvertFrom-Json
    if (-not $saved.notes) { throw 'No sample note was saved on close.' }
    Write-Output 'Packaged app opened and closed, and saved sample notes to isolated AppData.'
} finally {
    if ($launcher -and -not $launcher.HasExited) {
        $launcher.Kill($true)
        $null = $launcher.WaitForExit(5000)
    }
    $env:APPDATA = $originalAppData
    $env:TUKUSHI_SMOKE_READY_FILE = $originalReadyFile
}
