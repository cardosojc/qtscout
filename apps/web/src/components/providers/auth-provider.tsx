'use client'
import { apiFetch } from '@/lib/api-client'

import { createContext, useContext, useEffect, useState } from 'react'
import type { SessionUser } from '@/lib/api-schemas'

// Loads the signed-in user. Without a session, `apiFetch` goes to the login
// page (/entrar), which loads the app again once signed in.
type AuthContextType = {
  user: SessionUser | null
  loading: boolean
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  loading: true,
  signOut: async () => {},
})

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    apiFetch('/api/auth/profile')
      .then(async (response) => {
        if (cancelled) return
        setUser(response.ok ? await response.json() : null)
      })
      .catch(() => {
        if (!cancelled) setUser(null)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const signOut = async () => {
    await apiFetch('/api/auth/logout', { method: 'POST' })
    // A full page load on purpose: it clears the data cached in memory.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign('/entrar')
  }

  return <AuthContext.Provider value={{ user, loading, signOut }}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)
