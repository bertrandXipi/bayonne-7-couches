// Scène deck.gl : 7 calques empilés en isométrique, animés au défilement.
import { Deck, OrbitView, COORDINATE_SYSTEM } from '@deck.gl/core'
import { SolidPolygonLayer, PathLayer, ScatterplotLayer, BitmapLayer, TextLayer } from '@deck.gl/layers'
import { LAYERS, COLORS, CLC_COLORS, heightColor, minutesColor, hex } from './palette.js'

const GAP = 1150 // écart vertical entre calques déployés (m)
const FLAT_GAP = 4 // écart minimal (évite le z-fighting)
const EXAG = 1.6 // exagération des hauteurs de bâtiments

const nest = (flat) => {
  const out = new Array(flat.length / 2)
  for (let i = 0, j = 0; i < flat.length; i += 2, j++) out[j] = [flat[i], flat[i + 1]]
  return out
}
const nestPoly = (rings) => rings.map(nest)

export class Scene {
  constructor(container, { reducedMotion, onFrame } = {}) {
    this.container = container
    this.reduced = reducedMotion
    this.onFrame = onFrame
    this.data = {}
    this.labels = []
    this.cur = null
    this.tgt = null
    this.t0 = performance.now()
    this.view = new OrbitView({ id: 'orbit', orthographic: true, controller: false })
    this.deck = new Deck({
      parent: container,
      views: this.view,
      initialViewState: { target: [0, 0, 0], zoom: -3, rotationOrbit: -30, rotationX: 35 },
      controller: false,
      useDevicePixels: Math.min(window.devicePixelRatio || 1, 2),
      parameters: { clearColor: [0, 0, 0, 0] },
      layers: [],
      _typedArrayManagerProps: { overAlloc: 1, poolSize: 0 },
    })
    this.loop = this.loop.bind(this)
    requestAnimationFrame(this.loop)
    window.addEventListener('resize', () => this.render(true))
  }

  destroy() { this.dead = true; this.deck.finalize() }

  async load(base, meta) {
    this.meta = meta
    const ext = meta.etendue
    this.extent = Math.max(ext[2] - ext[0], ext[3] - ext[1])
    this.outline = null
    const get = (n) => fetch(`${base}/${n}.json`).then((r) => r.json())
    const order = ['fond', 'voirie', 'sols', 'bati', 'verdure', 'transports', 'risques', 'acces']
    const promises = order.map((n) => get(n).then((d) => { this.ingest(n, d, base); this.render(true) }))
    await Promise.all(promises)
  }

  ingest(name, d, base) {
    const D = this.data
    if (name === 'fond') {
      D.outline = d.outline.map(nestPoly)
      D.eau = d.eau.map(nestPoly)
      const b = d.relief.bounds
      D.relief = { image: `${base}/${d.relief.png}`, bounds: [b[0], b[1], b[2], b[3]] }
      this.outline = D.outline
    } else if (name === 'voirie') {
      D.voirie = []
      for (const cls of ['douce', 'locale', 'structurante', 'majeure']) for (const p of d[cls] || []) D.voirie.push({ c: cls, p: nest(p) })
    } else if (name === 'sols') {
      D.sols = d.map((x) => ({ c: x.c, p: nestPoly(x.p) }))
    } else if (name === 'bati') {
      D.bati = d.p.map((p, i) => ({ p: nest(p), h: d.h[i], f: d.f[i] }))
    } else if (name === 'verdure') {
      D.verdure = [
        ...d.bois.map((p) => ({ k: 'bois', p: nestPoly(p) })),
        ...d.haies.map((p) => ({ k: 'haie', p: nestPoly(p) })),
        ...d.parcs.map((p) => ({ k: 'parc', p: nestPoly(p) })),
      ]
      D.arbres = nest(d.arbres)
    } else if (name === 'transports') {
      D.lignes = d.lignes.map((l) => ({ c: l.c, n: l.n, p: nest(l.p) }))
      D.rails = d.rails.map(nest)
      const xy = nest(d.arrets.xy)
      D.arrets = xy.map((p, i) => ({ p, d: d.arrets.d[i] }))
    } else if (name === 'risques') {
      D.risques = d.map((x) => ({ t: x.t, p: nestPoly(x.p) }))
    } else if (name === 'acces') {
      D.acces = d.map((w) => ({ p: nest(w.p), a: w.a, q: w.q }))
    }
  }

  // ---------------------------------------------------------------- état cible
  setState(s) {
    const full = {
      explode: 1, focus: -1, show: [1, 1, 1, 1, 1, 1, 1], mode: 'normal', acces: 'q',
      orbit: -30, pitch: 35, zoomK: 1, lift: 0.5, spin: false, labels: 1, ctr: 0, ...s,
    }
    this.tgt = full
    if (!this.cur || this.reduced) this.cur = structuredClone(full)
    this.cur.mode = full.mode
    this.cur.acces = full.acces
    this.cur.spin = full.spin
    this.render(true)
  }

  loop(now) {
    if (this.dead) return
    requestAnimationFrame(this.loop)
    if (!this.tgt || !this.cur) return
    const dt = Math.min(0.1, (now - (this.last || now)) / 1000)
    this.last = now
    const k = this.reduced ? 1 : 1 - Math.exp(-dt / 0.32)
    const c = this.cur, t = this.tgt
    let moving = false
    const step = (a, b) => { const v = a + (b - a) * k; if (Math.abs(b - v) > 1e-3) moving = true; return Math.abs(b - v) < 1e-3 ? b : v }
    c.explode = step(c.explode, t.explode)
    c.focus = t.focus
    c.show = c.show.map((v, i) => step(v, t.show[i]))
    c.dim = (c.dim || [1, 1, 1, 1, 1, 1, 1]).map((v, i) => step(v, t.focus < 0 || t.focus === i ? 1 : 0.22))
    c.pitch = step(c.pitch, t.pitch)
    c.zoomK = step(c.zoomK, t.zoomK)
    c.lift = step(c.lift, t.lift)
    c.labels = step(c.labels, t.labels)
    c.ctr = step(c.ctr ?? 0, t.ctr)
    let orbitTarget = t.orbit
    if (t.spin && !this.reduced) { orbitTarget = t.orbit + ((now - this.t0) / 1000) * 2.2; moving = true }
    c.orbit = c.orbit + (orbitTarget - c.orbit) * (t.spin ? 1 - Math.exp(-dt / 1.2) : k)
    if (Math.abs(orbitTarget - c.orbit) > 1e-2) moving = true
    if (moving || this.dirty) { this.dirty = false; this.render() }
  }

  zFor(i) {
    const c = this.cur
    return i * (FLAT_GAP + (GAP - FLAT_GAP) * c.explode)
  }

  render(force) {
    if (force) this.dirty = true
    const c = this.cur
    if (!c || !this.extent) return
    const R = this.container.getBoundingClientRect()
    if (!R.width || !R.height) return
    // zone utile : à droite des cartes de texte sur grand écran, en haut sur mobile
    const wide = R.width >= 900
    const x0 = wide ? Math.min(560, R.width * 0.38) : 0
    const x1 = wide ? R.width - 150 : R.width
    const y0 = wide ? 40 : 96
    const y1 = wide ? R.height : 96 + R.height * 0.36
    const width = x1 - x0, height = y1 - y0
    const ax = (x0 + x1) / 2, ay = (y0 + y1) / 2
    const stackH = 6 * (FLAT_GAP + (GAP - FLAT_GAP) * c.explode)
    // l'emprise visible en isométrie ~ extent * 1.15 + hauteur de la pile projetée
    const pitchRad = (c.pitch * Math.PI) / 180
    const needW = this.extent * 1.12
    const needH = this.extent * Math.sin(pitchRad) * 1.12 + stackH * Math.cos(pitchRad) + 300
    // sur mobile, la couche active doit remplir la petite zone utile : on resserre le cadrage de la pile
    const mobileK = !wide && c.explode > 0.5 && this.tgt && this.tgt.focus >= 0 ? 1 + c.explode * 0.9 : 1
    const scale = Math.min(width / needW, height / needH) * c.zoomK * mobileK
    const viewState = {
      target: [(this.meta.dense?.[0] || 0) * c.ctr, (this.meta.dense?.[1] || 0) * c.ctr, stackH * c.lift], zoom: Math.log2(scale),
      rotationOrbit: c.orbit, rotationX: c.pitch,
    }
    // recentrage exact : le centre de la pile doit tomber au centre de la zone utile
    const vp = this.view.makeViewport({ width: R.width, height: R.height, viewState })
    const z0 = viewState.target[2]
    const P = vp.unproject([ax, ay], { targetZ: z0 })
    const T = viewState.target
    viewState.target = [2 * T[0] - P[0], 2 * T[1] - P[1], z0]
    this.deck.setProps({ viewState, layers: this.layers() })
    this.onFrame && this.onFrame(c)
  }

  layers() {
    const c = this.cur
    const D = this.data
    const out = []
    const base = { coordinateSystem: COORDINATE_SYSTEM.CARTESIAN }
    const at = (i, extraZ = 0) => {
      const z = this.zFor(i) + (1 - c.show[i]) * 2600 + extraZ
      return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, z, 1]
    }
    const op = (i) => c.show[i] * c.dim[i]
    const vis = (i) => c.show[i] > 0.01

    // plaques (une par calque) : remplissage léger + contour
    if (this.outline) {
      LAYERS.forEach((L, i) => {
        if (!vis(i)) return
        const col = hex(COLORS[L])
        const plateOpacity = c.explode * (c.mode === 'normal' ? 1 : 0)
        if (plateOpacity > 0.01) {
          out.push(new SolidPolygonLayer({ ...base, id: `plate-${L}`, data: this.outline, getPolygon: (d) => d,
            getFillColor: [...col, 22], opacity: op(i) * plateOpacity, modelMatrix: at(i, -2), parameters: { depthWriteEnabled: false } }))
        }
        out.push(new PathLayer({ ...base, id: `edge-${L}`, data: this.outline.flat(), getPath: (d) => d,
          getColor: [...col, 200], getWidth: 1.4, widthUnits: 'pixels', opacity: op(i) * Math.max(c.explode, i === 0 ? 1 : 0),
          modelMatrix: at(i, 1) }))
      })
      if (c.labels > 0.02 && c.explode > 0.3 && this.container.clientWidth >= 760) {
        const e = this.meta.etendue
        out.push(new TextLayer({ ...base, id: 'labels',
          data: LAYERS.map((L, i) => ({ L, i, text: `${i + 1}  ${this.labelNames ? this.labelNames[i] : L}` })).filter((d) => vis(d.i)),
          getPosition: (d) => [e[2] * 0.98, e[1] * 0.85, this.zFor(d.i) + (1 - c.show[d.i]) * 2600],
          getText: (d) => d.text, getColor: (d) => [...hex(COLORS[d.L]), 255], getSize: 14, sizeUnits: 'pixels',
          getTextAnchor: 'start', getAlignmentBaseline: 'center', fontFamily: 'Inter Variable, system-ui, sans-serif', fontWeight: 600,
          characterSet: 'auto', opacity: c.labels * Math.min(1, (c.explode - 0.3) * 2), billboard: true,
          updateTriggers: { getPosition: [c.explode, ...c.show], getText: [this.labelNames] } }))
      }
    }

    // 1 fond
    if (D.relief && vis(0)) {
      out.push(new BitmapLayer({ ...base, id: 'relief', image: D.relief.image, bounds: D.relief.bounds, opacity: op(0) * 0.95, modelMatrix: at(0), parameters: { depthWriteEnabled: false } }))
    }
    if (D.eau && vis(0)) {
      out.push(new SolidPolygonLayer({ ...base, id: 'eau', data: D.eau, getPolygon: (d) => d, getFillColor: hex(COLORS.eau), opacity: op(0), modelMatrix: at(0, 1) }))
    }
    // acces (mode dédié, sur le fond)
    if (c.mode === 'acces' && D.acces) {
      const key = c.acces
      out.push(new PathLayer({ ...base, id: 'acces', data: D.acces, getPath: (d) => d.p,
        getColor: (d) => d[key].map((m) => minutesColor(m / 10)), getWidth: 2.2, widthUnits: 'pixels', widthMinPixels: 1,
        modelMatrix: at(0, 6), updateTriggers: { getColor: key } }))
    }
    // 2 voirie
    if (D.voirie && vis(1) && c.mode === 'normal') {
      const W = { majeure: 3, structurante: 2, locale: 1, douce: 0.8 }
      out.push(new PathLayer({ ...base, id: 'voirie', data: D.voirie, getPath: (d) => d.p, getColor: (d) => hex(COLORS['v_' + d.c]),
        getWidth: (d) => W[d.c], widthUnits: 'pixels', opacity: op(1), modelMatrix: at(1, 1) }))
    }
    // 3 sols
    if (D.sols && vis(2) && c.mode === 'normal') {
      out.push(new SolidPolygonLayer({ ...base, id: 'sols', data: D.sols, getPolygon: (d) => d.p,
        getFillColor: (d) => [...hex(CLC_COLORS(d.c)), 215], opacity: op(2), modelMatrix: at(2) }))
    }
    // 7 risques (sous le bâti en mode inondation)
    if (D.risques && vis(6) && c.mode !== 'acces') {
      out.push(new SolidPolygonLayer({ ...base, id: 'risques', data: D.risques, getPolygon: (d) => d.p,
        getFillColor: (d) => [...hex(d.t === 'SM' ? COLORS.submersion : COLORS.risques), c.mode === 'flood' ? 110 : 150], opacity: op(6), modelMatrix: at(6, 2),
        parameters: { depthWriteEnabled: false }, updateTriggers: { getFillColor: c.mode } }))
    }
    // 4 bâti
    if (D.bati && vis(3) && c.mode !== 'acces') {
      const flood = c.mode === 'flood'
      out.push(new SolidPolygonLayer({ ...base, id: 'bati', data: D.bati, getPolygon: (d) => d.p, extruded: true,
        getElevation: (d) => d.h * EXAG,
        getFillColor: flood ? (d) => (d.f & 2 ? hex(COLORS.inonde) : [70, 82, 102]) : (d) => heightColor(d.h),
        opacity: op(3), modelMatrix: at(3), material: { ambient: 0.55, diffuse: 0.6, shininess: 8, specularColor: [40, 40, 40] },
        updateTriggers: { getFillColor: flood } }))
    }
    // 5 verdure
    if (D.verdure && vis(4) && c.mode === 'normal') {
      out.push(new SolidPolygonLayer({ ...base, id: 'verdure', data: D.verdure, getPolygon: (d) => d.p,
        getFillColor: (d) => [...hex(COLORS['g_' + d.k]), d.k === 'parc' ? 235 : 170], opacity: op(4), modelMatrix: at(4) }))
      out.push(new ScatterplotLayer({ ...base, id: 'arbres', data: D.arbres, getPosition: (d) => d, getRadius: 5, radiusMinPixels: 1,
        getFillColor: hex(COLORS.g_arbre), opacity: op(4), modelMatrix: at(4, 2) }))
    }
    // 6 transports
    if (D.lignes && vis(5) && c.mode === 'normal') {
      out.push(new PathLayer({ ...base, id: 'rails', data: D.rails, getPath: (d) => d, getColor: [200, 200, 210], getWidth: 1.5, widthUnits: 'pixels', opacity: op(5) * 0.7, modelMatrix: at(5) }))
      out.push(new PathLayer({ ...base, id: 'lignes', data: D.lignes, getPath: (d) => d.p,
        getColor: (d) => (d.c ? hex(d.c) : hex(COLORS.transports)), getWidth: (d) => 1.2 + Math.min(3, Math.sqrt(d.n) / 4), widthUnits: 'pixels',
        capRounded: true, jointRounded: true, opacity: op(5), modelMatrix: at(5, 1) }))
      out.push(new ScatterplotLayer({ ...base, id: 'arrets', data: D.arrets, getPosition: (d) => d.p,
        getRadius: (d) => 14 + Math.sqrt(Math.max(d.d, 0)) * 4.2, radiusMinPixels: 1.5, stroked: true, getLineColor: [14, 20, 32], lineWidthMinPixels: 0.5,
        getFillColor: hex(COLORS.arret), opacity: op(5), modelMatrix: at(5, 3) }))
    }
    return out
  }
}
