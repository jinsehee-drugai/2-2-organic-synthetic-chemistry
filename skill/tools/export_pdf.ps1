# usage: powershell -File export_pdf.ps1 <docx> <pdf>
# Prints TOTAL=<pages> and REFSTART=<page where the last level-1 heading (the reference list) begins>.
# ASCII only on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts without BOM.
param([string]$Docx, [string]$Pdf)
$ErrorActionPreference = "Stop"
$word = $null
$doc = $null
$code = 0
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Open($Docx, $false, $true)
    $doc.Repaginate()
    $total = $doc.ComputeStatistics(2)
    $ref = 0
    foreach ($p in $doc.Paragraphs) {
        if ($p.OutlineLevel -eq 1) { $ref = $p.Range.Information(3) }
    }
    $doc.ExportAsFixedFormat($Pdf, 17)
    Write-Output "TOTAL=$total"
    Write-Output "REFSTART=$ref"
}
catch {
    Write-Output "ERROR=$($_.Exception.Message)"
    $code = 1
}
finally {
    if ($doc) { $doc.Close($false) }
    if ($word) { $word.Quit() }
}
exit $code
