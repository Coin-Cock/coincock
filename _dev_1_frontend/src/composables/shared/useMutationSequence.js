export const createMutationSequence = () => {
  let currentSeq = 0

  const next = () => {
    currentSeq += 1
    return currentSeq
  }

  const isCurrent = (seq) => seq === currentSeq

  return {
    next,
    isCurrent,
  }
}
