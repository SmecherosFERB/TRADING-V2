import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router'
import { AppShell } from './components/AppShell'
import { Skeleton } from './components/ui'
import NotFound from './pages/NotFound'
import Today from './pages/Today'

const SignalDetail = lazy(() => import('./pages/SignalDetail'))
const Stats = lazy(() => import('./pages/Stats'))
const Positions = lazy(() => import('./pages/Positions'))
const Trial = lazy(() => import('./pages/Trial'))
const Look = lazy(() => import('./pages/Look'))
const Admin = lazy(() => import('./pages/Admin'))
const CryptoPro = lazy(() => import('./pages/CryptoPro'))

const wrap = (el: React.ReactNode) => <Suspense fallback={<Skeleton className="h-96" />}>{el}</Suspense>

/** The News page became a part of Look up: old links and bookmarks still open. */
function OldNews() {
  return <Navigate to={`/look${useLocation().search}`} replace />
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<Today />} />
          <Route path="/signal/:id" element={wrap(<SignalDetail />)} />
          <Route path="/positions" element={wrap(<Positions />)} />
          <Route path="/trial" element={wrap(<Trial />)} />
          <Route path="/look" element={wrap(<Look />)} />
          <Route path="/news" element={<OldNews />} />
          <Route path="/stats" element={wrap(<Stats />)} />
          <Route path="/settings" element={<Navigate to="/admin?tab=account" replace />} />
          <Route path="/admin" element={wrap(<Admin />)} />
          <Route path="*" element={<NotFound />} />
          <Route path="/pro" element={wrap(<CryptoPro />)} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
