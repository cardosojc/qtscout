'use client'

import { Field, LoginForm } from '../form'

/** Where `?next=` points, if it's a page of this site. */
function nextPage(): string {
  const next = new URLSearchParams(window.location.search).get('next')
  if (!next) return '/'
  try {
    const url = new URL(next, window.location.origin)
    return url.origin === window.location.origin ? url.pathname + url.search : '/'
  } catch {
    return '/'
  }
}

export default function LoginPage() {
  return (
    <>
      <h1 className="text-xl font-bold text-gray-900 dark:text-white mb-4">Entrar</h1>
      <LoginForm
        action="/api/auth/login"
        button="Entrar"
        prepare={(form) => ({ email: form.get('email'), password: form.get('password') })}
        destination={nextPage}
      >
        <Field label="Email" name="email" type="email" autoComplete="username" autoFocus />
        <Field label="Palavra-passe" name="password" type="password" autoComplete="current-password" />
      </LoginForm>
      <p className="mt-4 text-sm text-gray-500 dark:text-gray-400">
        Esqueceu-se da palavra-passe? Peça uma nova ligação a um administrador.
      </p>
    </>
  )
}
