import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react-swc'

// VITE_BASE is "/RackReader/" for GitHub Pages; the service serves the app from "/".
export default defineConfig({
  plugins: [react()],
  base: process.env.VITE_BASE || '/',
})
