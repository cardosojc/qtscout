import { test, expect, type Page } from '@playwright/test'
import { TEST_USER } from '../helpers/auth'

const signedOut = { cookies: [], origins: [] }

async function signIn(page: Page, email: string, password: string) {
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Palavra-passe').fill(password)
  await page.getByRole('button', { name: 'Entrar' }).click()
}

test.describe('Login', () => {
  test('goes back to the page asked for, and signs out', async ({ browser }) => {
    const page = await (await browser.newContext({ storageState: signedOut })).newPage()
    await page.goto('/membros?x=1')
    await page.waitForURL('**/entrar?next=*')
    await signIn(page, TEST_USER.email, 'palavra-passe errada')
    await expect(page.getByText('Email ou palavra-passe incorretos')).toBeVisible()
    await signIn(page, TEST_USER.email, TEST_USER.password)
    await page.waitForURL('**/membros?x=1')
    await page.getByRole('button', { name: 'Sair' }).filter({ visible: true }).click()
    await page.waitForURL('**/entrar')
    await page.goto('/meetings')
    await page.waitForURL('**/entrar?next=*')
  })

  test('does not leave the site after signing in', async ({ browser }) => {
    const page = await (await browser.newContext({ storageState: signedOut })).newPage()
    await page.goto('/entrar?next=//example.com/x')
    await signIn(page, TEST_USER.email, TEST_USER.password)
    await page.waitForURL('http://localhost:3000/meetings')
  })

  test('a new user sets the password with the link', async ({ page, browser }) => {
    const name = `Novo ${Date.now()}`
    const email = `novo-${Date.now()}@qtscout.test`
    await page.goto('/settings/users')
    await page.getByLabel('Nome', { exact: true }).fill(name)
    await page.getByLabel('Nome de utilizador').fill(`novo-${Date.now()}`)
    await page.getByLabel('Email').fill(email)
    await page.getByRole('button', { name: 'Adicionar' }).click()
    const link = await page.getByLabel('Ligação para definir a palavra-passe').inputValue()

    const other = await (await browser.newContext({ storageState: signedOut })).newPage()
    await other.goto(link)
    await other.getByLabel('Nova palavra-passe').fill('palavra-passe nova')
    await other.getByLabel('Repita a palavra-passe').fill('outra diferente')
    await other.getByRole('button', { name: 'Guardar e entrar' }).click()
    await expect(other.getByText('não são iguais')).toBeVisible()
    await other.getByLabel('Repita a palavra-passe').fill('palavra-passe nova')
    await other.getByRole('button', { name: 'Guardar e entrar' }).click()
    await other.waitForURL('**/meetings')
    await expect(other.getByText(name).filter({ visible: true })).toBeVisible()
  })
})
