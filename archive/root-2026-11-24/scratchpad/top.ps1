$top = Get-ChildItem 'D:\Obsidian' -ErrorAction SilentlyContinue
Write-Output ('top_level_items=' + $top.Count)
$top | ForEach-Object { Write-Output ($_.Name + ' [' + $_.GetType().Name + ']') }
