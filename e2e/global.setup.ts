import { test as setup } from '@playwright/test'
import { TEST_USER } from './helpers/auth'

// The test user (ADMIN) and the meeting types are seeded by the API's webServer
// command (apps/api/scripts/local_db.py --seed) into a throwaway database.
setup('sign in as the test user', async ({ page }) => {
  await page.goto('/')
  await page.waitForURL('**/entrar?next=*', { timeout: 30_000 })
  await page.getByLabel('Email').fill(TEST_USER.email)
  await page.getByLabel('Palavra-passe').fill(TEST_USER.password)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await page.waitForURL('**/meetings', { timeout: 30_000 })
  await page.getByRole('link', { name: 'Reuniões' }).first().waitFor({ timeout: 15_000 })

  await page.context().storageState({ path: '.auth/user.json' })
})
