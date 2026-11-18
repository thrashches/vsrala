import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { authApi } from '../api/endpoints'
import { ButtonSpinner } from '../components/skeletons'
import { useAuth } from '../hooks/AuthContext'

const REFERRAL_OPTIONS = [
  { value: 'friends', label: 'От друзей / знакомых' },
  { value: 'social', label: 'Соцсети / мессенджеры' },
  { value: 'search', label: 'Поиск в интернете' },
  { value: 'club', label: 'Велоклуб / сообщество' },
  { value: 'other', label: 'Другое' },
]

export default function RegisterPage() {
  const { isAuthenticated, loading } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [firstName, setFirstName] = useState('')
  const [referralSource, setReferralSource] = useState('')
  const [referralDetail, setReferralDetail] = useState('')
  const [about, setAbout] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  if (!loading && isAuthenticated) {
    return <Navigate to="/feed/" replace />
  }

  async function onSubmit(e) {
    e.preventDefault()
    setError('')
    if (!referralSource) {
      setError('Укажите, откуда вы узнали о сервисе')
      return
    }
    if (referralSource === 'other' && !referralDetail.trim()) {
      setError('Уточните источник в поле ниже')
      return
    }
    setSubmitting(true)
    try {
      await authApi.register({
        email,
        password,
        first_name: firstName,
        referral_source: referralSource,
        referral_detail: referralDetail,
        about,
      })
      setDone(true)
    } catch (err) {
      setError(err.message || 'Не удалось зарегистрироваться')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto flex min-h-[70vh] max-w-md items-center px-4 py-10">
      <div className="w-full rounded bg-white p-6 shadow-card">
        <div className="mb-4 flex justify-center">
          <img src="/logo.svg" alt="VSRALA" className="h-8 w-auto" />
        </div>
        <h1 className="text-center text-xl font-bold text-ink">Регистрация</h1>
        <div className="mt-4 rounded border border-amber-200 bg-amber-50 px-3 py-3 text-sm text-amber-950">
          <p className="font-semibold">Закрытый бета-тест</p>
          <p className="mt-1 text-amber-900/90">
            Проект в стадии закрытого бета-тестирования. После подтверждения email заявка
            рассматривается администратором — доступ появится только после одобрения.
          </p>
        </div>
        {done ? (
          <div className="mt-6 space-y-4 text-sm text-ink">
            <p>
              Мы отправили письмо на <strong>{email}</strong>. Подтвердите email, затем дождитесь
              одобрения заявки.
            </p>
            <button className="btn-brand w-full" type="button" onClick={() => navigate('/login/')}>
              К входу
            </button>
          </div>
        ) : (
          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            {error && (
              <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                {error}
              </div>
            )}
            <div>
              <label className="field-label" htmlFor="first_name">
                Имя
              </label>
              <input
                id="first_name"
                type="text"
                autoComplete="nickname"
                className="field-input"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="email">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                className="field-input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="field-label" htmlFor="password">
                Пароль
              </label>
              <input
                id="password"
                type="password"
                autoComplete="new-password"
                className="field-input"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="referral_source">
                Откуда узнали о VSRALA
              </label>
              <select
                id="referral_source"
                className="field-input"
                value={referralSource}
                onChange={(e) => setReferralSource(e.target.value)}
                required
              >
                <option value="" disabled>
                  Выберите вариант
                </option>
                {REFERRAL_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="field-label" htmlFor="referral_detail">
                Уточнение{referralSource === 'other' ? ' (обязательно)' : ' (необязательно)'}
              </label>
              <input
                id="referral_detail"
                type="text"
                className="field-input"
                placeholder="Например: Telegram-канал, имя друга…"
                value={referralDetail}
                onChange={(e) => setReferralDetail(e.target.value)}
                required={referralSource === 'other'}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="about">
                Немного о себе
              </label>
              <textarea
                id="about"
                className="field-input min-h-[88px]"
                placeholder="Как катаете, зачем хотите доступ…"
                value={about}
                onChange={(e) => setAbout(e.target.value)}
                maxLength={1000}
              />
            </div>
            <button className="btn-brand w-full" type="submit" disabled={submitting}>
              {submitting && <ButtonSpinner />}
              {submitting ? 'Отправка заявки…' : 'Отправить заявку'}
            </button>
            <p className="text-center text-sm text-ink-muted">
              Уже есть аккаунт?{' '}
              <Link to="/login/" className="text-brand hover:underline">
                Войти
              </Link>
            </p>
          </form>
        )}
      </div>
    </div>
  )
}
