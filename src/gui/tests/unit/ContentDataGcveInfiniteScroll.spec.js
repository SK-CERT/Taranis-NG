import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import ContentDataGcve from '@/components/gcve/ContentDataGcve.vue'
import { getGcveVulnerabilities } from '@/api/gcve'

vi.mock('@/api/gcve', async (importOriginal) => ({
    ...(await importOriginal()),
    getGcveVulnerabilities: vi.fn(),
    updateGcveVulnerability: vi.fn()
}))
vi.mock('@/composables/useSseResync', () => ({ useSseResync: () => {} }))

/**
 * The list loads its next page when the trigger under the last card comes on screen. It used to
 * drop that signal when it came within half a second of the previous one - a second arrival at
 * the end, or a page that left the trigger on screen - and then stayed where it was, saying
 * "End of list" over a list that had more.
 *
 * happy-dom lays nothing out, so the browser's observer is played here: `view.bottom` is how
 * many cards the screen reaches down to, and the trigger is on screen once the list is no longer
 * than that. As a browser does, the observer reports an element's state once when it starts
 * observing it (v-intersect starts again after every render), and again when the state changes.
 */
describe('GCVE list: loading the next page', () => {
    let wrapper
    let total
    let observers
    const view = { bottom: 0 }

    const cards = () => wrapper.findAll('.card-item').length
    const onScreen = (element) => element.classList.contains('infinite-scroll-trigger') && cards() <= view.bottom

    class FakeIntersectionObserver {
        constructor(callback) {
            this.callback = callback
            this.target = null
            observers.push(this)
        }

        observe(target) {
            this.target = target
            this.seen = undefined
            // After the page is laid out, never in the middle of an update.
            setTimeout(() => this.report(), 0)
        }

        unobserve() {
            this.target = null
        }

        disconnect() {
            this.target = null
        }

        report() {
            if (!this.target) return
            const isIntersecting = onScreen(this.target)
            if (isIntersecting === this.seen) return
            this.seen = isIntersecting
            this.callback([{ isIntersecting, target: this.target }], this)
        }
    }

    // Let the requests answer, the list render and the observers report, until all is quiet.
    const settle = async () => {
        for (let round = 0; round < 20; round++) {
            await new Promise((resolve) => setTimeout(resolve, 0))
            await flushPromises()
        }
    }

    // The user scrolls: the observers report what changed for them.
    const scrollTo = async (bottom) => {
        view.bottom = bottom
        observers.forEach((observer) => observer.report())
        await settle()
    }
    const scrollToEnd = () => scrollTo(cards() + 1)

    const item = (id) => ({ id, canonical_id: `CVE-2026-${1000 + id}`, title: `Example ${id}` })
    // The server's list: ids 1..total, paged by offset and limit.
    const page = (offset, limit) => {
        const items = []
        for (let id = offset + 1; id <= Math.min(total, offset + limit); id++) items.push(item(id))
        return { data: { total_count: total, items } }
    }
    const offsets = () => getGcveVulnerabilities.mock.calls.map((call) => call[1])
    const footer = () => wrapper.find('.infinite-scroll-trigger').text()

    const mountList = async () => {
        wrapper = mountWithPlugins(ContentDataGcve, {
            global: {
                stubs: {
                    CardGcve: { props: ['card'], template: '<div class="card-item" :data-id="card.id" />' },
                    GcveDetailDialog: true,
                    ContentSkeleton: true
                }
            }
        })
        wrapper.vm.updateFilter({ search: 'example' })
        await settle()
    }

    beforeEach(() => {
        observers = []
        total = 100
        view.bottom = 0
        vi.stubGlobal('IntersectionObserver', FakeIntersectionObserver)
        getGcveVulnerabilities.mockReset()
        getGcveVulnerabilities.mockImplementation((_filter, offset, limit) => Promise.resolve(page(offset, limit)))
    })

    afterEach(() => {
        wrapper?.unmount()
        vi.unstubAllGlobals()
    })

    it('loads the next page each time the end is reached, also twice in quick succession', async () => {
        view.bottom = 10
        await mountList()
        expect(cards()).toBe(20)
        expect(offsets()).toEqual([0])

        await scrollToEnd()
        expect(cards()).toBe(40)
        // The second arrival comes right after the first: no half second has passed.
        await scrollToEnd()
        expect(offsets()).toEqual([0, 20, 40])
        expect(cards()).toBe(60)
    })

    it('keeps loading while the end of the list is still on screen', async () => {
        // A screen tall enough for the whole list: no page pushes the trigger off it.
        total = 70
        view.bottom = 1000
        await mountList()

        expect(offsets()).toEqual([0, 20, 40, 60])
        expect(cards()).toBe(70)
        expect(footer()).toContain('End of list')
    })

    it('waits for a load in flight, then asks for the next page', async () => {
        view.bottom = 10
        await mountList()
        // The list is being loaded again, and the answer takes its time.
        let answer
        getGcveVulnerabilities.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
        void wrapper.vm.reload()
        await scrollToEnd()
        expect(offsets()).toEqual([0, 0])

        answer(page(0, 20))
        await settle()
        expect(offsets()).toEqual([0, 0, 20])
        expect(cards()).toBe(40)
    })

    it('says "End of list" only when everything is loaded', async () => {
        total = 30
        view.bottom = 10
        await mountList()
        expect(cards()).toBe(20)
        expect(footer()).not.toContain('End of list')

        await scrollToEnd()
        expect(cards()).toBe(30)
        expect(footer()).toContain('End of list')
        // Nothing is asked for past the end.
        await scrollTo(0)
        await scrollToEnd()
        expect(offsets()).toEqual([0, 20])
    })

    it('does not ask over and over for a page that brings nothing new', async () => {
        // The server keeps answering with cards the list already has, while its count says more.
        getGcveVulnerabilities.mockImplementation((_filter, _offset, limit) => Promise.resolve(page(0, limit)))
        view.bottom = 1000
        await mountList()

        expect(offsets()).toEqual([0, 20])
        expect(cards()).toBe(20)
        expect(footer()).not.toContain('End of list')

        // Leaving the end and coming back is a new attempt, and one only.
        await scrollTo(0)
        await scrollTo(1000)
        expect(offsets()).toEqual([0, 20, 20])
    })

    it('does not retry a page that failed until the end is reached again', async () => {
        const error = vi.spyOn(console, 'error').mockImplementation(() => {})
        try {
            view.bottom = 10
            await mountList()
            getGcveVulnerabilities.mockImplementation(() => Promise.reject(new Error('Network Error')))

            await scrollToEnd()
            expect(offsets()).toEqual([0, 20])
            expect(cards()).toBe(20)
            expect(footer()).not.toContain('End of list')

            getGcveVulnerabilities.mockImplementation((_filter, offset, limit) => Promise.resolve(page(offset, limit)))
            await scrollTo(0)
            await scrollToEnd()
            expect(offsets()).toEqual([0, 20, 20])
            expect(cards()).toBe(40)
        } finally {
            error.mockRestore()
        }
    })
})
