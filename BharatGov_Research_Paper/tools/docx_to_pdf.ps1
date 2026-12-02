# Convert paper.docx to paper_preview_from_docx.pdf with Microsoft Word (Windows only).
# This preview is NOT the IEEEtran-compiled PDF; compile main.tex for the submission PDF.
param(
  [string]$Docx = (Join-Path $PSScriptRoot "..\paper.docx"),
  [string]$Pdf  = (Join-Path $PSScriptRoot "..\paper_preview_from_docx.pdf")
)
$Docx = (Resolve-Path $Docx).Path
$Pdf  = [System.IO.Path]::GetFullPath($Pdf)
$word = New-Object -ComObject Word.Application
$word.Visible = $false
try {
  $doc = $word.Documents.Open($Docx, $false, $true)
  $doc.SaveAs([ref]$Pdf, [ref]17)   # 17 = wdFormatPDF
  $doc.Close([ref]0)
  Write-Output "wrote $Pdf"
} finally {
  $word.Quit()
}
