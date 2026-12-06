// Captures d'écran de chaque étape du récit (Playwright, WebGL logiciel).
// usage : node scripts/shot.mjs [url] [outdir] [w] [h]
import { chromium } from '@playwright/test'
const url = process.argv[2] || 'http://localhost:5173/'
const out = process.argv[3] || '../captures'
const W = +(process.argv[4] || 1440), H = +(process.argv[5] || 900)
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] })
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 })
const errs = []
page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errs.push(m.text()) })
page.on('pageerror', (e) => errs.push('PAGEERROR ' + e.message))
await page.goto(url, { waitUntil: 'networkidle' })
await page.evaluate(() => window.__start3d && window.__start3d())
await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 120000 })
let steps = await page.$$eval('.step', (els) => els.map((e) => e.id))
if (process.env.ONLY) steps = steps.filter((s) => process.env.ONLY.split(',').includes(s))
const fs = await import('node:fs')
fs.mkdirSync(out, { recursive: true })
for (const [i, id] of steps.entries()) {
  await page.evaluate((id) => document.getElementById(id).scrollIntoView({ block: 'center', behavior: 'instant' }), id)
  await page.waitForTimeout(2600)
  await page.screenshot({ path: `${out}/${String(i).padStart(2, '0')}-${id}-${W}x${H}.png` })
}
console.log(steps.length, 'captures ->', out)
if (errs.length) console.log('Console :\n' + [...new Set(errs)].slice(0, 20).join('\n'))
await browser.close()
