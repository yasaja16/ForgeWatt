import {
  BufferAttribute, BufferGeometry, DirectionalLight, HemisphereLight, Line, LineBasicMaterial,
  Mesh, MeshLambertMaterial, PerspectiveCamera, Raycaster, Scene, Vector2, WebGLRenderer,
} from './vendor/three.js'

const STOPS = [[0, [52, 73, 94]], [0.3, [122, 74, 82]], [0.6, [214, 92, 45]], [0.85, [247, 160, 60]], [1, [255, 226, 158]]]

export function heat(share) {
  const upper = Math.max(1, STOPS.findIndex(([place]) => place >= share))
  const [a, from] = STOPS[upper - 1]
  const [b, to] = STOPS[upper]
  const mix = Math.min(1, Math.max(0, (share - a) / (b - a)))
  return from.map((value, i) => value + (to[i] - value) * mix)
}

const linear = (value) => ((value / 255 + 0.055) / 1.055) ** 2.4

export function createTerrain(canvas, load, slots, choose) {
  const days = load.length / slots
  const columns = slots / 2
  const highest = Math.max(...load)
  const width = 30
  const depth = 74
  const scale = 7
  const at = (day, column) => (load[day * slots + column * 2] + load[day * slots + column * 2 + 1]) / 2 / highest
  const place = (day, column, lift = 0) => [(column / (columns - 1) - 0.5) * width, at(day, column) * scale + lift, (day / (days - 1) - 0.5) * depth]

  const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power' })
  const scene = new Scene()
  const camera = new PerspectiveCamera(34, 1, 1, 300)
  const points = new Float32Array(days * columns * 3)
  const colours = new Float32Array(days * columns * 3)
  for (let day = 0; day < days; day += 1) {
    for (let column = 0; column < columns; column += 1) {
      const i = (day * columns + column) * 3
      points.set(place(day, column), i)
      colours.set(heat(at(day, column)).map(linear), i)
    }
  }
  const faces = new Uint32Array((days - 1) * (columns - 1) * 6)
  let n = 0
  for (let day = 0; day < days - 1; day += 1) {
    for (let column = 0; column < columns - 1; column += 1) {
      const a = day * columns + column
      faces.set([a, a + columns, a + 1, a + 1, a + columns, a + columns + 1], n)
      n += 6
    }
  }
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new BufferAttribute(points, 3))
  geometry.setAttribute('color', new BufferAttribute(colours, 3))
  geometry.setIndex(new BufferAttribute(faces, 1))
  geometry.computeVertexNormals()
  const surface = new Mesh(geometry, new MeshLambertMaterial({ vertexColors: true, side: 2 }))
  scene.add(surface, new HemisphereLight(0xffffff, 0x33424f, 2.1))
  const sun = new DirectionalLight(0xfff0dc, 2.4)
  sun.position.set(-30, 34, 12)
  scene.add(sun)
  const ridge = new Line(new BufferGeometry(), new LineBasicMaterial({ color: 0xffffff }))
  ridge.frustumCulled = false
  scene.add(ridge)

  let turn = -1.12
  let waiting = false
  const draw = () => {
    if (waiting) return
    waiting = true
    requestAnimationFrame(() => {
      waiting = false
      const { clientWidth, clientHeight } = canvas.parentElement
      const ratio = clientWidth / clientHeight
      const far = ratio > 2 ? 53 : ratio > 1.3 ? 66 : 92
      renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
      renderer.setSize(clientWidth, clientHeight, false)
      camera.aspect = ratio
      camera.position.set(Math.sin(turn) * far, far * 0.46, Math.cos(turn) * far)
      camera.lookAt(0, ratio > 2 ? 0 : 1, 0)
      camera.updateProjectionMatrix()
      renderer.render(scene, camera)
    })
  }

  const pointer = { down: false, moved: 0, x: 0 }
  canvas.addEventListener('pointerdown', (event) => { Object.assign(pointer, { down: true, moved: 0, x: event.clientX }); canvas.setPointerCapture(event.pointerId) })
  canvas.addEventListener('pointermove', (event) => {
    if (!pointer.down) return
    const change = event.clientX - pointer.x
    pointer.x = event.clientX
    pointer.moved += Math.abs(change)
    turn -= change * 0.006
    draw()
  })
  canvas.addEventListener('pointercancel', () => { pointer.down = false })
  canvas.addEventListener('pointerup', (event) => {
    pointer.down = false
    if (pointer.moved > 6) return
    const box = canvas.getBoundingClientRect()
    const caster = new Raycaster()
    caster.setFromCamera(new Vector2(((event.clientX - box.left) / box.width) * 2 - 1, 1 - ((event.clientY - box.top) / box.height) * 2), camera)
    const [hit] = caster.intersectObject(surface)
    if (hit) choose(Math.min(days - 1, Math.max(0, Math.round((hit.point.z / depth + 0.5) * (days - 1)))))
  })
  new ResizeObserver(draw).observe(canvas.parentElement)

  return (day) => {
    const line = new Float32Array(columns * 3)
    for (let column = 0; column < columns; column += 1) line.set(place(day, column, 0.18), column * 3)
    ridge.geometry.dispose()
    ridge.geometry = new BufferGeometry()
    ridge.geometry.setAttribute('position', new BufferAttribute(line, 3))
    draw()
  }
}

export function drawFlat(canvas, load, slots, choose) {
  const days = load.length / slots
  canvas.width = days
  canvas.height = slots
  canvas.classList.add('flat')
  const pen = canvas.getContext('2d')
  const highest = Math.max(...load)
  const image = pen.createImageData(days, slots)
  load.forEach((value, i) => {
    const place = ((i % slots) * days + Math.floor(i / slots)) * 4
    image.data.set([...heat(value / highest).map(Math.round), 255], place)
  })
  pen.putImageData(image, 0, 0)
  canvas.addEventListener('click', (event) => {
    const box = canvas.getBoundingClientRect()
    choose(Math.min(days - 1, Math.floor(((event.clientX - box.left) / box.width) * days)))
  })
  return () => {}
}
