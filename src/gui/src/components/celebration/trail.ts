/**
 * What a celebration creature leaves behind: for most a ribbon along its path, and a scatter of
 * small things (stars, embers, bubbles, snowflakes, droplets, paw prints), drawn on a canvas under
 * the creature.
 *
 * Everything is sized against a creature 300 pixels wide and scaled to the real one. The colours
 * are saturated on purpose: the canvas sits over light and dark themes alike.
 */

import { PLUNGE_WATER } from './choreography'

export type TrailKind = 'rainbow' | 'embers' | 'bubbles' | 'snow' | 'splash' | 'paws'

type Point = { x: number; y: number }

export type TrailStep = {
    /** Seconds since the previous step. */
    dt: number
    /** Where the trail leaves the creature; null once the creature is gone. */
    emitter: Point | null
    /** The creature's centre: its lowest points set off a burst (a hoof fall, a splash, a step in the snow). */
    centre: Point | null
    /** Width of the creature's box, in pixels. */
    size: number
    /** 1 when the creature travels to the right, -1 to the left. */
    direction: 1 | -1
}

export type Trail = {
    resize: (width: number, height: number) => void
    step: (step: TrailStep) => void
    /** Whether anything is still fading. */
    readonly alive: boolean
}

type Shape = 'star' | 'glow' | 'bubble' | 'flake' | 'drop' | 'feather' | 'paw' | 'puff'

type Range = readonly [number, number]

type Emission = {
    shape: Shape
    /** Per second. */
    rate: number
    /** One for every so many pixels the creature covers instead: nothing piles up where it stands. */
    every?: number
    /** Left on the ground under the creature, not where the trail leaves it. */
    grounded?: boolean
    /** For a creature with water to go into: only while the trail leaves it above the surface. */
    dry?: boolean
    /** Thrown up from the surface over the creature, not from where the trail leaves it, and only while that is under it and no deeper than this (in widths of its box). */
    afloat?: number
    colors: readonly string[]
    size: Range
    /** Seconds. */
    life: Range
    /** Pixels per second, away from the creature: `back` against its travel, `up` towards the top. */
    back: Range
    up: Range
    /** Pixels per second squared; negative rises. */
    gravity: number
    /** Share of the speed lost per second. */
    drag: number
    /** Radians per second, either way. */
    spin: number
    /** How far from where the trail leaves the creature they may start, each way, in pixels (a tight knot if not given). */
    spread?: { x: number; y: number }
}

type Band = { color: string; width: number; offset: number; alpha: number }

type Ribbon = { bands: readonly Band[]; life: number; flutter: number }

type Recipe = {
    /** Left along the path; a creature that goes on foot leaves none. */
    ribbon?: Ribbon
    emissions: readonly Emission[]
    /** Thrown up at each lowest point of the path. */
    burst?: { emission: Emission; count: number; below: number }
    /** The water the creature goes into: its surface above the bottom of the screen, in widths of the creature's box. What falls back onto it ends there. */
    surface?: number
}

type Particle = {
    shape: Shape
    x: number
    y: number
    vx: number
    vy: number
    gravity: number
    drag: number
    age: number
    life: number
    size: number
    rotation: number
    spin: number
    color: string
    phase: number
    /** The water's surface, for what ends there. */
    surface: number | null
}

type RibbonPoint = Point & { age: number }

const RAINBOW = ['#ff5d8f', '#ff9f43', '#ffd93d', '#5fd97a', '#4aa8ff', '#a78bfa'] as const

const RECIPES: Record<TrailKind, Recipe> = {
    rainbow: {
        ribbon: {
            bands: RAINBOW.map((color, index) => ({ color, width: 8, offset: (index - 2.5) * 7.2, alpha: 0.9 })),
            life: 1.05,
            flutter: 9
        },
        emissions: [
            {
                shape: 'star',
                rate: 34,
                colors: ['#ffc928', '#ff8fc7', '#9d8cff', '#5cc8ff', '#fff2a8'],
                size: [5, 13],
                life: [0.7, 1.4],
                back: [-10, 70],
                up: [-60, 80],
                gravity: 45,
                drag: 0.9,
                spin: 2.4
            },
            {
                shape: 'glow',
                rate: 30,
                colors: ['#ffd43b', '#ff8fc7', '#b197fc', '#74c0fc'],
                size: [1.6, 3.2],
                life: [0.5, 1.1],
                back: [0, 90],
                up: [-70, 90],
                gravity: 60,
                drag: 1.2,
                spin: 0
            }
        ],
        burst: {
            emission: {
                shape: 'star',
                rate: 0,
                colors: ['#ffd43b', '#fff2a8', '#ff8fc7'],
                size: [4, 9],
                life: [0.45, 0.8],
                back: [-90, 130],
                up: [20, 150],
                gravity: 320,
                drag: 1.4,
                spin: 3
            },
            count: 6,
            below: 0.33
        }
    },
    embers: {
        ribbon: {
            bands: [
                { color: '#ff6b1a', width: 34, offset: 0, alpha: 0.3 },
                { color: '#ff9f1c', width: 18, offset: 0, alpha: 0.5 },
                { color: '#ffe066', width: 6, offset: 0, alpha: 0.9 }
            ],
            life: 0.8,
            flutter: 16
        },
        emissions: [
            {
                shape: 'glow',
                rate: 58,
                colors: ['#ffd43b', '#ff922b', '#ff6b6b', '#ffa94d', '#f06595'],
                size: [2, 5],
                life: [0.8, 1.7],
                back: [10, 120],
                up: [-50, 110],
                gravity: -55,
                drag: 1.1,
                spin: 0
            },
            {
                shape: 'star',
                rate: 12,
                colors: ['#ffc928', '#ff9f1c', '#ff6b9d'],
                size: [4, 10],
                life: [0.6, 1.2],
                back: [0, 80],
                up: [-60, 80],
                gravity: -20,
                drag: 1,
                spin: 2
            },
            {
                shape: 'feather',
                rate: 2.2,
                colors: ['#ff922b', '#f76707', '#e64980', '#ffc928'],
                size: [13, 20],
                life: [1.5, 2.3],
                back: [20, 70],
                up: [-30, 30],
                gravity: 55,
                drag: 1.3,
                spin: 1.6
            }
        ]
    },
    bubbles: {
        ribbon: {
            bands: [
                { color: '#3bc9db', width: 38, offset: 0, alpha: 0.2 },
                { color: '#66d9e8', width: 16, offset: 0, alpha: 0.3 },
                { color: '#c5f6fa', width: 4, offset: 0, alpha: 0.85 }
            ],
            life: 0.95,
            flutter: 10
        },
        emissions: [
            {
                shape: 'bubble',
                rate: 24,
                colors: ['#22b8cf', '#3bc9db', '#4dabf7', '#38d9a9'],
                size: [4, 13],
                life: [1, 2],
                back: [0, 70],
                up: [0, 60],
                gravity: -75,
                drag: 1.2,
                spin: 0
            },
            {
                shape: 'star',
                rate: 9,
                colors: ['#ffd43b', '#63e6be', '#74c0fc'],
                size: [4, 9],
                life: [0.6, 1.2],
                back: [0, 70],
                up: [-60, 70],
                gravity: 0,
                drag: 1,
                spin: 2
            }
        ]
    },
    // No ribbon: the chick walks. Snow falls around it from above its hat, and every step kicks a little up.
    snow: {
        emissions: [
            {
                shape: 'flake',
                rate: 11,
                colors: ['#4dabf7', '#74c0fc', '#91a7ff', '#66d9e8'],
                size: [4, 9.5],
                life: [1.7, 2.7],
                back: [-22, 22],
                up: [-105, -50],
                gravity: 14,
                drag: 0.15,
                spin: 1.4,
                spread: { x: 175, y: 34 }
            },
            {
                shape: 'glow',
                rate: 15,
                colors: ['#a5d8ff', '#74c0fc', '#d0bfff', '#99e9f2'],
                size: [1.5, 3.2],
                life: [1, 1.9],
                back: [-16, 16],
                up: [-90, -36],
                gravity: 10,
                drag: 0.2,
                spin: 0,
                spread: { x: 165, y: 60 }
            },
            {
                shape: 'star',
                rate: 3.5,
                colors: ['#74c0fc', '#b197fc', '#63e6be'],
                size: [4, 8],
                life: [0.7, 1.3],
                back: [-12, 12],
                up: [-40, 10],
                gravity: 0,
                drag: 0.6,
                spin: 2,
                spread: { x: 150, y: 110 }
            }
        ],
        burst: {
            emission: {
                shape: 'glow',
                rate: 0,
                colors: ['#a5d8ff', '#74c0fc', '#bcd1ee'],
                size: [2.2, 4.6],
                life: [0.35, 0.7],
                back: [-50, 80],
                up: [30, 110],
                gravity: 300,
                drag: 1.2,
                spin: 0,
                spread: { x: 26, y: 4 }
            },
            count: 4,
            below: 0.33
        }
    },
    // No ribbon: the seal pup comes in on its belly. On its rock it leaves a sparkle or two; in the sea, bubbles that
    // rise to the surface, and spray and glitter on the surface where it paddles. Its splashes are its scene's (props/Rock.vue).
    splash: {
        surface: PLUNGE_WATER,
        emissions: [
            {
                shape: 'drop',
                rate: 0,
                every: 12,
                afloat: 0.17,
                colors: ['#3bc9db', '#4dabf7', '#66d9e8'],
                size: [2.4, 5],
                life: [0.5, 0.9],
                back: [10, 120],
                up: [70, 210],
                gravity: 520,
                drag: 0.5,
                spin: 0,
                spread: { x: 18, y: 2 }
            },
            {
                shape: 'star',
                rate: 0,
                every: 40,
                afloat: 0.17,
                colors: ['#ffd43b', '#99e9f2', '#b197fc'],
                size: [3.5, 8],
                life: [0.6, 1.1],
                back: [0, 60],
                up: [10, 70],
                gravity: 0,
                drag: 1.2,
                spin: 2,
                spread: { x: 26, y: 3 }
            },
            {
                shape: 'star',
                rate: 0,
                every: 44,
                dry: true,
                colors: ['#ffd43b', '#99e9f2', '#b197fc'],
                size: [4, 9],
                life: [0.6, 1.2],
                back: [0, 70],
                up: [-30, 90],
                gravity: 20,
                drag: 1,
                spin: 2,
                spread: { x: 14, y: 14 }
            }
        ]
    },
    // No ribbon: the dog goes on foot. It leaves its paw prints on the ground, and kicks up dust and a spark or two.
    paws: {
        emissions: [
            {
                shape: 'paw',
                rate: 0,
                every: 46,
                grounded: true,
                colors: ['#e07b39', '#d9662b', '#e8904a'],
                size: [6.5, 7.5],
                life: [1.5, 2],
                back: [0, 0],
                up: [0, 0],
                gravity: 0,
                drag: 0,
                spin: 0,
                spread: { x: 3, y: 5 }
            },
            {
                shape: 'puff',
                rate: 0,
                every: 24,
                grounded: true,
                colors: ['#d9b48f', '#c9a27e', '#e6c9a8'],
                size: [4, 8],
                life: [0.45, 0.85],
                back: [10, 70],
                up: [6, 44],
                gravity: -12,
                drag: 1.6,
                spin: 0,
                spread: { x: 8, y: 3 }
            },
            {
                shape: 'star',
                rate: 0,
                every: 42,
                colors: ['#ffc928', '#ff922b', '#ffe066', '#ff8fa3'],
                size: [3.5, 8],
                life: [0.5, 1],
                back: [0, 70],
                up: [10, 110],
                gravity: 90,
                drag: 1,
                spin: 2,
                spread: { x: 12, y: 8 }
            }
        ],
        burst: {
            emission: {
                shape: 'puff',
                rate: 0,
                colors: ['#d9b48f', '#c9a27e', '#e6c9a8'],
                size: [5, 10],
                life: [0.4, 0.8],
                back: [-60, 90],
                up: [10, 60],
                gravity: -10,
                drag: 1.8,
                spin: 0,
                spread: { x: 40, y: 3 }
            },
            count: 4,
            below: 0.29
        }
    }
}

/** The size everything above is measured against. */
const REFERENCE_SIZE = 300
const MAX_PARTICLES = 260
const MAX_PIXEL_RATIO = 2
/** How far from where the trail leaves the creature its things start, each way, unless their recipe spreads them. */
const KNOT = 7
/** A paw print lies on the ground, seen from the side: this much of its height is left, and it may be this far (radians) off the way the creature went. */
const PAW_FLAT = 0.58
const PAW_TURN = 0.28
/** Where the four toes of a paw print are around its pad, in radians from straight ahead. */
const PAW_TOES = [-0.95, -0.33, 0.33, 0.95] as const
/** The clumps of a puff of dust: where each is and how far it reaches, in radii. */
const PUFF_CLUMPS: ReadonlyArray<readonly [number, number, number]> = [
    [0, 0, 1],
    [-0.85, 0.2, 0.68],
    [0.8, 0.25, 0.6]
]
/** Falling slower than this (pixels per second) counts as level. */
const LEVEL_SPEED = 6
/** How fast the ribbon follows the creature up and down, in seconds: it rounds off every bound. */
const RIBBON_EASE_S = 0.085

/** The rings of a spark, from its halo in to its core: how far each reaches (in radii) and how solid it is. */
const GLOW_HALO: ReadonlyArray<readonly [number, number]> = [
    [2.6, 0.1],
    [1.7, 0.2],
    [0.85, 1]
]

const between = ([min, max]: Range): number => min + Math.random() * (max - min)
const pick = <T>(items: readonly T[]): T => items[Math.floor(Math.random() * items.length)] as T

const rgba = (hex: string, alpha: number): string => {
    const value = Number.parseInt(hex.slice(1), 16)
    return `rgba(${(value >> 16) & 255}, ${(value >> 8) & 255}, ${value & 255}, ${alpha})`
}

/** Fades in fast and out slowly. */
const envelope = (particle: Particle): number => {
    const share = particle.age / particle.life
    return Math.min(1, particle.age / 0.07) * (1 - share * share)
}

function drawStar(ctx: CanvasRenderingContext2D, particle: Particle): void {
    const twinkle = 0.72 + 0.28 * Math.sin(particle.age * 11 + particle.phase)
    const radius = particle.size * twinkle
    ctx.fillStyle = rgba(particle.color, 0.22)
    ctx.beginPath()
    ctx.arc(0, 0, radius * 1.15, 0, Math.PI * 2)
    ctx.fill()

    ctx.fillStyle = particle.color
    ctx.beginPath()
    for (let corner = 0; corner < 8; corner++) {
        const reach = corner % 2 === 0 ? radius : radius * 0.3
        const turn = (corner * Math.PI) / 4
        ctx.lineTo(Math.cos(turn) * reach, Math.sin(turn) * reach)
    }
    ctx.closePath()
    ctx.fill()

    ctx.fillStyle = 'rgba(255, 255, 255, 0.9)'
    ctx.beginPath()
    ctx.arc(0, 0, radius * 0.2, 0, Math.PI * 2)
    ctx.fill()
}

/** A spark: a hot point in a halo that thins out towards its edge. */
function drawGlow(ctx: CanvasRenderingContext2D, particle: Particle): void {
    const flicker = 0.8 + 0.2 * Math.sin(particle.age * 14 + particle.phase)
    const radius = particle.size * flicker
    for (const [reach, alpha] of GLOW_HALO) {
        ctx.fillStyle = rgba(particle.color, alpha)
        ctx.beginPath()
        ctx.arc(0, 0, radius * reach, 0, Math.PI * 2)
        ctx.fill()
    }
    ctx.fillStyle = 'rgba(255, 255, 255, 0.85)'
    ctx.beginPath()
    ctx.arc(0, 0, radius * 0.38, 0, Math.PI * 2)
    ctx.fill()
}

function drawBubble(ctx: CanvasRenderingContext2D, particle: Particle): void {
    const radius = particle.size
    ctx.fillStyle = rgba(particle.color, 0.16)
    ctx.strokeStyle = particle.color
    ctx.lineWidth = Math.max(1, radius * 0.16)
    ctx.beginPath()
    ctx.arc(0, 0, radius, 0, Math.PI * 2)
    ctx.fill()
    ctx.stroke()

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.9)'
    ctx.lineCap = 'round'
    ctx.lineWidth = Math.max(1, radius * 0.18)
    ctx.beginPath()
    ctx.arc(0, 0, radius * 0.6, Math.PI * 1.08, Math.PI * 1.45)
    ctx.stroke()
}

function drawFlake(ctx: CanvasRenderingContext2D, particle: Particle): void {
    const reach = particle.size
    ctx.strokeStyle = particle.color
    ctx.lineCap = 'round'
    ctx.lineWidth = Math.max(1, reach * 0.14)
    ctx.beginPath()
    for (let arm = 0; arm < 6; arm++) {
        const turn = (arm * Math.PI) / 3
        const x = Math.cos(turn)
        const y = Math.sin(turn)
        ctx.moveTo(0, 0)
        ctx.lineTo(x * reach, y * reach)
        // Two short barbs two thirds of the way out.
        for (const side of [-1, 1]) {
            const barb = turn + side * 0.9
            ctx.moveTo(x * reach * 0.6, y * reach * 0.6)
            ctx.lineTo(x * reach * 0.6 + Math.cos(barb) * reach * 0.28, y * reach * 0.6 + Math.sin(barb) * reach * 0.28)
        }
    }
    ctx.stroke()
}

function drawDrop(ctx: CanvasRenderingContext2D, particle: Particle): void {
    const radius = particle.size
    ctx.fillStyle = particle.color
    ctx.beginPath()
    ctx.moveTo(-radius * 2.4, 0)
    ctx.quadraticCurveTo(-radius * 0.4, -radius, radius * 0.3, -radius * 0.9)
    ctx.arc(radius * 0.3, 0, radius * 0.9, -Math.PI / 2, Math.PI / 2)
    ctx.quadraticCurveTo(-radius * 0.4, radius, -radius * 2.4, 0)
    ctx.fill()
    ctx.fillStyle = 'rgba(255, 255, 255, 0.85)'
    ctx.beginPath()
    ctx.arc(radius * 0.45, -radius * 0.3, radius * 0.28, 0, Math.PI * 2)
    ctx.fill()
}

function drawFeather(ctx: CanvasRenderingContext2D, particle: Particle): void {
    const length = particle.size
    ctx.fillStyle = particle.color
    ctx.beginPath()
    ctx.moveTo(-length, 0)
    ctx.quadraticCurveTo(-length * 0.1, -length * 0.62, length, 0)
    ctx.quadraticCurveTo(-length * 0.1, length * 0.62, -length, 0)
    ctx.fill()
    ctx.strokeStyle = 'rgba(255, 244, 200, 0.9)'
    ctx.lineCap = 'round'
    ctx.lineWidth = Math.max(1, length * 0.09)
    ctx.beginPath()
    ctx.moveTo(-length * 1.15, 0)
    ctx.lineTo(length * 0.85, 0)
    ctx.stroke()
}

/** A paw print, toes towards where the creature was going: a pad and four toes. */
function drawPaw(ctx: CanvasRenderingContext2D, particle: Particle): void {
    const radius = particle.size
    const pad = -radius * 0.3
    ctx.fillStyle = particle.color
    ctx.beginPath()
    ctx.ellipse(pad, 0, radius * 0.62, radius * 0.72, 0, 0, Math.PI * 2)
    ctx.fill()
    for (const turn of PAW_TOES) {
        ctx.beginPath()
        ctx.ellipse(pad + Math.cos(turn) * radius * 1.14, Math.sin(turn) * radius * 1.14, radius * 0.31, radius * 0.25, turn, 0, Math.PI * 2)
        ctx.fill()
    }
}

/** A puff of dust: a few clumps with no edge to them, swelling as they thin out. */
function drawPuff(ctx: CanvasRenderingContext2D, particle: Particle): void {
    const radius = particle.size * (0.6 + 1.1 * (particle.age / particle.life))
    for (const [x, y, reach] of PUFF_CLUMPS) {
        const soft = ctx.createRadialGradient(x * radius, y * radius, 0, x * radius, y * radius, reach * radius)
        soft.addColorStop(0, rgba(particle.color, 0.5))
        soft.addColorStop(0.55, rgba(particle.color, 0.26))
        soft.addColorStop(1, rgba(particle.color, 0))
        ctx.fillStyle = soft
        ctx.beginPath()
        ctx.arc(x * radius, y * radius, reach * radius, 0, Math.PI * 2)
        ctx.fill()
    }
}

const DRAW: Record<Shape, (ctx: CanvasRenderingContext2D, particle: Particle) => void> = {
    star: drawStar,
    glow: drawGlow,
    bubble: drawBubble,
    flake: drawFlake,
    drop: drawDrop,
    feather: drawFeather,
    paw: drawPaw,
    puff: drawPuff
}

export function createTrail(kind: TrailKind, canvas: HTMLCanvasElement | null): Trail {
    const recipe = RECIPES[kind]
    // No 2D context (a test's DOM, a browser refusing canvases): the creature still crosses.
    const ctx = canvas?.getContext?.('2d') ?? null

    const particles: Particle[] = []
    const ribbon: RibbonPoint[] = []
    const owed = recipe.emissions.map(() => 0)
    let width = 0
    let height = 0
    let lastCentre: Point | null = null
    let lastEmitter: Point | null = null
    let falling = false
    let ribbonY: number | null = null
    /** The lowest the trail has left the creature so far: the ground, for a creature that goes on it. */
    let ground: number | null = null

    const spawn = (emission: Emission, at: Point, scale: number, direction: 1 | -1, surface: number | null = null): void => {
        if (particles.length >= MAX_PARTICLES) return
        particles.push({
            shape: emission.shape,
            x: at.x + (Math.random() * 2 - 1) * (emission.spread?.x ?? KNOT) * scale,
            y: at.y + (Math.random() * 2 - 1) * (emission.spread?.y ?? KNOT) * scale,
            vx: -direction * between(emission.back) * scale,
            vy: -between(emission.up) * scale,
            gravity: emission.gravity * scale,
            drag: emission.drag,
            age: 0,
            life: between(emission.life),
            size: between(emission.size) * scale,
            // A paw print points the way the creature went, give or take; everything else starts any way round.
            rotation:
                emission.shape === 'paw' ? (direction === 1 ? 0 : Math.PI) + (Math.random() * 2 - 1) * PAW_TURN : Math.random() * Math.PI * 2,
            spin: (Math.random() * 2 - 1) * emission.spin,
            color: pick(emission.colors),
            phase: Math.random() * Math.PI * 2,
            surface
        })
    }

    /** Whether a thing thrown up from the water has fallen back onto it: it is gone then, as what is under the water is. */
    const surfaced = (particle: Particle): boolean => particle.surface !== null && particle.vy > 0 && particle.y >= particle.surface

    const advance = (dt: number): void => {
        for (let index = particles.length - 1; index >= 0; index--) {
            const particle = particles[index] as Particle
            particle.age += dt
            if (particle.age >= particle.life) {
                particles.splice(index, 1)
                continue
            }
            const slowed = Math.max(0, 1 - particle.drag * dt)
            particle.vx *= slowed
            particle.vy = particle.vy * slowed + particle.gravity * dt
            particle.x += particle.vx * dt
            particle.y += particle.vy * dt
            particle.rotation += particle.spin * dt
            // Bubbles and feathers drift from side to side on the way.
            if (particle.shape === 'bubble' || particle.shape === 'feather') {
                particle.x += Math.sin(particle.age * 5 + particle.phase) * 22 * dt
            }
            if (surfaced(particle)) particles.splice(index, 1)
        }
        for (let index = ribbon.length - 1; index >= 0; index--) {
            const point = ribbon[index] as RibbonPoint
            point.age += dt
            if (point.age >= (recipe.ribbon?.life ?? 0)) ribbon.splice(index, 1)
        }
    }

    const drawBand = (context: CanvasRenderingContext2D, { life, flutter }: Ribbon, band: Band, bandIndex: number, scale: number): void => {
        const left: Point[] = []
        const right: Point[] = []
        for (let index = 0; index < ribbon.length; index++) {
            const point = ribbon[index] as RibbonPoint
            const previous = ribbon[Math.max(0, index - 1)] as RibbonPoint
            const next = ribbon[Math.min(ribbon.length - 1, index + 1)] as RibbonPoint
            const dx = next.x - previous.x
            const dy = next.y - previous.y
            const length = Math.hypot(dx, dy) || 1
            const normal = { x: -dy / length, y: dx / length }

            const share = point.age / life
            // The older a stretch is, the thinner it gets and the more it flutters.
            const centre = band.offset * scale + flutter * scale * share * Math.sin(point.age * 8 + bandIndex * 0.45)
            const half = (band.width * scale * (1 - 0.65 * share)) / 2
            left.push({ x: point.x + normal.x * (centre - half), y: point.y + normal.y * (centre - half) })
            right.push({ x: point.x + normal.x * (centre + half), y: point.y + normal.y * (centre + half) })
        }

        const tail = ribbon[0] as RibbonPoint
        const head = ribbon[ribbon.length - 1] as RibbonPoint
        const fade = context.createLinearGradient(tail.x, tail.y, head.x, head.y)
        fade.addColorStop(0, rgba(band.color, 0))
        fade.addColorStop(0.35, rgba(band.color, band.alpha * 0.55))
        fade.addColorStop(1, rgba(band.color, band.alpha))

        context.fillStyle = fade
        context.beginPath()
        left.forEach((point, index) => (index === 0 ? context.moveTo(point.x, point.y) : context.lineTo(point.x, point.y)))
        for (let index = right.length - 1; index >= 0; index--) {
            const point = right[index] as Point
            context.lineTo(point.x, point.y)
        }
        context.closePath()
        context.fill()
    }

    const draw = (context: CanvasRenderingContext2D, scale: number): void => {
        context.clearRect(0, 0, width, height)

        if (recipe.ribbon && ribbon.length > 2) {
            const strip = recipe.ribbon
            strip.bands.forEach((band, index) => drawBand(context, strip, band, index, scale))
        }

        for (const particle of particles) {
            context.save()
            context.globalAlpha = envelope(particle)
            context.translate(particle.x, particle.y)
            if (particle.shape === 'paw') context.scale(1, PAW_FLAT)
            // A droplet points where it is going; everything else just turns.
            context.rotate(particle.shape === 'drop' ? Math.atan2(particle.vy, particle.vx) : particle.rotation)
            DRAW[particle.shape](context, particle)
            context.restore()
        }
    }

    return {
        resize(nextWidth: number, nextHeight: number): void {
            if (nextWidth === width && nextHeight === height) return
            width = nextWidth
            height = nextHeight
            ground = null
            if (!canvas || !ctx) return
            const ratio = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO)
            canvas.width = Math.round(width * ratio)
            canvas.height = Math.round(height * ratio)
            ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
        },

        step({ dt, emitter, centre, size, direction }: TrailStep): void {
            const scale = size / REFERENCE_SIZE
            advance(dt)

            if (emitter) {
                if (recipe.ribbon) {
                    // A gallop lands hard; a ribbon that copied it would be all corners.
                    ribbonY = ribbonY === null ? emitter.y : ribbonY + (emitter.y - ribbonY) * (1 - Math.exp(-dt / RIBBON_EASE_S))
                    ribbon.push({ x: emitter.x, y: ribbonY, age: 0 })
                }
                ground = Math.max(ground ?? emitter.y, emitter.y)
                const covered = lastEmitter ? Math.abs(emitter.x - lastEmitter.x) : 0
                const below = { x: emitter.x, y: ground }
                const surface = recipe.surface === undefined ? null : height - recipe.surface * size
                const depth = surface === null ? null : emitter.y - surface
                const afloat = { x: emitter.x, y: surface ?? emitter.y }
                recipe.emissions.forEach((emission, index) => {
                    // What belongs above the water or on it is not owed while the creature is elsewhere.
                    const placed = !emission.dry || (depth !== null && depth <= 0)
                    const shallow = emission.afloat === undefined || (depth !== null && depth > 0 && depth <= emission.afloat * size)
                    if (!placed || !shallow) return
                    owed[index] = (owed[index] ?? 0) + (emission.every ? covered / (emission.every * scale) : emission.rate * dt)
                    while ((owed[index] ?? 0) >= 1) {
                        owed[index] = (owed[index] ?? 0) - 1
                        const from = emission.grounded ? below : emission.afloat === undefined ? emitter : afloat
                        spawn(emission, from, scale, direction, surface)
                    }
                })
            }
            lastEmitter = emitter

            if (centre && lastCentre && dt > 0 && recipe.burst) {
                const speed = (centre.y - lastCentre.y) / dt
                if (falling && speed <= LEVEL_SPEED * scale) {
                    const at = { x: centre.x, y: centre.y + recipe.burst.below * size }
                    for (let count = 0; count < recipe.burst.count; count++) spawn(recipe.burst.emission, at, scale, direction)
                }
                falling = speed > LEVEL_SPEED * scale
            }
            lastCentre = centre

            if (ctx) draw(ctx, scale)
        },

        get alive(): boolean {
            return particles.length > 0 || ribbon.length > 0
        }
    }
}
