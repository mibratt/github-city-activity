# Estimates 2025 active developers for mainland China, in batches (several hours in total).
# Each run stops cleanly after $Minutes (between steps); finished work is saved in
# data/pilot/checkpoint_*.jsonl, so running the same command again carries on. When
# everything is done the result row is written and a run does nothing more.
# Keeps Windows from sleeping on its own while it runs.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run_china.ps1 -Minutes 300
param([int]$Minutes = 300)

$power = Add-Type -Name Power -Namespace Pilot -PassThru -MemberDefinition `
    '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
$continuous = [uint32]"0x80000000"
$stayAwake = [uint32]"0x80000001"

$env:PYTHONIOENCODING = "utf-8"
try {
    [void]$power::SetThreadExecutionState($stayAwake)
    python -B -u "$PSScriptRoot\github_city_activity.py" `
        --queries "$PSScriptRoot\..\queries\city_queries_china.csv" --year 2025 --sample 1500 `
        --min-sample 20 --ai --max-minutes $Minutes --cities China
} finally {
    [void]$power::SetThreadExecutionState($continuous)
}
