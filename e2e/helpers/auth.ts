// The user that the API's Playwright webServer seeds (playwright.config.ts) into
// a throwaway database, and that global.setup.ts signs in.
export const TEST_USER = {
  email: 'e2e-test@qtscout.test',
  password: 'e2e-palavra-passe',
  username: 'e2e-tester',
  name: 'E2E Tester',
  role: 'ADMIN',
}
