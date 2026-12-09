import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import { useConfigStore } from '@/stores/config'
import { useUserStore } from '@/stores/user'
import { useReportTypesStore } from '@/stores/report_types'
import ReportTypesView from '@/views/admin/ReportTypesView.vue'
import { setReportItemTypeEnabled } from '@/api/config'

vi.mock('@/api/config', () => ({
    getAllReportItemTypes: vi.fn().mockResolvedValue({ data: { total_count: 0, items: [] } }),
    deleteReportItemType: vi.fn(),
    exportReportTypes: vi.fn(),
    importReportTypes: vi.fn(),
    setReportItemTypeEnabled: vi.fn()
}))

vi.mock('vue-router', () => ({
    useRoute: () => ({ params: {}, path: '/config/reports/types' }),
    useRouter: () => ({ push: vi.fn() })
}))

vi.mock('@/components/common/ToolbarFilter.vue', () => ({
    default: {
        template: '<div><slot name="prepend" /></div>'
    }
}))

vi.mock('@/components/config/reports/NewReportType.vue', () => ({
    default: {
        template: '<div />'
    }
}))

describe('ReportTypesView selection mode', () => {
    beforeEach(() => {
        vi.clearAllMocks()
    })

    it('shows and hides per-card checkboxes when the toolbar toggle is pressed', async () => {
        const wrapper = mountWithPlugins(ReportTypesView, {
            global: {
                stubs: {
                    ContentData: {
                        template:
                            '<div><div v-for="item in items" :key="item.id" class="test-card" :data-multi="String(multiSelectActive)" /></div>',
                        props: { items: Array, multiSelectActive: Boolean, selectedIds: Array },
                        emits: ['selection-change']
                    }
                }
            }
        })
        // Seed the store only after mount - `mountWithPlugins` installs a fresh Pinia, so calling
        // useConfigStore() beforehand registers the store on an orphaned instance the component
        // never sees.
        await flushPromises()
        const configStore = useConfigStore()
        configStore.loadReportItemTypesConfig = vi.fn().mockImplementation(async () => {
            configStore.$patch((state) => {
                state.reportItemTypesConfig = {
                    total_count: 2,
                    items: [
                        { id: 1, title: 'First report', tag: 'mdi-file' },
                        { id: 2, title: 'Second report', tag: 'mdi-file' }
                    ]
                }
            })
        })
        await configStore.loadReportItemTypesConfig({})
        useUserStore().setUser({ permissions: ['CONFIG_REPORT_TYPE_ACCESS'] })

        const toolbarStore = useReportTypesStore()

        const toggle = () => wrapper.find('button[aria-label="Toggle report type selection mode"]')
        expect(wrapper.html()).toContain('data-multi="false"')

        await toggle().trigger('click')
        await flushPromises()
        expect(toolbarStore.getReportTypesMultiSelect).toBe(true)
        expect(wrapper.html()).toContain('data-multi="true"')

        await toggle().trigger('click')
        await flushPromises()
        expect(toolbarStore.getReportTypesMultiSelect).toBe(false)
        expect(wrapper.html()).toContain('data-multi="false"')

        wrapper.unmount()
    })

    it('forgets the ticked cards when selection mode is switched off', async () => {
        const ContentDataStub = {
            template: '<div />',
            props: ['items', 'multiSelectActive', 'selectedIds'],
            emits: ['selection-change']
        }
        const wrapper = mountWithPlugins(ReportTypesView, { global: { stubs: { ContentData: ContentDataStub } } })
        await flushPromises()
        useConfigStore().reportItemTypesConfig = {
            total_count: 2,
            items: [
                { id: 1, title: 'First report', tag: 'mdi-file' },
                { id: 2, title: 'Second report', tag: 'mdi-file' }
            ]
        }
        useUserStore().setUser({ permissions: ['CONFIG_REPORT_TYPE_ACCESS'] })
        const store = useReportTypesStore()
        const cards = wrapper.findComponent(ContentDataStub)

        store.multiSelectReportType(true)
        await flushPromises()
        cards.vm.$emit('selection-change', { id: 1 }, true)
        cards.vm.$emit('selection-change', { id: 2 }, true)
        await flushPromises()
        expect(cards.props('selectedIds')).toEqual([1, 2])
        expect(store.getReportTypesSelection.map((item) => item.id)).toEqual([1, 2])

        // Off and on again. The store starts over; the cards used to stay ticked, with "2 selected"
        // shown beside an Export button that had nothing to export.
        store.multiSelectReportType(false)
        await flushPromises()
        store.multiSelectReportType(true)
        await flushPromises()

        expect(store.getReportTypesSelection).toEqual([])
        expect(cards.props('selectedIds')).toEqual([])

        wrapper.unmount()
    })

    it('fills and empties the checkbox selection on toolbar select-all / clear-selection', async () => {
        const wrapper = mountWithPlugins(ReportTypesView, {
            global: {
                stubs: {
                    // Real ToolbarGroup so its `select-all`/`clear-selection` emits are exercised.
                    ContentData: {
                        template: '<div />',
                        props: ['items', 'multiSelectActive', 'selectedIds']
                    }
                }
            }
        })
        await flushPromises()
        const configStore = useConfigStore()
        configStore.reportItemTypesConfig = {
            total_count: 2,
            items: [
                { id: 1, title: 'First report', tag: 'mdi-file' },
                { id: 2, title: 'Second report', tag: 'mdi-file' }
            ]
        }
        useUserStore().setUser({ permissions: ['CONFIG_REPORT_TYPE_ACCESS'] })

        const store = useReportTypesStore()
        store.multiSelectReportType(true)
        await flushPromises()

        const toolbar = wrapper.findComponent({ name: 'ToolbarGroup' })
        toolbar.vm.$emit('select-all')
        await flushPromises()
        expect(store.getReportTypesSelection.map((item) => item.id)).toEqual([1, 2])

        toolbar.vm.$emit('clear-selection')
        await flushPromises()
        expect(store.getReportTypesSelection).toEqual([])
        // Clearing the selection must not drop the view out of selection mode.
        expect(store.getReportTypesMultiSelect).toBe(true)

        wrapper.unmount()
    })

    it('leaves a shipped report type out of select-all, as it is never exported', async () => {
        const wrapper = mountWithPlugins(ReportTypesView, {
            global: {
                stubs: {
                    ContentData: {
                        template: '<div />',
                        props: ['items', 'multiSelectActive', 'selectedIds']
                    }
                }
            }
        })
        await flushPromises()
        const configStore = useConfigStore()
        configStore.reportItemTypesConfig = {
            total_count: 2,
            items: [
                { id: 1, title: 'First report', tag: 'mdi-file' },
                { id: 2, title: 'CVD Report', tag: 'mdi-shield-bug', locked: true }
            ]
        }
        useUserStore().setUser({ permissions: ['CONFIG_REPORT_TYPE_ACCESS'] })

        const store = useReportTypesStore()
        store.multiSelectReportType(true)
        await flushPromises()

        wrapper.findComponent({ name: 'ToolbarGroup' }).vm.$emit('select-all')
        await flushPromises()
        expect(store.getReportTypesSelection.map((item) => item.id)).toEqual([1])

        wrapper.unmount()
    })

    it('switches a report type without showing the table loader and rolls back a failed save', async () => {
        const wrapper = mountWithPlugins(ReportTypesView, {
            global: {
                stubs: {
                    ContentData: {
                        name: 'ContentData',
                        template: '<div />',
                        props: ['items', 'multiSelectActive', 'selectedIds', 'togglePermission', 'toggleHint', 'togglingId', 'loading'],
                        emits: ['toggle-enabled']
                    }
                }
            }
        })
        await flushPromises()
        const configStore = useConfigStore()
        const { promise: refresh, resolve: finishRefresh } = Promise.withResolvers()
        configStore.loadReportItemTypesConfig = vi.fn().mockReturnValueOnce(refresh)
        configStore.reportItemTypesConfig = {
            total_count: 1,
            items: [{ id: 3, title: 'CVD Report', locked: true, enabled: true }]
        }
        await flushPromises()
        const list = wrapper.findComponent({ name: 'ContentData' })
        expect(list.props('togglePermission')).toBe('CONFIG_REPORT_TYPE_UPDATE')
        const item = () => configStore.reportItemTypesConfig.items[0]

        vi.mocked(setReportItemTypeEnabled).mockResolvedValueOnce({})
        list.vm.$emit('toggle-enabled', item(), false)
        await flushPromises()
        expect(setReportItemTypeEnabled).toHaveBeenCalledWith({ id: 3 }, false)
        expect(item().enabled).toBe(false)
        expect(configStore.loadReportItemTypesConfig).toHaveBeenCalled()
        expect(list.props('loading')).toBe(false)
        expect(list.props('togglingId')).toBe(3)

        finishRefresh()
        await flushPromises()
        expect(list.props('togglingId')).toBeNull()

        vi.mocked(setReportItemTypeEnabled).mockRejectedValueOnce(new Error('refused'))
        list.vm.$emit('toggle-enabled', item(), true)
        await flushPromises()
        expect(item().enabled).toBe(false)

        wrapper.unmount()
    })
})
