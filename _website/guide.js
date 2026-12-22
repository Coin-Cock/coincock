const guideLanguageButton = document.querySelector("[data-guide-language]");
const guideText = document.querySelectorAll("[data-text]");
const guideRoutes = document.querySelectorAll("[data-guide-route]");
const guideArticles = document.querySelectorAll("[data-guide-locale]");
const guideUrl = new URL(location.href);
const browserLocale = navigator.languages?.[0] || navigator.language || "";
const guideLocaleParam = guideUrl.searchParams.get("lang");
let guideLocale = /^zh(?:-|$)/i.test(guideLocaleParam || browserLocale) ? "zh" : "en";
const guideAddressInputs = document.querySelectorAll("[data-guide-address]");
const guideAddressNotes = document.querySelectorAll("[data-guide-address-note]");
const addressInput = guideAddressInputs[0];
const exampleAddress = addressInput?.placeholder;
const domainInput = addressInput?.dataset.guideAddress === "domain";
const addressKey = domainInput ? "guideDomain" : "guideAddress";
const addressExamples = [];
let addressStatus = "Hint";

for (const section of document.querySelectorAll("[data-guide-address-examples]")) {
  const walker = document.createTreeWalker(section, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.data.includes(exampleAddress)) addressExamples.push([node, node.data]);
  }
}

function validGuideAddress(value) {
  if (/^(?:0|[1-9]\d{0,2})(?:\.(?:0|[1-9]\d{0,2})){3}$/.test(value)) {
    return value.split(".").every((part) => Number(part) <= 255);
  }
  if (!value.includes(":") || !/^[\da-f:.]+$/i.test(value)) return false;
  try {
    return Boolean(new URL(`http://[${value}]`).hostname);
  } catch {
    return false;
  }
}

function showGuideAddressStatus(copy) {
  for (const note of guideAddressNotes) note.textContent = copy[addressKey + addressStatus];
}

const domainPattern = /^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
for (const input of guideAddressInputs) {
  input.closest("[data-guide-address-panel]").hidden = false;
  input.addEventListener("input", () => {
    const trimmed = input.value.trim();
    const value = domainInput ? trimmed.toLowerCase() : trimmed;
    const valid = domainInput ? domainPattern.test(value) : validGuideAddress(value);
    const invalid = Boolean(value && !valid);
    for (const field of guideAddressInputs) {
      if (field !== input) field.value = input.value;
      field.setAttribute("aria-invalid", String(invalid));
    }
    for (const [node, original] of addressExamples) {
      node.data = valid ? original.replaceAll(exampleAddress, value) : original;
    }
    addressStatus = valid ? "Applied" : invalid ? "Invalid" : "Hint";
    showGuideAddressStatus(messages[guideLocale === "zh" ? "zh-MY" : "en"]);
  });
}

function renderGuideLanguage() {
  const copy = messages[guideLocale === "zh" ? "zh-MY" : "en"];
  document.documentElement.lang = guideLocale === "zh" ? "zh-Hans" : "en";
  guideLanguageButton.textContent = copy.language;
  guideLanguageButton.setAttribute("aria-label", copy.switchLanguage);
  for (const element of guideText) element.textContent = copy[element.dataset.text];
  showGuideAddressStatus(copy);
  for (const article of guideArticles) article.hidden = article.dataset.guideLocale !== guideLocale;
  for (const link of guideRoutes) {
    const destination = new URL(link.href);
    destination.searchParams.set("lang", guideLocale);
    link.href = destination.href;
  }
  document.title = `${document.querySelector("main:not([hidden]) h1").textContent.trim()} · CoinCock`;
}

function alignGuideFragment() {
  const match = /^#(?:zh-)?(step-\d+)$/.exec(location.hash);
  if (!match) return;
  const id = guideLocale === "zh" ? `zh-${match[1]}` : match[1];
  guideUrl.hash = id;
  history.replaceState(null, "", guideUrl);
  document.getElementById(id)?.scrollIntoView();
}

guideLanguageButton.addEventListener("click", () => {
  guideLocale = guideLocale === "en" ? "zh" : "en";
  guideUrl.searchParams.set("lang", guideLocale);
  guideUrl.hash = location.hash;
  history.replaceState(null, "", guideUrl);
  renderGuideLanguage();
  alignGuideFragment();
});

for (const button of document.querySelectorAll("[data-guide-copy]")) {
  let feedbackTimer;
  button.hidden = false;
  button.addEventListener("click", async () => {
    const code = button.closest(".guide-command").querySelector("pre > code");
    const copy = messages[guideLocale === "zh" ? "zh-MY" : "en"];
    clearTimeout(feedbackTimer);
    try {
      await navigator.clipboard.writeText(code.textContent.replace(/\n$/, ""));
      button.textContent = copy.guideCopied;
    } catch {
      window.getSelection().selectAllChildren(code);
      button.textContent = copy.guideCopyManual;
    }
    feedbackTimer = setTimeout(() => {
      button.textContent = messages[guideLocale === "zh" ? "zh-MY" : "en"].guideCopy;
    }, 2000);
  });
}

guideLanguageButton.hidden = false;
renderGuideLanguage();
alignGuideFragment();
