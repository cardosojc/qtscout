'use client'

import { Field, LoginForm } from '../form'

// Opened from the one-time link an admin sends: /palavra-passe#<token>.
export default function PasswordPage() {
  return (
    <>
      <h1 className="text-xl font-bold text-gray-900 dark:text-white mb-1">Definir palavra-passe</h1>
      <p className="mb-4 text-sm text-gray-500 dark:text-gray-400">
        Pelo menos 10 caracteres. Depois entra com o seu email e esta palavra-passe.
      </p>
      <LoginForm
        action="/api/auth/password"
        button="Guardar e entrar"
        prepare={(form) => {
          const token = window.location.hash.slice(1)
          if (!token) return 'A ligação está incompleta. Abra-a tal como a recebeu.'
          if (form.get('password') !== form.get('repeat')) return 'As palavras-passe não são iguais.'
          return { token, password: form.get('password') }
        }}
        destination={() => '/'}
      >
        <Field label="Nova palavra-passe" name="password" type="password" minLength={10} maxLength={200} autoComplete="new-password" />
        <Field label="Repita a palavra-passe" name="repeat" type="password" maxLength={200} autoComplete="new-password" />
      </LoginForm>
    </>
  )
}
