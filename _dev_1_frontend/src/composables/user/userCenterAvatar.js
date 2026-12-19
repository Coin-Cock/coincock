const avatarSize = 128
export const avatarDataPrefix = 'data:image/png;base64,'

export async function renderUserCenterAvatar(source, clipCircle = false) {
  const image = new Image()
  image.src = source
  await image.decode()

  const canvas = document.createElement('canvas')
  canvas.width = avatarSize
  canvas.height = avatarSize
  const context = canvas.getContext('2d')
  const cropSize = Math.min(image.naturalWidth, image.naturalHeight)
  if (!context || !cropSize) throw new Error('invalid_image')

  if (clipCircle) {
    context.beginPath()
    context.arc(avatarSize / 2, avatarSize / 2, avatarSize / 2, 0, 2 * Math.PI)
    context.clip()
  }
  context.imageSmoothingQuality = 'high'
  context.drawImage(
    image,
    (image.naturalWidth - cropSize) / 2,
    (image.naturalHeight - cropSize) / 2,
    cropSize,
    cropSize,
    0,
    0,
    avatarSize,
    avatarSize,
  )
  return context
}

export async function prepareUserCenterAvatar(file) {
  const source = URL.createObjectURL(file)
  try {
    const context = await renderUserCenterAvatar(source, true)
    const png = await new Promise((resolve) => context.canvas.toBlob(resolve, 'image/png'))
    if (!png) throw new Error('invalid_image')
    return png
  } finally {
    URL.revokeObjectURL(source)
  }
}
