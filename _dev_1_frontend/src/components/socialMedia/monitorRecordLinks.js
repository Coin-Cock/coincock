export function getTelegramMessageLink(chatId, messageId, topicId) {
  const chat = String(chatId ?? '')
  const message = String(messageId ?? '')
  const topic = String(topicId ?? '')
  if (!/^-?[1-9]\d*$/.test(chat) || !/^[1-9]\d*$/.test(message)) return ''

  const peer = BigInt(chat)
  if (peer < -1000000000000n) {
    const channelId = -peer - 1000000000000n
    const topicPath = /^[1-9]\d*$/.test(topic) && topic !== '1' ? topic + '/' : ''
    return `https://t.me/c/${channelId}/${topicPath}${message}`
  }

  const peerParam = peer < 0n ? `chat_id=${-peer}` : `user_id=${peer}`
  return `tg://openmessage?${peerParam}&message_id=${message}`
}

export function getTwitterPostLink(postId, existingUrl = '') {
  const id = String(postId ?? '')
  if (!/^[1-9]\d*$/.test(id)) return ''
  if (/^https:\/\/(?:www\.)?(?:x\.com|twitter\.com)\/[\w/]+\/status\/\d+\/?$/i.test(existingUrl)) {
    return existingUrl
  }
  return `https://x.com/i/web/status/${id}`
}
