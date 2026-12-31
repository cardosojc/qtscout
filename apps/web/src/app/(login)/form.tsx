'use client'

import { useState } from 'react'
import { apiFetch } from '@/lib/api-client'

type FieldProps = React.InputHTMLAttributes<HTMLInputElement> & { label: string; name: string }

export function Field({ label, ...props }: FieldProps) {
  return (
    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">
      {label}
      <input
        required
        {...props}
        className="mt-1 w-full text-base font-normal border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-2 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
      />
    </label>
  )
}

/** Posts the fields to the API; `prepare` may refuse them with a message. */
export function LoginForm(props: {
  action: string
  button: string
  prepare: (form: FormData) => Record<string, unknown> | string
  destination: () => string
  children: React.ReactNode
}) {
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const body = props.prepare(new FormData(e.currentTarget))
    if (typeof body === 'string') return setError(body)
    setError(null)
    setSending(true)
    try {
      const res = await apiFetch(props.action, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (res.ok) {
        // A full page load, so that the app starts with the new session.
        window.location.replace(props.destination())
        return
      }
      const data = await res.json().catch(() => null)
      setError(data?.error ?? 'Não foi possível entrar. Tente novamente.')
    } catch {
      setError('Sem ligação ao servidor. Tente novamente.')
    }
    setSending(false)
  }

  return (
    <form method="post" onSubmit={submit} className="space-y-4">
      {props.children}
      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={sending}
        className="w-full px-4 py-2 font-medium rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {sending ? 'Um momento...' : props.button}
      </button>
    </form>
  )
}
