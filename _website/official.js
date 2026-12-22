const textElements = document.querySelectorAll("[data-text]");
const labelledElements = document.querySelectorAll("[data-label]");
const titledElements = document.querySelectorAll("[data-title]");
const languageButton = document.querySelector("[data-language]");
const demoLink = document.querySelector("[data-demo-link]");
const guideLinks = document.querySelectorAll("[data-guide-link]");
const readmeLinks = document.querySelectorAll("[data-github-readme]");
const platformSelector = document.querySelector("[data-platform-selector]");
const platformHint = document.querySelector("[data-platform-hint]");
const downloadButton = document.querySelector("[data-download]");
const downloadLabel = document.querySelector("[data-download-label]");
const command = document.querySelector("[data-command]");
const copyStatus = document.querySelector("[data-copy-status]");
const heroIntro = document.querySelector('[data-text="intro"]');
const heroActions = document.querySelector(".hero-actions");
const heroReel = document.querySelector("[data-hero-reel]");
const heroVideos = Array.from(heroReel.querySelectorAll("video"));
const heroDots = Array.from(heroReel.querySelectorAll("[data-hero-slide]"));
const heroPlayback = heroReel.querySelector("[data-hero-playback]");
let heroIndex = 0;
const repository = "https://github.com/Coin-Cock/coincock";
const release = `${repository}/releases/latest/download`;
const platformFiles = {
  mac: "coincock-frontend-macos-arm64.dmg",
  windows: "coincock-frontend-windows-x64.exe",
  linux: "coincock-frontend-linux-x64.AppImage",
  android: "coincock-frontend-android.apk",
};
const browserLanguage = navigator.languages?.[0] || navigator.language || "";
const requestedLanguage = new URLSearchParams(location.search).get("lang");
let language = /^zh(?:-|$)/i.test(requestedLanguage || browserLanguage) ? "zh-MY" : "en";

function alignHeroActions() {
  const range = document.createRange();
  range.selectNodeContents(heroIntro);
  const left = heroIntro.getBoundingClientRect().left;
  const right = Math.max(left, ...Array.from(range.getClientRects(), (line) => line.right));
  if (right > left) heroActions.style.setProperty("--hero-intro-width", `${right - left}px`);
}

function renderHeroPlayback() {
  const video = heroVideos[heroIndex];
  const playing = !video.paused && !video.ended;
  const label = messages[language][playing ? "heroPause" : "heroPlay"];
  heroReel.toggleAttribute("data-playing", playing);
  heroPlayback.setAttribute("aria-label", label);
}

function playHeroVideo() {
  heroVideos[heroIndex].play().catch(renderHeroPlayback);
}

function selectHeroVideo(index) {
  if (index !== heroIndex) {
    const previous = heroVideos[heroIndex];
    heroIndex = index;
    previous.pause();
    heroVideos[heroIndex].currentTime = 0;
    heroVideos.forEach((video, position) => {
      if (position === heroIndex) video.removeAttribute("aria-hidden");
      else video.setAttribute("aria-hidden", "true");
    });
    heroDots.forEach((dot, position) => {
      if (position === heroIndex) dot.setAttribute("aria-current", "true");
      else dot.removeAttribute("aria-current");
    });
  }
  playHeroVideo();
}

function stepHeroVideo(offset) {
  selectHeroVideo((heroIndex + offset + heroVideos.length) % heroVideos.length);
}

for (const video of heroVideos) {
  video.muted = true;
  video.addEventListener("play", renderHeroPlayback);
  video.addEventListener("pause", renderHeroPlayback);
  video.addEventListener("ended", () => {
    if (video === heroVideos[heroIndex]) stepHeroVideo(1);
  });
}
heroReel.querySelectorAll("[data-hero-step]").forEach((button) => {
  button.addEventListener("click", () => stepHeroVideo(Number(button.dataset.heroStep)));
});
heroDots.forEach((dot, index) => {
  dot.addEventListener("click", () => selectHeroVideo(index));
});
heroPlayback.addEventListener("click", () => {
  const video = heroVideos[heroIndex];
  if (video.paused || video.ended) playHeroVideo();
  else video.pause();
});

function detectPlatform({ userAgentData, platform = "", userAgent = "", maxTouchPoints = 0 }) {
  const system = userAgentData?.platform || platform;
  if (/ipad|iphone|ipod/i.test(userAgent) || /^ios$/i.test(system) ||
      (/^mac/i.test(system) && maxTouchPoints > 1)) return "ios";
  if (/android/i.test(`${system} ${userAgent}`)) return "android";
  if (/windows phone/i.test(userAgent)) return "";
  if (/chrome ?os|cros/i.test(`${system} ${userAgent}`)) return "";
  if (/^win/i.test(system) || /windows nt/i.test(userAgent)) return "windows";
  if (/^mac/i.test(system) || /macintosh/i.test(userAgent)) return "mac";
  if (/linux/i.test(`${system} ${userAgent}`)) return "linux";
  return "";
}

const detectedPlatform = detectPlatform(navigator);
let selectedPlatform = detectedPlatform;
let mobileAssets;
let mobileAssetsRequest;

function loadMobileAssets() {
  if (mobileAssetsRequest) return;
  mobileAssetsRequest = fetch("https://api.github.com/repos/Coin-Cock/coincock/releases/latest")
    .then((response) => {
      if (!response.ok) throw new Error("Release lookup failed");
      return response.json();
    })
    .then((data) => { mobileAssets = new Set(data.assets.map((asset) => asset.name)); })
    .catch(() => { mobileAssets = null; })
    .finally(renderPlatform);
}

function renderPlatform() {
  for (const option of platformSelector.elements) {
    option.checked = option.value === selectedPlatform;
  }
  const platformFile = platformFiles[selectedPlatform];
  const copy = messages[language];
  const android = selectedPlatform === "android";
  const apple = selectedPlatform === "ios";
  const downloadable = platformFile && (!android || mobileAssets?.has(platformFile));
  const locale = language === "zh-MY" ? "zh" : "en";
  const destination = apple ? `./guide/iphone-ipad/?lang=${locale}`
    : downloadable ? `${release}/${platformFile}` : "";
  downloadButton.hidden = !apple && !platformFile;
  if (!downloadButton.hidden) {
    if (destination) {
      downloadButton.href = destination;
      downloadButton.removeAttribute("aria-disabled");
    } else {
      downloadButton.removeAttribute("href");
      downloadButton.setAttribute("aria-disabled", "true");
    }
    downloadLabel.textContent = copy.downloadFor.replace("{platform}", copy[selectedPlatform]);
  }
  const hint = !android ? "" : mobileAssets === undefined ? copy.mobileChecking
    : mobileAssets === null ? copy.mobileLookupFailed : !downloadable ? copy.mobileNotPublished
    : copy.androidDownloadNote;
  platformHint.textContent = hint;
  platformHint.hidden = !hint;
  platformSelector.hidden = false;
  if (android) loadMobileAssets();
}

function renderLanguage() {
  const copy = messages[language];
  const locale = language === "zh-MY" ? "zh" : "en";
  const installer = `coincock-install-${locale}.sh`;
  const documentation = `${repository}/blob/main`;
  document.documentElement.lang = language === "zh-MY" ? "zh-Hans" : "en";
  document.title = `CoinCock — ${copy.headline}`;
  demoLink.href = `./demo/?lang=${locale}`;
  document.querySelector('meta[name="description"]').content = copy.intro;
  textElements.forEach((element) => {
    const text = copy[element.dataset.text];
    if (typeof text === "string") element.textContent = text;
  });
  labelledElements.forEach((element) => {
    element.setAttribute("aria-label", copy[element.dataset.label]);
  });
  readmeLinks.forEach((link) => {
    link.href = `${documentation}/README.${locale}.md`;
  });
  guideLinks.forEach((link) => {
    link.href = `./guide/?lang=${locale}`;
  });
  titledElements.forEach((element) => {
    element.title = copy[element.dataset.title];
  });
  renderHeroPlayback();
  alignHeroActions();
  command.textContent = `( set -e; if ! command -v curl >/dev/null; then apt-get update; apt-get install -y curl; fi; work=$(mktemp -d); cd "$work"; trap 'rm -f -- ${installer} ${installer}.sha256; cd /; rmdir -- "$work"' EXIT; url=${release}; curl -fsSL -O "$url/${installer}" -O "$url/${installer}.sha256"; sha256sum -c ${installer}.sha256; bash ${installer} )`;
  copyStatus.textContent = "";
  renderPlatform();
}

platformSelector.addEventListener("change", (event) => {
  selectedPlatform = event.target.value;
  renderPlatform();
});

languageButton.addEventListener("click", () => {
  language = language === "en" ? "zh-MY" : "en";
  renderLanguage();
});

document.querySelector("[data-copy]").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(command.textContent);
    copyStatus.textContent = messages[language].copied;
  } catch {
    command.parentElement.focus();
    window.getSelection().selectAllChildren(command);
    copyStatus.textContent = messages[language].copyUnavailable;
  }
});

renderLanguage();
new ResizeObserver(alignHeroActions).observe(heroIntro);
if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) playHeroVideo();
