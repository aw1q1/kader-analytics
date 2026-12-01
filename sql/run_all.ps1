# Build the KADER database from data/processed in one go.
# Usage (PowerShell, from the repo folder):
#   .\sql\run_all.ps1
#   .\sql\run_all.ps1 -Server "localhost\SQLEXPRESS" -DataPath "D:\kader\data\processed"
param(
    [string]$Server = ".\SQLEXPRESS",
    [string]$DataPath = (Join-Path (Split-Path $PSScriptRoot -Parent) "data\processed")
)
$ErrorActionPreference = "Stop"
# sqlcmd reads scripting variables from the environment, which avoids
# quoting problems with drive letters and backslashes on the command line.
$env:DataPath = $DataPath.TrimEnd("\")
foreach ($f in "01_schema.sql", "02_load.sql", "03_views.sql", "04_dq_tests.sql") {
    Write-Host "== $f"
    & sqlcmd -S $Server -E -C -b -f 65001 -i (Join-Path $PSScriptRoot $f)
    if ($LASTEXITCODE -ne 0) { throw "$f failed (exit $LASTEXITCODE)" }
}
Write-Host "Done. Connect Power BI to $Server, database KADER."
