import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { getAllRemoteNodes, setRemoteNodeEnabled } from '@/api/config'
import RemoteNodesView from '@/views/admin/RemoteNodesView.vue'
import { mountWithPlugins } from '../helpers/mount-helpers'

const node = { id: 7, name: 'Peer', enabled: true }
const nodeList = (enabled) => ({ data: { total_count: 1, items: [{ ...node, enabled }] } })
const permissions = vi.hoisted(() => ({ update: true }))

vi.mock('@/api/config', () => ({
    getAllRemoteNodes: vi.fn(),
    setRemoteNodeEnabled: vi.fn(),
    deleteRemoteNode: vi.fn()
}))

vi.mock('@/composables/useAuth', () => ({
    useAuth: () => ({ checkPermission: (key) => key !== 'CONFIG_REMOTE_NODE_UPDATE' || permissions.update })
}))

async function mountView() {
    const wrapper = mountWithPlugins(RemoteNodesView, { global: { stubs: { NewRemoteNode: true } } })
    await flushPromises()
    return wrapper
}

describe('Remote Nodes Enabled switch', () => {
    beforeEach(() => {
        vi.clearAllMocks()
        permissions.update = true
        vi.mocked(getAllRemoteNodes).mockResolvedValue(nodeList(true))
    })

    it('saves only the enabled state and keeps the table visible during refresh', async () => {
        const wrapper = await mountView()
        const input = wrapper.get('tbody input[aria-label="Peer"]')
        const { promise: refresh, resolve: finishRefresh } = Promise.withResolvers()
        vi.mocked(getAllRemoteNodes).mockReturnValueOnce(refresh)

        input.element.checked = false
        await input.trigger('input')
        await flushPromises()

        expect(setRemoteNodeEnabled).toHaveBeenCalledExactlyOnceWith({ id: 7 }, false)
        expect(getAllRemoteNodes).toHaveBeenCalledTimes(2)
        expect(wrapper.get('.config-table').attributes('aria-busy')).toBe('false')
        expect(wrapper.get('tbody input[aria-label="Peer"]').element).toBe(input.element)
        expect(wrapper.find('tbody button[aria-label="Edit"]').exists()).toBe(true)
        expect(wrapper.find('tbody button[aria-label="Delete"]').exists()).toBe(true)

        finishRefresh(nodeList(false))
        await flushPromises()
        expect(input.element.checked).toBe(false)
        expect(input.element.disabled).toBe(false)
        wrapper.unmount()
    })

    it('restores the original state when saving fails', async () => {
        vi.mocked(setRemoteNodeEnabled).mockRejectedValueOnce(new Error('Update failed'))
        const wrapper = await mountView()
        const input = wrapper.get('tbody input[aria-label="Peer"]')

        input.element.checked = false
        await input.trigger('input')
        await flushPromises()

        expect(input.element.checked).toBe(true)
        wrapper.unmount()
    })

    it('enables a switched-off node without changing the last editor draft', async () => {
        vi.mocked(getAllRemoteNodes).mockResolvedValue(nodeList(false))
        const wrapper = await mountView()
        const editor = wrapper.getComponent({ name: 'NewRemoteNode' })
        await wrapper.get('tbody button[aria-label="Edit"]').trigger('click')
        const draft = editor.props('editItem')
        expect(draft.enabled).toBe(false)
        const input = wrapper.get('tbody input[aria-label="Peer"]')
        const { promise: save, resolve: finishSave } = Promise.withResolvers()
        vi.mocked(setRemoteNodeEnabled).mockReturnValueOnce(save)
        vi.mocked(getAllRemoteNodes).mockResolvedValue(nodeList(true))

        input.element.checked = true
        await input.trigger('input')

        expect(setRemoteNodeEnabled).toHaveBeenCalledExactlyOnceWith({ id: 7 }, true)
        expect(editor.props('editItem')).toBe(draft)
        expect(draft.enabled).toBe(false)
        finishSave()
        await flushPromises()
        expect(input.element.checked).toBe(true)
        wrapper.unmount()
    })

    it('requires update permission to toggle a node', async () => {
        permissions.update = false
        const wrapper = await mountView()

        expect(wrapper.get('tbody input[aria-label="Peer"]').element.disabled).toBe(true)
        wrapper.unmount()
    })
})
