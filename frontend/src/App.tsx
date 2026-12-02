import { lazy, Suspense } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router'
import { AppShell } from './components/AppShell'
import { Skeleton } from './components/ui'
import Today from './pages/Today'

const SignalDetail = lazy(() => import('./pages/SignalDetail'))
const Stats = lazy(() => import('./pages/Stats'))
const Settings = lazy(() => import('./pages/Settings'))

const wrap = (el: React.ReactNode) => <Suspense fallback={<Skeleton className="h-96" />}>{el}</Suspense>

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<Today />} />
          <Route path="/semnal/:id" element={wrap(<SignalDetail />)} />
          <Route path="/statistici" element={wrap(<Stats />)} />
          <Route path="/setari" element={wrap(<Settings />)} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
