if (Test-Path 'D:\Obsidian') {
    Write-Output 'EXISTS'
    $git = Test-Path 'D:\Obsidian\.git'
    Write-Output ('has_git=' + $git)
} else {
    Write-Output 'MISSING'
}
