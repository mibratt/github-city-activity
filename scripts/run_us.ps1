# Estimates 2025 active developers for the United States, in batches (14-20 hours in total).
# Each run stops cleanly after $Minutes (between steps); finished work is saved in
# data/pilot/checkpoint_*.jsonl, so running the same command again carries on. When
# everything is done the result row is written and a run does nothing more.
# Keeps Windows from sleeping on its own while it runs.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run_us.ps1 -Minutes 300
param([int]$Minutes = 300)

$power = Add-Type -Name Power -Namespace Pilot -PassThru -MemberDefinition `
    '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
$continuous = [uint32]"0x80000000"
$stayAwake = [uint32]"0x80000001"

$env:PYTHONIOENCODING = "utf-8"
try {
    [void]$power::SetThreadExecutionState($stayAwake)
    python -B -u "$PSScriptRoot\github_city_activity.py" `
        --queries "$PSScriptRoot\..\queries\city_queries_us.csv" --year 2025 --sample 1500 --ai `
        --max-minutes $Minutes --cities "United States"
} finally {
    [void]$power::SetThreadExecutionState($continuous)
}
