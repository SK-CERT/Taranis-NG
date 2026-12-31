import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import GcveProviderSettings from '@/components/config/data-providers/GcveProviderSettings.vue'
import { defaultGcveConfig } from '@/components/config/data-providers/gcve-provider'

/**
 * The GCVE data provider carries the feed's settings: whether it syncs, which sources, how often,
 * and the two retention periods (full data in the database, downloaded data in the cache).
 */

vi.mock('@/composables/useAuth', () => ({
    useAuth: () => ({ checkPermission: () => true })
}))

const api = vi.hoisted(() => ({
    getGcveSources: vi.fn(),
    requestGcveSync: vi.fn()
}))
vi.mock('@/api/gcve', () => api)

let wrapper = null

const mountSettings = async (props = {}) => {
    wrapper = mountWithPlugins(GcveProviderSettings, { props: { modelValue: defaultGcveConfig(), ...props } })
    await flushPromises()
    return wrapper
}

afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    vi.clearAllMocks()
})

describe('GcveProviderSettings', () => {
    it('starts disabled with the defaults core seeds', () => {
        expect(defaultGcveConfig()).toEqual({
            enabled: false,
            sources: ['cvelistv5', 'github', 'gna-*', 'pysec', 'osv_*'],
            sync_interval_minutes: 30,
            backfill_days: 3,
            full_retention_days: 14,
            cache_ttl_hours: 24
        })
    })

    it('reports each change as a whole config', async () => {
        await mountSettings()
        const retention = wrapper.find('[data-test="gcve-full_retention_days"] input')
        await retention.setValue('30')
        const [config] = wrapper.emitted('update:modelValue').at(-1)
        expect(config).toMatchObject({ full_retention_days: 30, cache_ttl_hours: 24, enabled: false })
    })

    it('offers the instance sources for an existing provider', async () => {
        api.getGcveSources.mockResolvedValue({ data: { items: [{ source: 'cvelistv5', records: 420785 }] } })
        await mountSettings({ providerId: 3 })
        expect(api.getGcveSources).toHaveBeenCalled()
    })

    it('asks for a sync only when the feed is enabled', async () => {
        api.getGcveSources.mockResolvedValue({ data: { items: [] } })
        api.requestGcveSync.mockResolvedValue({ data: { requested: true } })
        await mountSettings({ providerId: 3 })
        expect(wrapper.find('[data-test="gcve-sync-now"]').attributes('disabled')).toBeDefined()

        await wrapper.setProps({ modelValue: { ...defaultGcveConfig(), enabled: true } })
        await wrapper.find('[data-test="gcve-sync-now"]').trigger('click')
        await flushPromises()
        expect(api.requestGcveSync).toHaveBeenCalledTimes(1)
        expect(wrapper.find('[data-test="gcve-sync-now"]').text()).toContain('Synchronization requested')
    })

    it('shows when the feed last synced and which sources failed', async () => {
        api.getGcveSources.mockResolvedValue({ data: { items: [] } })
        await mountSettings({
            providerId: 3,
            syncStatus: { last_success_at: '2026-11-07T10:00:00+00:00', errors: [{ source: 'osv_ubuntu', error: 'HTTP 502' }] }
        })
        expect(wrapper.text()).toContain('Last synchronized')
        expect(wrapper.text()).toContain('Synchronization of osv_ubuntu failed')
    })
})
