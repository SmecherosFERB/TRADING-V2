import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import './index.css'
import App from './App'
import { ToastProvider } from './components/Toast'

const qc = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } } })

// The app was updated while this page stayed open: its next page's file is gone. Load the new version, once a minute at most.
window.addEventListener('vite:preloadError', (e) => {
  const last = Number(sessionStorage.getItem('tv2-reloaded') ?? 0)
  if (Date.now() - last < 60_000) return
  e.preventDefault()
  sessionStorage.setItem('tv2-reloaded', String(Date.now()))
  location.reload()
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <App />
        </ToastProvider>
      </QueryClientProvider>
    </MotionConfig>
  </StrictMode>,
)
