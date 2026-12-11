import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CelebrationOverlay from '@/components/celebration/CelebrationOverlay.vue'
import { PLUNGE, plungeMarks } from '@/components/celebration/choreography'
import { CREATURE_IDS, CREATURES } from '@/components/celebration/creatures'
import { celebrate } from '@/composables/useCelebration'
import { useSettingsStore } from '@/stores/settings'
import type { SettingEntry } from '@/types/settings'

// A creature crosses the screen when a product is published - but only where the application
// allows it (off until an administrator says so) and the user has not switched theirs off.

const LONGEST_CROSSING_MS = Math.max(...CREATURE_IDS.map((id) => CREATURES[id].duration))
const mounted: VueWrapper[] = []

const layer = (): HTMLElement | null => document.body.querySelector('[data-test="celebration-layer"]')
const actor = (): HTMLElement | null => layer()?.querySelector<HTMLElement>('[data-creature]') ?? null
const creature = (): string | undefined => actor()?.dataset['creature']
const thrown = (): HTMLElement | null => layer()?.querySelector<HTMLElement>('[data-test="celebration-prop"]') ?? null
/** How far the crossing has got, as the layer tells everything on it. */
const progress = (): number => Number(layer()?.style.getPropertyValue('--celebration-progress') || Number.NaN)

function mountOverlay(settings: Partial<Record<'CELEBRATIONS_ENABLED' | 'CELEBRATIONS', string>>): VueWrapper {
    const pinia = createPinia()
    setActivePinia(pinia)
    useSettingsStore().settings = Object.entries(settings).map(([key, value]) => ({ key, value })) as SettingEntry[]
    const wrapper = mount(CelebrationOverlay, { global: { plugins: [pinia] }, attachTo: document.body })
    mounted.push(wrapper)
    return wrapper
}

/** Let the creature's drawing load and the layer render. */
async function settle(): Promise<void> {
    await vi.dynamicImportSettled()
    await flushPromises()
}

const stillness = (wanted: boolean): void => {
    window.matchMedia = vi.fn().mockReturnValue({ matches: wanted }) as unknown as typeof window.matchMedia
}

describe('CelebrationOverlay', () => {
    beforeEach(() => {
        vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'setTimeout', 'clearTimeout', 'performance'] })
        stillness(false)
    })

    afterEach(() => {
        mounted.splice(0).forEach((wrapper) => wrapper.unmount())
        vi.useRealTimers()
        vi.restoreAllMocks()
    })

    it('shows nothing until the application switches celebrations on', async () => {
        mountOverlay({ CELEBRATIONS_ENABLED: 'false', CELEBRATIONS: 'true' })

        celebrate()
        await settle()

        expect(layer()).toBeNull()
    })

    it('shows nothing on a database that does not have the settings yet', async () => {
        mountOverlay({})

        celebrate()
        await settle()

        expect(layer()).toBeNull()
    })

    it('shows nothing to a user who switched theirs off', async () => {
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'false' })

        celebrate()
        await settle()

        expect(layer()).toBeNull()
    })

    it('lets a creature cross the screen, out of the way of clicks and screen readers, and clears up after it', async () => {
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })

        celebrate()
        await settle()

        expect(CREATURE_IDS).toContain(creature())
        expect(layer()?.getAttribute('aria-hidden')).toBe('true')
        expect(layer()?.querySelector('svg')).not.toBeNull()
        // In the page, not inside the application's own tree: above every dialog.
        expect(layer()?.parentElement).toBe(document.body)

        // Mid-way it has been put in its place.
        vi.advanceTimersByTime(1000)
        expect(actor()?.style.transform).toMatch(/^translate3d\(.+\) scaleX\(-?1\) rotate\(.+deg\)$/)
        expect(actor()?.style.visibility).toBe('visible')
        // Its drawing is told how the box is turned, to keep level what has to stay level,
        // and where it is in its steps and in its act, to move its feet and its arms by.
        expect(actor()?.style.getPropertyValue('--celebration-lean')).toMatch(/^-?\d+\.\d\ddeg$/)
        for (const share of ['stride', 'act']) {
            expect(actor()?.style.getPropertyValue(`--celebration-${share}`)).toMatch(/^[01]\.\d{3}$/)
        }
        // And everything on the layer is told how far the crossing has got.
        expect(layer()?.style.getPropertyValue('--celebration-progress')).toMatch(/^0\.\d{4}$/)
        expect(progress()).toBeGreaterThan(0)
        expect(progress()).toBeLessThan(1)

        vi.advanceTimersByTime(LONGEST_CROSSING_MS + 3000)
        await flushPromises()
        expect(layer()).toBeNull()
    })

    it.each([
        { direction: 1, way: 'left to right' },
        { direction: -1, way: 'right to left' }
    ] as const)('has the penguin chick throw its snowball at the screen once it stands in the middle ($way)', async ({ direction }) => {
        // The overlay draws the direction: below a half is left to right.
        vi.spyOn(Math, 'random').mockReturnValue(direction === 1 ? 0 : 0.9)
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })
        const { duration, prop } = CREATURES.penguin

        celebrate({ creature: 'penguin' })
        await settle()

        // It walks in with the snowball in its mitten.
        vi.advanceTimersByTime(duration * 0.3)
        await flushPromises()
        expect(actor()?.style.getPropertyValue('--celebration-act')).toBe('0.000')
        expect(thrown()).toBeNull()

        // Half-way it stands in the middle and has let go: the snowball is on its own, in front of the chick.
        vi.advanceTimersByTime(duration * 0.25)
        await flushPromises()
        const act = Number(actor()?.style.getPropertyValue('--celebration-act'))
        expect(act).toBeGreaterThan(prop?.at ?? 1)
        expect(act).toBeLessThan(1)
        const ball = thrown()
        expect(ball).not.toBeNull()
        expect(ball?.previousElementSibling).toBe(actor())

        // It starts at the mitten - on the side the chick came from, above its middle - and bursts mid-screen.
        const px = (name: string): number => Number.parseFloat(ball?.style.getPropertyValue(name) ?? '')
        const width = Number.parseFloat(actor()?.style.width ?? '')
        expect(px('--snb-from-x')).toBeCloseTo(window.innerWidth / 2 + direction * (prop?.from?.x ?? 0) * width, 0)
        expect(px('--snb-from-y')).toBeLessThan(window.innerHeight - width * 0.4)
        expect(px('--snb-to-x')).toBeCloseTo(window.innerWidth / 2, 1)
        expect(px('--snb-to-y')).toBeCloseTo(window.innerHeight * 0.42, 1)
        expect(px('--snb-box')).toBeGreaterThanOrEqual(150)
        // Showing the snowball did not disturb the chick.
        expect(actor()?.style.transform).toMatch(/^translate3d\(.+\) scaleX\(-?1\) rotate\(.+deg\)$/)
        expect(actor()?.style.visibility).toBe('visible')

        // One snowball, left where it was thrown from, however far the chick has walked on since.
        const from = px('--snb-from-x')
        vi.advanceTimersByTime(duration * 0.3)
        await flushPromises()
        expect(layer()?.querySelectorAll('[data-test="celebration-prop"]')).toHaveLength(1)
        expect(thrown()).toBe(ball)
        expect(px('--snb-from-x')).toBe(from)
        expect(actor()?.style.getPropertyValue('--celebration-act')).toBe('1.000')

        // And it goes with the chick.
        vi.advanceTimersByTime(duration + 3000)
        await flushPromises()
        expect(layer()).toBeNull()

        // The next chick comes with a snowball of its own, still in its mitten.
        celebrate({ creature: 'penguin' })
        await settle()
        vi.advanceTimersByTime(duration * 0.3)
        await flushPromises()
        expect(creature()).toBe('penguin')
        expect(thrown()).toBeNull()
    })

    it.each([
        { direction: 1, way: 'left to right' },
        { direction: -1, way: 'right to left' }
    ] as const)('has the dog stop short of a bush with a rabbit in it, and keeps the two in step ($way)', async ({ direction }) => {
        vi.spyOn(Math, 'random').mockReturnValue(direction === 1 ? 0 : 0.9)
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })
        const { duration } = CREATURES.dog

        celebrate({ creature: 'dog' })
        await settle()

        // The bush is there as soon as the dog is: on its own, in front of the dog, which will run past behind it.
        vi.advanceTimersByTime(100)
        await flushPromises()
        const bush = thrown()
        expect(bush).not.toBeNull()
        expect(bush?.previousElementSibling).toBe(actor())

        // It stands on the far side of the screen from where the dog comes in, on the bottom of it, and faces the dog's way.
        const read = (name: string): number => Number.parseFloat(bush?.style.getPropertyValue(name) ?? '')
        const width = Number.parseFloat(actor()?.style.width ?? '')
        const across = direction === 1 ? read('--bun-x') / window.innerWidth : 1 - read('--bun-x') / window.innerWidth
        expect(across).toBeGreaterThan(0.7)
        expect(across).toBeLessThan(0.9)
        expect(read('--bun-y')).toBeCloseTo(window.innerHeight, 1)
        expect(read('--bun-way')).toBe(direction)
        // Drawn to the dog's measure, and the rabbit has far enough to run to be gone past the edge.
        expect(read('--bun-box')).toBeCloseTo(width, 1)
        expect((read('--bun-run') * width) / 400).toBeGreaterThan(window.innerWidth * (1 - across))

        // Half-way the dog stands a third of the way across, in the middle of its act; the scene is told the same moment.
        vi.advanceTimersByTime(duration * 0.5 - 100)
        await flushPromises()
        const stood = /translate3d\((-?[\d.]+)px/.exec(actor()?.style.transform ?? '')
        const centre = Number(stood?.[1]) + width / 2
        expect(direction === 1 ? centre / window.innerWidth : 1 - centre / window.innerWidth).toBeCloseTo(0.3, 2)
        expect(Number(actor()?.style.getPropertyValue('--celebration-act'))).toBeCloseTo(0.5, 1)
        expect(progress()).toBeCloseTo(0.5, 1)
        expect(thrown()).toBe(bush)

        // Then it runs: the act is over, the scene goes on to its end, and still there is the one bush.
        vi.advanceTimersByTime(duration * 0.35)
        await flushPromises()
        expect(actor()?.style.getPropertyValue('--celebration-act')).toBe('1.000')
        expect(progress()).toBeGreaterThan(0.8)
        expect(layer()?.querySelectorAll('[data-test="celebration-prop"]')).toHaveLength(1)

        // Once the dog is gone the scene has played out; it goes with the trail.
        vi.advanceTimersByTime(duration * 0.2)
        await flushPromises()
        if (layer()) expect(progress()).toBe(1)
        vi.advanceTimersByTime(3000)
        await flushPromises()
        expect(layer()).toBeNull()
    })

    it.each([
        { direction: 1, way: 'left to right' },
        { direction: -1, way: 'right to left' }
    ] as const)(
        'gives the seal pup a rock to leap from and the screen for its water, laid out as its path goes ($way)',
        async ({ direction }) => {
            vi.spyOn(Math, 'random').mockReturnValue(direction === 1 ? 0 : 0.9)
            mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })
            const { duration } = CREATURES.seal

            celebrate({ creature: 'seal' })
            await settle()

            // The scene is there as soon as the pup is, on its own, after the pup.
            vi.advanceTimersByTime(100)
            await flushPromises()
            const scene = thrown()
            expect(scene).not.toBeNull()
            expect(scene?.previousElementSibling).toBe(actor())
            expect(layer()?.querySelectorAll('[data-test="celebration-prop"]')).toHaveLength(1)

            // It comes in two halves for the pup to go between: the rock, then what the pup throws up going in and coming out.
            // None of the water is drawn: the screen is the water.
            const [back, front] = [...(scene?.children ?? [])]
            expect(scene?.children).toHaveLength(2)
            expect(back?.classList.contains('rck-half--back')).toBe(true)
            expect(front?.classList.contains('rck-half--front')).toBe(true)
            expect(back?.querySelector('.rck-rock')).not.toBeNull()
            expect(back?.querySelector('.rck-crown')).toBeNull()
            expect(front?.querySelector('.rck-rock')).toBeNull()
            expect(front?.querySelectorAll('.rck-crown')).toHaveLength(2)
            expect(scene?.querySelectorAll('svg')).toHaveLength(3)

            // Laid out by the marks the pup's path goes by, from the edge it comes in at, and facing its way.
            const read = (name: string): number => Number.parseFloat(scene?.style.getPropertyValue(name) ?? '')
            const width = Number.parseFloat(actor()?.style.width ?? '')
            const height = Number.parseFloat(actor()?.style.height ?? '')
            const marks = plungeMarks({ width: window.innerWidth, height: window.innerHeight }, width)
            expect(read('--rck-way')).toBe(direction)
            expect(read('--rck-box')).toBeCloseTo(width, 1)
            expect(read('--rck-water')).toBeCloseTo(marks.water, 1)
            // The surface is the bottom of the screen, near enough.
            expect(window.innerHeight - read('--rck-water')).toBeGreaterThan(0)
            expect(window.innerHeight - read('--rck-water')).toBeLessThan(0.06 * width)
            expect(read('--rck-top')).toBeCloseTo(marks.rock, 1)
            expect(read('--rck-lip')).toBeCloseTo(marks.lip, 1)
            expect(read('--rck-entry')).toBeCloseTo(marks.entry, 1)
            // Its head comes up a little ahead of its middle, and a little before it: so does the splash it makes. Its nose goes in first, too.
            expect(read('--rck-surface')).toBeGreaterThan(marks.surface)
            expect(read('--rck-surface')).toBeLessThan(marks.surface + 0.1 * width)
            expect(read('--rck-surface')).toBeLessThan(window.innerWidth)
            expect(PLUNGE.splash - read('--rck-in')).toBeGreaterThan(0)
            expect(PLUNGE.splash - read('--rck-in')).toBeLessThan(0.04)
            expect(PLUNGE.surface - read('--rck-up')).toBeGreaterThan(0)
            expect(PLUNGE.surface - read('--rck-up')).toBeLessThan(0.04)

            /** Where the middle of the pup's box is: how far from the edge it came in at, and how far down the screen. */
            const middle = (): { across: number; down: number } => {
                const moved = /translate3d\((-?[\d.]+)px, (-?[\d.]+)px/.exec(actor()?.style.transform ?? '')
                const x = Number(moved?.[1]) + width / 2
                return { across: direction === 1 ? x : window.innerWidth - x, down: Number(moved?.[2]) + height / 2 }
            }

            // A fifth of the way it is on the rock, short of the lip, and its story has not begun.
            vi.advanceTimersByTime(duration * 0.2 - 100)
            await flushPromises()
            expect(middle().across).toBeLessThan(marks.lip)
            expect(middle().down).toBeLessThan(marks.rock)
            expect(actor()?.style.getPropertyValue('--celebration-act')).toBe('0.000')
            expect(actor()?.style.getPropertyValue('--celebration-lean')).toBe('0.00deg')

            // Under the water it is below the bottom of the screen, beyond where it went in, and in the middle of its story.
            vi.advanceTimersByTime(duration * 0.27)
            await flushPromises()
            expect(progress()).toBeGreaterThan(PLUNGE.splash)
            expect(progress()).toBeLessThan(PLUNGE.surface)
            expect(middle().across).toBeGreaterThan(marks.entry)
            expect(middle().down).toBeGreaterThan(window.innerHeight)
            const act = Number(actor()?.style.getPropertyValue('--celebration-act'))
            expect(act).toBeGreaterThan(0.2)
            expect(act).toBeLessThan(0.6)

            // Then it hangs where the scene has its second splash, upright, its middle under the surface and its head out.
            vi.advanceTimersByTime(duration * 0.15)
            await flushPromises()
            expect(progress()).toBeGreaterThan(PLUNGE.surface)
            expect(progress()).toBeLessThan(PLUNGE.turn)
            expect(middle().across).toBeGreaterThanOrEqual(marks.surface - 0.5)
            expect(middle().across).toBeLessThan(read('--rck-surface') + 0.5)
            expect(middle().down).toBeGreaterThan(marks.water)
            expect(Number.parseFloat(actor()?.style.getPropertyValue('--celebration-lean') ?? '')).toBeLessThan(-70)
            expect(thrown()).toBe(scene)

            // It swims away: the story is over, and it goes with the one scene it came with.
            vi.advanceTimersByTime(duration * 0.2)
            await flushPromises()
            expect(actor()?.style.getPropertyValue('--celebration-act')).toBe('1.000')
            expect(layer()?.querySelectorAll('[data-test="celebration-prop"]')).toHaveLength(1)
            vi.advanceTimersByTime(duration * 0.2 + 3000)
            await flushPromises()
            expect(layer()).toBeNull()
        }
    )

    it('never tells a drawing its act is over before it is', async () => {
        // The frames come when this test says, at the moments it says.
        let next: FrameRequestCallback | null = null
        vi.spyOn(globalThis, 'requestAnimationFrame').mockImplementation((callback) => {
            next = callback
            return 1
        })
        const frameAt = (elapsed: number): void => {
            const frame = next
            next = null
            frame?.(5000 + elapsed)
        }
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })
        const { duration } = CREATURES.dog
        const act = (): string | undefined => actor()?.style.getPropertyValue('--celebration-act')

        celebrate({ creature: 'dog' })
        await settle()
        frameAt(0)
        expect(act()).toBe('0.000')

        // The dog runs from 70 % of its crossing, and its drawing changes legs at 1. A millisecond before, it still stands.
        frameAt(duration * 0.7 - 1)
        expect(act()).toBe('0.999')
        frameAt(duration * 0.7)
        expect(act()).toBe('1.000')
    })

    it('plays one at a time: a second publish meanwhile shares the creature already crossing', async () => {
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })

        celebrate({ creature: 'otter' })
        await settle()
        celebrate({ creature: 'phoenix' })
        await settle()

        expect(document.body.querySelectorAll('[data-test="celebration-layer"]')).toHaveLength(1)
        expect(creature()).toBe('otter')

        // Once it has left, the next one plays.
        vi.advanceTimersByTime(LONGEST_CROSSING_MS + 3000)
        await flushPromises()
        celebrate({ creature: 'phoenix' })
        await settle()
        expect(creature()).toBe('phoenix')
    })

    it('does not follow one creature with the same one', async () => {
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })
        const seen: Array<string | undefined> = []

        for (let turn = 0; turn < 6; turn++) {
            celebrate()
            await settle()
            seen.push(creature())
            vi.advanceTimersByTime(LONGEST_CROSSING_MS + 3000)
            await flushPromises()
        }

        seen.slice(1).forEach((id, index) => expect(id).not.toBe(seen[index]))
    })

    it('stays still when the system asks for reduced motion', async () => {
        stillness(true)
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })

        celebrate()
        await settle()

        expect(layer()).toBeNull()
    })

    it('stays still in a tab nobody is looking at', async () => {
        vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
        mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })

        celebrate()
        await settle()

        expect(layer()).toBeNull()
    })

    it('plays a preview somebody asked for whatever the settings and the system say', async () => {
        stillness(true)
        mountOverlay({ CELEBRATIONS_ENABLED: 'false', CELEBRATIONS: 'false' })

        celebrate({ creature: 'seal', force: true })
        await settle()

        expect(creature()).toBe('seal')
    })

    it.each(CREATURE_IDS)('has a drawing for the %s', async (id) => {
        mountOverlay({})

        celebrate({ creature: id, force: true })
        await settle()

        expect(creature()).toBe(id)
        const drawing = layer()?.querySelector('svg')
        expect(drawing?.getAttribute('viewBox')).toBe('0 0 400 300')
        // Gradient and shape ids are global in the page: each creature keeps to its own prefix.
        const ids = [...(drawing?.querySelectorAll('[id]') ?? [])].map((element) => element.id)
        expect(ids.length).toBeGreaterThan(5)
        const prefix = ids[0]?.split('-')[0]
        ids.forEach((elementId) => expect(elementId.startsWith(`${prefix}-`)).toBe(true))
    })

    it('takes the creature away when the application goes (signing out mid-crossing)', async () => {
        const wrapper = mountOverlay({ CELEBRATIONS_ENABLED: 'true', CELEBRATIONS: 'true' })
        celebrate()
        await settle()
        expect(layer()).not.toBeNull()

        wrapper.unmount()
        mounted.length = 0

        expect(layer()).toBeNull()
        // And it no longer listens.
        celebrate({ force: true })
        await settle()
        expect(layer()).toBeNull()
    })
})
