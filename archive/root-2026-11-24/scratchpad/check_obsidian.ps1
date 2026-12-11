if (Test-Path 'D:\Obsidian') {
    $items = Get-ChildItem -Recurse 'D:\Obsidian' -ErrorAction SilentlyContinue
    $size = ($items | Measure-Object -Property Length -Sum).Sum
    Write-Output ('EXISTS size_bytes=' + $size)
    $git = Test-Path 'D:\Obsidian\.git'
    Write-Output ('has_git=' + $git)
    $count = ($items | Where-Object { -not $_.PSIsContainer }).Count
    Write-Output ('file_count=' + $count)
} else {
    Write-Output 'MISSING'
}
