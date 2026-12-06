export const LAYERS = ['fond', 'voirie', 'sols', 'bati', 'verdure', 'transports', 'risques']

export const COLORS = {
  fond: '#9db0c6', voirie: '#f2c14e', sols: '#e9876d', bati: '#f4e3c3', verdure: '#6cc08b', transports: '#b79af5', risques: '#4fb3ff',
  eau: '#2c6f9b', submersion: '#7fd6ff', inonde: '#ff5a5f',
  v_majeure: '#f6c453', v_structurante: '#e9a07a', v_locale: '#8d9ab0', v_douce: '#5fd1b0',
  g_parc: '#7fdc8f', g_bois: '#2f8f55', g_haie: '#58a46e', g_arbre: '#b6f2a2',
  arret: '#efe6ff',
}

export function hex(h) {
  const v = h.replace('#', '')
  return [parseInt(v.slice(0, 2), 16), parseInt(v.slice(2, 4), 16), parseInt(v.slice(4, 6), 16)]
}

const CLC = {
  '11': '#e2627d', '12': '#c47ab8', '13': '#a97f94', '14': '#e6a3d6',
  '21': '#eadb7b', '22': '#e3b55a', '23': '#d6e07a', '24': '#e9cf8f',
  '31': '#3f9a5c', '32': '#8fc46b', '33': '#cfd6b8',
  '41': '#86c3d6', '42': '#86c3d6', '51': '#3d86c6', '52': '#3d86c6',
}
export const CLC_COLORS = (code) => CLC[String(code).slice(0, 2)] || '#888888'
export const CLC_LEVEL1 = { 1: '#e2627d', 2: '#eadb7b', 3: '#3f9a5c', 5: '#3d86c6' }

const H = [[0, '#55657d'], [6, '#8fa2bd'], [12, '#e9d6ad'], [20, '#ffae7a'], [40, '#ff7a6b']]
export function heightColor(h) { return ramp(H, h) }
export const HEIGHT_LEGEND = { h1: '#55657d', h2: '#8fa2bd', h3: '#e9d6ad', h4: '#ffae7a' }

const M = [[0, '#19d3c5'], [5, '#9be06a'], [10, '#ffd166'], [15, '#f78c6b'], [20, '#e5486f']]
export function minutesColor(m) { return m < 0 ? [60, 66, 80] : ramp(M, m) }
export const MINUTES_STOPS = M

function ramp(stops, v) {
  if (v <= stops[0][0]) return hex(stops[0][1])
  for (let i = 1; i < stops.length; i++) {
    if (v <= stops[i][0]) {
      const [a, ca] = stops[i - 1], [b, cb] = stops[i]
      const t = (v - a) / (b - a)
      const x = hex(ca), y = hex(cb)
      return [0, 1, 2].map((k) => Math.round(x[k] + (y[k] - x[k]) * t))
    }
  }
  return hex(stops[stops.length - 1][1])
}
