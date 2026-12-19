export const LADDER_FEED_REASON = 'strategy.ladder.forced_precision'
export const isLadderTask = (key) => String(key || '').toLowerCase() === 'ladder'
export const lockLadderFeedMap = (map) => ({ ...map, ladder: 'PRECISION' })
