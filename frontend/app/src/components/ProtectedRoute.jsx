import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../hooks/AuthContext'
import AppShell from './AppShell'
import { AppShellSkeleton } from './skeletons'

export default function ProtectedRoute() {
  const { token, user, loading } = useAuth()
  const location = useLocation()

  if (loading) {
    return <AppShellSkeleton />
  }

  if (!token || !user) {
    return <Navigate to="/login/" replace state={{ from: location }} />
  }

  return (
    <AppShell>
      <main>
        <Outlet />
      </main>
    </AppShell>
  )
}
