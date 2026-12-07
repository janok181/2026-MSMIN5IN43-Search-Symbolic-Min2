# Exporte slides/soutenance.pptx en PDF via PowerPoint (Windows, PowerPoint installé).
# Usage : powershell -ExecutionPolicy Bypass -File scripts/export_pdf.ps1
$root = Split-Path -Parent $PSScriptRoot
$pptx = Join-Path $root "slides\soutenance.pptx"
$pdf  = Join-Path $root "slides\soutenance.pdf"
$app = New-Object -ComObject PowerPoint.Application
$deck = $app.Presentations.Open($pptx, $true, $false, $false)
$deck.SaveAs($pdf, 32)   # 32 = ppSaveAsPDF
$deck.Close()
$app.Quit()
Write-Output "PDF écrit : $pdf"
