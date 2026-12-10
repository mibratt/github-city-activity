# Estimates 2025 active developers for eight countries (several hours).
# Keeps Windows from sleeping on its own while it runs; closing the lid or choosing
# Sleep still suspends it. Safe to rerun: finished countries are skipped.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run_countries.ps1

$power = Add-Type -Name Power -Namespace Pilot -PassThru -MemberDefinition `
    '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
$continuous = [uint32]"0x80000000"
$stayAwake = [uint32]"0x80000001"

$env:PYTHONIOENCODING = "utf-8"
try {
    [void]$power::SetThreadExecutionState($stayAwake)
    python -B -u "$PSScriptRoot\github_city_activity.py" `
        --queries "$PSScriptRoot\..\queries\city_queries_countries.csv" --year 2025 --sample 1000 `
        --cities Uruguay "Costa Rica" Croatia "New Zealand" Ireland Norway Denmark Finland
    if ($LASTEXITCODE -eq 0) { python -B "$PSScriptRoot\compare_economies.py" }
} finally {
    [void]$power::SetThreadExecutionState($continuous)
}
