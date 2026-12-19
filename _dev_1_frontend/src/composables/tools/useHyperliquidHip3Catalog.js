import { computed, ref } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'
import { getAppLocale } from '@/utils/appDateTime'

export const HYPERLIQUID_HIP3_STORAGE_KEY = 'trade_hyperliquid_hip3_catalog_v1'
export const HYPERLIQUID_HIP3_SUBNET_ORDER_KEY = 'trade_hyperliquid_hip3_subnet_order_v1'
export const HYPERLIQUID_HIP3_VISIBLE_NETWORK_KEY = 'trade_hyperliquid_hip3_visible_network_v1'
export const HYPERLIQUID_HIP3_SELECTED_ACCOUNT_KEY = 'hlHip3SelectedAccountId'
export const HYPERLIQUID_HIP3_SELECTED_ACCOUNT_DEMO_KEY = 'hlHip3SelectedAccountIsDemo'
export const HYPERLIQUID_MAINNET_NETWORK = 'mainnet'
export const HYPERLIQUID_TESTNET_NETWORK = 'testnet'
export const HYPERLIQUID_MAINNET_DEX = 'mainnet'
export const HYPERLIQUID_MAINNET_QUOTE = 'USDC'

const catalogSnapshot = ref(readCatalogSnapshot())
const isRefreshing = ref(false)
const refreshError = ref('')
const hip3SettingsSaveSeq = createMutationSequence()

let bootstrapPromise = null

function normalizeBaseSymbol(raw) {
  const text = String(raw || '').trim().toUpperCase()
  if (!text) return ''
  if (text.includes(':')) return normalizeBaseSymbol(text.split(':', 2)[1])
  if (text.includes('/')) return normalizeBaseSymbol(text.split('/', 2)[0])
  if (text.includes('_')) return normalizeBaseSymbol(text.split('_', 2)[0])
  return text
}

function normalizeQuoteSymbol(raw) {
  return String(raw || '').trim().toUpperCase()
}

export function normalizeHyperliquidHip3Network(raw, fallback = HYPERLIQUID_MAINNET_NETWORK) {
  const text = String(raw || '').trim().toLowerCase()
  if (text === HYPERLIQUID_TESTNET_NETWORK) return HYPERLIQUID_TESTNET_NETWORK
  if (text === HYPERLIQUID_MAINNET_NETWORK) return HYPERLIQUID_MAINNET_NETWORK
  return String(fallback || HYPERLIQUID_MAINNET_NETWORK).trim().toLowerCase() ===
    HYPERLIQUID_TESTNET_NETWORK
    ? HYPERLIQUID_TESTNET_NETWORK
    : HYPERLIQUID_MAINNET_NETWORK
}

export function resolveHyperliquidAccountNetwork(selectedAccountIsDemo = null) {
  return selectedAccountIsDemo ? HYPERLIQUID_TESTNET_NETWORK : HYPERLIQUID_MAINNET_NETWORK
}

function normalizeDexType(raw, fallback = HYPERLIQUID_MAINNET_DEX) {
  const text = String(raw || '').trim().toLowerCase()
  return text || String(fallback || HYPERLIQUID_MAINNET_DEX).trim().toLowerCase()
}

function formatTradePairOptionLabel(baseSymbol, quoteSymbol, dexType, dexLabel = '') {
  const resolvedDexLabel = String(dexLabel || '').trim()
  const badgeText =
    resolvedDexLabel ||
    (normalizeDexType(dexType) === HYPERLIQUID_MAINNET_DEX
      ? 'MAINNET'
      : normalizeDexType(dexType))
  return `${normalizeBaseSymbol(baseSymbol)}/${normalizeQuoteSymbol(quoteSymbol)} [${badgeText}]`
}

export function buildHyperliquidTradePairSelectionKey(
  baseSymbol,
  quoteSymbol,
  dexType,
  network = HYPERLIQUID_MAINNET_NETWORK,
) {
  const base = normalizeBaseSymbol(baseSymbol)
  const quote = normalizeQuoteSymbol(quoteSymbol)
  const dex = normalizeDexType(dexType)
  const resolvedNetwork = normalizeHyperliquidHip3Network(network)
  if (!base || !quote || !dex || !resolvedNetwork) return ''
  return `${resolvedNetwork}|${base}|${quote}|${dex}`
}

function buildNormalizedTradePairOption(raw = {}) {
  const dex = normalizeDexType(raw.dex)
  const network = normalizeHyperliquidHip3Network(raw.network)
  const baseSymbol = normalizeBaseSymbol(raw.base_symbol || raw.coin)
  const quoteSymbol =
    normalizeQuoteSymbol(raw.quote_symbol) ||
    (dex === HYPERLIQUID_MAINNET_DEX ? HYPERLIQUID_MAINNET_QUOTE : '')
  const dexLabel =
    dex === HYPERLIQUID_MAINNET_DEX
      ? String(
          raw.dex_label ||
            raw.label ||
            (network === HYPERLIQUID_TESTNET_NETWORK ? 'TESTNET' : 'MAINNET'),
        ).trim()
      : String(raw.dex_label || raw.label || raw.dex || dex).trim()
  const selectionKey = buildHyperliquidTradePairSelectionKey(baseSymbol, quoteSymbol, dex, network)
  return {
    network,
    dex,
    dex_label: dexLabel,
    coin: baseSymbol,
    base_symbol: baseSymbol,
    quote_symbol: quoteSymbol,
    qualified_coin: String(raw.qualified_coin || '').trim(),
    updated_at: String(raw.updated_at || '').trim(),
    is_mainnet: dex === HYPERLIQUID_MAINNET_DEX,
    selection_key: selectionKey,
    label: formatTradePairOptionLabel(baseSymbol, quoteSymbol, dex, dexLabel),
  }
}

function normalizeItem(raw = {}) {
  return {
    network: normalizeHyperliquidHip3Network(raw.network),
    dex: String(raw.dex || '').trim().toLowerCase(),
    dex_label: String(raw.dex_label || raw.label || raw.dex || '').trim().toUpperCase(),
    coin: String(raw.coin || raw.base_symbol || '').trim().toUpperCase(),
    base_symbol: String(raw.base_symbol || raw.coin || '').trim().toUpperCase(),
    qualified_coin: String(raw.qualified_coin || '').trim(),
    display_symbol: String(raw.display_symbol || '').trim(),
    quote_symbol: String(raw.quote_symbol || 'USDC').trim().toUpperCase(),
    updated_at: String(raw.updated_at || '').trim(),
  }
}

function normalizeSection(raw = {}) {
  const items = Array.isArray(raw.items) ? raw.items.map((item) => normalizeItem(item)) : []
  return {
    dex: String(raw.dex || '').trim().toLowerCase(),
    label: String(raw.label || raw.dex || '').trim().toUpperCase(),
    updated_at: String(raw.updated_at || '').trim(),
    count: Number(raw.count || items.length || 0),
    items,
  }
}

function normalizeNetwork(raw = {}, networkKey = 'mainnet') {
  const sections = Array.isArray(raw.sections)
    ? raw.sections.map((section) => ({
        ...normalizeSection(section),
        items: Array.isArray(section.items)
          ? section.items.map((item) =>
              normalizeItem({
                ...item,
                network: networkKey,
              }),
            )
          : [],
      }))
    : []
  return {
    network: networkKey === 'testnet' ? 'testnet' : 'mainnet',
    label: String(
      raw.label || tGlobal(
        networkKey === 'testnet'
          ? 'ui.app.text.utility_tool_hyperliquid_hip3_network_testnet'
          : 'ui.app.text.utility_tool_hyperliquid_hip3_network_mainnet',
      ),
    ).trim(),
    updated_at: String(raw.updated_at || '').trim(),
    count: Number(raw.count || 0),
    stale: Boolean(raw.stale),
    dexes: Array.isArray(raw.dexes) ? raw.dexes.map((item) => String(item || '').trim().toLowerCase()) : [],
    sections,
  }
}

function normalizeCatalogSnapshot(raw = {}) {
  const networksRaw = raw && typeof raw === 'object' ? raw.networks : null
  const rawRefreshIntervalDays = Number.parseInt(raw?.refresh_interval_days, 10)
  return {
    version: Number(raw?.version || 1),
    updated_at: String(raw?.updated_at || '').trim(),
    refreshing: Boolean(raw?.refreshing),
    last_refresh_started_at: String(raw?.last_refresh_started_at || '').trim(),
    last_refresh_finished_at: String(raw?.last_refresh_finished_at || '').trim(),
    last_refresh_reason: String(raw?.last_refresh_reason || '').trim(),
    last_refresh_error: String(raw?.last_refresh_error || '').trim(),
    refresh_interval_days:
      Number.isFinite(rawRefreshIntervalDays) && rawRefreshIntervalDays > 0
        ? rawRefreshIntervalDays
        : 1,
    networks: {
      mainnet: normalizeNetwork(networksRaw?.mainnet || {}, 'mainnet'),
      testnet: normalizeNetwork(networksRaw?.testnet || {}, 'testnet'),
    },
  }
}

function formatPairLabel(item = {}) {
  const baseSymbol = String(item.base_symbol || item.coin || '').trim().toUpperCase()
  const quoteSymbol = String(item.quote_symbol || '').trim().toUpperCase()
  if (!baseSymbol) return ''
  return quoteSymbol ? `${baseSymbol}-${quoteSymbol}` : baseSymbol
}

function buildVisibleNetworks(snapshot) {
  const normalizedSnapshot = normalizeCatalogSnapshot(snapshot)
  return ['mainnet', 'testnet']
    .map((networkKey) => normalizedSnapshot.networks?.[networkKey])
    .filter((networkItem) => networkItem && (networkItem.count > 0 || networkItem.updated_at))
}

export function compareHyperliquidHip3SubnetByDefaultOrder(a, b) {
  const aDex = String(a?.dex || '').trim().toLowerCase()
  const bDex = String(b?.dex || '').trim().toLowerCase()
  const aIsXyz = aDex === 'xyz'
  const bIsXyz = bDex === 'xyz'
  if (aIsXyz !== bIsXyz) return aIsXyz ? -1 : 1

  const countDiff = Number(b?.count || 0) - Number(a?.count || 0)
  if (countDiff !== 0) return countDiff

  const locale = getAppLocale()
  const labelDiff = String(a?.label || '').localeCompare(String(b?.label || ''), locale)
  if (labelDiff !== 0) return labelDiff

  return String(a?.network || '').localeCompare(String(b?.network || ''), locale)
}

export function buildHyperliquidHip3Subnets(snapshot = catalogSnapshot.value) {
  return buildVisibleNetworks(snapshot).flatMap((networkItem) =>
    (networkItem.sections || []).map((section) => {
      const items = (Array.isArray(section.items) ? [...section.items] : [])
        .map((item) => ({
          ...item,
          network: String(networkItem.network || '').trim(),
        }))
        .sort((a, b) => formatPairLabel(a).localeCompare(formatPairLabel(b), getAppLocale()))
      const pairs = items
        .map((item) => formatPairLabel(item))
        .filter(Boolean)

      return {
        order_key: `${String(networkItem.network || '').trim()}:${String(section.dex || '').trim()}`,
        network: String(networkItem.network || '').trim(),
        network_updated_at: String(networkItem.updated_at || '').trim(),
        network_stale: Boolean(networkItem.stale),
        dex: String(section.dex || '').trim().toLowerCase(),
        label: String(section.label || section.dex || '').trim().toUpperCase(),
        updated_at: String(section.updated_at || networkItem.updated_at || '').trim(),
        count: Number(section.count || pairs.length || 0),
        items,
        pairs,
      }
    }),
  )
}

function buildDefaultSubnetOrder(subnets = []) {
  return (Array.isArray(subnets) ? subnets : [])
    .map((item) => String(item?.order_key || '').trim())
    .filter(Boolean)
}

function areStringArraysEqual(left = [], right = []) {
  if (left.length !== right.length) return false
  return left.every((value, index) => value === right[index])
}

export function readHyperliquidHip3SubnetOrder() {
  if (typeof localStorage === 'undefined') return []
  try {
    const raw = localStorage.getItem(HYPERLIQUID_HIP3_SUBNET_ORDER_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.map((item) => String(item || '').trim()).filter(Boolean) : []
  } catch {
    return []
  }
}

export function hasCustomizedHyperliquidHip3SubnetOrder(
  rawSubnets = [],
  subnetOrder = readHyperliquidHip3SubnetOrder(),
) {
  if (!subnetOrder.length) return false
  return !areStringArraysEqual(subnetOrder, buildDefaultSubnetOrder(rawSubnets))
}

export function sortHyperliquidHip3Subnets(
  rawSubnets = [],
  subnetOrder = readHyperliquidHip3SubnetOrder(),
) {
  const defaultOrderedSubnets = [...(Array.isArray(rawSubnets) ? rawSubnets : [])].sort(
    compareHyperliquidHip3SubnetByDefaultOrder,
  )
  if (!hasCustomizedHyperliquidHip3SubnetOrder(rawSubnets, subnetOrder)) {
    return defaultOrderedSubnets
  }

  const orderIndex = new Map(subnetOrder.map((key, index) => [key, index]))
  return [...defaultOrderedSubnets].sort((a, b) => {
    const aIndex = orderIndex.has(a.order_key) ? orderIndex.get(a.order_key) : Number.MAX_SAFE_INTEGER
    const bIndex = orderIndex.has(b.order_key) ? orderIndex.get(b.order_key) : Number.MAX_SAFE_INTEGER
    if (aIndex !== bIndex) return aIndex - bIndex
    return compareHyperliquidHip3SubnetByDefaultOrder(a, b)
  })
}

function collectAllCatalogSections(snapshot) {
  const normalizedSnapshot = normalizeCatalogSnapshot(snapshot)
  return ['mainnet', 'testnet'].flatMap(
    (networkKey) => normalizedSnapshot.networks?.[networkKey]?.sections || [],
  )
}

function collectAllCatalogItems(snapshot) {
  return collectAllCatalogSections(snapshot).flatMap((section) => section.items || [])
}

export function getHyperliquidHip3NetworkSnapshot(
  snapshot = catalogSnapshot.value,
  network = HYPERLIQUID_MAINNET_NETWORK,
) {
  const normalizedSnapshot = normalizeCatalogSnapshot(snapshot)
  return normalizedSnapshot.networks?.[normalizeHyperliquidHip3Network(network)] || null
}

export function readHyperliquidHip3VisibleNetwork() {
  if (typeof localStorage === 'undefined') return HYPERLIQUID_MAINNET_NETWORK
  try {
    const raw = localStorage.getItem(HYPERLIQUID_HIP3_VISIBLE_NETWORK_KEY)
    return normalizeHyperliquidHip3Network(raw, HYPERLIQUID_MAINNET_NETWORK)
  } catch {
    return HYPERLIQUID_MAINNET_NETWORK
  }
}

export function persistHyperliquidHip3VisibleNetwork(network) {
  const normalized = normalizeHyperliquidHip3Network(network, HYPERLIQUID_MAINNET_NETWORK)
  if (typeof localStorage !== 'undefined') {
    try {
      localStorage.setItem(HYPERLIQUID_HIP3_VISIBLE_NETWORK_KEY, normalized)
    } catch {
      // ignore storage failure
    }
  }
  return normalized
}

export function resolveHyperliquidTradePairOptions({
  symbol,
  selectedAccountId = '',
  selectedAccountIsDemo = null,
  exchangeId = '',
  snapshot = catalogSnapshot.value,
} = {}) {
  if (resolveExchangeId(exchangeId, selectedAccountId) !== 'hyperliquid') return []

  const baseSymbol = normalizeBaseSymbol(symbol)
  if (!baseSymbol) return []

  const accountNetwork = resolveHyperliquidAccountNetwork(selectedAccountIsDemo)
  const dedup = new Map()
  const orderedSubnets = sortHyperliquidHip3Subnets(buildHyperliquidHip3Subnets(snapshot))
  for (const subnet of orderedSubnets) {
    if (normalizeHyperliquidHip3Network(subnet.network) !== accountNetwork) continue
    for (const item of subnet.items || []) {
      const option = buildNormalizedTradePairOption(item)
      if (!option.base_symbol || option.base_symbol !== baseSymbol) continue
      if (!option.selection_key || dedup.has(option.selection_key)) continue
      dedup.set(option.selection_key, option)
    }
  }

  const mainnetOption = buildNormalizedTradePairOption({
    dex: HYPERLIQUID_MAINNET_DEX,
    dex_label: accountNetwork === HYPERLIQUID_TESTNET_NETWORK ? 'TESTNET' : 'MAINNET',
    network: accountNetwork,
    base_symbol: baseSymbol,
    quote_symbol: HYPERLIQUID_MAINNET_QUOTE,
  })
  dedup.delete(mainnetOption.selection_key)

  return [...dedup.values(), mainnetOption]
}

function readCatalogSnapshot() {
  if (typeof localStorage === 'undefined') {
    return normalizeCatalogSnapshot()
  }
  try {
    const raw = localStorage.getItem(HYPERLIQUID_HIP3_STORAGE_KEY)
    if (!raw) return normalizeCatalogSnapshot()
    return normalizeCatalogSnapshot(JSON.parse(raw))
  } catch {
    return normalizeCatalogSnapshot()
  }
}

function persistCatalogSnapshot(snapshot) {
  const normalized = normalizeCatalogSnapshot(snapshot)
  catalogSnapshot.value = normalized
  if (typeof localStorage !== 'undefined') {
    try {
      localStorage.setItem(HYPERLIQUID_HIP3_STORAGE_KEY, JSON.stringify(normalized))
    } catch {
      // ignore storage failure
    }
  }
  return normalized
}

async function fetchCatalogSnapshot(force = false) {
  isRefreshing.value = true
  refreshError.value = ''
  try {
    const response = force
      ? await api.post('/hyperliquid/hip3-markets/refresh')
      : await api.get('/hyperliquid/hip3-markets')
    return persistCatalogSnapshot(response?.data || {})
  } catch (error) {
    refreshError.value =
      String(error?.response?.data?.detail || error?.message || '').trim() || 'Hip-3 catalog fetch failed'
    throw error
  } finally {
    isRefreshing.value = false
  }
}

export function ensureHyperliquidHip3CatalogBootstrapped({ reload = false } = {}) {
  if (!bootstrapPromise || reload) {
    bootstrapPromise = fetchCatalogSnapshot(false).catch(() => catalogSnapshot.value)
  }
  return bootstrapPromise
}

export function refreshHyperliquidHip3Catalog() {
  return fetchCatalogSnapshot(true)
}

export async function updateHyperliquidHip3CatalogSettings({ refreshIntervalDays }) {
  const days = Number.parseInt(refreshIntervalDays, 10)
  if (!Number.isFinite(days) || days <= 0) {
    return catalogSnapshot.value
  }
  const previousSnapshot = catalogSnapshot.value
  const seq = hip3SettingsSaveSeq.next()
  const optimisticSnapshot = persistCatalogSnapshot({
    ...previousSnapshot,
    refresh_interval_days: days,
  })

  try {
    const response = await api.post('/hyperliquid/hip3-markets/settings', {
      refresh_interval_days: days,
    })
    const nextSnapshot = response?.data || optimisticSnapshot
    if (hip3SettingsSaveSeq.isCurrent(seq)) {
      return persistCatalogSnapshot(nextSnapshot)
    }
    return nextSnapshot
  } catch (error) {
    if (hip3SettingsSaveSeq.isCurrent(seq)) {
      persistCatalogSnapshot(previousSnapshot)
    }
    throw error
  }
}

function resolveExchangeId(exchangeId, selectedAccountId) {
  const explicit = String(exchangeId || '').trim().toLowerCase()
  if (explicit) return explicit
  const accountText = String(selectedAccountId || '').trim().toLowerCase()
  return accountText.split('/')[0] || ''
}

function normalizeSymbolLookup(rawSymbol) {
  let symbol = String(rawSymbol || '').trim()
  if (!symbol) return ''
  if (symbol.includes('/')) symbol = symbol.split('/', 1)[0]
  if (symbol.includes('_')) symbol = symbol.split('_', 1)[0]
  if (!symbol.includes(':')) return symbol.toUpperCase()
  const [dex, coin] = symbol.split(':', 2)
  return `${String(dex || '').trim().toLowerCase()}:${String(coin || '').trim().toUpperCase()}`
}

export function resolveHyperliquidHip3Matches({
  symbol,
  selectedAccountId = '',
  selectedAccountIsDemo = null,
  exchangeId = '',
  snapshot = catalogSnapshot.value,
} = {}) {
  if (resolveExchangeId(exchangeId, selectedAccountId) !== 'hyperliquid') return []
  const lookup = normalizeSymbolLookup(symbol)
  if (!lookup) return []

  const accountNetwork = resolveHyperliquidAccountNetwork(selectedAccountIsDemo)
  const allItems = collectAllCatalogItems(snapshot)
  if (lookup.includes(':')) {
    return allItems.filter(
      (item) =>
        normalizeHyperliquidHip3Network(item.network) === accountNetwork &&
        normalizeSymbolLookup(item.qualified_coin) === lookup,
    )
  }
  return allItems.filter(
    (item) =>
      normalizeHyperliquidHip3Network(item.network) === accountNetwork &&
      normalizeSymbolLookup(item.base_symbol || item.coin) === lookup,
  )
}

export function resolveHyperliquidHip3BadgeLabel(options = {}) {
  const matches = resolveHyperliquidHip3Matches(options)
  if (matches.length <= 0) return ''
  if (matches.length === 1) {
    return String(matches[0].dex_label || matches[0].dex || 'HIP-3').trim().toUpperCase()
  }
  return 'HIP-3'
}

export function useHyperliquidHip3Catalog() {
  const networks = computed(() => catalogSnapshot.value.networks || {})
  const visibleNetworks = computed(() => buildVisibleNetworks(catalogSnapshot.value))

  return {
    catalogSnapshot,
    networks,
    visibleNetworks,
    isRefreshing,
    refreshError,
    ensureHyperliquidHip3CatalogBootstrapped,
    refreshHyperliquidHip3Catalog,
    updateHyperliquidHip3CatalogSettings,
  }
}
