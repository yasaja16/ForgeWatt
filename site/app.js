import { simulateRule } from './battery.js'
import { createTerrain, drawFlat } from './terrain.js'

const $ = (selector) => document.querySelector(selector)
const SLOTS = 96
const NAMES = { none: 'No battery', rule: 'Fixed rule, tuned on past months', agent: 'ForgeWatt agent', own: 'Your rule', best: 'Perfect foresight' }
const TIER_NAMES = ['Cheap rate', 'Middle rate', 'Top rate']
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
const won = (value) => `₩${(value / 1e6).toFixed(2)} million`
const percent = (value, digits = 1) => `${(value * 100).toFixed(digits)}%`
const dateOf = (day) => new Date(Date.UTC(2018, 0, 1 + day))
const dateText = (day) => dateOf(day).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
const clock = (slot) => `${String(Math.floor(slot / 4)).padStart(2, '0')}:${String((slot % 4) * 15).padStart(2, '0')}`
const state = { window: 'autumn', plan: 'agent', day: 0, ceiling: 300, results: {} }
let plant
let evidence
let mark = () => {}

function element(tag, attributes = {}, ...children) {
  const node = document.createElement(tag)
  for (const [name, value] of Object.entries(attributes)) {
    if (name === 'style') node.style.cssText = value
    else node.setAttribute(name, value)
  }
  node.append(...children)
  return node
}

function drawing(tag, attributes = {}, text) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value)
  if (text !== undefined) node.textContent = text
  return node
}

function table(headings, rows) {
  return element('table', {}, element('thead', {}, element('tr', {}, ...headings.map((text) => element('th', { scope: 'col' }, text)))),
    element('tbody', {}, ...rows.map((cells) => element('tr', {}, ...cells.map((cell, i) => element(i ? 'td' : 'th', i ? {} : { scope: 'row' }, cell))))))
}

async function read(name) {
  const response = await fetch(`data/${name}.json`)
  if (!response.ok) throw new Error(name)
  return response.json()
}

function preparePlant(source) {
  const { summer, winter, springAutumn } = source.config.tariff.energy
  const size = source.load.length
  const month = Array.from({ length: size }, (_, t) => dateOf(Math.floor(t / SLOTS)).getUTCMonth() + 1)
  const tier = Array.from(source.tier, Number)
  const rates = (m) => ([6, 7, 8].includes(m) ? summer : [11, 12, 1, 2].includes(m) ? winter : springAutumn)
  return { ...source, month, tier, price: tier.map((level, t) => rates(month[t])[level]) }
}

const record = () => evidence.windows.find((item) => item.key === state.window)
const results = () => state.results[state.window]
const ownPlan = () => simulateRule({ ...plant, ...record(), battery: plant.config.battery, demandRate: plant.config.tariff.demandPerKw, ceiling: state.ceiling })

function showPlans() {
  const item = record()
  const base = item.bills.none
  results().plans.own = ownPlan()
  const bills = { ...item.bills, own: results().plans.own.bill }
  const most = Math.max(1 - item.bills.best / base, 0.0001)
  const rows = ['none', 'rule', 'own', 'agent', 'best'].map((key) => {
    const saving = 1 - bills[key] / base
    return element('div', { class: `plan ${key}` },
      element('span', { class: 'plan-name' }, NAMES[key]),
      element('span', { class: 'plan-saving' }, key === 'none' ? 'Nothing saved' : `${percent(saving)} saved`),
      element('span', { class: 'plan-bar' }, element('i', { style: `width:${Math.max(0, (saving / most) * 100)}%` })),
      element('span', { class: 'plan-bill' }, won(bills[key])))
  })
  $('#bars').replaceChildren(...rows)
  const reach = item.savings.agent / item.savings.best
  $('#plans-text').textContent = `The agent learned only from the months before ${item.name}. It captured ${percent(reach, 0)} of what a planner who knew the whole future could save.`
}

function frame(host, width, height, edge, label) {
  const svg = drawing('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': label })
  $(host).replaceChildren(svg)
  return { svg, inner: { left: edge.left, right: width - edge.right, top: edge.top, bottom: height - edge.bottom } }
}

function showDay(moment = null) {
  const { start } = record()
  const first = state.day * SLOTS
  const plan = results().plans[state.plan]
  const offset = first - start
  const load = plant.load.slice(first, first + SLOTS).map((value) => value * 4)
  const grid = plan.grid.slice(offset, offset + SLOTS).map((value) => value * 4)
  const stored = plan.stored.slice(offset, offset + SLOTS)
  const small = innerWidth < 640
  const width = small ? 420 : 1100
  const size = small ? 300 : 340
  const edge = { left: 44, right: 10, top: 14, bottom: 48 }
  const { svg, inner } = frame('#day-chart', width, size, edge, `Plant load and grid draw on ${dateText(state.day)}`)
  const top = Math.max(200, Math.ceil(Math.max(...load, ...grid) / 100) * 100)
  const x = (slot) => inner.left + (slot / SLOTS) * (inner.right - inner.left)
  const y = (value) => inner.bottom - (value / top) * (inner.bottom - inner.top)
  for (let value = 0; value <= top; value += top > 300 ? 200 : 100) {
    svg.append(drawing('line', { x1: inner.left, x2: inner.right, y1: y(value), y2: y(value), class: 'rule' }))
    svg.append(drawing('text', { x: inner.left - 7, y: y(value) + 4, 'text-anchor': 'end' }, String(value)))
  }
  const steps = (values) => values.map((value, i) => `${x(i)},${y(value)} ${x(i + 1)},${y(value)}`).join(' ')
  svg.append(drawing('polygon', { points: `${x(0)},${y(0)} ${steps(load)} ${x(SLOTS)},${y(0)}`, class: 'load-area' }))
  svg.append(drawing('polyline', { points: steps(grid), class: 'grid-draw' }))
  for (let slot = 0; slot < SLOTS;) {
    let end = slot
    while (end < SLOTS && plant.tier[first + end] === plant.tier[first + slot]) end += 1
    const level = plant.tier[first + slot]
    svg.append(drawing('rect', { x: x(slot) + 1, y: inner.bottom + 5, width: Math.max(1, x(end) - x(slot) - 2), height: 15, class: `tier-${level}` }))
    if (x(end) - x(slot) > (small ? 62 : 70)) svg.append(drawing('text', { x: (x(slot) + x(end)) / 2, y: inner.bottom + 17, 'text-anchor': 'middle', class: `tier-text on-${level}` }, small ? ['Cheap', 'Middle', 'Top'][level] : TIER_NAMES[level]))
    slot = end
  }
  for (let slot = 0; slot <= SLOTS; slot += small ? 24 : 12) svg.append(drawing('text', { x: x(slot), y: size - 8, 'text-anchor': slot === 0 ? 'start' : slot === SLOTS ? 'end' : 'middle' }, clock(slot)))

  const layer = drawing('g')
  svg.append(layer)
  const drawBattery = (slot) => {
    const height = small ? 120 : 110
    const bottom = frame('#battery-chart', width, height, { left: 44, right: 10, top: 10, bottom: 10 }, 'Battery energy through the day')
    const full = plant.config.battery.capacityKwh
    const level = (value) => bottom.inner.bottom - (value / full) * (bottom.inner.bottom - bottom.inner.top)
    for (const value of [0, full]) {
      bottom.svg.append(drawing('line', { x1: inner.left, x2: inner.right, y1: level(value), y2: level(value), class: 'rule' }))
      bottom.svg.append(drawing('text', { x: inner.left - 7, y: level(value) + 5, 'text-anchor': 'end' }, String(value)))
    }
    bottom.svg.append(drawing('polygon', { points: `${x(0)},${level(0)} ${stored.map((value, i) => `${x(i + 1)},${level(value)}`).join(' ')} ${x(SLOTS)},${level(0)}`, class: 'battery-area' }))
    if (slot !== null) bottom.svg.append(drawing('line', { x1: x(slot), x2: x(slot), y1: bottom.inner.top, y2: bottom.inner.bottom, class: 'cursor' }))
  }
  const point = (slot) => {
    const forecast = results().forecasts[offset + slot]
    layer.replaceChildren(drawing('line', { x1: x(slot), x2: x(slot), y1: inner.top, y2: inner.bottom, class: 'cursor' }))
    forecast?.forEach((value, i) => {
      if (slot + i < SLOTS) layer.append(drawing('circle', { cx: x(slot + i + 0.5), cy: y(Math.min(top, value * 4)), r: small ? 3 : 4, class: 'guess' }))
    })
    drawBattery(slot)
    $('#day-reading').textContent = `${clock(slot)}: plant used ${Math.round(load[slot])} kW, grid supplied ${Math.round(grid[slot])} kW, battery held ${Math.round(stored[slot])} kWh, ${TIER_NAMES[plant.tier[first + slot]].toLowerCase()}.`
  }
  const cover = drawing('rect', { x: inner.left, y: 0, width: inner.right - inner.left, height: size, fill: 'transparent' })
  svg.append(cover)
  const choose = (event) => {
    const box = svg.getBoundingClientRect()
    point(Math.min(SLOTS - 1, Math.max(0, Math.floor(((((event.clientX - box.left) / box.width) * width - inner.left) / (inner.right - inner.left)) * SLOTS))))
  }
  cover.addEventListener('pointermove', choose)
  cover.addEventListener('pointerdown', choose)
  point(moment ?? 34)
  $('#day-title').textContent = dateText(state.day)
}

function showMonths() {
  const plan = results().plans[state.plan]
  const none = results().plans.none
  $('#months').replaceChildren(table(['Month', 'Highest draw', 'Energy', 'Demand charge', 'Battery wear', 'Total', 'No battery'], plan.months.map((month, i) => [
    MONTHS[month.month - 1], `${Math.round(month.peak)} kW`, won(month.energy), won(month.demand), won(month.wear), won(month.energy + month.demand + month.wear), won(none.months[i].energy + none.months[i].demand)])))
}

function lineChart(host, series, { labels, floor = 0, unit = '' , format = (v) => String(v) }) {
  const width = 520
  const height = 250
  const { svg, inner } = frame(host, width, height, { left: 52, right: 14, top: 14, bottom: 32 }, series.map((item) => item.name).join(', '))
  const all = series.flatMap((item) => item.values)
  const high = Math.max(...all, 0)
  const low = Math.min(floor, ...all)
  const x = (i, count) => inner.left + (i / (count - 1)) * (inner.right - inner.left)
  const y = (value) => inner.bottom - ((value - low) / (high - low)) * (inner.bottom - inner.top)
  const rough = (high - low) / 4
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough)
  for (let value = Math.ceil(low / step) * step; value <= high; value += step) {
    svg.append(drawing('line', { x1: inner.left, x2: inner.right, y1: y(value), y2: y(value), class: 'rule' }))
    svg.append(drawing('text', { x: inner.left - 7, y: y(value) + 4, 'text-anchor': 'end' }, format(value) + unit))
  }
  labels.forEach((text, i) => svg.append(drawing('text', { x: x(i, labels.length), y: height - 8, 'text-anchor': i === 0 ? 'start' : i === labels.length - 1 ? 'end' : 'middle' }, text)))
  for (const item of series) svg.append(drawing('polyline', { points: item.values.map((value, i) => `${x(i, item.values.length)},${y(value)}`).join(' '), class: `trace ${item.kind}` }))
  if (series.length > 1) $(host).prepend(element('ul', { class: 'legend' }, ...series.map((item) => element('li', { class: item.kind }, item.name))))
}

const peaks = (plan) => Math.round(Math.max(...state.results.autumn.plans[plan].months.map((month) => month.peak)))

function showEvidence() {
  const [autumn, winter] = evidence.windows
  $('#verdict').textContent = `Both test periods were kept out of training. In ${autumn.name} the agent saved ${percent(autumn.savings.agent)} against ${percent(autumn.savings.rule)} for the best fixed rule found on earlier months. In ${winter.name} the fixed rule came out ahead, ${percent(winter.savings.rule)} to ${percent(winter.savings.agent)}. Over the four months the agent saved ${won(autumn.bills.none + winter.bills.none - autumn.bills.agent - winter.bills.agent)} and the rule ${won(autumn.bills.none + winter.bills.none - autumn.bills.rule - winter.bills.rule)}. The gap in ${autumn.name} comes from peaks: the rule let grid draw reach ${peaks('rule')} kW, while the agent held it to ${peaks('agent')} kW.`
  const item = record()
  const kinds = ['agent-line', 'week-line', 'yesterday-line', 'held-line']
  lineChart('#errors', item.forecast.map((entry, i) => ({ name: entry.name, values: entry.byStep, kind: kinds[i] })), { labels: ['15 min', '2 hours', '4 hours'] })
  $('#error-table').replaceChildren(table(['Forecast', 'Average miss'], item.forecast.map((entry) => [entry.name, `${entry.error.toFixed(1)} kWh`])))
  lineChart('#learning', [{ name: 'Reward', values: item.learning.map((value) => value / 1000), kind: 'agent-line' }], { labels: ['Start', 'Round 250', 'Round 500'], floor: 0 })
}

async function chooseWindow(key) {
  state.window = key
  if (!results()) state.results[key] = await read(`results-${key}`)
  const { start, stop } = record()
  if (state.day * SLOTS < start || state.day * SLOTS >= stop) state.day = start / SLOTS + (key === 'autumn' ? 17 : 13)
  showPlans()
  refreshDay()
  showMonths()
  showEvidence()
  document.querySelectorAll('#windows input').forEach((input) => { input.checked = input.value === key })
}

function refreshDay() {
  const { start, stop } = record()
  $('#previous').disabled = (state.day - 1) * SLOTS < start
  $('#next').disabled = (state.day + 1) * SLOTS >= stop
  showDay()
  pick(state.day)
}

function pick(day) {
  mark(day)
  const use = plant.load.slice(day * SLOTS, (day + 1) * SLOTS)
  $('#picked').textContent = `${dateText(day)}: ${Math.round(use.reduce((sum, value) => sum + value, 0)).toLocaleString('en')} kWh used, highest draw ${Math.round(Math.max(...use) * 4)} kW.`
}

async function selectDay(day) {
  pick(day)
  const found = evidence.windows.find((item) => day * SLOTS >= item.start && day * SLOTS < item.stop)
  if (!found) {
    $('#picked').textContent += ' This day was used for training, so it has no test result.'
    return
  }
  state.day = day
  await chooseWindow(found.key)
}

async function begin() {
  const [source, proof] = await Promise.all([read('plant'), read('evidence')])
  plant = preparePlant(source)
  evidence = proof
  $('#windows').append(...evidence.windows.map((item) => {
    const input = element('input', { type: 'radio', name: 'window', value: item.key })
    input.addEventListener('change', () => chooseWindow(item.key))
    return element('label', {}, input, element('span', {}, item.name))
  }))
  $('#plan').append(...['agent', 'rule', 'own', 'none'].map((key) => element('option', { value: key }, key === 'rule' ? 'Fixed rule' : NAMES[key])))
  $('#plan').addEventListener('change', (event) => { state.plan = event.target.value; showDay(); showMonths() })
  $('#previous').addEventListener('click', () => { state.day -= 1; refreshDay() })
  $('#next').addEventListener('click', () => { state.day += 1; refreshDay() })
  const showCeiling = () => { $('#ceiling-value').textContent = `${state.ceiling} kW` }
  $('#ceiling').addEventListener('input', (event) => {
    state.ceiling = Number(event.target.value)
    showCeiling()
    showPlans()
    if (state.plan === 'own') { showDay(); showMonths() }
  })
  showCeiling()
  try {
    mark = createTerrain($('#scene'), plant.load, SLOTS, selectDay)
  } catch {
    const flat = element('canvas', { id: 'scene', 'aria-label': 'Plant load for every quarter hour of 2018' })
    $('#scene').replaceWith(flat)
    mark = drawFlat(flat, plant.load, SLOTS, selectDay)
    $('.hint').textContent = 'Each column is a day and each row a quarter hour. Select a column to read that day.'
  }
  await chooseWindow('autumn')
  let wide = innerWidth >= 640
  addEventListener('resize', () => { if (innerWidth >= 640 !== wide) { wide = !wide; showDay() } })
}

begin().catch(() => {
  $('#problem').textContent = 'The plant data could not be loaded. Open this page through the server, not as a file.'
  $('#problem').hidden = false
})
