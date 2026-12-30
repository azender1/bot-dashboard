param(
    [ValidateSet("iex","sip")][string]$Feed = "iex",
    [ValidateSet("run","report","check","reconcile","smoke")][string]$Mode = "run",
    [string]$Project = "C:\trading\bearpath_lab_v0_1",
    [double]$Capital = 1500
)
$ErrorActionPreference = "Stop"
$py = Join-Path $Project ".venv\Scripts\python.exe"
$engine = Join-Path $PSScriptRoot "noise_forward.py"
$state = Join-Path $PSScriptRoot ("state_" + $Feed)
$null = New-Item -ItemType Directory -Force -Path $state
$db = Join-Path $state "forward.sqlite"
$out = Join-Path $state "reports"
$stamp = Get-Date -Format "yyyy-MM-dd_HHmmss_fff"
$audit = Join-Path $state ("launcher_" + $stamp + ".log")

function Write-Audit([string]$Message) {
    Add-Content -LiteralPath $audit -Value ("{0} {1}" -f (Get-Date -Format o), $Message)
}

function Invoke-NoisePython {
    param([string[]]$ChildArgs, [string]$Label, [switch]$ShowOutput)
    $stdout = Join-Path $state ($Label + "_" + $stamp + ".stdout.log")
    $stderr = Join-Path $state ($Label + "_" + $stamp + ".stderr.log")
    $commandLine = ($ChildArgs | ForEach-Object { '"' + $_ + '"' }) -join ' '
    Write-Audit ("START " + $Label + " stdout=" + $stdout + " stderr=" + $stderr)
    $p = Start-Process -FilePath $py -ArgumentList $commandLine -WorkingDirectory $Project -RedirectStandardOutput $stdout -RedirectStandardError $stderr -WindowStyle Hidden -PassThru -Wait
    $code = $p.ExitCode
    Write-Audit ("END " + $Label + " exit=" + $code)
    if ($ShowOutput) {
        if (Test-Path $stdout) { Get-Content -LiteralPath $stdout | Out-Host }
        if ((Test-Path $stderr) -and (Get-Item $stderr).Length -gt 0) { Get-Content -LiteralPath $stderr | Out-Host }
    }
    if ($null -eq $code) { throw "Missing Python process exit code: $Label" }
    return [int]$code
}

try {
    if (!(Test-Path $py) -or !(Test-Path $engine)) { throw "Missing project Python or engine" }
    $argsCommon = @("--project",$Project,"--feed",$Feed,"--db",$db,"--out",$out,"--capital",$Capital.ToString([Globalization.CultureInfo]::InvariantCulture))
    Write-Audit ("LAUNCH mode=" + $Mode)
    if ($Mode -eq "smoke") {
        $probe = "import sys,time; print('SMOKE_START',flush=True); time.sleep(12); print('SMOKE_END',flush=True); print('SMOKE_STDERR_CAPTURED',file=sys.stderr,flush=True)"
        $rc = Invoke-NoisePython -ChildArgs @("-u","-c",$probe) -Label "smoke" -ShowOutput
        if ($rc -ne 0) { throw "Smoke test failed, exit $rc" }
    } elseif ($Mode -eq "run") {
        $rc = Invoke-NoisePython -ChildArgs (@("-u",$engine,"run") + $argsCommon) -Label "run"
        $reportRc = Invoke-NoisePython -ChildArgs (@("-u",$engine,"report") + $argsCommon) -Label "report" -ShowOutput
        if ($rc -ne 0) { throw "Watcher exited with error $rc. Inspect run stdout/stderr and launcher logs." }
        if ($reportRc -ne 0) { throw "Report failed, exit $reportRc" }
        Start-Sleep -Seconds 65
        $reconcileRc = Invoke-NoisePython -ChildArgs (@("-u",$engine,"reconcile") + $argsCommon) -Label "reconcile" -ShowOutput
        if ($reconcileRc -ne 0) { throw "Reconcile failed, exit $reconcileRc" }
    } else {
        $rc = Invoke-NoisePython -ChildArgs (@("-u",$engine,$Mode) + $argsCommon) -Label $Mode -ShowOutput
        if ($rc -ne 0) { throw "Operation failed, exit $rc" }
    }
    Write-Audit "SUCCESS"
    exit 0
} catch {
    Write-Audit ("ERROR " + $_.Exception.Message)
    Write-Host ("ERROR: " + $_.Exception.Message)
    Write-Host ("Launcher audit: " + $audit)
    exit 1
}
