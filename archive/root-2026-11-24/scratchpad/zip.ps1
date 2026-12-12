$src = 'D:\Obsidian'
$dst = 'D:\Obsidian_backup.zip'
if (Test-Path $dst) { Remove-Item $dst -Force }
Write-Output 'Starting compress...'
Compress-Archive -Path $src -DestinationPath $dst -CompressionLevel Optimal -Force
$size = (Get-Item $dst).Length
Write-Output ('ZIP_CREATED size_bytes=' + $size)
Write-Output ('ZIP_CREATED size_mb=' + [math]::Round($size/1MB,2))
