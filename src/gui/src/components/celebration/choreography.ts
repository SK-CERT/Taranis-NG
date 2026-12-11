/**
 * Where a celebration creature is at each moment of its crossing.
 *
 * Every path is a pure function of the progress `t` (0 at the start, 1 at the end), so the same
 * crossing can be replayed, mirrored and tested. A creature is drawn facing right; crossing the
 * other way mirrors both the path and the drawing.
 */

export type Viewport = { width: number; height: number }

export type Pose = {
    /** The creature's centre in the viewport. */
    x: number
    y: number
    /** How far it leans, in degrees (clockwise). */
    angle: number
    /** Where it is in a stride (a pair of steps, a bound): 0 to 1. */
    stride: number
    /** How far it is through what it stops to do on the way: 0 before, 1 after. */
    act: number
}

export type PathKind = 'gallop' | 'soar' | 'swim' | 'toddle' | 'plunge' | 'chase'

export type Direction = 1 | -1

export type Flight = {
    kind: PathKind
    view: Viewport
    /** Width of the creature's box, in pixels. */
    size: number
    /** How long the crossing takes, in milliseconds. */
    duration: number
    direction: Direction
}

type Point = { x: number; y: number }

type Path = {
    position: (t: number, flight: Flight) => Point
    /** How much of the path's slope the creature leans into (0: stays level). */
    lean: number
    /** The most it leans, in degrees. */
    maxLean: number
    /** A sway on top of the lean, in degrees. */
    sway?: (t: number, flight: Flight) => number
    /** Where it is in a stride: 0 to 1. */
    stride?: (t: number, flight: Flight) => number
    /** How far it is through what it stops to do: 0 before, 1 after. */
    act?: (t: number) => number
}

/** How long one stride of the unicorn takes; its legs (Unicorn.vue) cycle at the same pace. */
export const GALLOP_STRIDE_MS = 560
/** How long one wing beat of the phoenix takes; its wings (Phoenix.vue) beat at the same pace. */
export const WING_BEAT_MS = 620

const clamp = (value: number, min: number, max: number): number => Math.min(max, Math.max(min, value))

/** Which way a slope points, in degrees clockwise from straight ahead. */
const degrees = (down: number, along: number): number => (Math.atan2(down, along) * 180) / Math.PI

/** 0 before `from`, 1 after `to`, and the share of the way in between. */
const within = (t: number, from: number, to: number): number => clamp((t - from) / (to - from), 0, 1)

/** From 0 to 1 with no jolt at either end. */
const smooth = (share: number): number => share * share * (3 - 2 * share)

/** From fully off one edge to fully off the other. */
const travel = (t: number, { view, size }: Flight): number => -0.75 * size + t * (view.width + 1.5 * size)

/** The penguin chick walks in until the first, stands and throws until the second, then walks on. */
const TODDLE_STOP = 0.37
const TODDLE_GO = 0.63
/** How far a pair of its steps takes it, in widths of its box. */
const TODDLE_PACE = 0.6
/** The fewest steps it takes each way: on a narrow screen it steps shorter, not slower. */
const TODDLE_FEWEST_STEPS = 8
/** How far it tips from foot to foot, in degrees, and how much every step lifts it, in widths of its box. */
const TODDLE_TIP = 5
const TODDLE_BOB = 0.018
/** Its feet under the centre of its box, and the snow they stand on above the bottom of the screen, in widths of its box. */
const TODDLE_FEET = 0.325
const TODDLE_GROUND = 0.05
/** The share of a walk it keeps its pace for; over the rest it slows down to the stop. */
const TODDLE_STEADY = 0.75

/** The share of a walk done after the share `u` of its time: steady, then slowing down to a stop. */
const slowToStop = (u: number): number => {
    const pace = 2 / (1 + TODDLE_STEADY)
    return u <= TODDLE_STEADY ? pace * u : 1 - (pace * (1 - u) ** 2) / (2 * (1 - TODDLE_STEADY))
}

/** Where the chick's feet are, and how many steps it has taken to get there. */
const toddle = (t: number, { view, size }: Flight): { x: number; steps: number } => {
    // Each walk is half of the way: in from beyond the edge to the middle, and on from there.
    const walk = view.width / 2 + 0.75 * size
    // A whole number of steps each way: it stops, and leaves, with both feet down.
    const steps = Math.max(TODDLE_FEWEST_STEPS, Math.round((2 * walk) / (TODDLE_PACE * size)))
    let walked = 1
    if (t < TODDLE_STOP) walked = slowToStop(t / TODDLE_STOP)
    else if (t > TODDLE_GO) walked = 2 - slowToStop((1 - t) / (1 - TODDLE_GO))
    return { x: -0.75 * size + walked * walk, steps: walked * steps }
}

/** Tipped onto the foot that stays down (clockwise onto the leading one), level whenever both are. */
const tip = (t: number, flight: Flight): number => TODDLE_TIP * Math.sin(Math.PI * toddle(t, flight).steps)

/** The dog trots in until the first, stands (looks round, barks, spots the rabbit) until the second, then runs after it. */
const CHASE_STOP = 0.3
const CHASE_GO = 0.7
/** Where it stands, across the screen from the edge it came in at: the rabbit's bush (props/Bunny.vue) is well beyond. */
const CHASE_STAND = 0.3
/** How far a stride of its trot and a bound of its gallop take it, in widths of its box. */
const CHASE_TROT = 0.5
const CHASE_GALLOP = 0.9
/** The fewest strides it trots in with and the fewest bounds of the chase: on a narrow screen they get shorter, not slower. */
const CHASE_FEWEST_STRIDES = 3
const CHASE_FEWEST_BOUNDS = 4
/** How high the steps of a trot and the leaps of a gallop lift it, in widths of its box, and how far a bound rocks it, in degrees. */
const CHASE_BOB = 0.012
const CHASE_LEAP = 0.03
const CHASE_ROCK = 4
/** Where in a bound the chase starts (Dog.vue): hind paws down and pushing off, front ones already up. */
const CHASE_PUSH_OFF = 0.75

/** Where the dog is, where it is in its stride, and how far off the ground (0 to 1). */
const chase = (t: number, { view, size }: Flight): { x: number; stride: number; up: number; bounding: boolean } => {
    const stand = CHASE_STAND * view.width
    if (t < CHASE_GO) {
        const way = stand + 0.75 * size
        // Whole half strides: a trot stands square at every half, so the dog stops just as it will stand.
        const strides = Math.max(CHASE_FEWEST_STRIDES, Math.round((2 * way) / (CHASE_TROT * size)) / 2)
        const trotted = t < CHASE_STOP ? slowToStop(t / CHASE_STOP) : 1
        const stride = (trotted * strides) % 1
        // Up with each of its two steps, down when it stands square.
        return { x: -0.75 * size + trotted * way, stride, up: Math.sin(2 * Math.PI * stride) ** 2, bounding: false }
    }
    const way = view.width + 0.75 * size - stand
    // The chase is the stop the other way round: off from standing, then flat out.
    const run = 1 - slowToStop((1 - t) / (1 - CHASE_GO))
    const stride = (CHASE_PUSH_OFF + run * Math.max(CHASE_FEWEST_BOUNDS, way / (CHASE_GALLOP * size))) % 1
    // In the air stretched out (at 0) and gathered (at a half), a pair of paws down at the quarters between.
    return { x: stand + run * way, stride, up: Math.cos(2 * Math.PI * stride) ** 2, bounding: true }
}

/**
 * The seal pup's crossing, as shares of it: it galumphs along its rock until `crouch`, gathers itself
 * at the lip until `leap`, is through the surface at `splash`, comes up at `surface`, looks about
 * until `turn`, swims for good from `swim`, and is past the far edge at `out`. Its drawing
 * (SealPup.vue) and its scene (props/Rock.vue) keep these moments.
 */
export const PLUNGE = { crouch: 0.29, leap: 0.325, splash: 0.405, surface: 0.53, turn: 0.68, swim: 0.75, out: 0.95 } as const
/**
 * The water the pup leaps into is the screen itself: none of it is drawn, and what goes under it goes
 * out of sight past the bottom of the screen. Its surface is just above that, for the rings the pup
 * leaves on it to show; the top of the rock is this far above the surface. Both in widths of its box.
 */
export const PLUNGE_WATER = 0.04
const PLUNGE_ROCK = 0.2
/** The rock reaches this many widths of the pup's box from the edge it comes in at, but no less and no more than these shares of the screen. */
const PLUNGE_LEDGE = 0.9
const PLUNGE_LEDGE_SHARES = [0.3, 0.36] as const
/** The pup's belly under the centre of its box, and how far short of the lip its centre stops for its nose to be over it. */
const PLUNGE_BELLY = 0.135
const PLUNGE_REACH = 0.34
/** How far a galumph takes it, in widths of its box, the fewest it comes in with, and how much of its pace goes into the lunge. */
const PLUNGE_PACE = 0.45
const PLUNGE_FEWEST_GALUMPHS = 3
const PLUNGE_LUNGE = 0.6
/** Where in a galumph it lunges fastest (SealPup.vue: it has reared up and is flopping onto its chest). */
const PLUNGE_LUNGE_AT = 0.4
/** The leap: how far out it takes it, in widths of its box, and when it is at its top (a share of its time). */
const PLUNGE_JUMP = 0.75
const PLUNGE_TOP = 0.3
/** Under the water it goes this share of the screen along, but no less and no more than these widths of its box. */
const PLUNGE_GLIDE = 0.22
const PLUNGE_GLIDE_WIDTHS = [0.55, 1.1] as const
/** It comes up at least this far short of the far edge, and this far beyond where it went in, in widths of its box. */
const PLUNGE_SHORT = 0.22
const PLUNGE_BEYOND = 0.3
/** How hard it turns under the water, going down and coming up (the arms of the curve, in widths of its box), and how fast it still is when it comes up. */
const PLUNGE_DOWN = 0.42
const PLUNGE_UP = 0.34
const PLUNGE_WAY_ON = 1
/** Hanging in the water with its head out: how deep its centre is, in widths of its box, and how it is turned, in degrees. */
const PLUNGE_HANG = 0.1
const PLUNGE_HANG_TURN = -78
/** It bounces at the surface (radians per second) and settles (the share lost per second); it sways this far (degrees) and drifts on for this long (seconds). */
const PLUNGE_BOUNCE = 9
const PLUNGE_SETTLE = 3.2
const PLUNGE_SWAY = 4
const PLUNGE_DRIFT = 0.2
/** Swimming: how deep its centre is and how it is turned, head up. */
const PLUNGE_FLOAT = 0.035
const PLUNGE_FLOAT_TURN = -3
/** A stroke of its swim: how far it takes it, in widths of its box, the fewest of them, and how far each bobs it (widths) and rocks it (degrees). */
const PLUNGE_STROKE = 0.6
const PLUNGE_FEWEST_STROKES = 3
const PLUNGE_BOB = 0.01
const PLUNGE_ROCKING = 2.5

/**
 * Where the pup's water and its rock are on a screen, in pixels: the surface and the top of the rock
 * from the top of the screen; the lip of the rock, where the pup goes in and where it comes up from
 * the edge it comes in at.
 */
export function plungeMarks(view: Viewport, size: number): { water: number; rock: number; lip: number; entry: number; surface: number } {
    const water = view.height - PLUNGE_WATER * size
    const lip = clamp(PLUNGE_LEDGE * size, PLUNGE_LEDGE_SHARES[0] * view.width, PLUNGE_LEDGE_SHARES[1] * view.width)
    const entry = lip + (PLUNGE_JUMP - PLUNGE_REACH) * size
    const glide = clamp(PLUNGE_GLIDE * view.width, PLUNGE_GLIDE_WIDTHS[0] * size, PLUNGE_GLIDE_WIDTHS[1] * size)
    // On the narrowest screens it still comes up where it can be seen.
    const surface = Math.max(entry + PLUNGE_BEYOND * size, Math.min(entry + glide, view.width - PLUNGE_SHORT * size))
    return { water, rock: water - PLUNGE_ROCK * size, lip, entry, surface }
}

/** Where the pup's centre is, how it is turned (degrees), and where it is in a galumph or a stroke. */
const plunge = (t: number, flight: Flight): Point & { angle: number; stride: number } => {
    const { view, size, duration } = flight
    const { water, rock, lip, entry, surface } = plungeMarks(view, size)
    const lying = rock - PLUNGE_BELLY * size
    const edge = lip - PLUNGE_REACH * size

    if (t < PLUNGE.leap) {
        const way = edge + 0.75 * size
        // Whole galumphs: it reaches the lip as it lies, ready to gather itself.
        const galumphs = Math.max(PLUNGE_FEWEST_GALUMPHS, Math.round(way / (PLUNGE_PACE * size)))
        const done = (t < PLUNGE.crouch ? slowToStop(t / PLUNGE.crouch) : 1) * galumphs
        const stride = done % 1
        // It lunges and waits for its rump: more of a galumph's ground is covered in the middle of it.
        const quarter = 2 * Math.PI * (PLUNGE_LUNGE_AT - 0.25)
        const lunge = (PLUNGE_LUNGE / (2 * Math.PI)) * (Math.cos(quarter) - Math.cos(2 * Math.PI * stride - quarter))
        return { x: -0.75 * size + ((done + lunge) / galumphs) * way, y: lying, angle: 0, stride }
    }

    // The leap: up off the rock a little and down into the water, nose first.
    const rise = (water - lying) / (((1 - PLUNGE_TOP) / PLUNGE_TOP) ** 2 - 1)
    const leaping = (flown: number): Point & { dx: number; dy: number } => {
        const off = (flown - PLUNGE_TOP) / PLUNGE_TOP
        return {
            x: edge + flown * PLUNGE_JUMP * size,
            y: lying - rise * (1 - off * off),
            dx: PLUNGE_JUMP * size,
            dy: (2 * rise * off) / PLUNGE_TOP
        }
    }
    if (t < PLUNGE.splash) {
        const flown = (t - PLUNGE.leap) / (PLUNGE.splash - PLUNGE.leap)
        const { x, y, dx, dy } = leaping(flown)
        // It leaves the rock as it lay on it, and is turned into its way by the top of the leap.
        return { x, y, angle: smooth(within(flown, 0, PLUNGE_TOP)) * degrees(dy, dx), stride: 0 }
    }

    // Under the water: on down the way it went in, along, and up to where it will hang with its head out.
    const hang = { x: surface, y: water + PLUNGE_HANG * size }
    const up = { x: Math.cos((PLUNGE_HANG_TURN * Math.PI) / 180), y: Math.sin((PLUNGE_HANG_TURN * Math.PI) / 180) }
    const rising = (PLUNGE_WAY_ON * 3 * PLUNGE_UP * size) / (((PLUNGE.surface - PLUNGE.splash) * duration) / 1000)
    if (t < PLUNGE.surface) {
        const dived = (t - PLUNGE.splash) / (PLUNGE.surface - PLUNGE.splash)
        const went = leaping(1)
        const speed = Math.hypot(went.dx, went.dy)
        const down = { x: entry + (PLUNGE_DOWN * size * went.dx) / speed, y: water + (PLUNGE_DOWN * size * went.dy) / speed }
        const back = { x: hang.x - PLUNGE_UP * size * up.x, y: hang.y - PLUNGE_UP * size * up.y }
        // As fast as it went in to begin with, slower as the water takes its way off it.
        const fast = (speed * (PLUNGE.surface - PLUNGE.splash)) / (PLUNGE.splash - PLUNGE.leap) / (3 * PLUNGE_DOWN * size)
        const u = fast * (dived ** 3 - 2 * dived ** 2 + dived) + (3 * dived ** 2 - 2 * dived ** 3) + PLUNGE_WAY_ON * (dived ** 3 - dived ** 2)
        const curve = (from: number, first: number, second: number, to: number): { at: number; slope: number } => ({
            at: (1 - u) ** 3 * from + 3 * (1 - u) ** 2 * u * first + 3 * (1 - u) * u ** 2 * second + u ** 3 * to,
            slope: 3 * (1 - u) ** 2 * (first - from) + 6 * (1 - u) * u * (second - first) + 3 * u ** 2 * (to - second)
        })
        const across = curve(entry, down.x, back.x, hang.x)
        const deep = curve(water, down.y, back.y, hang.y)
        return { x: across.at, y: deep.at, angle: degrees(deep.slope, across.slope), stride: 0 }
    }

    // At the surface: it comes up with some way on, bounces, and is left hanging there, swaying.
    const hanging = (until: number): Point & { angle: number } => {
        const since = ((until - PLUNGE.surface) * duration) / 1000
        const bounce = Math.exp(-PLUNGE_SETTLE * since) * Math.sin(PLUNGE_BOUNCE * since)
        return {
            x: hang.x + rising * up.x * PLUNGE_DRIFT * (1 - Math.exp(-since / PLUNGE_DRIFT)),
            y: hang.y + ((rising * up.y) / PLUNGE_BOUNCE) * bounce,
            angle: PLUNGE_HANG_TURN + PLUNGE_SWAY * bounce
        }
    }
    if (t < PLUNGE.turn) return { ...hanging(t), stride: 0 }

    // Away: it tips forward as it gets going, and paddles off with its head up.
    const from = hanging(PLUNGE.turn)
    const far = view.width + 0.75 * size
    const pace = 2 / (1 + TODDLE_STEADY)
    const going = (share: number): number => from.x + (share < 1 ? 1 - slowToStop(1 - share) : 1 + (share - 1) * pace) * (far - from.x)
    const x = going((t - PLUNGE.turn) / (PLUNGE.out - PLUNGE.turn))
    const start = going((PLUNGE.swim - PLUNGE.turn) / (PLUNGE.out - PLUNGE.turn))
    const strokes = Math.max(PLUNGE_FEWEST_STROKES, (far - start) / (PLUNGE_STROKE * size))
    const stride = t < PLUNGE.swim ? 0 : (((x - start) / (far - start)) * strokes) % 1
    const level = smooth(within(t, PLUNGE.turn, PLUNGE.swim))
    const stroke = Math.sin(2 * Math.PI * stride)
    return {
        x,
        y: from.y + level * (water + PLUNGE_FLOAT * size - from.y) + PLUNGE_BOB * size * stroke,
        angle: from.angle + level * (PLUNGE_FLOAT_TURN - from.angle) - PLUNGE_ROCKING * stroke,
        stride
    }
}

const PATHS: Record<PathKind, Path> = {
    // Bounding strides along a low, gentle rise.
    gallop: {
        position: (t, flight) => {
            const stride = Math.abs(Math.sin((Math.PI * t * flight.duration) / GALLOP_STRIDE_MS))
            return {
                x: travel(t, flight),
                y: flight.view.height * 0.7 - flight.view.height * 0.07 * Math.sin(Math.PI * t) - flight.size * 0.09 * stride
            }
        },
        lean: 0.35,
        maxLean: 7
    },
    // A long swoop across the upper half, lifted a little by every wing beat.
    soar: {
        position: (t, flight) => {
            const beat = Math.sin((2 * Math.PI * t * flight.duration) / WING_BEAT_MS)
            return {
                x: travel(t, flight),
                y: flight.view.height * 0.36 + flight.view.height * 0.14 * Math.sin(2 * Math.PI * t * 1.1 + 0.5) - flight.size * 0.025 * beat
            }
        },
        lean: 0.7,
        maxLean: 20
    },
    // A lazy wave through the middle, on its back all the way.
    swim: {
        position: (t, flight) => ({
            x: travel(t, flight),
            y: flight.view.height * 0.56 + flight.view.height * 0.055 * Math.sin(2 * Math.PI * t * 2.1)
        }),
        lean: 0.6,
        maxLean: 12
    },
    // Small steps along the bottom, tipping from foot to foot, with a stop in the middle of the screen.
    toddle: {
        position: (t, flight) => {
            const { x, steps } = toddle(t, flight)
            const tipped = (tip(t, flight) * Math.PI) / 180
            const feet = flight.size * TODDLE_FEET
            // The box turns around its centre, the chick around its feet: the centre swings over them.
            return {
                x: x + feet * Math.sin(tipped),
                y:
                    flight.view.height -
                    flight.size * TODDLE_GROUND -
                    feet * Math.cos(tipped) -
                    flight.size * TODDLE_BOB * Math.sin(Math.PI * steps) ** 2
            }
        },
        lean: 0,
        maxLean: 0,
        sway: tip,
        stride: (t, flight) => (toddle(t, flight).steps / 2) % 1,
        act: (t) => within(t, TODDLE_STOP, TODDLE_GO)
    },
    // Along a rock, off its lip into the water, up again further out, and away with its head above the surface.
    plunge: {
        position: (t, flight) => plunge(t, flight),
        lean: 0,
        maxLean: 0,
        sway: (t, flight) => plunge(t, flight).angle,
        stride: (t, flight) => plunge(t, flight).stride,
        act: (t) => within(t, PLUNGE.crouch, PLUNGE.swim)
    },
    // A trot in along the bottom, a stop a third of the way across, and a gallop out after the rabbit.
    chase: {
        position: (t, flight) => {
            const { x, up, bounding } = chase(t, flight)
            // Its box stands on the bottom of the screen, as the bush's does: both draw the ground they share.
            return { x, y: flight.view.height - flight.size * (0.375 + (bounding ? CHASE_LEAP : CHASE_BOB) * up) }
        },
        lean: 0,
        maxLean: 0,
        // Nose up when it is stretched out, down when it is gathered, level when it pushes off and lands.
        sway: (t, flight) => {
            const { stride, bounding } = chase(t, flight)
            return bounding ? -CHASE_ROCK * Math.cos(2 * Math.PI * stride) : 0
        },
        stride: (t, flight) => chase(t, flight).stride,
        act: (t) => within(t, CHASE_STOP, CHASE_GO)
    }
}

const SLOPE_STEP = 0.002

/** The creature's pose at progress `t`, mirrored when it crosses from right to left. */
export function poseAt(t: number, flight: Flight): Pose {
    const path = PATHS[flight.kind]
    const here = path.position(t, flight)
    const before = path.position(t - SLOPE_STEP, flight)
    const after = path.position(t + SLOPE_STEP, flight)

    const slope = (Math.atan2(after.y - before.y, after.x - before.x) * 180) / Math.PI
    const angle = clamp(slope * path.lean, -path.maxLean, path.maxLean) + (path.sway?.(t, flight) ?? 0)

    return {
        x: flight.direction === 1 ? here.x : flight.view.width - here.x,
        y: here.y,
        angle,
        stride: path.stride?.(t, flight) ?? 0,
        act: path.act?.(t) ?? 0
    }
}

/**
 * Where a point of the creature is in the viewport: `offset` is measured from its centre, in
 * pixels, on the creature as drawn (facing right, level).
 */
export function pointOn(pose: Pick<Pose, 'x' | 'y' | 'angle'>, offset: Point, direction: Direction): Point {
    const radians = (pose.angle * Math.PI) / 180
    const x = offset.x * Math.cos(radians) - offset.y * Math.sin(radians)
    const y = offset.x * Math.sin(radians) + offset.y * Math.cos(radians)
    return { x: pose.x + direction * x, y: pose.y + y }
}

/** The transform that puts a creature's box (`width` x `height`, at the origin) into its pose. */
export function poseTransform(pose: Pick<Pose, 'x' | 'y' | 'angle'>, width: number, height: number, direction: Direction): string {
    const x = (pose.x - width / 2).toFixed(1)
    const y = (pose.y - height / 2).toFixed(1)
    return `translate3d(${x}px, ${y}px, 0) scaleX(${direction}) rotate(${pose.angle.toFixed(2)}deg)`
}
