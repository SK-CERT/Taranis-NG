import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import ToolbarFilterGcve from '@/components/gcve/ToolbarFilterGcve.vue'
import { useKeyboard } from '@/composables/useKeyboard'
import { HotkeyAction } from '@/types/settings'

/**
 * The CVSS and EPSS range sliders of the GCVE toolbar apply their range at the end of a pointer
 * drag. A thumb moved with the keyboard never ends a drag: the range must be applied when the
 * key is released, and the key must not also run the list shortcuts behind the menu.
 *
 * The real v-menu and v-range-slider are mounted: which events a thumb sends is Vuetify's.
 */
describe('GCVE toolbar range sliders and the keyboard', () => {
    let wrapper

    const mountToolbar = () =>
        mountWithPlugins(ToolbarFilterGcve, {
            attachTo: document.body,
            global: {
                stubs: {
                    // Only its slots matter here; the base toolbar brings the search and day ranges.
                    BaseToolbarFilter: { template: '<div><slot name="custom-filters" /><slot name="sort-buttons" /></div>' },
                    GcveFacetSelect: true
                }
            }
        })

    const lastFilter = () => wrapper.emitted('update-filter').at(-1)[0]

    const openMenu = async (name) => {
        await wrapper.find(`[data-test="gcve-filter-${name}"]`).trigger('click')
        await flushPromises()
        const thumbs = document.querySelectorAll(`[data-test="gcve-${name}-range"] [role="slider"]`)
        expect(thumbs).toHaveLength(2)
        return thumbs
    }

    // What a key press on the focused thumb sends: the key going down, then up, both bubbling.
    const press = async (thumb, key) => {
        thumb.focus()
        thumb.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
        await flushPromises()
        thumb.dispatchEvent(new KeyboardEvent('keyup', { key, bubbles: true, cancelable: true }))
        await flushPromises()
    }

    beforeEach(() => {
        wrapper = mountToolbar()
    })

    afterEach(() => {
        wrapper.unmount()
        document.body.innerHTML = ''
    })

    it('applies a CVSS range set with the arrow keys', async () => {
        const [low, high] = await openMenu('cvss')
        expect(lastFilter()).toMatchObject({ cvss_min: null, cvss_max: null })

        await press(low, 'ArrowRight')
        await press(low, 'ArrowRight')
        expect(low.getAttribute('aria-valuenow')).toBe('0.2')
        expect(lastFilter()).toMatchObject({ cvss_min: 0.2, cvss_max: null })

        await press(high, 'ArrowLeft')
        expect(lastFilter()).toMatchObject({ cvss_min: 0.2, cvss_max: 9.9 })
        // The chip counts the range as one active filter.
        expect(wrapper.find('[data-test="gcve-filter-cvss"]').text()).toContain('(1)')

        await press(low, 'Home')
        await press(high, 'End')
        expect(lastFilter()).toMatchObject({ cvss_min: null, cvss_max: null })
    })

    it('applies an EPSS range set with the keyboard as a probability', async () => {
        const [low] = await openMenu('epss')

        await press(low, 'ArrowRight')
        expect(lastFilter()).toMatchObject({ epss_min: 0.01, epss_max: null })
    })

    it('still applies the range when a pointer lets go of a thumb', async () => {
        await openMenu('cvss')
        const slider = wrapper.findComponent({ name: 'VRangeSlider' })
        const sent = wrapper.emitted('update-filter').length

        slider.vm.$emit('end', [3, 8.5])
        await flushPromises()
        expect(lastFilter()).toMatchObject({ cvss_min: 3, cvss_max: 8.5 })
        expect(wrapper.emitted('update-filter')).toHaveLength(sent + 1)
        // Letting go where the range already is changes nothing.
        slider.vm.$emit('end', [3, 8.5])
        await flushPromises()
        expect(wrapper.emitted('update-filter')).toHaveLength(sent + 1)
    })

    it('sends nothing for a key that does not move a thumb', async () => {
        const [low] = await openMenu('cvss')
        const sent = wrapper.emitted('update-filter').length

        await press(low, 'Tab')
        await press(low, 'Shift')
        expect(wrapper.emitted('update-filter')).toHaveLength(sent)
    })

    describe('with the list shortcuts on', () => {
        let keyboard
        let onKeyDown
        let opened

        beforeEach(() => {
            opened = vi.fn()
            const scroller = document.body.appendChild(Object.assign(document.createElement('div'), { className: 'view-content' }))
            scroller.scrollTo = vi.fn()
            const list = scroller.appendChild(Object.assign(document.createElement('div'), { className: 'card-list' }))
            for (const id of [1, 2, 3]) {
                const card = Object.assign(document.createElement('div'), { className: 'card-item', tabIndex: 0 })
                card.setAttribute('data-id', String(id))
                card.addEventListener('click', () => opened(id))
                list.appendChild(card)
            }
            keyboard = useKeyboard('gcve', {})
            keyboard.state.value.shortcuts = [
                { key: 'ArrowRight', alias: HotkeyAction.SHOW_ITEM_2 },
                { key: 'ArrowLeft', alias: HotkeyAction.CLOSE_ITEM_2 },
                { key: 'ArrowDown', alias: HotkeyAction.COLLECTION_DOWN_1 },
                { key: 'Home', alias: HotkeyAction.HOME },
                { key: 'End', alias: HotkeyAction.END }
            ]
            keyboard.reindexCardItems('append')
            // GcveView listens on window.
            onKeyDown = (event) => keyboard.keyAction(event)
            window.addEventListener('keydown', onKeyDown)
        })

        afterEach(() => window.removeEventListener('keydown', onKeyDown))

        it('keeps the focus on the thumb and leaves the cards alone', async () => {
            const [low, high] = await openMenu('cvss')

            // The first shortcut key normally gives the focus to the current card.
            await press(low, 'ArrowRight')
            expect(document.activeElement).toBe(low)
            await press(low, 'ArrowRight')
            await press(high, 'ArrowDown')
            await press(high, 'Home')
            await press(high, 'End')
            expect(document.activeElement).toBe(high)
            expect(opened).not.toHaveBeenCalled()
            expect(document.querySelector('.card-item[data-focused]')).toBeNull()
            expect(lastFilter()).toMatchObject({ cvss_min: 0.2, cvss_max: null })
        })

        it('still lets a key the slider does not use reach the shortcuts', async () => {
            const [low] = await openMenu('cvss')
            keyboard.state.value.shortcuts.push({ key: 'j', alias: HotkeyAction.COLLECTION_DOWN_2 })

            await press(low, 'j')
            expect(document.querySelector('.card-item[data-focused]')).not.toBeNull()
        })
    })
})
