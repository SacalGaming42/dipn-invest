import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { useTheme } from '../hooks/useTheme'
import AiChatWidget from './AiChatWidget'
import Masthead from './Masthead'
import Sidebar from './Sidebar'

function Layout() {
  // useTheme handles the hydration sync — instantiating it here makes the
  // logged-in path keep theme aligned with the server.
  useTheme()

  const location = useLocation()
  const [sidebarOpen, setSidebarOpen] = useState(false)

  // Auto-close drawer on route change.
  useEffect(() => {
    setSidebarOpen(false)
  }, [location.pathname])

  return (
    <>
      <Masthead onOpenSidebar={() => setSidebarOpen(true)} />
      <div className="shell">
        <Sidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />
        {sidebarOpen && (
          <div
            className="sidebar-backdrop is-open"
            aria-hidden="true"
            onClick={() => setSidebarOpen(false)}
          />
        )}
        <main className="main" role="main">
          <Outlet />
        </main>
      </div>
      <footer className="app-footer">
        <span>© {new Date().getFullYear()} DIPN&amp;Invest</span>
        <nav aria-label="Footer">
          <Link to="/about">Despre noi</Link>
          <Link to="/contact">Contact</Link>
          <Link to="/contact">Suport</Link>
        </nav>
      </footer>
      <AiChatWidget />
    </>
  )
}

export default Layout
