import { beforeEach, describe, expect, it, vi } from 'vitest'
import ContentData from '@/components/common/ContentData.vue'
import { mountWithPlugins } from '../helpers/mount-helpers'

const { permissions } = vi.hoisted(() => ({ permissions: new Set() }))

vi.mock('@/composables/useAuth', () => ({
    useAuth: () => ({ checkPermission: (permission) => permissions.has(permission) })
}))

const items = [
    { id: 1, title: 'Local report', description: 'Editable report type' },
    { id: 2, title: 'Shipped report', locked: true }
]

const mountTable = (props = {}) =>
    mountWithPlugins(ContentData, {
        props: {
            items,
            updatePermission: 'CONFIG_REPORT_TYPE_UPDATE',
            deletePermission: 'CONFIG_REPORT_TYPE_DELETE',
            ...props
        },
        global: { stubs: { ConfirmationDialog: true } }
    })

describe('shared configuration table controls', () => {
    beforeEach(() => permissions.clear())

    it('opens a record by clicking its row and isolates deletion from that click', async () => {
        permissions.add('CONFIG_REPORT_TYPE_UPDATE').add('CONFIG_REPORT_TYPE_DELETE')
        const wrapper = mountTable()
        const [local, shipped] = wrapper.findAll('tbody tr')

        await local.get('td').trigger('click')
        expect(wrapper.emitted('edit')).toEqual([[items[0]]])
        expect(shipped.find('[aria-label="Details"]').exists()).toBe(true)
        expect(shipped.find('[aria-label="Delete"]').exists()).toBe(false)

        await local.get('[aria-label="Delete"]').trigger('click')
        const confirm = wrapper.getComponent({ name: 'ConfirmationDialog' })
        expect(confirm.props('modelValue')).toBe(true)
        expect(wrapper.emitted('edit')).toEqual([[items[0]]])
        expect(wrapper.emitted('delete')).toBeUndefined()

        confirm.vm.$emit('confirm')
        expect(wrapper.emitted('delete')).toEqual([[items[0]]])
        wrapper.unmount()
    })

    it('keeps shipped records out of bulk selection and allows their enabled switch for editors', async () => {
        permissions.add('CONFIG_REPORT_TYPE_UPDATE')
        const wrapper = mountTable({ multiSelectActive: true, togglePermission: 'CONFIG_REPORT_TYPE_UPDATE' })
        const [local, shipped] = wrapper.findAll('tbody tr')
        const localSelect = local.getComponent({ name: 'VCheckbox' })
        const shippedSelect = shipped.getComponent({ name: 'VCheckbox' })

        expect(shippedSelect.props('disabled')).toBe(true)
        shippedSelect.vm.$emit('update:modelValue', true)
        localSelect.vm.$emit('update:modelValue', true)
        expect(wrapper.emitted('selection-change')).toEqual([[items[0], true]])

        const shippedSwitch = shipped.getComponent({ name: 'VSwitch' })
        expect(shippedSwitch.props('disabled')).toBe(false)
        shippedSwitch.vm.$emit('update:modelValue', false)
        expect(wrapper.emitted('toggle-enabled')).toEqual([[items[1], false]])
        expect(wrapper.emitted('edit')).toBeUndefined()
        wrapper.unmount()
    })
})
