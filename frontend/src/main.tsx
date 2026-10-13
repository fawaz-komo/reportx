import React from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/dm-sans'
import '@fontsource-variable/space-grotesk'
import App from './App'
import './styles.css'
import './app.css'

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
