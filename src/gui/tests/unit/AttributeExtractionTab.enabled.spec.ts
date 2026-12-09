import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { AxiosHeaders } from 'axios'
import { getAllAttributeExtractionRules, updateAttributeExtractionRule } from '@/api/config'
import EditableEntityTable from '@/components/common/EditableEntityTable.vue'
import AttributeExtractionTab from '@/components/config/attribute-extraction/AttributeExtractionTab.vue'
import { mountWithPlugins } from '../helpers/mount-helpers'

const rule = {
    id: 1,
    name: 'Ticket',
    attribute_key: 'Ticket',
    pattern: 'TICKET-[0-9]+',
    description: '',
    capture_group: 0,
    max_matches: 10,
    enabled: true,
    osint_source_groups: [{ id: 'group-1' }]
}

vi.mock('@/api/config', () => ({
    getAllAttributeExtractionRules: vi.fn(),
    getAllOSINTSourceGroups: vi.fn().mockResolvedValue({ data: { total_count: 0, items: [] } }),
    createNewAttributeExtractionRule: vi.fn(),
    deleteAttributeExtractionRule: vi.fn(),
    updateAttributeExtractionRule: vi.fn()
}))

const permissions = vi.hoisted(() => ({ update: true }))
vi.mock('@/composables/useAuth', () => ({
    useAuth: () => ({ checkPermission: (permission: string) => permission !== 'CONFIG_ATTRIBUTE_EXTRACTION_UPDATE' || permissions.update })
}))

const ruleResponse = (enabled: boolean) => ({
    data: { total_count: 1, items: [{ ...rule, enabled }] },
    status: 200,
    statusText: 'OK',
    headers: {},
    config: { headers: new AxiosHeaders() }
})
const mountTab = async () => {
    const wrapper = mountWithPlugins(AttributeExtractionTab)
    await flushPromises()
    return wrapper
}

describe('Attribute extraction rule switches', () => {
    beforeEach(() => {
        vi.clearAllMocks()
        permissions.update = true
        vi.mocked(getAllAttributeExtractionRules).mockResolvedValue(ruleResponse(true))
    })

    it('saves the entire rule and keeps switch clicks separate from row clicks', async () => {
        const wrapper = await mountTab()
        const table = wrapper.getComponent(EditableEntityTable)
        const input = wrapper.get<HTMLInputElement>('tbody input[aria-label="Ticket"]')
        const addButton = wrapper.get('.add-new-button').element
        let finishRefresh!: () => void
        const refresh = new Promise<ReturnType<typeof ruleResponse>>((resolve) => {
            finishRefresh = () => resolve(ruleResponse(false))
        })
        vi.mocked(getAllAttributeExtractionRules).mockReturnValueOnce(refresh)

        await input.trigger('click')
        expect(table.props()).toMatchObject({ dialog: false })
        input.element.checked = false
        await input.trigger('input')
        await flushPromises()

        expect(updateAttributeExtractionRule).toHaveBeenCalledExactlyOnceWith({ ...rule, enabled: false })
        expect(getAllAttributeExtractionRules).toHaveBeenCalledTimes(2)
        expect(wrapper.get('.add-new-button').element).toBe(addButton)
        expect(wrapper.get<HTMLButtonElement>('.add-new-button').element.disabled).toBe(false)
        expect(table.props()).toMatchObject({ loading: false })
        expect(wrapper.get('tbody input[aria-label="Ticket"]').element).toBe(input.element)
        expect(wrapper.find('tbody button[aria-label="Edit"]').exists()).toBe(true)
        expect(wrapper.find('tbody button[aria-label="Delete"]').exists()).toBe(true)

        finishRefresh()
        await flushPromises()
        expect(input.element.checked).toBe(false)
        await wrapper.get('tbody td:nth-child(2)').trigger('click')
        expect(table.props()).toMatchObject({ dialog: true })
        wrapper.unmount()
    })

    it('restores the previous state and displays the server error on failure', async () => {
        vi.mocked(updateAttributeExtractionRule).mockRejectedValueOnce({ response: { data: { error: 'Could not update rule' } } })
        const wrapper = await mountTab()
        const input = wrapper.get<HTMLInputElement>('tbody input[aria-label="Ticket"]')

        input.element.checked = false
        await input.trigger('input')
        await flushPromises()

        expect(input.element.checked).toBe(true)
        expect(wrapper.get('[role="alert"]').text()).toContain('Could not update rule')
        wrapper.unmount()
    })

    it('disables the switch without update permission', async () => {
        permissions.update = false
        const wrapper = await mountTab()

        expect(wrapper.get<HTMLInputElement>('tbody input[aria-label="Ticket"]').element.disabled).toBe(true)
        wrapper.unmount()
    })
})
