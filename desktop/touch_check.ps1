$home1 = $env:USERPROFILE
$files = @()
$files += Get-ChildItem -Path (Join-Path $home1 '.dsh') -Recurse -Depth 3 -Filter 'feedback.jsonl' -ErrorAction SilentlyContinue
if (-not $files) {
    Write-Host '找不到 feedback.jsonl：Demo.exe 沒有寫觸碰紀錄（或還沒摸過她）。'
    Write-Host '請先打開她、摸她幾下，再雙擊這個檔一次。'
} else {
    foreach ($f in $files) {
        Write-Host ('=== ' + $f.FullName + '（' + $f.Length + ' bytes）')
        Get-Content -Path $f.FullName -Tail 15 -Encoding UTF8
    }
}
Write-Host ''
Write-Host '把上面這些字全部複製貼給 Claude。'
