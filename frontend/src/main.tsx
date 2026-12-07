import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import SessionGate from './SessionGate.tsx'

import OwnerActivation from './OwnerActivation.tsx'

const invitationToken = new URLSearchParams(window.location.hash.slice(1)).get('invite')

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {invitationToken ? <OwnerActivation token={invitationToken} /> : <SessionGate />}
  </StrictMode>,
)
