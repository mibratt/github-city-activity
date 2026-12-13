# Estimates 2024 active developers for 20 European cities (several hours), for the comparison with
# Eurostat urban audit jobs in information and communication (urb_llma, EC2033V).
# Keeps Windows from sleeping on its own while it runs; closing the lid or choosing Sleep still
# suspends it. Safe to rerun: finished cities are skipped.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run_eurostat_cities.ps1

$power = Add-Type -Name Power -Namespace Pilot -PassThru -MemberDefinition `
    '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
$continuous = [uint32]"0x80000000"
$stayAwake = [uint32]"0x80000001"

$env:PYTHONIOENCODING = "utf-8"
try {
    [void]$power::SetThreadExecutionState($stayAwake)
    python -B -u "$PSScriptRoot\github_city_activity.py" `
        --queries "$PSScriptRoot\..\queries\city_queries_eurostat.csv" --year 2024 --sample 1500
} finally {
    [void]$power::SetThreadExecutionState($continuous)
}
