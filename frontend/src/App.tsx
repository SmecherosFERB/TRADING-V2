import { BrowserRouter, Route, Routes } from 'react-router'
import { AppShell } from './components/AppShell'
import Today from './pages/Today'
import SignalDetail from './pages/SignalDetail'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<Today />} />
          <Route path="/semnal/:id" element={<SignalDetail />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
