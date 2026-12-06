// Vidéo verticale 9:16 de démonstration : défilement automatique du récit, enregistré par Playwright puis converti par ffmpeg.
// usage : node scripts/video.mjs [url] [sortie.mp4]
import { chromium } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
const url = process.argv[2] || 'http://localhost:4173/'
const out = process.argv[3] || '../videos/bayonne-7-couches-9x16.mp4'
const dir = '../videos/_brut'
fs.mkdirSync(dir, { recursive: true })
const browser = await chromium.launch({ channel: 'chromium', args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] })
const ctx = await browser.newContext({ viewport: { width: 540, height: 960 }, deviceScaleFactor: 1, recordVideo: { dir, size: { width: 540, height: 960 } }, locale: 'fr-FR' })
const page = await ctx.newPage()
await page.goto(url, { waitUntil: 'networkidle' })
await page.waitForTimeout(1500)
await page.evaluate(() => window.__start3d && window.__start3d())
await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 120000 })
await page.waitForTimeout(2500)
const steps = await page.$$eval('.step', (els) => els.map((e) => e.id).filter((id) => id !== 'methode'))
for (const id of steps.slice(1)) {
  // défilement doux jusqu'au centre de l'étape
  await page.evaluate(async (id) => {
    const el = document.getElementById(id)
    const target = el.getBoundingClientRect().top + scrollY + el.offsetHeight / 2 - innerHeight / 2
    const from = scrollY, t0 = performance.now(), D = 1400
    await new Promise((res) => { const f = (now) => { const k = Math.min(1, (now - t0) / D); const e = k < .5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2; scrollTo(0, from + (target - from) * e); k < 1 ? requestAnimationFrame(f) : res() }; requestAnimationFrame(f) })
  }, id)
  await page.waitForTimeout(id === 'acces' ? 2200 : 2600)
  if (id === 'acces') { await page.click('[data-acces="a"]'); await page.waitForTimeout(2200) }
}
const vid = page.video()
await ctx.close(); await browser.close()
const raw = await vid.path()
fs.mkdirSync('../videos', { recursive: true })
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', raw, '-ss', '2', '-vf', 'fps=30,crop=iw*0.9:ih*0.9:iw*0.05:0,scale=1080:1920:flags=lanczos', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '23', '-movflags', '+faststart', out])
fs.rmSync(dir, { recursive: true, force: true })
console.log('vidéo ->', out)
