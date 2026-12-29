import { useEffect } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import i18n from './i18n'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'
import Alerts from './pages/Alerts'
import Checkout from './pages/Checkout'
import Dashboard from './pages/Dashboard'
import Discovery from './pages/Discovery'
import Landing from './pages/Landing'
import ForgotPassword from './pages/ForgotPassword'
import Legal from './pages/Legal'
import Login from './pages/Login'
import ResetPassword from './pages/ResetPassword'
import Education from './pages/Education'
import KYC from './pages/KYC'
import Market from './pages/Market'
import ModuleDetail from './pages/ModuleDetail'
import NewOrder from './pages/NewOrder'
import OAuthGoogleCallback from './pages/OAuthGoogleCallback'
import News from './pages/News'
import Portfolio from './pages/Portfolio'
import Register from './pages/Register'
import Reports from './pages/Reports'
import Settings from './pages/Settings'
import TickerDetail from './pages/TickerDetail'
import Watchlist from './pages/Watchlist'
import Glossary from './pages/Glossary'
import About from './pages/About'
import Contact from './pages/Contact'
import AdminUsers from './pages/AdminUsers'
import { useAuthStore } from './store/auth'

function App() {
  // On app boot, try to exchange the persisted refresh token for a fresh
  // access token and load the user profile. Runs once.
  useEffect(() => {
    void useAuthStore.getState().hydrate()
  }, [])

  // Sync UI language to the authenticated user's saved preference. Runs every
  // time the user changes (login / profile reload) and aligns i18next with
  // `user.language` so the interface flips without a refresh.
  const userLanguage = useAuthStore((s) => s.user?.language)
  useEffect(() => {
    if (userLanguage && userLanguage !== i18n.language) {
      void i18n.changeLanguage(userLanguage)
    }
  }, [userLanguage])

  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/about" element={<About />} />
      <Route path="/contact" element={<Contact />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/auth/google/callback" element={<OAuthGoogleCallback />} />
      <Route path="/legal" element={<Legal />} />
      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/portfolio" element={<Portfolio />} />
        <Route path="/market" element={<Market />} />
        <Route path="/discovery" element={<Discovery />} />
        <Route path="/market/tickers/:symbol" element={<TickerDetail />} />
        <Route path="/watchlist" element={<Watchlist />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/news" element={<News />} />
        <Route path="/orders/new" element={<NewOrder />} />
        <Route path="/education" element={<Education />} />
        <Route path="/education/glossary" element={<Glossary />} />
        <Route path="/education/glossary/:slug" element={<Glossary />} />
        <Route path="/education/:slug" element={<ModuleDetail />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/kyc" element={<KYC />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/checkout" element={<Checkout />} />
        <Route path="/admin/users" element={<AdminUsers />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App
