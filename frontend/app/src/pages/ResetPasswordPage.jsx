import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { authApi } from '../api/endpoints'
import { ButtonSpinner } from '../components/skeletons'

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const uid = searchParams.get('uid') || ''
  const token = searchParams.get('token') || ''
  const [password, setPassword] = useState('')
  const [password2, setPassword2] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const missing = !uid || !token

  async function onSubmit(e) {
    e.preventDefault()
    setError('')
    if (password !== password2) {
      setError('Пароли не совпадают')
      return
    }
    setSubmitting(true)
    try {
      await authApi.passwordResetConfirm({
        uid,
        token,
        new_password: password,
      })
      navigate('/login/', { replace: true, state: { passwordReset: true } })
    } catch (err) {
      setError(err.message || 'Не удалось обновить пароль')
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
        <h1 className="text-center text-xl font-bold text-ink">Новый пароль</h1>
        {missing ? (
          <div className="mt-6 space-y-4">
            <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              Ссылка неполная или повреждена.
            </div>
            <Link to="/forgot-password/" className="btn-brand inline-flex w-full justify-center">
              Запросить новую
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
              <label className="field-label" htmlFor="password">
                Новый пароль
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
              <label className="field-label" htmlFor="password2">
                Повтор пароля
              </label>
              <input
                id="password2"
                type="password"
                autoComplete="new-password"
                className="field-input"
                value={password2}
                onChange={(e) => setPassword2(e.target.value)}
                required
                minLength={8}
              />
            </div>
            <button className="btn-brand w-full" type="submit" disabled={submitting}>
              {submitting && <ButtonSpinner />}
              {submitting ? 'Сохранение…' : 'Сохранить пароль'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
