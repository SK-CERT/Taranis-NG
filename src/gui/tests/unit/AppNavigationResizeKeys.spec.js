import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { h } from 'vue'
import { VLayout } from 'vuetify/components'
import { mountWithPlugins } from '../helpers/mount-helpers'
import AppNavigation from '@/components/AppNavigation.vue'
import { useKeyboard } from '@/composables/useKeyboard'
import { HotkeyAction } from '@/types/settings'

/**
 * The sidebar's resize handle takes ArrowLeft / ArrowRight / Home / End while it has the focus.
 * The list shortcuts listen for the same keys on window (ArrowRight opens the current item,
 * ArrowLeft closes it, Home / End move to the ends of the list): a key the handle used must not
 * reach them as well.
 */
describe('sidebar resize handle and the list shortcuts', () => {
    let wrapper
    let keyboard
    let onKeyDown
    let opened

    const card = (id) => document.querySelector(`.card-item[data-id="${id}"]`)

    const renderCards = (ids) => {
        const scroller = document.body.appendChild(Object.assign(document.createElement('div'), { className: 'view-content' }))
        scroller.scrollTo = vi.fn()
        const list = scroller.appendChild(Object.assign(document.createElement('div'), { className: 'card-list' }))
        for (const id of ids) {
            const element = Object.assign(document.createElement('div'), { className: 'card-item', tabIndex: 0 })
            element.setAttribute('data-id', String(id))
            element.addEventListener('click', () => opened(id))
            list.appendChild(element)
        }
    }

    const handle = () => wrapper.find('.app-navigation__resize')
    const width = () => Number(handle().attributes('aria-valuenow'))
    const currentId = () => keyboard.currentCard.value?.element.getAttribute('data-id')

    beforeEach(() => {
        localStorage.clear()
        opened = vi.fn()
        // The drawer needs a layout around it; the handle is the component's own.
        wrapper = mountWithPlugins(
            { render: () => h(VLayout, null, { default: () => h(AppNavigation, { modelValue: true }) }) },
            { attachTo: document.body }
        )
        renderCards([1, 2, 3])
        keyboard = useKeyboard('assess', {})
        keyboard.state.value.shortcuts = [
            { key: 'ArrowRight', alias: HotkeyAction.SHOW_ITEM_2 },
            { key: 'ArrowLeft', alias: HotkeyAction.CLOSE_ITEM_2 },
            { key: 'Home', alias: HotkeyAction.HOME },
            { key: 'End', alias: HotkeyAction.END }
        ]
        keyboard.reindexCardItems('append')
        keyboard.setCurrentCard(2)
        // The views listen on window, as AssessView, GcveView and useListKeyboard do.
        onKeyDown = (event) => keyboard.keyAction(event)
        window.addEventListener('keydown', onKeyDown)
    })

    afterEach(() => {
        window.removeEventListener('keydown', onKeyDown)
        wrapper.unmount()
        document.body.innerHTML = ''
        localStorage.clear()
    })

    it('resizes the sidebar without opening the current item or moving through the list', async () => {
        expect(handle().exists()).toBe(true)
        handle().element.focus()
        const start = width()

        await handle().trigger('keydown', { key: 'ArrowRight' })
        expect(width()).toBe(start + 16)
        expect(opened).not.toHaveBeenCalled()

        await handle().trigger('keydown', { key: 'ArrowLeft' })
        expect(width()).toBe(start)

        await handle().trigger('keydown', { key: 'End' })
        expect(width()).toBe(Number(handle().attributes('aria-valuemax')))
        expect(currentId()).toBe('2')

        await handle().trigger('keydown', { key: 'Home' })
        expect(width()).toBe(Number(handle().attributes('aria-valuemin')))
        expect(currentId()).toBe('2')
        expect(opened).not.toHaveBeenCalled()
        expect(document.activeElement).toBe(handle().element)
    })

    it('leaves the other keys of the handle, and the same keys elsewhere, to the shortcuts', async () => {
        handle().element.focus()
        // Not one of the handle's keys: it travels on to the list.
        keyboard.state.value.shortcuts.push({ key: 'j', alias: HotkeyAction.COLLECTION_DOWN_2 })
        await handle().trigger('keydown', { key: 'j' })
        expect(currentId()).toBe('3')

        card(3).focus()
        card(3).dispatchEvent(new KeyboardEvent('keydown', { key: 'Home', bubbles: true }))
        expect(currentId()).toBe('1')
        card(1).dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
        expect(opened).toHaveBeenCalledWith(1)
    })
})
