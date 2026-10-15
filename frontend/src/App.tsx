import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClientProvider } from '@tanstack/react-query'
import { makeQueryClient } from './api/hooks'
import { ActiveAssessmentProvider } from './auth/ActiveAssessment'
import { AuthProvider, useAuth } from './auth/AuthContext'
import Layout from './components/Layout'
import { ToastProvider } from './components/toast'
import { ErrorState, Spinner } from './components/ui'
import Login from './pages/Login'
import AuthCallback from './pages/AuthCallback'
import Overview from './pages/Overview'
import Assessments from './pages/Assessments'
import Findings from './pages/Findings'
import FindingDetailPage from './pages/FindingDetail'
import EvidencePage from './pages/Evidence'
import EvidenceDetailPage from './pages/EvidenceDetail'
import Assets from './pages/Assets'
import AssetDetailPage from './pages/AssetDetail'
import Notes from './pages/Notes'
import Reports from './pages/Reports'
import ReportDetailPage from './pages/ReportDetail'
import Settings from './pages/Settings'
import NotFound from './pages/NotFound'

// Cytoscape is large, so the graph page is loaded on demand.
const GraphPage = lazy(() => import('./pages/Graph'))
const queryClient = makeQueryClient()

function Protected() {
  const { status, error, retry } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <div className="boot"><Spinner label="Connecting to ReportX" /></div>
  if (status === 'error') return <div className="boot"><ErrorState error={error} onRetry={retry} title="Could not restore your session" /></div>
  if (status === 'anon') return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <ActiveAssessmentProvider><Layout /></ActiveAssessmentProvider>
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ToastProvider>
          <AuthProvider>
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route path="/auth/callback" element={<AuthCallback />} />
              <Route element={<Protected />}>
                <Route index element={<Overview />} />
                <Route path="assessments" element={<Assessments />} />
                <Route path="assessments/:id" element={<Assessments />} />
                <Route path="graph" element={<Suspense fallback={<Spinner label="Loading graph" />}><GraphPage /></Suspense>} />
                <Route path="findings" element={<Findings />} />
                <Route path="findings/:id" element={<FindingDetailPage />} />
                <Route path="evidence" element={<EvidencePage />} />
                <Route path="evidence/:id" element={<EvidenceDetailPage />} />
                <Route path="assets" element={<Assets />} />
                <Route path="assets/:id" element={<AssetDetailPage />} />
                <Route path="notes" element={<Notes />} />
                <Route path="reports" element={<Reports />} />
                <Route path="reports/:id" element={<ReportDetailPage />} />
                <Route path="settings" element={<Settings />} />
                <Route path="*" element={<NotFound />} />
              </Route>
            </Routes>
          </AuthProvider>
        </ToastProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
