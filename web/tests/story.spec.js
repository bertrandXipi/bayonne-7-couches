import { test, expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const errors = (page) => {
  const list = []
  page.on('pageerror', (e) => list.push(e.message))
  page.on('console', (m) => { if (m.type() === 'error') list.push(m.text()) })
  return list
}

test('le récit se charge avec ses 7 couches et sans erreur', async ({ page }) => {
  const errs = errors(page)
  await page.goto('./')
  await expect(page.locator('h1')).toHaveText('Bayonne en 7 couches')
  await expect(page.locator('section.step')).toHaveCount(13)
  for (const L of ['fond', 'voirie', 'sols', 'bati', 'verdure', 'transports', 'risques']) {
    await expect(page.locator(`#couche-${L} .big`)).not.toHaveText(/—|NaN|undefined/)
  }
  await page.mouse.wheel(0, 200)
  await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 60000 })
  await expect(page.locator('#stage canvas')).toHaveCount(1)
  expect(errs).toEqual([])
})

test('la pile suit le défilement et le clavier', async ({ page }) => {
  await page.goto('./')
  await page.keyboard.press('Tab')
  await expect(page.locator('#skip-link')).toBeFocused()
  await page.locator('#couche-sols').scrollIntoViewIfNeeded()
  await page.evaluate(() => document.getElementById('couche-sols').scrollIntoView({ block: 'center', behavior: 'instant' }))
  await expect(page.locator('#pile a[aria-current="step"]')).toHaveAttribute('data-target', 'sols')
})

test('bascule accessibilité 10 min', async ({ page }) => {
  await page.goto('./')
  const b = page.locator('[data-acces="a"]')
  await b.scrollIntoViewIfNeeded()
  await b.click()
  await expect(b).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('[data-acces="q"]')).toHaveAttribute('aria-pressed', 'false')
})

for (const [lang, h1] of [['en', 'Bayonne in 7 layers'], ['es', 'Bayonne en 7 capas']]) {
  test(`langue ${lang}`, async ({ page }) => {
    await page.goto(`./?lang=${lang}`)
    await expect(page.locator('h1')).toHaveText(h1)
    await expect(page.locator('html')).toHaveAttribute('lang', lang)
  })
}

test('générateur : changer de ville', async ({ page }) => {
  await page.goto('./')
  await page.locator('#ville').selectOption('pau')
  await expect(page).toHaveURL(/ville=pau/)
  await expect(page.locator('h1')).toHaveText('Pau en 7 couches')
  await expect(page.locator('#compare tbody tr')).toHaveCount(4)
})

test('accessibilité axe : aucune violation grave', async ({ page }) => {
  await page.goto('./')
  await page.waitForSelector('#methode')
  const r = await new AxeBuilder({ page }).exclude('#stage').analyze()
  const bad = r.violations.filter((v) => ['serious', 'critical'].includes(v.impact))
  expect(bad.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' | ')}`)).toEqual([])
})

test('pas de défilement horizontal', async ({ page }) => {
  await page.goto('./')
  await page.waitForSelector('#methode')
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(over).toBeLessThanOrEqual(0)
})

test('affiche et carrousel téléchargeables', async ({ page, request }) => {
  await page.goto('./')
  const a = page.locator('#downloads a').first()
  await expect(a).toHaveAttribute('href', /affiche-A2\.pdf$/)
  const r = await request.get('affiches/bayonne/affiche-A2.pdf')
  expect(r.ok()).toBeTruthy()
})
