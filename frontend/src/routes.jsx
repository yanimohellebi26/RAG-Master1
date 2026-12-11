/**
 * Routes -- Central route definitions.
 *
 * To add a new page:
 *   1. Create a component in src/pages/
 *   2. Import it here
 *   3. Add a <Route> below
 *   4. Add a <NavLink> in Layout.jsx
 */

import React from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Layout from './app/components/layout/Layout'
import ChatPage from './pages/ChatPage'
import EvaluationPage from './pages/EvaluationPage'
import YouTubePage from './pages/YouTubePage'
import GoogleDrivePage from './pages/GoogleDrivePage'
import GmailPage from './pages/GmailPage'
import { DEMO_OFFLINE } from './demo/flags'

export default function AppRoutes() {
  return (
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
  )
}
