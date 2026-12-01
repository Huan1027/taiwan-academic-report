param(
    [ValidateSet('codex','claude','both')][string]$Platform = 'both',
    [ValidateSet('project','user')][string]$Scope = 'project',
    [string]$Project = (Get-Location).Path,
    [string]$Python = 'python',
    [switch]$DryRun,
    [switch]$Replace
)
$ErrorActionPreference = 'Stop'
$skillArgs = @((Join-Path $PSScriptRoot 'manage_skill.py'), 'install', '--platform', $Platform, '--scope', $Scope, '--project', $Project)
if ($DryRun) { $skillArgs += '--dry-run' }
if ($Replace) { $skillArgs += '--replace' }
& $Python @skillArgs
exit $LASTEXITCODE
