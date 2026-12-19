export function getAppScrollViewport() {
  return document.querySelector('html:is(.is-desktop-client, .is-website-demo) [data-app-scroll-viewport]') ?? window
}
