import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { authApi } from '../api/endpoints'
import { ButtonSpinner } from '../components/skeletons'
import { useAuth } from '../hooks/AuthContext'

export default function ForgotPasswordPage() {
  const { isAuthenticated, loading } = useAuth()
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  if (!loading && isAuthenticated) {
    return <Navigate to="/feed/" replace />
  }

  async function onSubmit(e) {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await authApi.passwordReset(email)
      setDone(true)
    } catch (err) {
      setError(err.message || 'Не удалось отправить письмо')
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
        <h1 className="text-center text-xl font-bold text-ink">Сброс пароля</h1>
        {done ? (
          <div className="mt-6 space-y-4 text-sm text-ink">
            <p>
              Если аккаунт с адресом <strong>{email}</strong> существует, мы отправили ссылку для
              сброса пароля.
            </p>
            <Link to="/login/" className="btn-brand inline-flex w-full justify-center">
              К входу
            </Link>
          </div>
        ) : (
          <form onSubmit={onSubmit} className="mt-6 space-y-4">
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
            <button className="btn-brand w-full" type="submit" disabled={submitting}>
              {submitting && <ButtonSpinner />}
              {submitting ? 'Отправка…' : 'Отправить ссылку'}
            </button>
            <p className="text-center text-sm text-ink-muted">
              <Link to="/login/" className="text-brand hover:underline">
                Назад ко входу
              </Link>
            </p>
          </form>
        )}
      </div>
    </div>
  )
}
