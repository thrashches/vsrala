import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/AuthContext'
import Avatar from './Avatar'

const STORAGE_KEY = 'vsrala.sidebarCollapsed'
const DRAWER_MS = 280

const NAV_ITEMS = [
  { to: '/feed/', label: 'Лента', icon: 'dynamic_feed', end: true },
  { to: '/people/', label: 'Люди', icon: 'people' },
  { to: '/activities/my/', label: 'Мои занятия', icon: 'directions_bike' },
  { to: '/routes/', label: 'Маршруты', icon: 'map' },
  { to: '/plan/', label: 'План', icon: 'event_note' },
  { to: '/calendar/', label: 'Календарь', icon: 'calendar_month' },
  { to: '/stats/', label: 'Статистика', icon: 'bar_chart' },
]

function readCollapsed() {
  try {
    return localStorage.getItem(STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

export function sectionTitleFromPath(pathname) {
  const path = pathname.endsWith('/') ? pathname : `${pathname}/`

  if (path === '/feed/') return 'Лента'
  if (path === '/activities/my/') return 'Мои занятия'
  if (path === '/activities/upload/') return 'Загрузить занятие'
  if (/^\/activities\/[^/]+\/edit\/$/.test(path)) return 'Редактировать занятие'
  if (/^\/activities\/[^/]+\/$/.test(path)) return 'Занятие'

  if (path === '/people/requests/') return 'Запросы'
  if (path === '/people/following/' || /\/following\/$/.test(path)) return 'Подписки'
  if (path === '/people/followers/' || /\/followers\/$/.test(path)) return 'Подписчики'
  if (/^\/people\/[^/]+\/$/.test(path) && path !== '/people/') return 'Профиль'
  if (path.startsWith('/people/')) return 'Люди'

  if (path === '/routes/upload/') return 'Загрузить маршрут'
  if (path.startsWith('/routes/from-activity/')) return 'Сохранить как маршрут'
  if (/^\/routes\/[^/]+\/edit\/$/.test(path)) return 'Редактировать маршрут'
  if (/^\/routes\/[^/]+\/$/.test(path)) return 'Маршрут'
  if (path.startsWith('/routes/')) return 'Маршруты'

  if (path === '/workouts/' || path === '/workouts/new/') return 'Библиотека тренировок'
  if (path.startsWith('/workouts/')) return 'Тренировка'
  if (path === '/plan/workouts/new/') return 'Новая тренировка'
  if (path.startsWith('/plan/workouts/')) return 'Плановая тренировка'
  if (path.startsWith('/plan/')) return 'План'

  if (/^\/calendar\/\d{4}\/\d{1,2}\/$/.test(path)) return 'Месяц'
  if (path.startsWith('/calendar/')) return 'Календарь'
  if (path.startsWith('/stats/')) return 'Статистика'
  if (path.startsWith('/settings/')) return 'Настройки'
  if (path.startsWith('/changelog/')) return 'Что нового'

  return 'VSRALA'
}

function navItemClass({ isActive }, collapsed) {
  const base = collapsed
    ? 'flex items-center justify-center rounded px-0 py-2.5 text-ink transition hover:bg-gray-100'
    : 'flex items-center gap-3 rounded px-3 py-2.5 text-sm font-semibold text-ink transition hover:bg-gray-100'
  return `${base} ${isActive ? 'bg-gray-100' : ''}`
}

function Icon({ name, className = 'text-[22px] leading-none' }) {
  return (
    <span className={`material-icons shrink-0 ${className}`} aria-hidden="true">
      {name}
    </span>
  )
}

function UserMenu({ align = 'right' }) {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const menuRef = useRef(null)
  const navigate = useNavigate()

  useEffect(() => {
    function onDocClick(e) {
      if (menuRef.current && !menuRef.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('click', onDocClick)
    return () => document.removeEventListener('click', onDocClick)
  }, [])

  if (!user) return null

  async function handleLogout() {
    setOpen(false)
    await logout()
    navigate('/login/')
  }

  return (
    <div className="relative" ref={menuRef}>
      <button
        type="button"
        className="flex items-center gap-1 rounded-full py-0.5 pl-0.5 pr-1.5 transition hover:bg-gray-100"
        aria-expanded={open}
        aria-haspopup="true"
        aria-label="Меню пользователя"
        onClick={() => setOpen((v) => !v)}
      >
        <Avatar person={user} className="h-9 w-9 text-sm" />
        <Icon name="expand_more" className="text-base leading-none text-ink-muted" />
      </button>
      {open && (
        <div
          className={`absolute top-full z-20 mt-2 w-44 overflow-hidden rounded border border-gray-200 bg-white py-1 shadow-card ${
            align === 'right' ? 'right-0' : 'left-0'
          }`}
          role="menu"
        >
          <Link
            to={`/people/${user.id}/`}
            className="block px-4 py-2 text-sm font-medium text-ink hover:bg-gray-50"
            role="menuitem"
            onClick={() => setOpen(false)}
          >
            Профиль
          </Link>
          <Link
            to="/settings/"
            className="block px-4 py-2 text-sm font-medium text-ink hover:bg-gray-50"
            role="menuitem"
            onClick={() => setOpen(false)}
          >
            Настройки
          </Link>
          <Link
            to="/changelog/"
            className="block px-4 py-2 text-sm font-medium text-ink hover:bg-gray-50"
            role="menuitem"
            onClick={() => setOpen(false)}
          >
            Что нового
          </Link>
          <button
            type="button"
            className="block w-full px-4 py-2 text-left text-sm font-medium text-ink hover:bg-gray-50"
            role="menuitem"
            onClick={handleLogout}
          >
            Выход
          </button>
        </div>
      )}
    </div>
  )
}

function SidebarNav({ collapsed, onNavigate }) {
  const { pendingRequests } = useAuth()

  return (
    <div className="flex h-full flex-col">
      <nav className={`flex flex-1 flex-col gap-1 ${collapsed ? 'px-2' : 'px-3'}`} aria-label="Основная навигация">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            title={collapsed ? item.label : undefined}
            aria-label={collapsed ? item.label : undefined}
            className={(args) => navItemClass(args, collapsed)}
            onClick={onNavigate}
          >
            <Icon name={item.icon} />
            {!collapsed && <span className="truncate">{item.label}</span>}
          </NavLink>
        ))}
      </nav>

      <div className={`mt-auto space-y-1 border-t border-gray-200 py-3 ${collapsed ? 'px-2' : 'px-3'}`}>
        <Link
          to="/activities/upload/"
          title={collapsed ? 'Загрузить' : undefined}
          aria-label={collapsed ? 'Загрузить' : undefined}
          className={
            collapsed
              ? 'flex items-center justify-center rounded bg-brand py-2.5 text-white transition hover:bg-brand-dark'
              : 'flex items-center gap-3 rounded bg-brand px-3 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-dark'
          }
          onClick={onNavigate}
        >
          <Icon name="add" className="text-[20px] leading-none" />
          {!collapsed && <span>Загрузить</span>}
        </Link>

        <Link
          to="/people/requests/"
          title={collapsed ? 'Запросы' : undefined}
          aria-label={collapsed ? 'Запросы' : undefined}
          className={
            collapsed
              ? 'relative flex items-center justify-center rounded py-2.5 text-ink transition hover:bg-gray-100'
              : 'relative flex items-center gap-3 rounded px-3 py-2.5 text-sm font-semibold text-ink transition hover:bg-gray-100'
          }
          onClick={onNavigate}
        >
          <span className="relative inline-flex">
            <Icon name="group" />
            {pendingRequests > 0 && (
              <span className="absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full bg-red-500" aria-hidden="true" />
            )}
          </span>
          {!collapsed && <span>Запросы</span>}
        </Link>
      </div>
    </div>
  )
}

function SidebarLogo({ collapsed }) {
  if (collapsed) {
    return (
      <div className="flex h-14 shrink-0 items-center justify-center border-b border-gray-200 px-2">
        <Link to="/feed/" className="flex h-9 w-9 items-center justify-center" title="VSRALA">
          <img src="/logo-mark.svg" alt="VSRALA" className="h-7 w-7" />
        </Link>
      </div>
    )
  }

  return (
    <div className="flex h-14 shrink-0 items-center border-b border-gray-200 px-3">
      <Link to="/feed/" className="flex min-w-0 items-center">
        <img src="/logo.svg" alt="VSRALA" className="h-7 w-auto" />
      </Link>
    </div>
  )
}

function SidebarCollapseToggle({ collapsed, onToggle }) {
  return (
    <div
      className={`shrink-0 border-t border-gray-200 py-2 ${collapsed ? 'flex justify-center px-2' : 'px-3'}`}
    >
      <button
        type="button"
        className={
          collapsed
            ? 'inline-flex h-9 w-9 items-center justify-center rounded text-ink transition hover:bg-gray-100'
            : 'flex w-full items-center gap-3 rounded px-3 py-2.5 text-sm font-semibold text-ink transition hover:bg-gray-100'
        }
        aria-label={collapsed ? 'Развернуть меню' : 'Свернуть меню'}
        aria-expanded={!collapsed}
        onClick={onToggle}
      >
        <Icon name={collapsed ? 'chevron_right' : 'chevron_left'} className="text-[22px] leading-none" />
        {!collapsed && <span>Свернуть</span>}
      </button>
    </div>
  )
}

export default function AppShell({ children }) {
  const { user } = useAuth()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [drawerMounted, setDrawerMounted] = useState(false)
  const [drawerShown, setDrawerShown] = useState(false)
  const closeTimer = useRef(null)
  const sectionTitle = sectionTitleFromPath(location.pathname)

  useEffect(() => {
    setMobileOpen(false)
  }, [location.pathname])

  useEffect(() => {
    if (closeTimer.current) {
      clearTimeout(closeTimer.current)
      closeTimer.current = null
    }

    if (mobileOpen) {
      setDrawerMounted(true)
      const id = requestAnimationFrame(() => {
        requestAnimationFrame(() => setDrawerShown(true))
      })
      return () => cancelAnimationFrame(id)
    }

    setDrawerShown(false)
    closeTimer.current = setTimeout(() => {
      setDrawerMounted(false)
      closeTimer.current = null
    }, DRAWER_MS)
    return () => {
      if (closeTimer.current) clearTimeout(closeTimer.current)
    }
  }, [mobileOpen])

  useEffect(() => {
    if (!mobileOpen) return undefined
    function onKey(e) {
      if (e.key === 'Escape') setMobileOpen(false)
    }
    document.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = prev
    }
  }, [mobileOpen])

  if (!user) return children

  function toggleCollapsed() {
    setCollapsed((prev) => {
      const next = !prev
      try {
        localStorage.setItem(STORAGE_KEY, next ? '1' : '0')
      } catch {
        /* ignore */
      }
      return next
    })
  }

  return (
    <div className="flex min-h-screen">
      <aside
        className={`sticky top-0 z-[1100] hidden h-screen shrink-0 flex-col overflow-hidden border-r border-gray-200 bg-white transition-[width] duration-300 ease-out md:flex md:flex-col ${
          collapsed ? 'w-16' : 'w-60'
        }`}
      >
        <SidebarLogo collapsed={collapsed} />
        <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden py-3">
          <SidebarNav collapsed={collapsed} />
        </div>
        <SidebarCollapseToggle collapsed={collapsed} onToggle={toggleCollapsed} />
      </aside>

      {drawerMounted && (
        <div className="fixed inset-0 z-[1200] md:hidden" role="dialog" aria-modal="true" aria-label="Меню">
          <button
            type="button"
            className={`absolute inset-0 bg-black/40 transition-opacity duration-300 ease-out ${
              drawerShown ? 'opacity-100' : 'opacity-0'
            }`}
            aria-label="Закрыть меню"
            onClick={() => setMobileOpen(false)}
          />
          <aside
            className={`absolute inset-y-0 left-0 flex w-60 max-w-[85vw] flex-col bg-white shadow-card transition-transform duration-300 ease-out ${
              drawerShown ? 'translate-x-0' : '-translate-x-full'
            }`}
          >
            <div className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-gray-200 px-3">
              <Link to="/feed/" className="flex items-center" onClick={() => setMobileOpen(false)}>
                <img src="/logo.svg" alt="VSRALA" className="h-7 w-auto" />
              </Link>
              <button
                type="button"
                className="inline-flex h-9 w-9 items-center justify-center rounded text-ink transition hover:bg-gray-100"
                aria-label="Закрыть меню"
                onClick={() => setMobileOpen(false)}
              >
                <Icon name="close" className="text-[22px] leading-none" />
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto py-3">
              <SidebarNav collapsed={false} onNavigate={() => setMobileOpen(false)} />
            </div>
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-[1100] flex h-14 items-center gap-3 border-b border-gray-200 bg-white px-3 md:px-4">
          <button
            type="button"
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded text-ink transition hover:bg-gray-100 md:hidden"
            aria-label="Открыть меню"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen(true)}
          >
            <Icon name="menu" className="text-[24px] leading-none" />
          </button>
          <h1 className="min-w-0 flex-1 truncate text-lg font-bold text-ink">{sectionTitle}</h1>
          <UserMenu />
        </header>

        <div className="min-w-0 flex-1">{children}</div>
      </div>
    </div>
  )
}
