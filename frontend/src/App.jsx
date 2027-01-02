import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { GuestOnlyRoute, ProtectedRoute } from './components/common/RouteGuards'
import { AuthProvider } from './context/AuthContext'
import AppLayout from './layouts/AppLayout'
import AuthLayout from './layouts/AuthLayout'
import DashboardPage from './pages/Dashboard/DashboardPage'
import EmailDetectionPage from './pages/EmailDetection/EmailDetectionPage'
import HistoryPage from './pages/History/HistoryPage'
import LoginPage from './pages/Login/LoginPage'
import MessageDetectionPage from './pages/MessageDetection/MessageDetectionPage'
import NotFoundPage from './pages/NotFoundPage'
import ProfilePage from './pages/Profile/ProfilePage'
import AnnotationDashboardPage from './pages/Annotations/AnnotationDashboardPage'
import RegisterPage from './pages/Register/RegisterPage'
import ResultsPage from './pages/Results/ResultsPage'
import URLDetectionPage from './pages/URLDetection/URLDetectionPage'
import { ROUTES } from './utils/constants'

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<GuestOnlyRoute />}>
            <Route element={<AuthLayout />}>
              <Route path={ROUTES.LOGIN} element={<LoginPage />} />
              <Route path={ROUTES.REGISTER} element={<RegisterPage />} />
            </Route>
          </Route>

          <Route element={<ProtectedRoute />}>
            <Route element={<AppLayout />}>
              <Route path={ROUTES.HOME} element={<Navigate to={ROUTES.DASHBOARD} replace />} />
              <Route path={ROUTES.DASHBOARD} element={<DashboardPage />} />
              <Route path={ROUTES.DETECT_EMAIL} element={<EmailDetectionPage />} />
              <Route path={ROUTES.DETECT_MESSAGE} element={<MessageDetectionPage />} />
              <Route path={ROUTES.DETECT_URL} element={<URLDetectionPage />} />
              <Route path={ROUTES.RESULTS} element={<ResultsPage />} />
              <Route path={ROUTES.HISTORY} element={<HistoryPage />} />
              <Route path={ROUTES.PROFILE} element={<ProfilePage />} />
              <Route path={ROUTES.ANNOTATIONS} element={<AnnotationDashboardPage />} />
            </Route>
          </Route>

          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App
