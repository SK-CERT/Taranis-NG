import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import NewsItemAttribute from '@/components/assess/NewsItemAttribute.vue'

vi.mock('@/api/analyze', () => ({ downloadAttachment: vi.fn() }))

const COPY = '[data-test="news-item-attribute-copy"]'

const mountAttribute = (attribute: Record<string, unknown>) =>
    mountWithPlugins(NewsItemAttribute, {
        props: {
            attribute: { id: 7, key: 'CVE', value: 'CVE-2026-12345', binary_mime_type: '', ...attribute },
            newsItemData: { id: 42 }
        }
    })

describe('NewsItemAttribute copy to clipboard', () => {
    let notifications: Array<Record<string, unknown>>
    const onNotification = (event: Event) => notifications.push((event as CustomEvent).detail)

    beforeEach(() => {
        notifications = []
        window.addEventListener('notification', onNotification)
    })

    afterEach(() => {
        window.removeEventListener('notification', onNotification)
        vi.useRealTimers()
    })

    it('copies the value exactly as stored and confirms it', async () => {
        vi.useFakeTimers()
        const writeText = vi.fn().mockResolvedValue(undefined)
        Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
        const wrapper = mountAttribute({ value: '  CVE-2026-12345\nCVE-2026-54321 ' })

        await wrapper.find(COPY).trigger('click')
        await flushPromises()

        expect(writeText).toHaveBeenCalledWith('  CVE-2026-12345\nCVE-2026-54321 ')
        expect(notifications).toEqual([{ type: 'success', loc: 'assess.value_copied' }])
        expect(wrapper.find(`${COPY} .mdi-check`).exists()).toBe(true)

        vi.advanceTimersByTime(2000)
        await flushPromises()
        expect(wrapper.find(`${COPY} .mdi-content-copy`).exists()).toBe(true)
    })

    it('says when the clipboard refuses', async () => {
        const writeText = vi.fn().mockRejectedValue(new Error('denied'))
        Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
        const wrapper = mountAttribute({})

        await wrapper.find(COPY).trigger('click')
        await flushPromises()

        expect(notifications).toEqual([{ type: 'error', loc: 'assess.copy_failed' }])
        expect(wrapper.find(`${COPY} .mdi-content-copy`).exists()).toBe(true)
    })

    it('is labelled for assistive technology', () => {
        const wrapper = mountAttribute({})
        const button = wrapper.find(COPY)

        expect(button.attributes('aria-label')).toBe('Copy value')
        expect(wrapper.findComponent({ name: 'VTooltip' }).props('text')).toBe('Copy value')
    })

    it('offers no copy for an empty value or a file attachment', () => {
        expect(mountAttribute({ value: '' }).find(COPY).exists()).toBe(false)
        expect(mountAttribute({ binary_mime_type: 'application/pdf', value: 'report.pdf' }).find(COPY).exists()).toBe(false)
    })
})
