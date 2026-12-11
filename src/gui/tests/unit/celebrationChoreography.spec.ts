import { describe, expect, it } from 'vitest'
import {
    PLUNGE,
    plungeMarks,
    pointOn,
    poseAt,
    poseTransform,
    type Flight,
    type PathKind,
    type Viewport
} from '@/components/celebration/choreography'
import { CREATURE_IDS, CREATURES, nextCreature, pickCreature } from '@/components/celebration/creatures'

// A celebration creature crosses the whole screen: it comes in from beyond one edge, leaves beyond
// the other, and stays where it can be seen in between.

const KINDS: PathKind[] = ['gallop', 'soar', 'swim', 'toddle', 'plunge', 'chase']
/** The penguin chick, the seal pup and the dog stop on the way; the others keep going. */
const NON_STOP = KINDS.filter((kind) => kind !== 'toddle' && kind !== 'plunge' && kind !== 'chase')
// When the chick stands still (TODDLE_STOP and TODDLE_GO in choreography.ts), and where its feet are under its centre.
const STOP = 0.37
const GO = 0.63
const FEET = 0.325
// When the dog stands (CHASE_STOP and CHASE_GO), where (CHASE_STAND), and where in a bound it starts its chase (CHASE_PUSH_OFF).
const CHASE_STOP = 0.3
const CHASE_GO = 0.7
const CHASE_STAND = 0.3
const PUSH_OFF = 0.75
const DESKTOP = { width: 1920, height: 1080 }
const LAPTOP = { width: 1280, height: 720 }
const PHONE = { width: 390, height: 844 }
const VIEWS = [DESKTOP, LAPTOP, PHONE]
const SIZE = 300

const flight = (kind: PathKind, view = DESKTOP, direction: 1 | -1 = 1): Flight => ({ kind, view, size: SIZE, duration: 4200, direction })

describe('celebration paths', () => {
    it.each(KINDS)('%s starts and ends with the creature fully off the screen', (kind) => {
        for (const view of VIEWS) {
            const start = poseAt(0, flight(kind, view))
            const end = poseAt(1, flight(kind, view))
            expect(start.x + SIZE / 2).toBeLessThanOrEqual(0)
            expect(end.x - SIZE / 2).toBeGreaterThanOrEqual(view.width)
        }
    })

    it.each(KINDS)('%s keeps the creature inside the height of the screen and never takes it back', (kind) => {
        for (const view of VIEWS) {
            let previous = poseAt(0, flight(kind, view))
            for (let step = 1; step <= 200; step++) {
                const pose = poseAt(step / 200, flight(kind, view))
                expect(pose.y).toBeGreaterThan(0)
                // The seal pup's water is the screen itself: what goes under it goes out of sight below the screen ('the plunge' tells how).
                if (kind !== 'plunge') expect(pose.y).toBeLessThan(view.height)
                expect(pose.x).toBeGreaterThanOrEqual(previous.x)
                previous = pose
            }
        }
    })

    it.each(NON_STOP)('%s keeps the creature moving all the way', (kind) => {
        for (const view of VIEWS) {
            let previous = poseAt(0, flight(kind, view))
            for (let step = 1; step <= 200; step++) {
                const pose = poseAt(step / 200, flight(kind, view))
                expect(pose.x).toBeGreaterThan(previous.x)
                previous = pose
            }
        }
    })

    it.each(KINDS)('%s mirrors when the creature crosses from right to left', (kind) => {
        const view = LAPTOP
        for (const t of [0, 0.25, 0.5, 0.8, 1]) {
            const right = poseAt(t, flight(kind, view, 1))
            const left = poseAt(t, flight(kind, view, -1))
            expect(left.x).toBeCloseTo(view.width - right.x, 6)
            expect(left.y).toBeCloseTo(right.y, 6)
            expect(left.angle).toBeCloseTo(right.angle, 6)
            expect(left.stride).toBeCloseTo(right.stride, 6)
            expect(left.act).toBeCloseTo(right.act, 6)
        }
    })

    it('keeps the swimmer on its back all the way', () => {
        for (let step = 0; step <= 200; step++) {
            expect(Math.abs(poseAt(step / 200, flight('swim')).angle)).toBeLessThanOrEqual(12)
        }
    })

    it.each(NON_STOP)('%s has no steps to count and nothing to stop for', (kind) => {
        for (const t of [0, 0.2, 0.5, 0.8, 1]) {
            const pose = poseAt(t, flight(kind))
            expect(pose.stride).toBe(0)
            expect(pose.act).toBe(0)
        }
    })
})

describe('the toddle', () => {
    /** Where the chick's feet are: under the centre of its box, however it is tipped. */
    const feet = (t: number, view = DESKTOP): { x: number; y: number } => {
        const pose = poseAt(t, flight('toddle', view))
        return pointOn(pose, { x: 0, y: SIZE * FEET }, 1)
    }

    it('stands in the middle of the screen, straight and on both feet, for as long as its act takes', () => {
        for (const view of VIEWS) {
            for (const t of [STOP, 0.45, 0.5, 0.58, GO]) {
                const pose = poseAt(t, flight('toddle', view))
                expect(pose.x).toBeCloseTo(view.width / 2, 6)
                expect(pose.angle).toBeCloseTo(0, 6)
                // Both feet are down at the start and in the middle of a pair of steps.
                expect((pose.stride * 2) % 1).toBeCloseTo(0, 6)
                // The bottom of its box (4:3) is the bottom of the screen: nothing of it is cut off.
                expect(pose.y + (SIZE * 0.75) / 2).toBeCloseTo(view.height, 6)
            }
        }
    })

    it('goes through its act while it stands: nothing of it before, all of it after', () => {
        for (const t of [0, 0.2, STOP]) expect(poseAt(t, flight('toddle')).act).toBe(0)
        for (const t of [GO, 0.8, 1]) expect(poseAt(t, flight('toddle')).act).toBe(1)
        expect(poseAt(0.5, flight('toddle')).act).toBeCloseTo(0.5, 6)

        let previous = 0
        for (let step = 0; step <= 100; step++) {
            const { act } = poseAt(STOP + ((GO - STOP) * step) / 100, flight('toddle'))
            expect(act).toBeGreaterThanOrEqual(previous)
            previous = act
        }
    })

    it('takes a whole number of steps each way, so it comes in, stops and leaves on both feet', () => {
        for (const view of VIEWS) {
            for (const t of [0, STOP, GO, 1]) {
                const { stride } = poseAt(t, flight('toddle', view))
                // The stride is a share of a pair of steps: both feet are down at 0 and at a half, and 1 is 0 again.
                const offBeat = Math.abs(((stride * 2 + 0.5) % 1) - 0.5)
                expect(offBeat).toBeCloseTo(0, 6)
            }
        }
    })

    it('tips from foot to foot as it walks, and both ways the same', () => {
        const angles = Array.from({ length: 400 }, (_, step) => poseAt((STOP * step) / 400, flight('toddle')).angle)
        expect(Math.max(...angles)).toBeGreaterThan(4)
        expect(Math.max(...angles)).toBeLessThanOrEqual(5)
        expect(Math.min(...angles)).toBeLessThan(-4)
        expect(Math.min(...angles)).toBeGreaterThanOrEqual(-5)
    })

    it('counts its steps by the ground it covers: as many in as out, and at least four pairs on the narrowest screen', () => {
        for (const view of VIEWS) {
            const pairs = (from: number, to: number): number => {
                let wraps = 0
                let previous = poseAt(from, flight('toddle', view)).stride
                for (let step = 1; step <= 2000; step++) {
                    const { stride } = poseAt(from + ((to - from) * step) / 2000, flight('toddle', view))
                    if (stride < previous - 0.5) wraps++
                    previous = stride
                }
                return wraps
            }
            // A pair that ends exactly at the stop has not wrapped yet: the walk in may count one fewer.
            expect(pairs(0, STOP)).toBeGreaterThanOrEqual(3)
            expect(pairs(0, 1)).toBeGreaterThanOrEqual(7)
            expect(Math.abs(pairs(0, STOP) - pairs(GO, 1))).toBeLessThanOrEqual(1)
        }
    })

    it('walks at one pace until it slows for the stop, however it tips', () => {
        // Its feet, not the centre of its box, which swings over them with every step.
        const strides = Array.from({ length: 40 }, (_, step) => feet((STOP * 0.7 * (step + 1)) / 40).x - feet((STOP * 0.7 * step) / 40).x)
        for (const stride of strides) expect(stride).toBeCloseTo(strides[0] as number, 6)
    })

    it('tips over its feet: they stay on the snow and only ever go forward', () => {
        for (const view of VIEWS) {
            const ground = view.height - SIZE * 0.05
            let previous = feet(0, view)
            for (let step = 1; step <= 400; step++) {
                const now = feet(step / 400, view)
                expect(now.x).toBeGreaterThanOrEqual(previous.x - 1e-9)
                // A step lifts the chick by a few pixels, never more, and never pushes it into the snow.
                expect(now.y).toBeLessThanOrEqual(ground + 1e-9)
                expect(now.y).toBeGreaterThan(ground - SIZE * 0.02)
                previous = now
            }
        }
    })

    it('steps with the ground it covers: slower towards the stop, and off again from standing', () => {
        const x = (t: number): number => feet(t).x
        const early = x(0.1) - x(0.05)
        const late = x(STOP) - x(STOP - 0.05)
        expect(late).toBeLessThan(early * 0.7)
        const leaving = x(GO + 0.05) - x(GO)
        expect(leaving).toBeCloseTo(late, 6)
    })
})

describe('the plunge', () => {
    // The seal pup galumphs along a flat rock, leaps off it into the water, comes up further out, and swims away.
    // None of the water is drawn: the screen is the water, and under it the pup is out of sight below the screen.
    // Its box is as wide as the overlay makes it on each screen (CelebrationOverlay.vue): a third of the screen, within limits.
    const TINY = { width: 320, height: 568 }
    const FOLDED = { width: 280, height: 653 }
    const SCREENS: { view: Viewport; size: number }[] = [
        { view: DESKTOP, size: 365 },
        { view: LAPTOP, size: 282 },
        { view: PHONE, size: 173 },
        { view: TINY, size: 173 },
        // So narrow that it has to come up sooner than it would, to come up on the screen at all.
        { view: FOLDED, size: 173 }
    ]
    const DURATION = CREATURES.seal.duration
    const pup = (t: number, { view, size } = SCREENS[0]!): ReturnType<typeof poseAt> =>
        poseAt(t, { kind: 'plunge', view, size, duration: DURATION, direction: 1 })
    /** Moments from one to another, the ends left out. */
    const between = (from: number, to: number, count = 60): number[] =>
        Array.from({ length: count - 1 }, (_, index) => from + ((to - from) * (index + 1)) / count)
    /** How many times the stride starts over between two moments. */
    const strides = (from: number, to: number, screen = SCREENS[0]!): number => {
        let wraps = 0
        let previous = pup(from, screen).stride
        for (const t of [...between(from, to, 4000), to]) {
            const { stride } = pup(t, screen)
            if (stride < previous - 0.5) wraps++
            previous = stride
        }
        return wraps
    }

    it('keeps the moments its drawing and its scene were made for', () => {
        // SealPup.vue tells its story between these and Rock.vue times its splashes by them: move one, and both are to be drawn again.
        expect(PLUNGE).toEqual({ crouch: 0.29, leap: 0.325, splash: 0.405, surface: 0.53, turn: 0.68, swim: 0.75, out: 0.95 })
        expect(CREATURES.seal.path).toBe('plunge')
    })

    it('takes the bottom of any screen for its water: the rock at the edge it comes in at, and room to go in and to come up further out', () => {
        for (const { view, size } of SCREENS) {
            const { water, rock, lip, entry, surface } = plungeMarks(view, size)
            // The surface is the bottom of the screen, a ring's height above it, and the top of the rock stands well out of it.
            expect(water).toBeLessThan(view.height)
            expect(water).toBeGreaterThan(view.height - 0.06 * size)
            expect(rock).toBeLessThan(water - 0.15 * size)
            // The rock takes a third of the screen or so, however small or large the pup is on it.
            expect(lip).toBeGreaterThanOrEqual(view.width * 0.3 - 1e-9)
            expect(lip).toBeLessThanOrEqual(view.width * 0.36 + 1e-9)
            // It goes in clear of the rock, and comes up further from it - with its whole head still on the screen.
            expect(entry).toBeGreaterThan(lip + 0.2 * size)
            expect(surface).toBeGreaterThanOrEqual(entry + 0.3 * size - 1e-9)
            expect(surface).toBeLessThanOrEqual(view.width - 0.2 * size)
        }
        // On a wide screen it glides further under the water than on a narrow one.
        const far = (index: number): number => {
            const { entry, surface } = plungeMarks(SCREENS[index]!.view, SCREENS[index]!.size)
            return (surface - entry) / SCREENS[index]!.size
        }
        expect(far(0)).toBeGreaterThan(far(3))
        expect(far(3)).toBeGreaterThan(far(4))
    })

    it('galumphs along the flat top of its rock: level, its belly on it all the way, in whole galumphs', () => {
        for (const screen of SCREENS) {
            const { rock, lip } = plungeMarks(screen.view, screen.size)
            const lying = pup(0, screen).y
            // Its belly is under the middle of its box: the middle is a little above the rock.
            expect(rock - lying).toBeGreaterThan(0.1 * screen.size)
            expect(rock - lying).toBeLessThan(0.2 * screen.size)
            for (const t of between(0, PLUNGE.crouch)) {
                const pose = pup(t, screen)
                expect(pose.y).toBeCloseTo(lying, 6)
                expect(pose.angle).toBe(0)
                expect(pose.act).toBe(0)
                // Its nose never gets beyond the lip before it leaps.
                expect(pose.x).toBeLessThan(lip)
            }
            // At least three galumphs, and it arrives at the end of one: lying, ready to gather itself.
            expect(strides(0, PLUNGE.crouch - 1e-6, screen)).toBeGreaterThanOrEqual(2)
            expect(pup(PLUNGE.crouch - 1e-6, screen).stride).toBeGreaterThan(0.99)
            expect(pup(PLUNGE.crouch, screen).stride).toBe(0)
        }
        // More rock, more galumphs.
        expect(strides(0, PLUNGE.crouch, SCREENS[0])).toBeGreaterThanOrEqual(strides(0, PLUNGE.crouch, SCREENS[3]))
    })

    it('lunges and waits for its rump: it covers more ground in the middle of a galumph than at its ends', () => {
        // Evenly through its first galumphs, before it slows for the lip.
        const samples = between(0, PLUNGE.crouch * 0.5, 600).map((t) => pup(t))
        const paces = samples.slice(1).map((pose, index) => ({ stride: pose.stride, pace: pose.x - samples[index]!.x }))
        const mean = (wanted: (stride: number) => boolean): number => {
            const chosen = paces.filter(({ stride }) => wanted(stride))
            return chosen.reduce((sum, { pace }) => sum + pace, 0) / chosen.length
        }
        expect(mean((stride) => stride > 0.3 && stride < 0.5)).toBeGreaterThan(mean((stride) => stride < 0.1 || stride > 0.9) * 1.8)
        // But it never slides back.
        for (const { pace } of paces) expect(pace).toBeGreaterThan(0)
    })

    it('gathers itself at the lip without moving, its nose over the edge', () => {
        for (const screen of SCREENS) {
            const { lip } = plungeMarks(screen.view, screen.size)
            const still = pup(PLUNGE.crouch, screen)
            // The front of its box is past the lip; its middle is not.
            expect(still.x).toBeLessThan(lip)
            expect(still.x + screen.size / 2).toBeGreaterThan(lip)
            for (const t of [...between(PLUNGE.crouch, PLUNGE.leap, 10), PLUNGE.leap - 1e-9]) {
                const pose = pup(t, screen)
                expect(pose.x).toBeCloseTo(still.x, 6)
                expect(pose.y).toBeCloseTo(still.y, 6)
                expect(pose.angle).toBe(0)
                expect(pose.stride).toBe(0)
            }
        }
    })

    it('leaps up off the rock and comes down nose first, into the water where its marks say', () => {
        for (const screen of SCREENS) {
            const { water, lip, entry } = plungeMarks(screen.view, screen.size)
            const lying = pup(PLUNGE.crouch, screen).y
            // Off as it lay: nothing jumps when the leap begins.
            const off = pup(PLUNGE.leap, screen)
            expect(off.x).toBeCloseTo(pup(PLUNGE.leap - 1e-9, screen).x, 3)
            expect(off.y).toBeCloseTo(lying, 6)
            expect(off.angle).toBeCloseTo(0, 6)

            const flown = between(PLUNGE.leap, PLUNGE.splash).map((t) => pup(t, screen))
            const top = Math.min(...flown.map((pose) => pose.y))
            // Up a little first, never under the water before the splash, and always forward.
            expect(lying - top).toBeGreaterThan(0.02 * screen.size)
            expect(lying - top).toBeLessThan(0.25 * screen.size)
            for (const pose of flown) expect(pose.y).toBeLessThan(water)
            expect(flown.at(-1)!.x).toBeGreaterThan(lip)

            // It goes in at the splash: its middle at the surface, at the entry, steeply nose down.
            const went = pup(PLUNGE.splash, screen)
            expect(went.x).toBeCloseTo(entry, 3)
            expect(went.y).toBeCloseTo(water, 3)
            expect(went.angle).toBeGreaterThan(40)
            expect(went.angle).toBeLessThan(75)
            expect(pup(PLUNGE.splash - 1e-6, screen).angle).toBeCloseTo(went.angle, 1)
        }
    })

    it('turns along its way through the air and under the water, without a jerk', () => {
        for (const screen of SCREENS) {
            const moments = [PLUNGE.leap, ...between(PLUNGE.leap, PLUNGE.surface, 400), PLUNGE.surface]
            for (let index = 1; index < moments.length; index++) {
                const turned = pup(moments[index]!, screen).angle - pup(moments[index - 1]!, screen).angle
                expect(Math.abs(turned)).toBeLessThan(6)
            }
            // Under the water its spine lies along its way.
            for (const t of between(PLUNGE.splash + 0.01, PLUNGE.surface - 0.01, 20)) {
                const step = 1e-5
                const before = pup(t - step, screen)
                const after = pup(t + step, screen)
                const way = (Math.atan2(after.y - before.y, after.x - before.x) * 180) / Math.PI
                expect(pup(t, screen).angle).toBeCloseTo(way, 0)
            }
        }
    })

    it('goes out of sight under the bottom of the screen, and comes up further from the rock than it went in', () => {
        for (const screen of SCREENS) {
            const { water, entry, surface } = plungeMarks(screen.view, screen.size)
            const dive = between(PLUNGE.splash, PLUNGE.surface, 200).map((t) => pup(t, screen))
            for (const pose of dive) expect(pose.y).toBeGreaterThan(water - 1e-6)
            // In the middle of its dive nothing of it is left on the screen: not its nose, not its hind flippers, not its back.
            for (const t of between(0.45, 0.475, 10)) {
                const pose = pup(t, screen)
                const turned = (pose.angle * Math.PI) / 180
                const reach = 0.335 * screen.size * Math.abs(Math.sin(turned)) + 0.14 * screen.size * Math.abs(Math.cos(turned))
                expect(pose.y - reach).toBeGreaterThan(screen.view.height)
            }
            // Nose down as it goes in, nose up as it comes back.
            expect(dive[10]!.angle).toBeGreaterThan(20)
            expect(dive.at(-10)!.angle).toBeLessThan(-40)

            const up = pup(PLUNGE.surface, screen)
            expect(up.x).toBeCloseTo(surface, 3)
            expect(up.x).toBeGreaterThan(entry + 0.3 * screen.size - 1e-6)
            // It does not stop dead on the way: no jump where the dive ends and the hanging begins.
            const last = pup(PLUNGE.surface - 1e-6, screen)
            expect(last.x).toBeCloseTo(up.x, 2)
            expect(last.y).toBeCloseTo(up.y, 2)
            expect(last.angle).toBeCloseTo(up.angle, 0)
        }
    })

    it('hangs in the water with its head out, upright, bobbing less and less, for a look round', () => {
        for (const screen of SCREENS) {
            const { water, surface } = plungeMarks(screen.view, screen.size)
            const rest = pup(PLUNGE.turn - 1e-6, screen)
            // Its middle is under the surface and its head, at the front of its box, well above it.
            expect(rest.y).toBeGreaterThan(water)
            expect(rest.y).toBeLessThan(water + 0.15 * screen.size)
            expect(rest.angle).toBeLessThan(-70)
            expect(rest.angle).toBeGreaterThan(-90)
            const head = pointOn(rest, { x: 0.235 * screen.size, y: 0 }, 1)
            expect(head.y).toBeLessThan(water - 0.1 * screen.size)
            // That is all there is to see of it: its hind flippers are far under the bottom of the screen.
            expect(pointOn(rest, { x: -0.3 * screen.size, y: 0 }, 1).y).toBeGreaterThan(screen.view.height + 0.1 * screen.size)

            const hung = between(PLUNGE.surface, PLUNGE.turn, 200).map((t) => pup(t, screen))
            for (const pose of hung) {
                expect(pose.stride).toBe(0)
                // It stays where it came up: a drift of a few pixels, never back.
                expect(pose.x).toBeGreaterThanOrEqual(surface - 1e-6)
                expect(pose.x).toBeLessThan(surface + 0.08 * screen.size)
                expect(Math.abs(pose.y - rest.y)).toBeLessThan(0.08 * screen.size)
                expect(Math.abs(pose.angle - rest.angle)).toBeLessThan(5)
            }
            // It comes up with way on, so it bobs: well above where it will rest at first, and all but settled by the end.
            const popped = rest.y - Math.min(...hung.slice(0, 60).map((pose) => pose.y))
            expect(popped).toBeGreaterThan(0.03 * screen.size)
            const late = hung.slice(-40).map((pose) => Math.abs(pose.y - rest.y))
            expect(Math.max(...late)).toBeLessThan(popped * 0.2)
        }
    })

    it('tips forward and swims away near the surface, head up, faster and faster, off the screen', () => {
        for (const screen of SCREENS) {
            const { water } = plungeMarks(screen.view, screen.size)
            // Nothing jumps as it starts to turn.
            const hung = pup(PLUNGE.turn - 1e-6, screen)
            const turning = pup(PLUNGE.turn, screen)
            expect(turning.x).toBeCloseTo(hung.x, 2)
            expect(turning.y).toBeCloseTo(hung.y, 2)
            expect(turning.angle).toBeCloseTo(hung.angle, 2)

            // From the moment it swims for good it is nearly level, its middle just under the surface: its head and its back show.
            for (const t of [PLUNGE.swim, ...between(PLUNGE.swim, PLUNGE.out, 100), PLUNGE.out]) {
                const pose = pup(t, screen)
                expect(Math.abs(pose.angle)).toBeLessThan(8)
                expect(pose.y).toBeGreaterThan(water)
                expect(pose.y).toBeLessThan(water + 0.08 * screen.size)
            }
            // It gets going: slow off the mark, fast by the time it leaves.
            const x = (t: number): number => pup(t, screen).x
            expect(x(PLUNGE.turn + 0.02) - x(PLUNGE.turn)).toBeLessThan((x(PLUNGE.out) - x(PLUNGE.out - 0.02)) * 0.3)
            // At least three strokes of its flippers on the way, counted by the water it covers.
            expect(pup(PLUNGE.swim, screen).stride).toBe(0)
            expect(strides(PLUNGE.swim, PLUNGE.out, screen)).toBeGreaterThanOrEqual(2)
            // Gone before the crossing is over, and it keeps going, not parked beyond the edge.
            expect(x(PLUNGE.out) - screen.size / 2).toBeGreaterThanOrEqual(screen.view.width)
            expect(x(1)).toBeGreaterThan(x(PLUNGE.out))
        }
    })

    it('goes through its story between the crouch and swimming for good: nothing of it on the rock, all of it once it swims', () => {
        for (const t of [0, 0.15, PLUNGE.crouch]) expect(pup(t).act).toBe(0)
        for (const t of [PLUNGE.swim, 0.85, 1]) expect(pup(t).act).toBe(1)
        expect(pup((PLUNGE.crouch + PLUNGE.swim) / 2).act).toBeCloseTo(0.5, 6)
        // Its drawing looks these moments up in the act: the leap is this far into it.
        expect(pup(PLUNGE.leap).act).toBeCloseTo((PLUNGE.leap - PLUNGE.crouch) / (PLUNGE.swim - PLUNGE.crouch), 6)

        let previous = 0
        for (const t of between(PLUNGE.crouch, PLUNGE.swim, 100)) {
            const { act } = pup(t)
            expect(act).toBeGreaterThanOrEqual(previous)
            previous = act
        }
    })

    it('counts galumphs only on the rock and strokes only once it swims: nothing in between', () => {
        for (const screen of SCREENS) {
            for (const t of [PLUNGE.crouch, ...between(PLUNGE.crouch, PLUNGE.swim, 120), PLUNGE.swim]) expect(pup(t, screen).stride).toBe(0)
        }
    })
})

describe('the chase', () => {
    /** How far the bottom of the dog's box (4:3) is above the bottom of the screen. */
    const offGround = (t: number, view = DESKTOP): number => view.height - (poseAt(t, flight('chase', view)).y + (SIZE * 0.75) / 2)

    /** How many times the stride starts over between two moments. */
    const strides = (from: number, to: number, view = DESKTOP): number => {
        let wraps = 0
        let previous = poseAt(from, flight('chase', view)).stride
        for (let step = 1; step <= 4000; step++) {
            const { stride } = poseAt(from + ((to - from) * step) / 4000, flight('chase', view))
            if (stride < previous - 0.5) wraps++
            previous = stride
        }
        return wraps
    }

    it('stands well short of the middle, level and square on its paws, for as long as its act takes', () => {
        for (const view of VIEWS) {
            for (const t of [CHASE_STOP, 0.4, 0.5, 0.6, CHASE_GO - 1e-6]) {
                const pose = poseAt(t, flight('chase', view))
                // The far side of the screen is the rabbit's.
                expect(pose.x).toBeCloseTo(view.width * CHASE_STAND, 6)
                expect(pose.angle).toBeCloseTo(0, 6)
                // A trot stands square at the start and in the middle of a stride.
                expect((pose.stride * 2) % 1).toBeCloseTo(0, 6)
                // The bottom of its box is the bottom of the screen, as the bush's is: they stand on the same ground.
                expect(offGround(t, view)).toBeCloseTo(0, 6)
            }
        }
    })

    it('goes through its act while it stands: nothing of it before, all of it from the moment it runs', () => {
        for (const t of [0, 0.15, CHASE_STOP]) expect(poseAt(t, flight('chase')).act).toBe(0)
        for (const t of [CHASE_GO, 0.85, 1]) expect(poseAt(t, flight('chase')).act).toBe(1)
        expect(poseAt(0.5, flight('chase')).act).toBeCloseTo(0.5, 6)

        let previous = 0
        for (let step = 0; step <= 100; step++) {
            const { act } = poseAt(CHASE_STOP + ((CHASE_GO - CHASE_STOP) * step) / 100, flight('chase'))
            expect(act).toBeGreaterThanOrEqual(previous)
            previous = act
        }
    })

    it('trots in by the ground it covers, at least three strides of it, slowing into the stop', () => {
        for (const view of VIEWS) expect(strides(0, CHASE_STOP - 1e-6, view)).toBeGreaterThanOrEqual(2)
        // More ground, more strides.
        expect(strides(0, CHASE_STOP, DESKTOP)).toBeGreaterThan(strides(0, CHASE_STOP, PHONE))

        const x = (t: number): number => poseAt(t, flight('chase')).x
        expect(x(CHASE_STOP) - x(CHASE_STOP - 0.02)).toBeLessThan((x(0.1) - x(0.08)) * 0.5)
    })

    it('starts its chase pushing off the ground it stood on, and gets faster', () => {
        for (const view of VIEWS) {
            const pose = poseAt(CHASE_GO, flight('chase', view))
            expect(pose.x).toBeCloseTo(view.width * CHASE_STAND, 6)
            expect(pose.stride).toBeCloseTo(PUSH_OFF, 6)
            expect(pose.angle).toBeCloseTo(0, 6)
            expect(offGround(CHASE_GO, view)).toBeCloseTo(0, 6)
        }

        const x = (t: number): number => poseAt(t, flight('chase')).x
        expect(x(CHASE_GO + 0.02) - x(CHASE_GO)).toBeLessThan((x(0.92) - x(0.9)) * 0.5)
        // Flat out, it is faster than it ever trotted.
        expect(x(0.92) - x(0.9)).toBeGreaterThan(x(0.1) - x(0.08))
    })

    it('bounds after the rabbit: at least four bounds on the narrowest screen, more on a wide one', () => {
        expect(strides(CHASE_GO, 1, PHONE)).toBeGreaterThanOrEqual(4)
        expect(strides(CHASE_GO, 1, DESKTOP)).toBeGreaterThan(strides(CHASE_GO, 1, PHONE))
    })

    it('rocks with every bound: nose up when it is stretched out, down when it is gathered, level when its paws meet the ground', () => {
        for (const view of VIEWS) {
            for (let step = 1; step <= 600; step++) {
                const t = CHASE_GO + ((1 - CHASE_GO) * step) / 600
                const { stride, angle } = poseAt(t, flight('chase', view))
                expect(Math.abs(angle)).toBeLessThanOrEqual(4 + 1e-9)
                const fromStretched = Math.min(stride, 1 - stride)
                if (fromStretched < 0.03) expect(angle).toBeLessThan(-3.5)
                if (Math.abs(stride - 0.5) < 0.03) expect(angle).toBeGreaterThan(3.5)
                if (Math.abs(stride - 0.25) < 0.005 || Math.abs(stride - 0.75) < 0.005) expect(Math.abs(angle)).toBeLessThan(0.2)
            }
        }
    })

    it('leaves the ground by a few pixels at most, and never sinks into it', () => {
        for (const view of VIEWS) {
            for (let step = 0; step <= 800; step++) {
                const up = offGround(step / 800, view)
                expect(up).toBeGreaterThanOrEqual(-1e-9)
                expect(up).toBeLessThanOrEqual(SIZE * 0.03 + 1e-9)
            }
            // Down when its paws are: as it pushes off, and a bound later.
            expect(offGround(CHASE_GO, view)).toBeCloseTo(0, 6)
        }
    })
})

describe('placing the creature', () => {
    it('finds a point of the creature in the viewport, whichever way it faces', () => {
        const pose = { x: 500, y: 300, angle: 0 }
        expect(pointOn(pose, { x: -90, y: 20 }, 1)).toEqual({ x: 410, y: 320 })
        // Facing left, its tail is on the right.
        expect(pointOn(pose, { x: -90, y: 20 }, -1)).toEqual({ x: 590, y: 320 })

        const turned = pointOn({ x: 500, y: 300, angle: 90 }, { x: 100, y: 0 }, 1)
        expect(turned.x).toBeCloseTo(500, 6)
        expect(turned.y).toBeCloseTo(400, 6)
    })

    it('centres the box on the pose and mirrors it for the way back', () => {
        expect(poseTransform({ x: 500, y: 300, angle: 12.345 }, 300, 225, 1)).toBe(
            'translate3d(350.0px, 187.5px, 0) scaleX(1) rotate(12.35deg)'
        )
        expect(poseTransform({ x: 500, y: 300, angle: 0 }, 300, 225, -1)).toBe('translate3d(350.0px, 187.5px, 0) scaleX(-1) rotate(0.00deg)')
    })
})

describe('the cast', () => {
    it('has the six creatures, each with a path and a trail of its own', () => {
        expect([...CREATURE_IDS]).toEqual(['unicorn', 'phoenix', 'otter', 'penguin', 'seal', 'dog'])
        expect(new Set(CREATURE_IDS.map((id) => CREATURES[id].path)).size).toBe(6)
        expect(new Set(CREATURE_IDS.map((id) => CREATURES[id].trail)).size).toBe(6)
    })

    it('gives the penguin chick a snowball to let go of while it stands, the seal pup its rock, the dog a rabbit to chase, and nobody else anything', () => {
        expect(CREATURE_IDS.filter((id) => CREATURES[id].prop)).toEqual(['penguin', 'seal', 'dog'])
        const { path, prop } = CREATURES.penguin
        expect(path).toBe('toddle')
        expect(prop?.at).toBeGreaterThan(0)
        expect(prop?.at).toBeLessThan(1)

        // The pup's rock and the rabbit's bush are there from the start: neither has anything to let go of.
        expect(CREATURES.seal.path).toBe('plunge')
        expect(CREATURES.seal.prop?.at).toBeUndefined()
        expect(CREATURES.dog.path).toBe('chase')
        expect(CREATURES.dog.prop?.at).toBeUndefined()
    })

    it('never picks the creature that came last', () => {
        for (const last of CREATURE_IDS) {
            for (const roll of [0, 0.2, 0.4, 0.6, 0.8, 0.999999, 1]) {
                expect(pickCreature(last, () => roll).id).not.toBe(last)
            }
        }
    })

    it('can pick every creature for the first celebration', () => {
        const picked = new Set([0.05, 0.2, 0.4, 0.55, 0.7, 0.9].map((roll) => pickCreature(null, () => roll).id))
        expect(picked.size).toBe(6)
    })

    it('goes through the cast in order for the preview', () => {
        const shown: string[] = []
        let last: (typeof CREATURE_IDS)[number] | null = null
        for (let turn = 0; turn < 7; turn++) {
            last = nextCreature(last).id
            shown.push(last)
        }
        expect(shown).toEqual(['unicorn', 'phoenix', 'otter', 'penguin', 'seal', 'dog', 'unicorn'])
    })
})
