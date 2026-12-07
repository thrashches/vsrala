import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import PageContainer from './components/PageContainer'
import ProtectedRoute from './components/ProtectedRoute'
import { AuthProvider } from './hooks/AuthContext'
import ActivityDetailPage from './pages/ActivityDetailPage'
import ActivityEditPage from './pages/ActivityEditPage'
import ActivityUploadPage from './pages/ActivityUploadPage'
import ChangelogPage from './pages/ChangelogPage'
import FeedPage from './pages/FeedPage'
import FollowRequestsPage from './pages/FollowRequestsPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import LoginPage from './pages/LoginPage'
import PeopleListPage from './pages/PeopleListPage'
import PeopleSearchPage from './pages/PeopleSearchPage'
import ProfilePage from './pages/ProfilePage'
import RegisterPage from './pages/RegisterPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import RouteDetailPage from './pages/RouteDetailPage'
import RouteEditPage from './pages/RouteEditPage'
import RouteFromActivityPage from './pages/RouteFromActivityPage'
import RouteUploadPage from './pages/RouteUploadPage'
import RoutesListPage from './pages/RoutesListPage'
import SettingsPage from './pages/SettingsPage'
import VerifyEmailPage from './pages/VerifyEmailPage'

const StatsPage = lazy(() => import('./pages/StatsPage'))
const CalendarPage = lazy(() => import('./pages/CalendarPage'))
const CalendarMonthPage = lazy(() => import('./pages/CalendarMonthPage'))
const PlanPage = lazy(() => import('./pages/PlanPage'))
const WorkoutsLibraryPage = lazy(() => import('./pages/WorkoutsLibraryPage'))
const WorkoutEditorPage = lazy(() => import('./pages/WorkoutEditorPage'))

function LazyPage({ children }) {
  return (
    <Suspense
      fallback={
        <PageContainer variant="calendar" className="py-6 text-sm text-ink-muted">
          Загрузка…
        </PageContainer>
      }
    >
      {children}
    </Suspense>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login/" element={<LoginPage />} />
          <Route path="/register/" element={<RegisterPage />} />
          <Route path="/verify-email/" element={<VerifyEmailPage />} />
          <Route path="/forgot-password/" element={<ForgotPasswordPage />} />
          <Route path="/reset-password/" element={<ResetPasswordPage />} />
          <Route path="/changelog/" element={<ChangelogPage />} />
          <Route element={<ProtectedRoute />}>
            <Route path="/feed/" element={<FeedPage scope="feed" />} />
            <Route path="/activities/my/" element={<FeedPage scope="mine" />} />
            <Route path="/activities/upload/" element={<ActivityUploadPage />} />
            <Route path="/activities/:id/" element={<ActivityDetailPage />} />
            <Route path="/activities/:id/edit/" element={<ActivityEditPage />} />
            <Route path="/people/" element={<PeopleSearchPage />} />
            <Route path="/people/following/" element={<PeopleListPage mode="following" />} />
            <Route path="/people/followers/" element={<PeopleListPage mode="followers" />} />
            <Route path="/people/requests/" element={<FollowRequestsPage />} />
            <Route path="/people/:id/" element={<ProfilePage />} />
            <Route path="/people/:id/following/" element={<PeopleListPage mode="following" />} />
            <Route path="/people/:id/followers/" element={<PeopleListPage mode="followers" />} />
            <Route path="/routes/" element={<RoutesListPage />} />
            <Route path="/routes/upload/" element={<RouteUploadPage />} />
            <Route path="/routes/from-activity/:activityId/" element={<RouteFromActivityPage />} />
            <Route path="/routes/:id/" element={<RouteDetailPage />} />
            <Route path="/routes/:id/edit/" element={<RouteEditPage />} />
            <Route
              path="/plan/"
              element={
                <LazyPage>
                  <PlanPage />
                </LazyPage>
              }
            />
            <Route
              path="/plan/workouts/new/"
              element={
                <LazyPage>
                  <WorkoutEditorPage mode="planned-new" />
                </LazyPage>
              }
            />
            <Route
              path="/plan/workouts/:id/"
              element={
                <LazyPage>
                  <WorkoutEditorPage mode="planned" />
                </LazyPage>
              }
            />
            <Route
              path="/workouts/"
              element={
                <LazyPage>
                  <WorkoutsLibraryPage />
                </LazyPage>
              }
            />
            <Route
              path="/workouts/new/"
              element={
                <LazyPage>
                  <WorkoutEditorPage mode="library" />
                </LazyPage>
              }
            />
            <Route
              path="/workouts/:id/"
              element={
                <LazyPage>
                  <WorkoutEditorPage mode="library" />
                </LazyPage>
              }
            />
            <Route
              path="/calendar/"
              element={
                <LazyPage>
                  <CalendarPage />
                </LazyPage>
              }
            />
            <Route
              path="/calendar/:year/:month/"
              element={
                <LazyPage>
                  <CalendarMonthPage />
                </LazyPage>
              }
            />
            <Route
              path="/stats/"
              element={
                <Suspense
                  fallback={
                    <PageContainer variant="stats" className="py-6 text-sm text-ink-muted">
                      Загрузка…
                    </PageContainer>
                  }
                >
                  <StatsPage />
                </Suspense>
              }
            />
            <Route path="/settings/" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/feed/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
