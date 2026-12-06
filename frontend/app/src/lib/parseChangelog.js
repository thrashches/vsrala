/**
 * Parse Keep a Changelog markdown into structured releases.
 * @param {string} raw
 * @returns {{ version: string, date: string | null, isUnreleased: boolean, sections: { title: string, items: string[] }[] }[]}
 */
export function parseChangelog(raw) {
  if (!raw || typeof raw !== 'string') return []

  const lines = raw.replace(/\r\n/g, '\n').split('\n')
  const releases = []
  let current = null
  let section = null

  for (const line of lines) {
    const releaseMatch = line.match(/^##\s+\[([^\]]+)\](?:\s+-\s+(\d{4}-\d{2}-\d{2}))?\s*$/)
    if (releaseMatch) {
      if (current) releases.push(finalizeRelease(current))
      const version = releaseMatch[1]
      current = {
        version,
        date: releaseMatch[2] || null,
        isUnreleased: version.toLowerCase() === 'unreleased',
        sections: [],
      }
      section = null
      continue
    }

    if (!current) continue

    const sectionMatch = line.match(/^###\s+(.+)\s*$/)
    if (sectionMatch) {
      section = { title: sectionMatch[1].trim(), items: [] }
      current.sections.push(section)
      continue
    }

    const itemMatch = line.match(/^[-*]\s+(.+)\s*$/)
    if (itemMatch && section) {
      section.items.push(itemMatch[1].trim())
    }
  }

  if (current) releases.push(finalizeRelease(current))
  return releases.filter((r) => r.sections.some((s) => s.items.length > 0))
}

function finalizeRelease(release) {
  return {
    ...release,
    sections: release.sections.filter((s) => s.items.length > 0),
  }
}
