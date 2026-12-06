import '@fontsource-variable/inter/wght.css'
import '@fontsource-variable/fraunces/wght.css'
import './style.css'
import { LANGS, pickLang, formatters } from './i18n.js'
import { LAYERS, COLORS, CLC_LEVEL1, HEIGHT_LEGEND, MINUTES_STOPS } from './palette.js'

const params = new URLSearchParams(location.search)
const lang = pickLang()
const t = LANGS[lang]
const f = formatters(lang, t)
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const $ = (s, el = document) => el.querySelector(s)
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

// État de la scène pour chaque étape du récit
const STATES = {
  hero: { explode: 1, focus: -1, show: [1, 1, 1, 1, 1, 1, 1], spin: true, orbit: -30, pitch: 33, zoomK: 0.94, lift: 0.5 },
  ensemble: { explode: 0, focus: -1, show: [1, 1, 1, 1, 1, 1, 1], orbit: -20, pitch: 48, zoomK: 1.05, lift: 0, labels: 0 },
  acces: { explode: 0, focus: -1, show: [1, 0, 0, 0, 0, 0, 0], mode: 'acces', orbit: 0, pitch: 70, zoomK: 1.05, lift: 0, labels: 0 },
  flood: { explode: 0, focus: -1, show: [1, 0, 0, 1, 0, 0, 1], mode: 'flood', orbit: -35, pitch: 42, zoomK: 1.9, lift: 0, labels: 0, ctr: 1 },
  generateur: { explode: 1, focus: -1, show: [1, 1, 1, 1, 1, 1, 1], spin: true, orbit: 30, pitch: 30, zoomK: 0.95, lift: 0.5 },
  methode: { explode: 1, focus: -1, show: [1, 1, 1, 1, 1, 1, 1], spin: true, orbit: 60, pitch: 30, zoomK: 0.95, lift: 0.5 },
}
LAYERS.forEach((L, i) => {
  STATES[L] = { explode: 1, focus: i, show: LAYERS.map((_, j) => (j <= i ? 1 : 0)), orbit: -30 + i * 6, pitch: 30, zoomK: 1, lift: i / 6 }
})
// le bâti se lit de près : on plonge sur le foyer le plus dense, calques à plat
STATES.bati = { ...STATES.bati, explode: 0, show: [1, 0, 0, 1, 0, 0, 0], zoomK: 3.2, ctr: 1, pitch: 40, orbit: -20, lift: 0, labels: 0 }

let scene = null
let current = 'hero'
let accesMode = 'q'

async function main() {
  document.documentElement.lang = lang
  try { localStorage.setItem('lang', lang) } catch (e) { /* stockage indisponible */ }
  const villes = await fetch('data/villes.json').then((r) => r.json())
  const slug = villes.some((v) => v.slug === params.get('ville')) ? params.get('ville') : villes[0].slug
  const base = `data/${slug}`
  const meta = await fetch(`${base}/meta.json`).then((r) => r.json())
  renderStatic(meta)
  renderStory(meta, villes)
  observe()
  bootScene(base, meta)
}

function renderStatic(meta) {
  const s = meta.stats
  document.title = t.title(meta.nom)
  $('#hero-title').textContent = t.title(meta.nom)
  $('#hero-kicker').textContent = t.kicker
  $('#hero-intro').textContent = t.intro
  $('#hero-scroll').textContent = t.scroll
  $('#skip-link').textContent = t.skip
  $('#lang-label').textContent = t.langName
  $('#stage').setAttribute('aria-label', t.mapLabel)
  const sel = $('#lang-select')
  sel.value = lang
  sel.addEventListener('change', () => { const u = new URL(location); u.searchParams.set('lang', sel.value); location.href = u })
  $('#pile').setAttribute('aria-label', t.layer)
  $('#pile').innerHTML = `<ol>${LAYERS.map((L, i) => `<li><a href="#couche-${L}" data-target="${L}" style="--c:${COLORS[L]}"><span class="n">${i + 1}</span><span class="lbl">${esc(t.steps[L].short)}</span></a></li>`).join('')}</ol>`
  void s
}

function legend(items, colorOf) {
  return `<ul class="legend">${items.map(([k, label]) => `<li><span class="sw" style="--c:${colorOf(k)}"></span>${esc(label)}</li>`).join('')}</ul>`
}

function legendColor(L, k) {
  if (L === 'voirie') return COLORS['v_' + k]
  if (L === 'sols') return CLC_LEVEL1[k]
  if (L === 'bati') return HEIGHT_LEGEND[k]
  if (L === 'verdure') return COLORS['g_' + k]
  if (L === 'transports') return { ligne: '#e7b3ff', arret: COLORS.arret, rail: '#c8c8d2' }[k]
  if (L === 'risques') return k === 'SM' ? COLORS.submersion : COLORS.risques
  return COLORS[L]
}

function rose(p) {
  // rose polaire des orientations (36 classes de 10°), nord en haut
  const R = 54, cx = 60, cy = 60
  const max = Math.max(...p)
  const paths = p.map((v, i) => {
    const r = (v / max) * R
    const a0 = ((i * 10 - 5 - 90) * Math.PI) / 180, a1 = ((i * 10 + 5 - 90) * Math.PI) / 180
    return `M${cx},${cy} L${(cx + r * Math.cos(a0)).toFixed(1)},${(cy + r * Math.sin(a0)).toFixed(1)} A${r.toFixed(1)},${r.toFixed(1)} 0 0 1 ${(cx + r * Math.cos(a1)).toFixed(1)},${(cy + r * Math.sin(a1)).toFixed(1)} Z`
  }).join(' ')
  return `<svg class="rose" viewBox="0 0 120 120" role="img" aria-label="${esc(t.steps.voirie.roseLabel)}">
    <circle cx="60" cy="60" r="54" fill="none" stroke="currentColor" stroke-opacity=".18"/>
    <circle cx="60" cy="60" r="27" fill="none" stroke="currentColor" stroke-opacity=".12"/>
    <path d="${paths}" fill="${COLORS.voirie}" fill-opacity=".85"/>
    <text x="60" y="9" text-anchor="middle" font-size="8" fill="currentColor">N</text></svg>`
}

function renderStory(meta, villes) {
  const s = meta.stats
  const story = $('#story')
  const html = []
  LAYERS.forEach((L, i) => {
    const st = t.steps[L]
    const bigLabel = typeof st.bigLabel === 'function' ? st.bigLabel(s) : st.bigLabel
    html.push(`<section class="step" data-step="${L}" id="couche-${L}" aria-labelledby="h-${L}">
      <div class="card">
        <p class="eyebrow"><span class="dot" style="--c:${COLORS[L]}" aria-hidden="true"></span>${t.layer} ${i + 1} ${t.of} · ${esc(st.name)}</p>
        <h2 id="h-${L}">${esc(st.title)}</h2>
        <p class="big" style="--c:${COLORS[L]}">${esc(st.big(s, f))}</p>
        <p class="big-label">${esc(bigLabel)}</p>
        <div class="row">${L === 'voirie' ? rose(s.voirie.rose) : ''}<p>${esc(st.text(s, f))}</p></div>
        ${st.extra ? `<p class="extra">${esc(st.extra(s, f))}</p>` : ''}
        ${st.legend ? legend(st.legend, (k) => legendColor(L, k)) : ''}
        <p class="src">${t.sources} : ${esc(st.src)}</p>
      </div></section>`)
  })
  html.push(`<section class="step" data-step="ensemble" id="ensemble" aria-labelledby="h-ens"><div class="card">
      <h2 id="h-ens">${esc(t.ensemble.title)}</h2><p>${esc(t.ensemble.text)}</p></div></section>`)
  const grad = `linear-gradient(90deg, ${MINUTES_STOPS.map(([m, c]) => `${c} ${(m / 20) * 100}%`).join(', ')})`
  html.push(`<section class="step" data-step="acces" id="acces" aria-labelledby="h-acc"><div class="card">
      <h2 id="h-acc">${esc(t.acces.title)}</h2>
      <p class="big" style="--c:#9be06a">${esc(t.acces.big(s, f))}</p><p class="big-label">${esc(t.acces.bigLabel)}</p>
      <p>${esc(t.acces.text(s, f))}</p>
      <div class="toggle" role="group" aria-label="${esc(t.acces.toggle)}">
        <button type="button" data-acces="q" aria-pressed="true">${esc(t.acces.modes.q)}</button>
        <button type="button" data-acces="a" aria-pressed="false">${esc(t.acces.modes.a)}</button>
      </div>
      <p class="extra">${esc(t.acces.freqText(s, f))}</p>
      <div class="ramp"><span class="ramp-title">${esc(t.acces.legendTitle)}</span><span class="bar-grad" style="background:${grad}"></span>
      <span class="ticks"><span>0</span><span>5</span><span>10</span><span>15</span><span>20+</span></span></div>
    </div></section>`)
  html.push(`<section class="step" data-step="flood" id="inondation" aria-labelledby="h-fl"><div class="card">
      <h2 id="h-fl">${esc(t.flood.title)}</h2>
      <p class="big" style="--c:${COLORS.inonde}">${esc(f.n(s.risques.pop_inondable))}</p>
      <p>${esc(t.flood.text(s, f))}</p>
      <p class="extra">${esc(t.steps.risques.extra())}</p></div></section>`)
  html.push(`<section class="step" data-step="generateur" id="generateur" aria-labelledby="h-gen"><div class="card wide">
      <h2 id="h-gen">${esc(t.gen.title)}</h2><p>${esc(t.gen.text)}</p>
      <form class="pick" id="pick"><label for="ville">${esc(t.gen.choose)}</label>
        <select id="ville">${villes.map((v) => `<option value="${v.slug}" ${v.slug === meta.slug ? 'selected' : ''}>${esc(v.nom)} (${v.insee})</option>`).join('')}</select></form>
      <p class="downloads" id="downloads"></p>
      <h3>${esc(t.gen.compare)}</h3>
      <div class="table-wrap" tabindex="0" role="region" aria-label="${esc(t.gen.compare)}"><table id="compare"><thead><tr>${t.gen.cols.map((c) => `<th scope="col">${esc(c)}</th>`).join('')}</tr></thead><tbody></tbody></table></div>
      <h3>${esc(t.gen.cli)}</h3>
      <pre tabindex="0" aria-label="${esc(t.gen.cli)}"><code>cd pipeline
../.venv/bin/python -m septcouches build 64300   # code INSEE
../.venv/bin/python -m septcouches affiche &lt;slug&gt;</code></pre>
    </div></section>`)
  html.push(`<section class="step" data-step="methode" id="methode" aria-labelledby="h-met"><div class="card wide">
      <h2 id="h-met">${esc(t.method.title)}</h2><p>${esc(t.method.text)}</p>
      <ul class="sources">${meta.sources.map((x) => `<li><a href="${x.url}" rel="noopener">${esc(x.nom)}</a> — ${esc(x.licence)}</li>`).join('')}</ul>
      <p class="src">${esc(t.method.generated)} ${esc(new Date(meta.genere).toLocaleDateString(lang))} · INSEE ${meta.insee}</p>
    </div></section>`)
  story.insertAdjacentHTML('beforeend', html.join(''))

  $('#ville').addEventListener('change', (e) => { const u = new URL(location); u.searchParams.set('ville', e.target.value); location.href = u })
  story.querySelectorAll('[data-acces]').forEach((b) => b.addEventListener('click', () => {
    accesMode = b.dataset.acces
    story.querySelectorAll('[data-acces]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)))
    applyStep(current)
  }))
  fillCompare(villes, meta.slug)
  fillDownloads(meta.slug)
}

async function fillCompare(villes, active) {
  const rows = await Promise.all(villes.map((v) => fetch(`data/${v.slug}/meta.json`).then((r) => r.json()).catch(() => null)))
  $('#compare tbody').innerHTML = rows.filter(Boolean).map((m) => {
    const s = m.stats
    return `<tr${m.slug === active ? ' aria-current="true"' : ''}><th scope="row"><a href="?ville=${m.slug}&lang=${lang}">${esc(m.nom)}</a></th>
      <td>${f.n(s.fond.population)}</td><td>${f.p(s.sols.artificiel_pct)}</td><td>${f.d(s.bati.hauteur_moy, 1)} m</td>
      <td>${f.p(s.verdure.pop_parc_5min_pct)}</td><td>${f.p(s.transports.pop_quotidien_10min_pct)}</td><td>${f.p(s.risques.surface_inondable_pct)}</td></tr>`
  }).join('')
}

async function fillDownloads(slug) {
  const links = []
  const pdf = `affiches/${slug}/affiche-A2.pdf`
  try {
    const r = await fetch(pdf, { method: 'HEAD' })
    if (r.ok && (r.headers.get('content-type') || '').includes('pdf')) {
      links.push(`<a class="btn" href="${pdf}" download>${esc(t.gen.poster)}</a>`)
      links.push(`<a class="btn ghost" href="affiches/${slug}/carrousel-1.png" download>${esc(t.gen.carousel)}</a>`)
    }
  } catch (e) { /* pas d'affiche générée */ }
  $('#downloads').innerHTML = links.join(' ')
}

function observe() {
  const steps = [...document.querySelectorAll('.step')]
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => { if (e.isIntersecting) applyStep(e.target.dataset.step) })
  }, { rootMargin: '-48% 0px -48% 0px' })
  steps.forEach((s) => io.observe(s))
}

function applyStep(name) {
  current = name
  document.querySelectorAll('#pile a').forEach((a) => {
    const on = a.dataset.target === name
    a.classList.toggle('on', on)
    if (on) a.setAttribute('aria-current', 'step'); else a.removeAttribute('aria-current')
  })
  const idx = LAYERS.indexOf(name)
  document.querySelectorAll('#pile a').forEach((a, i) => a.classList.toggle('done', idx >= 0 && i < idx))
  if (scene) scene.setState({ ...STATES[name], acces: accesMode })
  const label = name in t.steps ? `${t.mapLabel} — ${t.steps[name].name}` : t.mapLabel
  $('#stage').setAttribute('aria-label', label)
}

function hasWebGL() {
  try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')) } catch (e) { return false }
}

function bootScene(base, meta) {
  const msg = $('#stage-msg')
  if (!hasWebGL()) { msg.textContent = t.noWebgl; msg.hidden = false; return }
  const go = async () => {
    const { Scene } = await import('./scene.js')
    scene = new Scene($('#stage'), { reducedMotion: reduced })
    scene.labelNames = LAYERS.map((L) => t.steps[L].short)
    scene.load(base, meta).then(() => document.body.classList.add('ready'))
    applyStep(current)
    window.__scene = scene
  }
  // La 3D (deck.gl + ~3 Mo de données) ne démarre qu'à la première interaction :
  // l'image statique de la pile tient lieu d'affiche, la page reste fluide sur mobile.
  const img = $('#stage-img')
  if (img && meta.slug) img.src = `og/${meta.slug}-pile.webp`
  let started = false
  const start = () => {
    if (started) return
    started = true
    EVENTS.forEach((e) => removeEventListener(e, start))
    go()
  }
  const EVENTS = ['scroll', 'wheel', 'pointerdown', 'keydown', 'touchstart']
  EVENTS.forEach((e) => addEventListener(e, start, { passive: true }))
  if (params.has('ville') || location.hash) start()
  window.__start3d = start
}

main()
