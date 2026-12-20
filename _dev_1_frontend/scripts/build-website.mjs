import { createHash } from 'node:crypto'
import { copyFile, cp, mkdir, readFile, writeFile } from 'node:fs/promises'
import { extname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'
import { buildWebsiteGuides } from './build-website-guides.mjs'
import { buildWebsiteNotifications } from './build-website-notifications.mjs'

const frontend = fileURLToPath(new URL('../', import.meta.url))
const website = fileURLToPath(new URL('../../_website/', import.meta.url))
const fontLicenses = fileURLToPath(new URL('../../_misc/licenses/', import.meta.url))
const output = process.argv[2] ? resolve(process.argv[2]) : join(website, 'build')

await build({
  root: frontend,
  configFile: join(frontend, 'vite.config.js'),
  mode: 'website-demo',
  build: {
    outDir: join(output, 'demo'),
    emptyOutDir: true,
    modulePreload: { polyfill: false },
  },
})

await mkdir(output, { recursive: true })
const homepageAssets = ['official.css', 'official.js', 'official-i18n.js', 'guide.css', 'guide.js']
const [homepage, assetNames] = await Promise.all([
  readFile(join(website, 'index.html'), 'utf8'),
  Promise.all(homepageAssets.map(async (name) => {
    const content = await readFile(join(website, name), 'utf8')
    const hash = createHash('sha256').update(content).digest('hex').slice(0, 12)
    const extension = extname(name)
    const publishedName = `${name.slice(0, -extension.length)}.${hash}${extension}`
    await writeFile(join(output, publishedName), content, 'utf8')
    return [name, publishedName]
  })),
  cp(join(website, 'assets'), join(output, 'assets'), { recursive: true }),
  cp(fontLicenses, join(output, 'demo', 'licenses'), { recursive: true }),
  copyFile(join(website, '_headers'), join(output, '_headers')),
  buildWebsiteNotifications(website, output),
])
const publishedHomepage = assetNames.reduce(
  (html, [name, publishedName]) => html.replace(`"./${name}"`, `"./${publishedName}"`),
  homepage,
)
await Promise.all([
  writeFile(join(output, 'index.html'), publishedHomepage, 'utf8'),
  buildWebsiteGuides(output, Object.fromEntries(assetNames)),
])
