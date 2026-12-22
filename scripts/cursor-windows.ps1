# Cursor must choose the Windows shell, regardless of the calling Git Bash environment.
$cursor = $args[0]
$cursorArgs = @($args | Select-Object -Skip 1)
Remove-Item Env:SHELL -ErrorAction SilentlyContinue
Remove-Item Env:MSYSTEM -ErrorAction SilentlyContinue
& $cursor @cursorArgs
$cursorSucceeded = $?
if ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE }
if (-not $cursorSucceeded) { exit 1 }
