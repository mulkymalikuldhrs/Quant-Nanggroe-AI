$size = 0
$count = 0
Get-ChildItem -Recurse 'D:\Obsidian' -File -ErrorAction SilentlyContinue | ForEach-Object { $size += $_.Length; $count++ }
Write-Output ('file_count=' + $count)
Write-Output ('size_bytes=' + $size)
Write-Output ('size_mb=' + [math]::Round($size/1MB,2))
