import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import MarkdownIt from 'markdown-it'

const templateUrl = new URL('../../_website/guide.html', import.meta.url)
const guidesUrl = new URL('../../_misc/guide/', import.meta.url)
const platforms = [
  { id: 'windows', name: 'Windows', icon: 'windows.svg', architecture: 'x64' },
  { id: 'mac', name: 'macOS', icon: 'macos.svg', architecture: 'arm64' },
  { id: 'linux', name: 'Linux', icon: 'linux.svg', architecture: 'x64' },
]
const arrow = '<span class="guide-arrow" aria-hidden="true">↗</span>'

// The guides are checked-in project content and use HTML for native details/summary.
const markdown = new MarkdownIt({ html: true })
const escape = markdown.utils.escapeHtml
markdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
  const link = tokens[index]
  if (link.attrGet('href')?.startsWith('https://github.com/Coin-Cock/coincock/releases/latest/download/coincock-frontend-')) {
    link.attrJoin('class', 'button guide-download')
  }
  return renderer.renderToken(tokens, index, options)
}
const renderFence = markdown.renderer.rules.fence
markdown.renderer.rules.fence = (tokens, index, options, env, renderer) => {
  const token = tokens[index]
  return `<div class="guide-command">
    <div class="guide-command-bar">
      <span>${escape(token.info.trim())}</span>
      <button type="button" data-guide-copy data-text="guideCopy" hidden>Copy</button>
    </div>
    ${renderFence(tokens, index, options, env, renderer)}
  </div>`
}

function renderGuide(source, locale) {
  const tokens = markdown.parse(source, {})
  const title = tokens[1].content
  // The website supplies a localized back link in the header.
  let start = 3
  if (tokens[start + 1]?.children?.[0]?.attrGet('href')?.startsWith('../../README.')) {
    start += 3
  }

  for (let index = start; index < tokens.length - 2; index++) {
    const [quote, paragraph, inline] = tokens.slice(index, index + 3)
    if (quote.type !== 'blockquote_open' || paragraph.type !== 'paragraph_open' || inline.type !== 'inline') continue
    const marker = /^\[!(TIP|NOTE|IMPORTANT)\]$/.exec(inline.children?.[0]?.content)
    if (marker && inline.children[1]?.type === 'softbreak') {
      quote.attrJoin('class', `guide-callout guide-callout-${marker[1].toLowerCase()}`)
      inline.children.splice(0, 2)
    }
  }

  const steps = tokens.flatMap((token, index) => {
    if (token.type !== 'heading_open' || token.tag !== 'h2' || token.level !== 0) return []
    const heading = tokens[index + 1].content
    return [{ index, title: heading.replace(/^\d+\.\s*/, '') }]
  })
  const render = (part) => markdown.renderer.render(part, markdown.options, {})
  const intro = render(tokens.slice(start, steps[0]?.index))
  const anchor = (index) => `${locale === 'zh' ? 'zh-' : ''}step-${index + 1}`
  const body = steps.map((step, index) => {
    const number = index + 1
    const content = render(tokens.slice(step.index + 3, steps[number]?.index))
    const addressInput = index === 0 ? `<div class="guide-server-address" data-guide-address-panel hidden>
      <label for="guide-address-${locale}" data-text="guideServerAddress"></label>
      <input id="guide-address-${locale}" type="text" placeholder="203.0.113.10" maxlength="45" dir="ltr"
        spellcheck="false" autocapitalize="off" autocomplete="off" inputmode="url"
        aria-describedby="guide-address-note-${locale}" data-guide-address>
      <p id="guide-address-note-${locale}" data-guide-address-note aria-live="polite"></p>
    </div>` : ''
    return `<section class="guide-step" id="${anchor(index)}" aria-labelledby="${anchor(index)}-title"${index > 0 ? ' data-guide-address-examples' : ''}>
      <h2 id="${anchor(index)}-title"><span class="guide-step-number">${number}</span>${escape(step.title)}</h2>
      ${content}
      ${addressInput}
    </section>`
  }).join('\n')
  const navigation = steps.map((step, index) => (
    `<li><a href="#${anchor(index)}"><span aria-hidden="true">${index + 1}</span>${escape(step.title)}</a></li>`
  )).join('\n')
  return { title, intro, body, navigation }
}

function platformCard({ id, name, icon, architecture }) {
  return `<a class="guide-platform" href="./${id}/?lang=en" data-guide-route>
    <img src="../assets/platforms/${icon}" width="56" height="56" alt="">
    <span class="guide-platform-label"><strong>${name}</strong><small data-text="${architecture}">${architecture === 'x64' ? 'x64' : 'Apple silicon · ARM64'}</small></span>
    ${arrow}
  </a>`
}

function guideArticle(content, locale, platform) {
  const lang = locale === 'zh' ? 'zh-Hans' : 'en'
  return `<main class="shell guide-document" lang="${lang}" data-guide-locale="${locale}"${locale === 'zh' ? ' hidden' : ''}>
    <div class="guide-document-head">
      <img src="../../assets/platforms/${platform.icon}" width="48" height="48" alt="">
      <h1>${escape(content.title)}</h1>
    </div>
    <div class="guide-document-layout">
      <nav class="guide-contents" aria-labelledby="guide-contents-${locale}">
        <p id="guide-contents-${locale}" data-text="guideContents">${locale === 'zh' ? '本页目录' : 'On this page'}</p>
        <ol>${content.navigation}</ol>
      </nav>
      <article class="guide-prose">${content.intro}${content.body}</article>
    </div>
  </main>`
}

export async function buildWebsiteGuides(output, assets) {
  const template = await readFile(templateUrl, 'utf8')
  const writePage = async (route, page) => {
    const directory = join(output, route)
    const values = { ...assets, ...page, route }
    const html = template.replace(/\{\{([\w.-]+)\}\}/g, (_, key) => {
      if (!Object.hasOwn(values, key)) throw new Error(`Unknown guide template field: ${key}`)
      return values[key]
    })
    await mkdir(directory, { recursive: true })
    await writeFile(join(directory, 'index.html'), html, 'utf8')
  }
  await Promise.all([
    writePage('guide', {
      root: '../', title: 'Setup guide', back: '../', backKey: 'guideHome', backText: 'Back to homepage',
      content: `<main class="shell guide-picker">
        <header class="guide-picker-heading">
          <h1 data-text="navGuide">Setup guide</h1>
          <p data-text="guideChooseSystem">Choose the operating system on the computer where you’ll use CoinCock.</p>
        </header>
        <div class="guide-platforms">${platforms.map(platformCard).join('\n')}</div>
      </main>`,
    }),
    ...platforms.map(async (platform) => {
      const [en, zh] = await Promise.all(['en', 'zh'].map(async (locale) => renderGuide(
        await readFile(new URL(`GUIDE.${platform.id}.${locale}.md`, guidesUrl), 'utf8'), locale,
      )))
      await writePage(`guide/${platform.id}`, {
        root: '../../', title: escape(en.title), back: '../?lang=en', backKey: 'guideBack', backText: 'Choose another system',
        content: guideArticle(en, 'en', platform) + guideArticle(zh, 'zh', platform),
      })
    }),
  ])
}
