$file = ".\frontend\src\pages\SupplierOrdersPage.jsx"
$backup = "$file.before_processing_qr_download.bak"

Copy-Item $file $backup -Force
$content = Get-Content $file -Raw

# 1. Import the new API function
$content = $content.Replace(
    "  getSupplierOrderDeliveryQr,`r`n  shipSupplierOrderWithQr,",
    "  getSupplierOrderDeliveryQr,`r`n  generateSupplierOrderDeliveryQr,`r`n  shipSupplierOrderWithQr,"
)

# 2. Add state for automatic PDF download
$content = $content.Replace(
    "  const [qrWarnings, setQrWarnings] = useState({})",
    "  const [qrWarnings, setQrWarnings] = useState({})`r`n  const [pendingQrDownload, setPendingQrDownload] = useState(null)"
)

# 3. Restore QR labels for Processing and Shipped orders
$content = $content.Replace(
    "const shippedOrders = loadedOrders.filter(`r`n          (order) => order.status === 'shipped'`r`n        )",
    "const qrOrders = loadedOrders.filter(`r`n          (order) => ['processing', 'shipped'].includes(order.status)`r`n        )"
)
$content = $content.Replace(
    "shippedOrders.map(async (order) => {",
    "qrOrders.map(async (order) => {"
)

# 4. Add an effect that downloads the PDF after labels render
$effect = @"

  useEffect(() => {
    if (!pendingQrDownload) return

    const order = orders.find(
      (item) => item.order_number === pendingQrDownload
    )

    if (!order || !qrLabels[pendingQrDownload]?.length) return

    setPendingQrDownload(null)
    downloadQrLabels(order)
  }, [pendingQrDownload, qrLabels, orders])
"@

$marker = "  async function updateOrder(order, payload) {"
if (-not $content.Contains($marker)) {
    throw "Could not find updateOrder insertion point."
}
$content = $content.Replace($marker, $effect + "`r`n" + $marker)

# 5. Use the new generation endpoint for Processing orders
$content = $content.Replace(
    "const result = await shipSupplierOrderWithQr(order.order_number)",
    "const result = order.status === 'processing'`r`n        ? await generateSupplierOrderDeliveryQr(order.order_number)`r`n        : await shipSupplierOrderWithQr(order.order_number)"
)

# 6. Remove the unnecessary refresh after QR generation and request PDF download
$start = $content.IndexOf("  async function generateQrLabels(order) {")
$end = $content.IndexOf("  function fulfillmentAction(order) {", $start)

if ($start -lt 0 -or $end -lt 0) {
    throw "Could not locate generateQrLabels function."
}

$section = $content.Substring($start, $end - $start)
$section = $section.Replace(
    "      setLoading(true)`r`n      setRefreshKey((current) => current + 1)`r`n",
    ""
)

$catchMarker = "    } catch (requestError) {"
if (-not $section.Contains($catchMarker)) {
    throw "Could not locate QR generation error handler."
}

$section = $section.Replace(
    $catchMarker,
    "      if (order.status === 'processing') {`r`n        setPendingQrDownload(order.order_number)`r`n      }`r`n" + $catchMarker
)

$content = $content.Substring(0, $start) + $section + $content.Substring($end)

# 7. Change the Processing button label
$content = $content.Replace(
    "'Generate QR & Ship'",
    "'Generate & Download QR'"
)

Set-Content -Path $file -Value $content -Encoding UTF8
Write-Host "Admin Processing QR changes applied. Backup: $backup"
