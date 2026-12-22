export function getAppScrollViewport() {
  return document.querySelector('html:is(.is-desktop-client, .is-website-demo, .is-app-mobile) [data-app-scroll-viewport]') ?? window
}
