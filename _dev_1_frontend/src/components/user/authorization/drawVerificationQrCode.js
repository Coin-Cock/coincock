import qrcodegen from '@/vendor/nayuki-qrcodegen.ts'

const QR_SIZE = 208
const QUIET_ZONE = 4

export function drawVerificationQrCode(canvas, uri) {
  const { QrCode } = qrcodegen
  const qr = QrCode.encodeText(uri, QrCode.Ecc.MEDIUM)
  const moduleCount = qr.size + 2 * QUIET_ZONE
  const pixelSize = Math.max(1, Math.floor(QR_SIZE * window.devicePixelRatio / moduleCount))
  const bitmapSize = moduleCount * pixelSize
  canvas.width = canvas.height = bitmapSize

  const context = canvas.getContext('2d')
  context.fillStyle = '#fff'
  context.fillRect(0, 0, bitmapSize, bitmapSize)
  context.fillStyle = '#000'
  for (let y = 0; y < qr.size; y++) {
    for (let x = 0; x < qr.size; x++) {
      if (qr.getModule(x, y)) {
        context.fillRect((x + QUIET_ZONE) * pixelSize, (y + QUIET_ZONE) * pixelSize, pixelSize, pixelSize)
      }
    }
  }
}
