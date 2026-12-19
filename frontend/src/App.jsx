import { useEffect, useState } from 'react'
import { Link, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from './context/useAuth.js'
import DashboardPage from './pages/DashboardPage.jsx'
import EmailVerificationPage from './pages/EmailVerificationPage.jsx'
import BusinessBuyerApplicationPage from './pages/BusinessBuyerApplicationPage.jsx'
import BuyerAccountActivationPage from './pages/BuyerAccountActivationPage.jsx'
import BuyerCartPage from './pages/BuyerCartPage.jsx'
import BuyerLoginPage from './pages/BuyerLoginPage.jsx'
import BuyerOrdersPage from './pages/BuyerOrdersPage.jsx'
import BuyerDeliveryQRPage from './pages/BuyerDeliveryQRPage.jsx'
import BuyerApiIntegrationPage from './pages/BuyerApiIntegrationPage.jsx'
import BusinessBuyersPage from './pages/BusinessBuyersPage.jsx'
import PublicProductDetailPage from './pages/PublicProductDetailPage.jsx'
import CategoriesPage from './pages/CategoriesPage.jsx'
import ForgotPasswordPage from './pages/ForgotPasswordPage.jsx'
import InventoryPage from './pages/InventoryPage.jsx'
import LoginPage from './pages/LoginPage.jsx'
import ModuleNoticePage from './pages/ModuleNoticePage.jsx'
import NotificationsPage from './pages/NotificationsPage.jsx'
import ReportsAnalyticsPage from './pages/ReportsAnalyticsPage.jsx'
import ProductsPage from './pages/ProductsPage.jsx'
import PublicCatalogPage from './pages/PublicCatalogPage.jsx'
import RegisterPage from './pages/RegisterPage.jsx'
import ResetPasswordPage from './pages/ResetPasswordPage.jsx'
import SupplierProfilePage from './pages/SupplierProfilePage.jsx'
import SupplierOrdersPage from './pages/SupplierOrdersPage.jsx'
import SupplierInvitationAcceptPage from './pages/SupplierInvitationAcceptPage.jsx'
import UserManagementPage from './pages/UserManagementPage.jsx'
import { getAdminNotifications, getApiErrorMessage } from './services/api.js'
import './App.css'

const supplierRoles = ['main_supplier_admin', 'supplier_admin', 'supplier_staff']
const supplierAdminRoles = ['main_supplier_admin', 'supplier_admin']

const navigationItems = [
  { to: '/dashboard', label: 'Dashboard', end: true },
  { to: '/supplier-profile', label: 'Supplier Profile' },
  { to: '/business-buyers', label: 'Business Buyers', adminOnly: true },
  { to: '/manage/products', label: 'Product Management' },
  { to: '/categories', label: 'Categories' },
  { to: '/inventory', label: 'Inventory' },
  { to: '/rfq-management', label: 'RFQ Management' },
  { to: '/quotation-management', label: 'Quotation Management' },
  { to: '/purchase-orders', label: 'Purchase Orders' },
  { to: '/dispatch-management', label: 'Dispatch Management' },
  { to: '/delivery-tracking', label: 'Delivery Tracking' },
  { to: '/receiving-confirmations', label: 'Receiving Confirmations' },
  { to: '/communications', label: 'Communications' },
  { to: '/notifications', label: 'Notifications' },
  { to: '/reports-analytics', label: 'Reports & Analytics' },
  { to: '/api-integration', label: 'API Integration', adminOnly: true },
  { to: '/users', label: 'User Management', adminOnly: true },
  { to: '/system-settings', label: 'System Settings', adminOnly: true },
]

const notReadyItems = navigationItems.filter(({ to }) => (
  ![
    '/dashboard',
    '/supplier-profile',
    '/business-buyers',
    '/manage/products',
    '/categories',
    '/inventory',
    '/users',
    '/purchase-orders',
    '/delivery-tracking',
    '/notifications',
    '/reports-analytics',
  ].includes(to)
))

const moduleDescriptions = {
  '/rfq-management': 'Review buyer requests for quotation and track supplier response status.',
  '/quotation-management': 'Prepare quotations from buyer RFQs and manage their validity and responses.',
  '/purchase-orders': 'Review official purchase orders submitted by connected business buyers.',
  '/dispatch-management': 'Record shipment quantities, carriers, and dispatch references.',
  '/delivery-tracking': 'Follow dispatch and delivery status shared with business buyers.',
  '/receiving-confirmations': 'Review buyer-submitted accepted, damaged, and rejected quantities.',
  '/communications': 'Review business communications associated with supplier transactions.',
  '/notifications': 'Review operational alerts for supplier activity.',
  '/reports-analytics': 'Review business performance summaries based on recorded transactions.',
  '/api-integration': 'Configure and review connections with independent buyer systems.',
  '/system-settings': 'Manage supplier workspace preferences and system configuration.',
}

function NavigationIcon({ dashboard = false }) {
  return dashboard ? (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="3.5" y="3.5" width="7" height="7" rx="1.5" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="1.5" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="1.5" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="1.5" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="4" y="4" width="16" height="16" rx="3" />
      <path d="M8 9h8M8 12h8M8 15h5" />
    </svg>
  )
}

function LoadingScreen({ message = 'Checking your sessionâ€¦' }) {
  return <main className="auth-screen"><p className="loading-message">{message}</p></main>
}

function ProtectedRoute({ children, adminOnly = false }) {
  const { user, status, error, refresh } = useAuth()
  const location = useLocation()

  if (status === 'loading') return <LoadingScreen />
  if (status === 'error') {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <h1>Unable to check your session</h1>
          <p className="auth-description">{error}</p>
          <button className="primary-button" type="button" onClick={() => refresh().catch(() => {})}>
            Try again
          </button>
        </section>
      </main>
    )
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />
  if (!supplierRoles.includes(user.role)) {
    return <Navigate to="/shop" replace />
  }
  if (adminOnly && !supplierAdminRoles.includes(user.role)) {
    return <Navigate to="/dashboard" replace />
  }
  return children
}

function GuestRoute({ children }) {
  const { user, status } = useAuth()
  if (status === 'loading') return <LoadingScreen />
  if (user && supplierRoles.includes(user.role)) {
    return <Navigate to="/dashboard" replace />
  }
  return children
}

function AppShell() {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [logoutError, setLogoutError] = useState('')
  const [unreadNotificationCount, setUnreadNotificationCount] = useState(0)

  useEffect(() => {
    if (!supplierAdminRoles.includes(user.role)) {
      setUnreadNotificationCount(0)
      return undefined
    }

    let active = true

    const loadUnreadCount = async () => {
      try {
        const data = await getAdminNotifications()
        if (active) {
          setUnreadNotificationCount(Number(data?.unread_count) || 0)
        }
      } catch {
        // Keep navigation available if notifications cannot be loaded.
      }
    }

    loadUnreadCount()
    const interval = window.setInterval(loadUnreadCount, 30000)

    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [user.role])
  const pageTitle = navigationItems.find((item) => item.to === pathname)?.label || 'Dashboard'

  async function handleLogout() {
    setLogoutError('')
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch (error) {
      setLogoutError(getApiErrorMessage(error))
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Main navigation">
        <Link className="brand" to="/dashboard" aria-label="Supplier Management home">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none">
              <path d="M4 19V9l8-5 8 5v10h-6v-6h-4v6H4Z" />
              <path d="M8 10h.01M12 10h.01M16 10h.01" />
            </svg>
          </span>
          <span className="brand-copy">
            <strong>Supplier</strong>
            <span>MANAGEMENT SYSTEM</span>
          </span>
        </Link>

        <div className="nav-caption">WORKSPACE</div>
        <nav className="primary-nav">
          {navigationItems
            .filter(({ adminOnly, to }) => (
              (!adminOnly || supplierAdminRoles.includes(user.role)) &&
              !(user.role === 'main_supplier_admin' && [
                '/supplier-profile',
                '/communications',
                '/api-integration',
                '/delivery-tracking',
                '/dispatch-management',
                '/quotation-management',
                '/rfq-management',
              ].includes(to))
            ))
            .map(({ to, label, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
              >
                <NavigationIcon dashboard={end} />
                {label}
                {to === '/notifications' && unreadNotificationCount > 0 && (
                  <span
                    className="nav-notification-count"
                    aria-label={`${unreadNotificationCount} unread notifications`}
                  >
                    {unreadNotificationCount > 99 ? '99+' : unreadNotificationCount}
                  </span>
                )}
              </NavLink>
            ))}
        </nav>

        <div className="sidebar-footer">
          <span className="status-dot" aria-hidden="true" />
          <span>
            {user.role === 'main_supplier_admin'
              ? 'Main Supplier Admin'
              : user.role === 'supplier_admin'
                ? 'Supplier administrator'
                : 'Supplier staff'}
          </span>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div>
            <p className="eyebrow">SUPPLIER OPERATIONS</p>
            <h1>{pageTitle}</h1>
          </div>
          <div className="topbar-actions">
            <div className="user-summary">
              <strong>{user.first_name || user.username}</strong>
              <span>{user.email}</span>
            </div>
            <button type="button" className="logout-button" onClick={handleLogout}>Sign out</button>
          </div>
        </header>

        <main className="page-content">
          {logoutError && <p className="form-message error" role="alert">{logoutError}</p>}
          <Outlet />
        </main>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<PublicCatalogPage />} />
      <Route path="/products" element={<PublicCatalogPage />} />
      <Route path="/products/:id" element={<PublicProductDetailPage />} />
      <Route path="/shop" element={<PublicCatalogPage />} />
      <Route path="/buyer/login" element={<BuyerLoginPage />} />
      <Route path="/buyer/activate" element={<BuyerAccountActivationPage />} />
      <Route path="/buyer/cart" element={<BuyerCartPage />} />
      <Route path="/buyer/orders" element={<BuyerOrdersPage />} />
      <Route path="/buyer/delivery/:token" element={<BuyerDeliveryQRPage />} />
      <Route path="/buyer/integration" element={<BuyerApiIntegrationPage />} />
      <Route path="/login" element={<GuestRoute><LoginPage /></GuestRoute>} />
      <Route path="/supplier/register" element={<GuestRoute><RegisterPage /></GuestRoute>} />
      <Route path="/register" element={<BusinessBuyerApplicationPage />} />
      <Route
        path="/supplier/accept-invitation"
        element={<GuestRoute><SupplierInvitationAcceptPage /></GuestRoute>}
      />
      <Route path="/verify-email" element={<EmailVerificationPage />} />
      <Route path="/forgot-password" element={<GuestRoute><ForgotPasswordPage /></GuestRoute>} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/business-buyers/apply" element={<BusinessBuyerApplicationPage />} />
      <Route element={<ProtectedRoute><AppShell /></ProtectedRoute>}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route
          path="users"
          element={<ProtectedRoute adminOnly><UserManagementPage /></ProtectedRoute>}
        />
        <Route path="supplier-profile" element={<SupplierProfilePage />} />
        <Route
          path="business-buyers"
          element={<ProtectedRoute adminOnly><BusinessBuyersPage /></ProtectedRoute>}
        />
        <Route path="/manage/products" element={<ProductsPage />} />
        <Route path="categories" element={<CategoriesPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="purchase-orders" element={<SupplierOrdersPage />} />
        <Route path="order-processing" element={<Navigate to="/purchase-orders" replace />} />
        <Route path="delivery-tracking" element={<SupplierOrdersPage title="Delivery tracking" />} />
        <Route
          path="notifications"
          element={<ProtectedRoute adminOnly><NotificationsPage /></ProtectedRoute>}
        />
        <Route
          path="reports-analytics"
          element={<ProtectedRoute adminOnly><ReportsAnalyticsPage /></ProtectedRoute>}
        />
        {notReadyItems.map(({ to, label, adminOnly }) => (
          <Route
            key={to}
            path={to.slice(1)}
            element={(
              <ProtectedRoute adminOnly={adminOnly}>
                <ModuleNoticePage title={label} description={moduleDescriptions[to]} />
              </ProtectedRoute>
            )}
          />
        ))}
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
