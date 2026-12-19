export const TWITTER_ACCOUNT_LOGO_PATH =
  'M12.6 0.75h2.454l-5.36 6.142L16 15.25h-4.937l-3.867 -5.07 -4.425 5.07H0.316l5.733 -6.57L0 0.75h5.063l3.495 4.633L12.601 0.75Zm-0.86 13.028h1.36L4.323 2.145H2.865z'

export const TWITTER_ACCOUNT_LOGO_SVG = `
<svg viewBox="-2.5 -2.5 21 21" aria-hidden="true" fill="currentColor" xmlns="http://www.w3.org/2000/svg">
  <path d="${TWITTER_ACCOUNT_LOGO_PATH}" stroke-width="1"></path>
</svg>
`

export const TWITTER_ACCOUNT_LOGO_MASK_SVG = `<svg viewBox="-2.5 -2.5 21 21" xmlns="http://www.w3.org/2000/svg"><path fill="#000" d="${TWITTER_ACCOUNT_LOGO_PATH}"/></svg>`

export const TWITTER_ACCOUNT_LOGO_MASK_URL = `url("data:image/svg+xml;utf8,${encodeURIComponent(TWITTER_ACCOUNT_LOGO_MASK_SVG)}")`

export const buildTwitterAccountLogoIconHtml = ({
  className = 'twitter-account-inline-logo',
  size = 16,
  color = 'currentColor',
} = {}) => {
  const iconSize = Number.isFinite(Number(size)) ? Math.max(1, Number(size)) : 16
  return `<span class="${className}" style="display:inline-flex;flex:0 0 ${iconSize}px;width:${iconSize}px;height:${iconSize}px;color:${color};align-items:center;justify-content:center;">${TWITTER_ACCOUNT_LOGO_SVG}</span>`
}
