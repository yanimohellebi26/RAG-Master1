/**
 * Routes -- Central route definitions.
 *
 * To add a new page:
 *   1. Create a component in src/pages/
 *   2. Load it here with lazy()
 *   3. Add a <Route> below
 *   4. Add it to LINKS in Layout.jsx
 */

import React, { lazy, Suspense } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Layout from './app/components/layout/Layout'
import ChatPage from './pages/ChatPage'
import { DEMO_OFFLINE } from './demo/flags'

const EvaluationPage = lazy(() => import('./pages/EvaluationPage'))
const YouTubePage = lazy(() => import('./pages/YouTubePage'))
const GoogleDrivePage = lazy(() => import('./pages/GoogleDrivePage'))
const GmailPage = lazy(() => import('./pages/GmailPage'))

export default function AppRoutes() {
  return (
    <Suspense fallback={null}>
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<ChatPage />} />
        <Route path="evaluation" element={<EvaluationPage />} />
        {DEMO_OFFLINE ? (
          // Demo hors ligne : YouTube, Drive et Gmail demandent un serveur.
          <Route path="*" element={<Navigate to="/" replace />} />
        ) : (
          <>
            <Route path="youtube" element={<YouTubePage />} />
            <Route path="gdrive" element={<GoogleDrivePage />} />
            <Route path="gmail" element={<GmailPage />} />
          </>
        )}
      </Route>
    </Routes>
    </Suspense>
  )
}
