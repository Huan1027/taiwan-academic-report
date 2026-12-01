param(
    [ValidateSet('codex','claude','both')][string]$Platform = 'both',
    [ValidateSet('project','user')][string]$Scope = 'project',
    [string]$Project = (Get-Location).Path,
    [string]$Python = 'python',
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$skillArgs = @((Join-Path $PSScriptRoot 'manage_skill.py'), 'uninstall', '--platform', $Platform, '--scope', $Scope, '--project', $Project)
if ($DryRun) { $skillArgs += '--dry-run' }
& $Python @skillArgs
exit $LASTEXITCODE
