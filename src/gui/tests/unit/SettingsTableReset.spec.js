import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import SettingsTable from '@/components/config/SettingsTable.vue'
import { mountWithPlugins } from '../helpers/mount-helpers'

const { settingsStore, checkPermission } = vi.hoisted(() => ({
    settingsStore: {
        getSettings: [],
        getDateTimeFormat: 'yyyy-MM-dd HH:mm',
        loadSettings: vi.fn().mockResolvedValue(undefined),
        saveSettings: vi.fn()
    },
    checkPermission: vi.fn()
}))

vi.mock('@/stores/settings', () => ({ useSettingsStore: () => settingsStore }))
vi.mock('@/composables/useAuth', () => ({ useAuth: () => ({ checkPermission }) }))

const settings = [
    { id: 1, key: 'PASSKEY_AUTHENTICATOR_LIST_URL', type: 'S', value: 'https://example.test/aaguid.json', default_val: '', is_global: true },
    { id: 2, key: 'PASSKEY_AUTHENTICATOR_LOOKUP', type: 'B', value: 'true', default_val: 'false', is_global: true },
    { id: 3, key: 'TAG_CLOUD_RETENTION_DAYS', type: 'I', value: '7', default_val: '7', is_global: true },
    { id: 4, key: 'DATE_FORMAT', type: 'S', value: 'yyyy-MM-dd', is_global: true },
    { id: 5, key: 'SPELLCHECK', type: 'B', value: 'false', default_val: 'true', is_global: false }
]

const resetLabel = 'Reset to default'
const dialogSelector = '[role="dialog"]'
const urlDescription = 'Passkey authenticator AAGUID - list URL'
const lookupDescription = 'Passkey authenticator AAGUID - use community list'
const resetButton = (wrapper, description) =>
    wrapper
        .findAll('tbody tr')
        .find((row) => row.text().includes(description))
        .get(`button[aria-label="${resetLabel}"]`)
const dialogButton = (wrapper, label) =>
    wrapper
        .get(dialogSelector)
        .findAll('button')
        .find((button) => button.text() === label)

async function mountTable(globalSetting = true) {
    const wrapper = mountWithPlugins(SettingsTable, {
        props: { globalSetting },
        global: {
            stubs: {
                ToolbarFilter: true,
                VDialog: { props: ['modelValue'], template: '<div v-if="modelValue" role="dialog"><slot /></div>' }
            }
        }
    })
    await flushPromises()
    return wrapper
}

enableAutoUnmount(afterEach)

describe('SettingsTable reset to default', () => {
    beforeEach(() => {
        checkPermission.mockImplementation((permission) => permission === 'CONFIG_SETTINGS_UPDATE')
        settingsStore.getSettings = settings.map((item) => ({ ...item }))
        settingsStore.saveSettings.mockReset().mockImplementation(async ({ data }) => {
            settingsStore.getSettings = settingsStore.getSettings.map((item) => (item.id === data.id ? data : item))
        })
    })

    it('opens confirmation and keeps the override when canceled', async () => {
        const wrapper = await mountTable()
        await resetButton(wrapper, urlDescription).trigger('click')

        const dialog = wrapper.get(dialogSelector)
        expect(dialog.text()).toContain(urlDescription)
        expect(settingsStore.saveSettings).not.toHaveBeenCalled()

        await dialogButton(wrapper, 'Cancel').trigger('click')

        expect(wrapper.find(dialogSelector).exists()).toBe(false)
        expect(settingsStore.saveSettings).not.toHaveBeenCalled()
        expect(resetButton(wrapper, urlDescription).element.disabled).toBe(false)
    })

    it.each([
        [urlDescription, 'PASSKEY_AUTHENTICATOR_LIST_URL', ''],
        [lookupDescription, 'PASSKEY_AUTHENTICATOR_LOOKUP', 'false']
    ])('restores the default for %s when confirmed', async (description, key, value) => {
        const wrapper = await mountTable()
        await resetButton(wrapper, description).trigger('click')
        await dialogButton(wrapper, resetLabel).trigger('click')
        await flushPromises()

        expect(settingsStore.saveSettings).toHaveBeenCalledExactlyOnceWith({
            data: expect.objectContaining({ key, value }),
            is_global: true
        })
        expect(wrapper.find(dialogSelector).exists()).toBe(false)
        expect(resetButton(wrapper, description).element.disabled).toBe(true)
    })

    it('blocks another reset while saving and allows retry after a failed save', async () => {
        const save = Promise.withResolvers()
        settingsStore.saveSettings.mockReturnValueOnce(save.promise)
        const wrapper = await mountTable()
        await resetButton(wrapper, urlDescription).trigger('click')
        await dialogButton(wrapper, resetLabel).trigger('click')

        expect(resetButton(wrapper, urlDescription).element.disabled).toBe(true)
        expect(resetButton(wrapper, lookupDescription).element.disabled).toBe(true)

        save.reject(new Error('Could not save setting'))
        await flushPromises()

        expect(resetButton(wrapper, urlDescription).element.disabled).toBe(false)
        expect(settingsStore.getSettings.find((item) => item.key === 'PASSKEY_AUTHENTICATOR_LIST_URL').value).toBe(settings[0].value)
    })

    it('disables resetting rows at their default and rows with no default', async () => {
        const wrapper = await mountTable()
        expect(resetButton(wrapper, 'Tag cloud retention (days)').element.disabled).toBe(true)
        expect(resetButton(wrapper, 'Date format').element.disabled).toBe(true)
    })

    it('disables resetting application settings for users without update permission', async () => {
        checkPermission.mockReturnValue(false)
        const wrapper = await mountTable()
        expect(resetButton(wrapper, urlDescription).element.disabled).toBe(true)
    })

    it('omits reset actions from personal settings', async () => {
        const wrapper = await mountTable(false)
        expect(wrapper.find(`button[aria-label="${resetLabel}"]`).exists()).toBe(false)
    })
})
