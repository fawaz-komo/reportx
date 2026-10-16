import React from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/dm-sans'
import '@fontsource-variable/space-grotesk'
import App from './App'
import { initTheme } from './lib/theme'
import './theme.css'
import './styles.css'
import './app.css'

initTheme()

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
