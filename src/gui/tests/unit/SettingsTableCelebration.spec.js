/* eslint-disable vue/one-component-per-file -- test harness uses minimal inline components */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import SettingsTable from '@/components/config/SettingsTable.vue'

// Celebrations are switched on for the application first; only then does a user get a switch of
// their own. A button beside either switch shows what it switches on.

const { settingsStore } = vi.hoisted(() => ({
    settingsStore: {
        getSettings: [],
        getDateTimeFormat: 'yyyy-MM-dd',
        loadSettings: vi.fn().mockResolvedValue(undefined),
        saveSettings: vi.fn().mockResolvedValue(undefined)
    }
}))

vi.mock('@/i18n', () => ({ supportedLocales: ['en'] }))

vi.mock('@/stores/settings', () => ({ useSettingsStore: () => settingsStore }))

vi.mock('@/composables/useAuth', () => ({ useAuth: () => ({ checkPermission: () => true }) }))

vi.mock('vue-i18n', () => ({
    useI18n: () => ({ t: (key) => key, te: () => false, locale: { value: 'en' } })
}))

vi.mock('vuetify', () => ({
    useTheme: () => ({ change: vi.fn(), global: { name: { value: 'taranis-light' } } })
}))

const DataTableStub = defineComponent({
    name: 'VDataTable',
    props: { items: { type: Array, default: () => [] } },
    template: `
        <div>
            <div v-for="item in items" :key="item.key" :data-setting="item.key">
                <slot name="item.value" :item="item" />
            </div>
        </div>
    `
})

const passthroughStub = (name) => defineComponent({ name, template: '<div><slot /></div>' })

const settings = (applicationValue) => [
    { id: 1, key: 'CELEBRATIONS_ENABLED', type: 'B', value: applicationValue, default_val: 'false', is_global: true },
    { id: 2, key: 'CELEBRATIONS', type: 'B', value: 'true', default_val: 'true', is_global: false },
    { id: 3, key: 'SPELLCHECK', type: 'B', value: 'true', default_val: 'true', is_global: false }
]

async function mountTable(globalSetting) {
    const pinia = createPinia()
    setActivePinia(pinia)
    const wrapper = mount(SettingsTable, {
        props: { globalSetting },
        global: {
            plugins: [pinia],
            stubs: {
                VContainer: passthroughStub('VContainer'),
                VCard: passthroughStub('VCard'),
                VCardText: passthroughStub('VCardText'),
                VRow: passthroughStub('VRow'),
                VCol: passthroughStub('VCol'),
                VDataTable: DataTableStub,
                VBtn: defineComponent({ name: 'VBtn', template: '<button type="button"><slot /></button>' }),
                VSelect: true,
                VSwitch: true,
                VIcon: true,
                VChip: true,
                VTooltip: true,
                SearchField: true,
                VDialog: true
            }
        }
    })
    await flushPromises()
    return wrapper
}

const rows = (wrapper) => wrapper.findAll('[data-setting]').map((row) => row.attributes('data-setting'))

describe('SettingsTable celebrations', () => {
    const celebrations = []
    const record = (event) => celebrations.push(event.detail)

    beforeEach(() => {
        celebrations.length = 0
        window.addEventListener('celebration', record)
    })

    afterEach(() => window.removeEventListener('celebration', record))

    it('gives a user no switch while the application has celebrations off', async () => {
        settingsStore.getSettings = settings('false')

        const wrapper = await mountTable(false)

        expect(rows(wrapper)).toEqual(['SPELLCHECK'])
    })

    it('gives a user their own switch once the application has them on', async () => {
        settingsStore.getSettings = settings('true')

        const wrapper = await mountTable(false)

        expect(rows(wrapper).sort()).toEqual(['CELEBRATIONS', 'SPELLCHECK'])
    })

    it('always shows the application switch among the application settings', async () => {
        settingsStore.getSettings = settings('false')

        const wrapper = await mountTable(true)

        expect(rows(wrapper)).toEqual(['CELEBRATIONS_ENABLED'])
    })

    it('previews the creatures one after the other, whatever the switch says', async () => {
        settingsStore.getSettings = settings('false')
        const wrapper = await mountTable(true)

        const preview = wrapper.get('[data-setting="CELEBRATIONS_ENABLED"] [data-test="celebration-preview"]')
        await preview.trigger('click')
        await preview.trigger('click')

        expect(celebrations).toEqual([
            { creature: 'unicorn', force: true },
            { creature: 'phoenix', force: true }
        ])
        // Looking is not switching: nothing was saved.
        expect(settingsStore.saveSettings).not.toHaveBeenCalled()
    })

    it('offers the preview beside the celebration switches only', async () => {
        settingsStore.getSettings = settings('true')

        const wrapper = await mountTable(false)

        expect(wrapper.find('[data-setting="CELEBRATIONS"] [data-test="celebration-preview"]').exists()).toBe(true)
        expect(wrapper.find('[data-setting="SPELLCHECK"] [data-test="celebration-preview"]').exists()).toBe(false)
    })
})
