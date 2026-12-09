import { flushPromises } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mountWithPlugins } from '../helpers/mount-helpers'
import NewReportType from '@/components/config/reports/NewReportType.vue'
import NewProductPreset from '@/components/config/product-presets/NewProductPreset.vue'
import CardCompact from '@/components/common/CardCompact.vue'
import { getProductPresetOptions, updateProductPreset, updateReportItemType } from '@/api/config'

// The CVD Report type and the GCVE Advisory preset ship with Taranis: they can only be
// switched on or off, so their dialogs show every other control disabled.

vi.mock('@/api/config', () => ({
    getAllAttributes: vi.fn(() => Promise.resolve({ data: { items: [] } })),
    getAllAiProviders: vi.fn(() => Promise.resolve({ data: { items: [] } })),
    createNewReportItemType: vi.fn(),
    updateReportItemType: vi.fn(() => Promise.resolve({ data: {} })),
    translateReportItemTypeLabels: vi.fn(),
    getGlossary: vi.fn(() => Promise.resolve({ data: { items: [], languages: [] } })),
    createGlossaryEntry: vi.fn(),
    updateGlossaryEntry: vi.fn(),
    deleteGlossaryEntry: vi.fn(),
    createProductPreset: vi.fn(),
    updateProductPreset: vi.fn(() => Promise.resolve({ data: { id: 7 } })),
    getProductPresetOptions: vi.fn()
}))

const auth = vi.hoisted(() => ({ allowed: true }))
vi.mock('@/composables/useAuth', () => ({
    useAuth: () => ({ checkPermission: () => auth.allowed })
}))

const VDialogStub = { name: 'VDialog', template: '<div><slot name="activator" :props="{}" /><slot /></div>' }
const VFormStub = defineComponent({
    name: 'VForm',
    props: { disabled: Boolean },
    setup(_, { expose, slots }) {
        expose({ validate: () => Promise.resolve({ valid: true }), reset: () => {}, resetValidation: () => {} })
        return () => h('form', slots['default']?.())
    }
})

const CVD_TYPE = {
    id: 3,
    title: 'CVD Report',
    description: 'Coordinated Vulnerability Disclosure, published as a GCVE record',
    system_key: 'cvd',
    locked: true,
    enabled: true,
    languages: [],
    label_language: 'en',
    attribute_groups: [{ id: 1, title: 'Record', description: '', section_title: '', index: 0, attribute_group_items: [] }]
}

const GCVE_PRESET = {
    id: 7,
    name: 'GCVE Advisory',
    description: 'CVD Reports published as GCVE records',
    system_key: 'gcve',
    locked: true,
    enabled: true,
    public_web_enabled: true,
    public_web_ids: [1],
    deliveries: []
}

const mounted = []
const mountDialog = async (component, editItem) => {
    const wrapper = mountWithPlugins(component, {
        props: { editItem },
        global: { stubs: { VDialog: VDialogStub, VForm: VFormStub, UnsavedChangesDialog: true } }
    })
    mounted.push(wrapper)
    await flushPromises()
    return wrapper
}

// The dialog's inputs, and whether each is disabled. Left out: the icon picker's search and the
// attribute table's add dialog (both only open from a disabled button, rendered here because the
// stubs render every slot), and the hidden inputs of selects.
const inputs = (wrapper) => {
    const skipped = [
        ...wrapper.findAll('[data-test$="-icon"]').map((picker) => picker.element),
        ...wrapper.findAllComponents({ name: 'AttributeTable' }).map((table) => table.element)
    ]
    return wrapper
        .findAll('input, textarea')
        .filter((input) => input.element.type !== 'hidden' && !skipped.some((element) => element.contains(input.element)))
        .map((input) => input.element.disabled)
}

describe('shipped report type', () => {
    beforeEach(() => vi.clearAllMocks())
    afterEach(() => mounted.splice(0).forEach((wrapper) => wrapper.unmount()))

    it('says it is shipped, shows it read-only and offers no Save (the list switches it)', async () => {
        const wrapper = await mountDialog(NewReportType, CVD_TYPE)

        expect(wrapper.find('[data-test="report-type-locked"]').exists()).toBe(true)
        expect(wrapper.find('[data-test="report-type-enabled"]').exists()).toBe(false)
        const disabled = inputs(wrapper)
        expect(disabled.length).toBeGreaterThan(3)
        expect(disabled.every(Boolean)).toBe(true)
        expect(wrapper.findComponent({ name: 'MdiIconPicker' }).props('disabled')).toBe(true)
        expect(wrapper.findComponent({ name: 'AttributeTable' }).props('disabled')).toBe(true)
        expect(wrapper.getComponent({ name: 'DialogToolbar' }).props('showSave')).toBe(false)
        expect(await wrapper.vm.persist()).toBe(false)
        expect(updateReportItemType).not.toHaveBeenCalled()
    })

    it('leaves a type of ones own editable, and its edit does not carry the switch', async () => {
        const wrapper = await mountDialog(NewReportType, { ...CVD_TYPE, system_key: null, locked: false, enabled: false, title: 'Advisory' })

        expect(wrapper.find('[data-test="report-type-locked"]').exists()).toBe(false)
        expect(inputs(wrapper).some((disabled) => !disabled)).toBe(true)
        expect(wrapper.getComponent({ name: 'DialogToolbar' }).props('showSave')).toBe(true)
        expect(await wrapper.vm.persist()).toBe(true)
        expect(vi.mocked(updateReportItemType).mock.calls[0][0]).not.toHaveProperty('enabled')
    })
})

describe('shipped product preset', () => {
    beforeEach(() => {
        vi.clearAllMocks()
        vi.mocked(getProductPresetOptions).mockResolvedValue({
            data: { formats: [], channels: [], public_webs: [{ id: 1, name: 'Example web' }] }
        })
    })
    afterEach(() => mounted.splice(0).forEach((wrapper) => wrapper.unmount()))

    it('says it is shipped, shows it read-only and offers no Save (the list switches it)', async () => {
        const wrapper = await mountDialog(NewProductPreset, GCVE_PRESET)

        expect(wrapper.find('[data-test="product-preset-locked"]').exists()).toBe(true)
        expect(wrapper.find('[data-test="product-preset-enabled"]').exists()).toBe(false)
        const disabled = inputs(wrapper)
        expect(disabled.length).toBeGreaterThan(2)
        expect(disabled.every(Boolean)).toBe(true)
        expect(wrapper.find('[data-test="add-format"]').attributes('disabled')).toBeDefined()
        expect(wrapper.findComponent({ name: 'MdiIconPicker' }).props('disabled')).toBe(true)
        expect(wrapper.getComponent({ name: 'DialogToolbar' }).props('showSave')).toBe(false)
        expect(await wrapper.vm.persist()).toBe(false)
        expect(updateProductPreset).not.toHaveBeenCalled()
    })
})

describe('the switch on a card', () => {
    afterEach(() => {
        auth.allowed = true
    })
    const mountCard = (card, props = {}) =>
        mountWithPlugins(CardCompact, {
            props: { card, toggleHint: 'Off: no new reports', ...props },
            global: { stubs: { ConfirmationDialog: true } }
        })
    const toggle = (wrapper) => wrapper.findComponent('[data-test="card-enabled"]')

    it('is shown where the list asks for it, and says what is switched', async () => {
        const wrapper = mountCard({ id: 4, title: 'Advisory', enabled: true }, { togglePermission: 'CONFIG_REPORT_TYPE_UPDATE' })

        expect(toggle(wrapper).props('modelValue')).toBe(true)
        expect(toggle(wrapper).props('disabled')).toBe(false)
        const input = wrapper.get('[data-test="card-enabled"] input')
        expect(
            wrapper
                .findAllComponents({ name: 'VTooltip' })
                .find((tip) => tip.find('[data-test="card-enabled"]').exists())
                .props('text')
        ).toBe('Off: no new reports')
        expect(input.attributes('aria-label')).toBe('Advisory')
        await input.setValue(false)

        expect(wrapper.emitted('toggle-enabled')).toEqual([[{ id: 4, title: 'Advisory', enabled: true }, false]])
        // The switch keeps its click: the card does not open for editing.
        expect(wrapper.emitted('edit')).toBeUndefined()
    })

    it('switches a shipped card too, and shows a switched-off one faded rather than with a chip', () => {
        const wrapper = mountCard(
            { id: 3, title: 'CVD Report', locked: true, enabled: false },
            { togglePermission: 'CONFIG_REPORT_TYPE_UPDATE' }
        )

        expect(toggle(wrapper).props('modelValue')).toBe(false)
        expect(toggle(wrapper).props('disabled')).toBe(false)
        expect(wrapper.find('.card-compact--off').exists()).toBe(true)
        expect(wrapper.find('[data-test="card-disabled"]').exists()).toBe(false)
    })

    it('is greyed out for someone who may not switch, and busy while saving', () => {
        auth.allowed = false
        const denied = mountCard({ id: 4, title: 'Advisory' }, { togglePermission: 'CONFIG_REPORT_TYPE_UPDATE' })
        auth.allowed = true
        const busy = mountCard({ id: 4, title: 'Advisory' }, { togglePermission: 'CONFIG_REPORT_TYPE_UPDATE', toggling: true })

        expect(toggle(denied).props('disabled')).toBe(true)
        expect(toggle(busy).props('disabled')).toBe(true)
        expect(toggle(busy).props('loading')).toBe(true)
    })

    it('is not there where the list does not ask for it', () => {
        const wrapper = mountCard({ id: 4, title: 'Advisory', enabled: false })

        expect(toggle(wrapper).exists()).toBe(false)
        expect(wrapper.find('.card-compact--off').exists()).toBe(false)
        expect(wrapper.get('[data-test="card-disabled"]').text()).toBe('Switched off')
    })
})

describe('shipped cards', () => {
    const mountCard = (card, props = {}) =>
        mountWithPlugins(CardCompact, {
            props: { card, ...props },
            global: { stubs: { ConfirmationDialog: true } }
        })
    const actions = (wrapper) => wrapper.findAllComponents({ name: 'ActionButton' }).map((button) => button.props('action'))

    it('shows a padlock in place of delete on a shipped card, and marks one switched off', () => {
        const wrapper = mountCard(
            { id: 3, title: 'CVD Report', locked: true, enabled: false },
            { deletePermission: 'CONFIG_REPORT_TYPE_DELETE' }
        )

        const lock = wrapper.findAllComponents({ name: 'ActionButton' }).find((button) => button.props('action') === 'lock')
        expect(lock.props('action')).toBe('lock')
        expect(lock.findComponent({ name: 'VTooltip' }).props('text')).toBe('Shipped with Taranis: it can only be switched on or off')
        expect(actions(wrapper)).toEqual(['lock'])
        expect(wrapper.get('[data-test="card-disabled"]').text()).toBe('Switched off')
    })

    it('cannot be selected, as a shipped card is never exported', () => {
        const shipped = mountCard({ id: 3, title: 'CVD Report', locked: true }, { multiSelectActive: true })
        const own = mountCard({ id: 4, title: 'Advisory' }, { multiSelectActive: true })

        expect(shipped.getComponent('[data-test="card-select"]').props('disabled')).toBe(true)
        expect(own.getComponent('[data-test="card-select"]').props('disabled')).toBe(false)
    })

    it('shows the padlock also to someone who may not delete', () => {
        const wrapper = mountCard({ id: 3, title: 'CVD Report', locked: true })

        expect(actions(wrapper)).toEqual(['lock'])
    })

    it('offers delete and marks nothing on a card of ones own', () => {
        const wrapper = mountCard({ id: 4, title: 'Advisory' }, { deletePermission: 'CONFIG_REPORT_TYPE_DELETE' })

        expect(actions(wrapper)).toEqual(['delete'])
        expect(wrapper.find('[data-test="card-locked"]').exists()).toBe(false)
        expect(wrapper.find('[data-test="card-disabled"]').exists()).toBe(false)
    })
})
