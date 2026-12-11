import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PLUNGE_WATER } from '@/components/celebration/choreography'
import { createTrail, type Trail } from '@/components/celebration/trail'

// What the seal pup leaves behind knows where its water is - the screen itself, with its surface at
// the bottom of it: stars along the rock, nothing from under the water, and spray thrown off the
// surface as it swims.

type Seen = { x: number; y: number; shape: 'bubble' | 'drop' | 'star' | 'other' }

const VIEW = { width: 1200, height: 800 }
/** As wide as the trail's own measure: a pixel here is a pixel in its recipes. */
const SIZE = 300
const SURFACE = VIEW.height - PLUNGE_WATER * SIZE
const FRAME_S = 1 / 60

/**
 * A canvas that keeps what is drawn on it, frame by frame: where each thing is, and what it is
 * (told by how it is drawn: a bubble is outlined, a drop has a curved tail, a star has corners).
 */
function recorder(): { canvas: HTMLCanvasElement; frames: Seen[][]; all: () => Seen[] } {
    const frames: Seen[][] = []
    let frame: Seen[] = []
    let thing: { at: { x: number; y: number } | null; drawn: Set<string> } | null = null
    const context = new Proxy(
        {},
        {
            get: (_target, name) => {
                if (name === 'createLinearGradient' || name === 'createRadialGradient') return () => ({ addColorStop: (): void => undefined })
                return (...args: number[]): void => {
                    if (name === 'clearRect') {
                        frame = []
                        frames.push(frame)
                    } else if (name === 'save') {
                        thing = { at: null, drawn: new Set() }
                    } else if (name === 'restore' && thing) {
                        const { at, drawn } = thing
                        const shape = drawn.has('stroke')
                            ? 'bubble'
                            : drawn.has('quadraticCurveTo')
                              ? 'drop'
                              : drawn.has('closePath')
                                ? 'star'
                                : 'other'
                        frame.push({ x: at?.x ?? Number.NaN, y: at?.y ?? Number.NaN, shape })
                        thing = null
                    } else if (name === 'translate' && thing && !thing.at) {
                        thing.at = { x: args[0] ?? Number.NaN, y: args[1] ?? Number.NaN }
                    } else if (typeof name === 'string') {
                        thing?.drawn.add(name)
                    }
                }
            },
            set: () => true
        }
    )
    const canvas = { width: 0, height: 0, getContext: () => context } as unknown as HTMLCanvasElement
    return { canvas, frames, all: () => frames.flat() }
}

/** Steps a trail for some seconds, its creature where `where` says at each moment (or gone). */
function run(trail: Trail, seconds: number, where: (elapsed: number) => { x: number; y: number } | null): void {
    trail.resize(VIEW.width, VIEW.height)
    for (let elapsed = 0; elapsed < seconds; elapsed += FRAME_S) {
        const emitter = where(elapsed)
        trail.step({ dt: FRAME_S, emitter, centre: emitter, size: SIZE, direction: 1 })
    }
}

const ON_THE_ROCK = SURFACE - 100
const DEEP = SURFACE + 0.4 * SIZE
const JUST_UNDER = SURFACE + 0.1 * SIZE
/** Crossing at 300 pixels a second, at a height. */
const along = (y: number) => (elapsed: number) => ({ x: 100 + 300 * elapsed, y })
const still = (y: number) => () => ({ x: 400, y })
const gone = (): null => null
const shapes = (seen: Seen[]): Set<string> => new Set(seen.map(({ shape }) => shape))

describe('the seal pup’s trail', () => {
    beforeEach(() => {
        // The same scatter every time.
        let seed = 12345
        vi.spyOn(Math, 'random').mockImplementation(() => {
            seed = (seed * 1103515245 + 12345) % 2147483648
            return seed / 2147483648
        })
    })

    afterEach(() => {
        vi.restoreAllMocks()
    })

    it('has its water at the bottom of the screen', () => {
        expect(VIEW.height - SURFACE).toBeGreaterThan(0)
        expect(VIEW.height - SURFACE).toBeLessThan(0.06 * SIZE)
    })

    it('leaves stars along the rock by the ground it covers, and nothing while it lies still', () => {
        const moving = recorder()
        run(createTrail('splash', moving.canvas), 1, along(ON_THE_ROCK))
        const left = moving.all()
        expect(left.length).toBeGreaterThan(0)
        expect(shapes(left)).toEqual(new Set(['star']))
        // Dry: nothing of it is in the water.
        for (const { y } of left) expect(y).toBeLessThan(SURFACE)

        const lying = recorder()
        const trail = createTrail('splash', lying.canvas)
        run(trail, 1, still(ON_THE_ROCK))
        expect(lying.all()).toHaveLength(0)
        expect(trail.alive).toBe(false)
    })

    it('leaves nothing from deep under the water, however fast it goes: it is out of sight there', () => {
        for (const where of [along(DEEP), still(DEEP)]) {
            const { canvas, all } = recorder()
            const trail = createTrail('splash', canvas)
            run(trail, 2, where)
            expect(all()).toHaveLength(0)
            expect(trail.alive).toBe(false)
        }
    })

    it('throws spray off the surface as it swims just under it: up from the water, and back into it', () => {
        const { canvas, frames, all } = recorder()
        const trail = createTrail('splash', canvas)
        run(trail, 2, along(JUST_UNDER))

        const drops = all().filter(({ shape }) => shape === 'drop')
        const stars = all().filter(({ shape }) => shape === 'star')
        expect(shapes(all())).toEqual(new Set(['drop', 'star']))
        expect(drops.length).toBeGreaterThan(20)
        // Off the surface over its flippers, not from down where they are: none of it is ever under the water...
        for (const { y } of [...drops, ...stars]) expect(y).toBeLessThan(SURFACE + 4)
        // ...it is thrown well up into the air...
        expect(Math.min(...drops.map(({ y }) => y))).toBeLessThan(SURFACE - 25)
        // ...and behind the pup, which is going to the right.
        const last = frames.at(-1) ?? []
        const flippers = along(JUST_UNDER)(2 - FRAME_S).x
        expect(last.some(({ shape }) => shape === 'drop')).toBe(true)
        for (const { x, shape } of last) if (shape === 'drop') expect(x).toBeLessThan(flippers + 20)

        // What goes up comes down and is gone at the surface: nothing is left hanging once the pup is away.
        const before = frames.length
        run(trail, 2, gone)
        for (const { y, shape } of frames.slice(before).flat()) if (shape === 'drop') expect(y).toBeLessThan(SURFACE + 4)
        expect(trail.alive).toBe(false)
    })

    it('throws none while the pup hangs still at the surface', () => {
        const { canvas, all } = recorder()
        const trail = createTrail('splash', canvas)
        run(trail, 2, still(JUST_UNDER))
        expect(all()).toHaveLength(0)
        expect(trail.alive).toBe(false)
    })

    it('keeps its water where the screen puts it: lower on a taller screen', () => {
        const { canvas, all } = recorder()
        const trail = createTrail('splash', canvas)
        trail.resize(VIEW.width, VIEW.height + 200)
        // Where the surface was is now 200 pixels of air above it: only stars there, as on the rock.
        for (let elapsed = 0; elapsed < 1; elapsed += FRAME_S) {
            const emitter = along(JUST_UNDER)(elapsed)
            trail.step({ dt: FRAME_S, emitter, centre: emitter, size: SIZE, direction: 1 })
        }
        expect(shapes(all())).toEqual(new Set(['star']))
    })

    it('still knows its water where there is no canvas to draw on', () => {
        const dry = createTrail('splash', null)
        run(dry, 1, still(ON_THE_ROCK))
        expect(dry.alive).toBe(false)
        run(dry, 1, along(ON_THE_ROCK))
        expect(dry.alive).toBe(true)

        const deep = createTrail('splash', null)
        run(deep, 1, along(DEEP))
        expect(deep.alive).toBe(false)

        const swimming = createTrail('splash', null)
        run(swimming, 1, along(JUST_UNDER))
        expect(swimming.alive).toBe(true)
        run(swimming, 3, gone)
        expect(swimming.alive).toBe(false)
    })
})

describe('the other trails', () => {
    it.each(['rainbow', 'embers', 'bubbles', 'snow', 'paws'] as const)(
        '%s has no water to mind: it is left wherever the creature is',
        (kind) => {
            for (const height of [ON_THE_ROCK, DEEP]) {
                const { canvas, all } = recorder()
                const trail = createTrail(kind, canvas)
                run(trail, 1, along(height))
                expect(all().length).toBeGreaterThan(0)
                expect(trail.alive).toBe(true)
            }
        }
    )
})
