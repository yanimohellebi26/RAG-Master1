import React from 'react'
import { LANG, t } from './i18n.js'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './app/App'
import '@fontsource/andika/latin-400.css'
import '@fontsource/andika/latin-700.css'
import '@fontsource/fira-mono/latin-400.css'
import './styles/index.css'

document.documentElement.lang = LANG
document.title = t(document.title, 'RAG Master 1: answers that cite the course')

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
)
