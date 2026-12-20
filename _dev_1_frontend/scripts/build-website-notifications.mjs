import { createHash } from 'node:crypto'
import { mkdir, readFile, readdir, unlink, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import {
  OFFICIAL_NOTICES_DIRECTORY,
  OFFICIAL_NOTICES_FILENAME,
  OFFICIAL_NOTICE_LOCALES,
  officialNoticeAssetName,
  parseOfficialNotifications,
} from '../src/views/guide/notifications/officialNotifications.js'

const sourceFilename = '【通知中心】消息 (可由本地小工具编辑)'

export async function buildWebsiteNotifications(website, output) {
  const source = await readFile(join(website, sourceFilename), 'utf8').catch((error) => {
    // 开源导出的官网可以单独构建，官方公告由开发仓库发布。
    if (error.code === 'ENOENT') return null
    throw error
  })
  if (source === null) return

  const notices = parseOfficialNotifications(JSON.parse(source))
  const revision = createHash('sha256').update(JSON.stringify(notices)).digest('hex').slice(0, 24)
  const directory = join(output, OFFICIAL_NOTICES_DIRECTORY)
  await mkdir(directory, { recursive: true })

  const assets = new Map()
  for (const [index, { id, publishedAt, priority, content }] of notices.entries()) {
    for (const locale of OFFICIAL_NOTICE_LOCALES) {
      assets.set(officialNoticeAssetName(revision, locale, index), { id, publishedAt, priority, ...content[locale] })
    }
  }
  await Promise.all([...assets].map(([name, data]) =>
    writeFile(join(directory, name), JSON.stringify(data), 'utf8'),
  ))
  await writeFile(
    join(directory, OFFICIAL_NOTICES_FILENAME),
    JSON.stringify({
      count: notices.length,
      revision,
      notices: notices.map(({ id, priority }) => ({ id, priority })),
    }),
    'utf8',
  )

  const entries = await readdir(directory, { withFileTypes: true })
  await Promise.all(entries
    .filter((entry) =>
      entry.isFile() && /^[a-f0-9]{24}-(?:en|zh-MY)-\d+\.json$/.test(entry.name) && !assets.has(entry.name),
    )
    .map((entry) => unlink(join(directory, entry.name))))
}
