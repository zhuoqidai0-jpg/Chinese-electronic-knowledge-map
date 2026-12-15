import { forceSimulation, forceManyBody, forceLink, forceCollide, forceX, forceY } from "d3-force"

export const graphStyle = [
  {
    selector: "node",
    style: {
      "background-color": "data(color)", width: 18, height: 18,
      label: "data(label)", "text-wrap": "wrap", "text-max-width": 190,
      "text-valign": "bottom", "text-margin-y": 6, "font-size": 14,
      "line-height": 1.25, color: "#223f60",
      "text-outline-color": "#fff", "text-outline-width": 2,
      "border-width": 2, "border-color": "#fff",
    },
  },
  {
    selector: "node.hub",
    style: { width: 32, height: 32, "font-weight": "bold", "font-size": 16 },
  },
  {
    selector: "node:selected, node:grabbed",
    style: { "underlay-color": "#387de3", "underlay-opacity": 0.17, "underlay-padding": 6,
      "border-width": 3, "border-color": "#75adff" },
  },
  {
    selector: "edge",
    style: {
      "curve-style": "bezier", "target-arrow-shape": "triangle",
      "target-arrow-color": "#96acc3", "line-color": "#bacde0", width: 1.6,
      "font-size": 11, "text-background-color": "#fff",
      "text-background-opacity": 1, "text-background-padding": 3, color: "#245791",
    },
  },
  {
    selector: "edge.active",
    style: { label: "data(rel)", "line-color": "#5489cb", "target-arrow-color": "#5489cb", width: 2 },
  },
  { selector: ".muted", style: { opacity: 0.23 } },
]

export function networkMotion(cy, center, animated) {
  const points = new Map()
  const links = forceLink().id(p => p.id).distance(183).strength(0.32)
  const collision = forceCollide().iterations(2)
  const sim = forceSimulation().stop()
    .force("link", links)
    .force("charge", forceManyBody().strength(-520))
    .force("collision", collision)
    .force("x", forceX().strength(0.05))
    .force("y", forceY().strength(0.05))
    .alphaDecay(0.045)
  let framing = false
  let start = 0

  function fit() {
    if (!points.size || !cy.width()) return
    cy.fit(undefined, 28)
    if (cy.zoom() > 1.25) {
      cy.zoom(1.25)
      cy.center()
    }
  }
  function render() {
    // Ease out from the previous layout while the forces find equilibrium.
    const remaining = framing ? Math.max(0, 1 - (performance.now() - start) / 520) ** 3 : 0
    cy.nodes().positions(n => {
      const p = points.get(n.id())
      if (n.grabbed()) return false
      return { x: p.x + (p.fromX - p.x) * remaining, y: p.y + (p.fromY - p.y) * remaining }
    })
    if (framing) fit()
  }
  sim.on("tick", render).on("end", () => { framing = false })
  function settle() {
    start = -1000
    sim.stop().alphaTarget(0).tick(155)
    render()
    framing = false
  }
  function arrange() {
    framing = true
    start = performance.now()
    for (const p of points.values()) {
      p.fromX = p.x
      p.fromY = p.y
    }
    collision.radius(p => Math.min(100, 46 + Math.max(...p.node.data("label").split("\n").map(s => s.length)) * 2.5))
    sim.alpha(0.95)
    if (!animated.value) return settle()
    sim.tick(2)
    render()
    sim.restart()
  }
  function sync(anchor, restore = false) {
    const origin = points.get(anchor) || { x: 0, y: 0 }
    const fresh = cy.nodes().filter(n => !points.has(n.id()))
    fresh.forEach((node, i) => {
      const id = node.id()
      const angle = i * 2.39996
      const radius = id === center ? 0 : 25 + 7 * Math.sqrt(i)
      const {x, y} = restore ? node.position() : {
        x: origin.x + radius * Math.cos(angle), y: origin.y + radius * Math.sin(angle),
      }
      points.set(id, {id, node, x, y, fromX: x, fromY: y})
      node.toggleClass("hub", id === center)
    })
    sim.nodes([...points.values()])
    links.links(cy.edges().map(e => ({source: e.source().id(), target: e.target().id()})))
    if (!restore) arrange()
    else highlight()
  }
  function pause() {
    sim.stop().alphaTarget(0)
    framing = false
    for (const p of points.values()) {
      p.x = p.node.position("x")
      p.y = p.node.position("y")
      p.vx = p.vy = 0
    }
  }
  cy.on("grab drag", "node", ({target}) => {
    if (framing) pause()
    const p = points.get(target.id())
    p.fx = p.x = target.position("x")
    p.fy = p.y = target.position("y")
    if (animated.value) sim.alphaTarget(0.26).restart()
  })
  cy.on("free", "node", ({target}) => {
    const p = points.get(target.id())
    p.fx = p.fy = null
    sim.alphaTarget(0)
  })
  cy.on("dragpan scrollzoom pinchzoom", () => { framing = false })
  cy.on("mouseover", "node", ({target}) => {
    cy.batch(() => {
      cy.elements().difference(target.closedNeighborhood()).addClass("muted")
      cy.edges().removeClass("active")
      target.connectedEdges().addClass("active")
    })
  })
  function highlight() {
    cy.batch(() => {
      cy.elements().removeClass("muted active")
      cy.nodes(":selected").connectedEdges().addClass("active")
    })
  }
  cy.on("mouseout", "node", highlight)
  cy.on("select unselect", "node", highlight)
  // Normalize pixel, line and page wheel units. Preserve native pinch gestures.
  const container = cy.container()
  const surface = container.parentElement
  function wheel(event) {
    if (!container.contains(event.target) || event.ctrlKey || !event.deltaY || !points.size) return
    event.preventDefault()
    event.stopPropagation()
    framing = false
    const unit = [1, 40, 120][event.deltaMode] || 1
    const steps = Math.max(-2, Math.min(2, event.deltaY * unit / 120))
    const rect = container.getBoundingClientRect()
    cy.zoom({
      level: Math.min(cy.maxZoom(), Math.max(cy.minZoom(), cy.zoom() * 1.22 ** -steps)),
      renderedPosition: { x: event.clientX - rect.left, y: event.clientY - rect.top },
    })
  }
  surface.addEventListener("wheel", wheel, { capture: true, passive: false })
  cy.on("destroy", () => {
    surface.removeEventListener("wheel", wheel, true)
    sim.stop()
  })
  return { sync, arrange, fit, pause }
}
