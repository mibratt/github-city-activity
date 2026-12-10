# Two checks on the same sample, eight countries, 2025 (about 4 hours):
#  1. private contributions that people show on their profile: do country positions change?
#  2. repository descriptions matched as AI, written to a file for a manual check of false matches
#     (public text only, no names; delete ai_description_review_* once it has been read).
# Keeps Windows from sleeping on its own while it runs; closing the lid or choosing Sleep still
# suspends it. Safe to rerun: finished countries are skipped.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run_ai_private_check.ps1

$power = Add-Type -Name Power -Namespace Pilot -PassThru -MemberDefinition `
    '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
$continuous = [uint32]"0x80000000"
$stayAwake = [uint32]"0x80000001"

$env:PYTHONIOENCODING = "utf-8"
try {
    [void]$power::SetThreadExecutionState($stayAwake)
    python -B -u "$PSScriptRoot\github_city_activity.py" --ai --private --review `
        --queries "$PSScriptRoot\..\queries\city_queries_countries.csv" --year 2025 --sample 1500 `
        --cities Uruguay "Costa Rica" Croatia "New Zealand" Ireland Norway Denmark Finland
} finally {
    [void]$power::SetThreadExecutionState($continuous)
}
