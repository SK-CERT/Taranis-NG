import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import AssessTabs from '@/components/assess/AssessTabs.vue'

/**
 * Assess gets its "News items | Vulnerabilities" tabs only once the GCVE feed is in use, so an
 * instance without it keeps the Assess it had; the vulnerabilities tab counts the unread ones.
 */

const api = vi.hoisted(() => ({ getGcveStatus: vi.fn() }))
vi.mock('@/api/gcve', () => api)

const stubs = { VTab: { name: 'VTab', props: ['value', 'to'], template: '<div class="tab"><slot /></div>' } }

let wrapper = null

const mountTabs = async (active = 'news') => {
    wrapper = mountWithPlugins(AssessTabs, { props: { active }, global: { stubs } })
    await flushPromises()
    return wrapper
}

afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    vi.clearAllMocks()
})

describe('AssessTabs', () => {
    it('stays hidden while the GCVE feed is not in use', async () => {
        api.getGcveStatus.mockResolvedValue({ data: { enabled: false, unread: 0 } })
        await mountTabs()
        expect(wrapper.find('[data-test="assess-tabs"]').exists()).toBe(false)
    })

    it('shows both tabs and the unread count once the feed is in use', async () => {
        api.getGcveStatus.mockResolvedValue({ data: { enabled: true, unread: 12345 } })
        await mountTabs()
        expect(wrapper.find('[data-test="assess-tabs"]').exists()).toBe(true)
        expect(wrapper.text()).toContain('News Items')
        expect(wrapper.text()).toContain('Vulnerabilities')
        expect(wrapper.find('[data-test="assess-tab-gcve-unread"]').exists()).toBe(true)
    })

    it('reloads the count when vulnerabilities change', async () => {
        vi.useFakeTimers()
        api.getGcveStatus.mockResolvedValue({ data: { enabled: true, unread: 1 } })
        await mountTabs()
        window.dispatchEvent(new CustomEvent('gcve-items-updated'))
        window.dispatchEvent(new CustomEvent('gcve-items-updated'))
        vi.advanceTimersByTime(500)
        await flushPromises()
        expect(api.getGcveStatus).toHaveBeenCalledTimes(2)
        vi.useRealTimers()
    })
})
