import { Link } from 'react-router-dom'
import AppShell from '../components/AppShell'
import { useAuth } from '../hooks/AuthContext'
import { parseChangelog } from '../lib/parseChangelog'
import changelogRaw from 'virtual:changelog'
import PageContainer from '../components/PageContainer'

const releases = parseChangelog(changelogRaw)

function releaseTitle(release) {
  if (release.isUnreleased) return 'Готовится'
  return release.version.startsWith('v') ? release.version : `v${release.version}`
}

function ChangelogContent({ showBackToFeed, showTitle }) {
  const hasHeader = showTitle || showBackToFeed
  return (
    <PageContainer as="main" className="py-8 sm:py-10">
      {hasHeader && (
        <div className={`flex items-center gap-4 ${showTitle ? 'justify-between' : 'justify-end'}`}>
          {showTitle && (
            <h1 className="text-3xl font-bold tracking-tight text-ink sm:text-4xl">Что нового</h1>
          )}
          {showBackToFeed && (
            <Link to="/feed/" className="btn-ghost text-sm">
              В ленту
            </Link>
          )}
        </div>
      )}

      {releases.length === 0 ? (
        <p className={`${hasHeader ? 'mt-10' : 'mt-0'} text-sm text-ink-muted`}>
          Пока нет опубликованных изменений.
        </p>
      ) : (
        <ol className={`relative ${hasHeader ? 'mt-10' : 'mt-0'} space-y-10`}>
          <div className="absolute bottom-2 left-[7px] top-2 w-0.5 bg-gray-200" aria-hidden="true" />
          {releases.map((release) => (
            <li key={release.version} className="relative pl-10">
              <span
                className={`absolute left-0 top-1.5 h-4 w-4 rounded-full border-2 ${
                  release.isUnreleased ? 'border-brand bg-white' : 'border-brand bg-brand'
                }`}
                aria-hidden="true"
              />
              <div className="mb-3">
                <h2 className="text-lg font-bold text-ink">{releaseTitle(release)}</h2>
                {release.date ? (
                  <time className="mt-0.5 block text-sm text-ink-muted">{formatDate(release.date)}</time>
                ) : release.isUnreleased ? (
                  <span className="mt-0.5 block text-sm text-ink-muted">скоро</span>
                ) : null}
              </div>
              <article className="rounded bg-white p-4 shadow-card sm:p-5">
                <div className="space-y-3">
                  {release.sections.map((section) => (
                    <section key={section.title}>
                      <h3 className="text-sm font-semibold text-ink">{section.title}</h3>
                      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-ink">
                        {section.items.map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    </section>
                  ))}
                </div>
              </article>
            </li>
          ))}
        </ol>
      )}
    </PageContainer>
  )
}

export default function ChangelogPage() {
  const { user } = useAuth()

  if (user) {
    return (
      <AppShell>
        <ChangelogContent showBackToFeed />
      </AppShell>
    )
  }

  return (
    <div className="min-h-screen bg-feed">
      <header className="border-b border-gray-200 bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-4 py-3">
          <Link to="/" className="flex shrink-0 items-center">
            <img src="/logo.svg" alt="VSRALA" className="h-7 w-auto" />
          </Link>
          <Link to="/login/" className="btn-brand">
            Войти
          </Link>
        </div>
      </header>
      <ChangelogContent showTitle />
    </div>
  )
}

function formatDate(iso) {
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d) return iso
  try {
    return new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' }).format(
      new Date(y, m - 1, d),
    )
  } catch {
    return iso
  }
}
