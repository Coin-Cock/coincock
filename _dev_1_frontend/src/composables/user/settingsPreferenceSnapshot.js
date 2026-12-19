export const bindPreference = (model, normalize, apply = (value) => { model.value = value }) => ({
  normalize,
  read: () => model.value,
  apply,
})

export function createPreferenceSnapshot(entries) {
  const fields = Object.entries(entries)
  const normalize = (values) => Object.fromEntries(
    fields.map(([key, entry]) => [key, entry.normalize(values?.[key])]),
  )
  const capture = () => Object.fromEntries(
    fields.map(([key, entry]) => [key, entry.normalize(entry.read())]),
  )
  const apply = (values) => {
    const normalized = normalize(values)
    for (const [key, entry] of fields) entry.apply?.(normalized[key])
  }
  return { normalize, capture, apply }
}
