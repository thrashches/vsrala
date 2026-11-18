import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { authApi } from '../api/endpoints'
import { ButtonSpinner } from '../components/skeletons'

export default function VerifyEmailPage() {
  const [searchParams] = useSearchParams()
  const [error, setError] = useState('')
  const [detail, setDetail] = useState('')
  const [status, setStatus] = useState('loading')

  useEffect(() => {
    const uid = searchParams.get('uid')
    const token = searchParams.get('token')
    if (!uid || !token) {
      setError('В ссылке нет параметров подтверждения')
      setStatus('error')
      return
    }

    let cancelled = false
    ;(async () => {
      try {
        const data = await authApi.verifyEmail(uid, token)
        if (cancelled) return
        setDetail(
          data?.detail ||
            'Email подтверждён. Заявка отправлена администратору — дождитесь одобрения.',
        )
        setStatus('ok')
      } catch (err) {
        if (cancelled) return
        setError(err.message || 'Не удалось подтвердить email')
        setStatus('error')
      }
    })()

    return () => {
      cancelled = true
    }
  }, [searchParams])

  return (
    <div className="mx-auto flex min-h-[70vh] max-w-sm items-center px-4">
      <div className="w-full rounded bg-white p-6 shadow-card text-center">
        <img src="/logo.svg" alt="VSRALA" className="mx-auto mb-4 h-8 w-auto" />
        <h1 className="text-xl font-bold text-ink">Подтверждение email</h1>
        {status === 'loading' && (
          <p className="mt-4 flex items-center justify-center gap-2 text-sm text-ink-muted">
            <ButtonSpinner />
            Проверяем ссылку…
          </p>
        )}
        {status === 'ok' && (
          <div className="mt-4 space-y-4 text-sm text-ink">
            <div className="rounded border border-green-200 bg-green-50 px-3 py-2 text-green-800">
              {detail}
            </div>
            <p className="text-ink-muted">
              Мы напишем на почту, когда администратор одобрит доступ к закрытому бета-тесту.
            </p>
            <Link to="/login/" className="btn-brand inline-flex">
              Ко входу
            </Link>
          </div>
        )}
        {status === 'error' && (
          <div className="mt-4 space-y-4">
            <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
            <Link to="/login/" className="btn-brand inline-flex">
              Ко входу
            </Link>
          </div>
        )}
      </div>
    </div>
  )
}
