import { type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuthStore } from '../store/auth'

interface Props {
  children: ReactNode
}

/**
 * Wraps routes that require an authenticated user. While the store is
 * hydrating (exchanging a stored refresh token for a fresh session),
 * renders nothing so we don't flash the login screen for already-logged-in
 * users.
 */
function ProtectedRoute({ children }: Props) {
  const location = useLocation()
  const hydrated = useAuthStore((s) => s.hydrated)
  const status = useAuthStore((s) => s.status)
  const user = useAuthStore((s) => s.user)

  if (!hydrated) return null // brief blank — avoid flicker

  if (status !== 'authenticated' || !user) {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return <>{children}</>
}

export default ProtectedRoute
