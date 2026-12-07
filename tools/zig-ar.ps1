param([Parameter(ValueFromRemainingArguments=$true)]$Rest)
$archive = $Rest[1]
$objects = @($Rest | Select-Object -Skip 2)
& "E:\Anime AI Studio 1\venv\Scripts\python.exe" -m ziglang ar rcs $archive @objects
exit $LASTEXITCODE
