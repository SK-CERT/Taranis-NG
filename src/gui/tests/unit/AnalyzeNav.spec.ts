import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import AnalyzeNav from '@/views/nav/AnalyzeNav.vue'
import { getAllReportItemGroups, getAllReportItemTypes } from '@/api/analyze'

// The Analyze sidebar lists All and the report types on top, the sources (Local, the remote
// groups) at the bottom; the list shows the reports of the type picked from the source picked.

const router = vi.hoisted(() => ({
    push: vi.fn(),
    replace: vi.fn(),
    route: { params: {} as Record<string, string> }
}))

vi.mock('vue-router', async () => {
    const { reactive } = await import('vue')
    router.route = reactive({ params: {} })
    return { useRouter: () => router, useRoute: () => router.route }
})

vi.mock('@/api/analyze', () => ({
    getAllReportItemTypes: vi.fn(),
    getAllReportItemGroups: vi.fn()
}))

const reportTypes = [
    { id: 2, title: 'OSINT Report', icon: 'mdi-shield-search' },
    { id: 4, title: 'Vulnerability Report', icon: null, enabled: true },
    // Switched off: no new reports are written with it, so the sidebar leaves it out.
    { id: 6, title: 'Old Template', icon: null, enabled: false }
]

type Wrapper = ReturnType<typeof mountWithPlugins>
let wrapper: Wrapper | undefined

const mountNav = async (params: Record<string, string> = { scope: 'local' }): Promise<Wrapper> => {
    router.route.params = params
    wrapper = mountWithPlugins(AnalyzeNav)
    await flushPromises()
    return wrapper
}

const typesOf = (nav: Wrapper) => nav.get('[data-test="analyze-nav-types"]')
const sourcesOf = (nav: Wrapper) => nav.get('[data-test="analyze-nav-sources"]')
const ids = (list: ReturnType<Wrapper['get']>) => list.findAll('[data-group-id]').map((node) => node.attributes('data-group-id'))
const entry = (list: ReturnType<Wrapper['get']>, id: string) => list.get(`[data-group-id="${id}"]`)

beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getAllReportItemTypes).mockResolvedValue({ data: { total_count: 3, items: reportTypes } } as never)
    vi.mocked(getAllReportItemGroups).mockResolvedValue({ data: ['Partner CERT'] } as never)
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
})

describe('AnalyzeNav', () => {
    it('lists All and the switched-on report types, then Local and the remote groups', async () => {
        const nav = await mountNav()

        expect(ids(typesOf(nav))).toEqual(['all', '2', '4'])
        expect(entry(typesOf(nav), 'all').text()).toContain('All Reports')
        expect(entry(typesOf(nav), '2').html()).toContain('mdi-shield-search')
        expect(entry(typesOf(nav), '4').html()).toContain('mdi-file-table-outline')
        expect(nav.text()).not.toContain('Old Template')
        expect(ids(sourcesOf(nav))).toEqual(['local', 'Partner CERT'])
        expect(entry(typesOf(nav), 'all').classes()).toContain('v-list-item--active')
        expect(entry(sourcesOf(nav), 'local').classes()).toContain('v-list-item--active')
        expect(router.replace).not.toHaveBeenCalled()
    })

    it('keeps the source when a report type is picked, and the report type when a source is', async () => {
        const nav = await mountNav({ scope: 'group-Partner CERT', reportTypeId: '4' })

        expect(entry(typesOf(nav), '4').classes()).toContain('v-list-item--active')
        expect(entry(sourcesOf(nav), 'Partner CERT').classes()).toContain('v-list-item--active')

        await entry(typesOf(nav), '2').trigger('click')
        expect(router.push).toHaveBeenLastCalledWith('/analyze/group-Partner%20CERT/2')
        await entry(typesOf(nav), 'all').trigger('click')
        expect(router.push).toHaveBeenLastCalledWith('/analyze/group-Partner%20CERT')
        await entry(sourcesOf(nav), 'local').trigger('click')
        expect(router.push).toHaveBeenLastCalledWith('/analyze/local/4')
    })

    it('lists every report type when the route names one the user cannot see or that is switched off', async () => {
        await mountNav({ scope: 'local', reportTypeId: '6' })

        expect(router.replace).toHaveBeenCalledWith('/analyze/local')
    })
})
