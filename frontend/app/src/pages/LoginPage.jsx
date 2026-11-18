import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { ButtonSpinner } from '../components/skeletons'
import { useAuth } from '../hooks/AuthContext'

export default function LoginPage() {
  const { login, isAuthenticated, loading } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const passwordResetOk = !!location.state?.passwordReset

  if (!loading && isAuthenticated) {
    return <Navigate to={location.state?.from?.pathname || '/feed/'} replace />
  }

  async function onSubmit(e) {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await login(email, password)
      navigate(location.state?.from?.pathname || '/feed/', { replace: true })
    } catch (err) {
      setError(err.message || 'Неверный email или пароль')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto flex min-h-[70vh] max-w-sm items-center px-4">
      <div className="w-full rounded bg-white p-6 shadow-card">
        <div className="mb-4 flex justify-center">
          <img src="/logo.svg" alt="VSRALA" className="h-8 w-auto" />
        </div>
        <h1 className="text-center text-xl font-bold text-ink">Вход в VSRALA</h1>
        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          {passwordResetOk && (
            <div className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-800">
              Пароль обновлён. Войдите с новым паролем.
            </div>
          )}
          {error && (
            <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          )}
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
              autoComplete="current-password"
              className="field-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <button className="btn-brand w-full" type="submit" disabled={submitting}>
            {submitting && <ButtonSpinner />}
            {submitting ? 'Вход…' : 'Войти'}
          </button>
          <div className="flex flex-col gap-2 text-center text-sm text-ink-muted">
            <Link to="/forgot-password/" className="text-brand hover:underline">
              Забыли пароль?
            </Link>
            <p>
              Нет аккаунта?{' '}
              <Link to="/register/" className="text-brand hover:underline">
                Регистрация
              </Link>
            </p>
          </div>
        </form>
      </div>
    </div>
  )
}
