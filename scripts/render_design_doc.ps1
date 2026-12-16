param(
    [string]$InputPath = 'docs/design/TestTap-Thiet-ke-he-thong.docx',
    [string]$OutputDirectory = 'artifacts/docx-render'
)
$ErrorActionPreference = 'Stop'
$sourceFile = (Resolve-Path -LiteralPath $InputPath).Path
$outputPath = [System.IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Path $outputPath -Force | Out-Null
$pdfPath = Join-Path $outputPath 'TestTap-Thiet-ke-he-thong.pdf'
$word = $null
$document = $null
$ownsWord = $false
try {
    $word = New-Object -ComObject Word.Application
    # Do not close or reconfigure a Word instance with documents belonging to the user.
    if ($word.Documents.Count -ne 0) { throw 'Word has existing documents; leave them untouched and retry separately.' }
    $ownsWord = $true
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $document = $word.Documents.Open($sourceFile, $false, $true)
    $document.Repaginate()
    $document.ExportAsFixedFormat($pdfPath, 17)
    Write-Output "Rendered by Microsoft Word: $pdfPath"
    Write-Output "Pages: $($document.ComputeStatistics(2))"
}
finally {
    if ($null -ne $document) {
        $document.Close(0)
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($document)
    }
    if ($null -ne $word) {
        if ($ownsWord) { $word.Quit(0) }
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($word)
    }
}
