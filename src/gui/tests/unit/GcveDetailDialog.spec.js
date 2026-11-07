import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import GcveDetailDialog from '@/components/gcve/GcveDetailDialog.vue'

/**
 * The detail of a GCVE vulnerability opens on its overview, laid out like the instance's page.
 * Timeline and VEX are fetched only when their tab is first opened, once per vulnerability.
 * Comments save themselves as in the news item detail.
 */

vi.mock('@/composables/useAuth', () => ({
    useAuth: () => ({ checkPermission: () => true })
}))

const api = vi.hoisted(() => ({
    getGcveVulnerability: vi.fn(),
    getGcvePart: vi.fn()
}))
vi.mock('@/api/gcve', () => api)

const VDialogStub = { name: 'VDialog', template: '<div><slot /></div>' }
const EditorStub = {
    name: 'RichTextEditor',
    props: ['modelValue', 'readonly'],
    emits: ['update:modelValue', 'blur'],
    template: '<div class="editor" />'
}

const item = (id = 7, overrides = {}) => ({
    id,
    canonical_id: `CVE-2026-${id}`,
    gcve0_id: `GCVE-0-2026-${id}`,
    kind: 'CVE',
    source: 'cvelistv5',
    state: 'PUBLISHED',
    title: 'Out-of-Bounds Write',
    description: 'From the list',
    published: '2026-10-22T13:35:41+00:00',
    updated: '2026-11-06T15:39:57+00:00',
    cvss_score: 9.2,
    cvss_severity: 'CRITICAL',
    kev: false,
    vex_vendors: [],
    cwe_ids: ['CWE-787'],
    comments: '',
    web_url: `https://db.gcve.eu/vuln/CVE-2026-${id}`,
    products: [],
    products_count: 0,
    other_ids: [],
    ...overrides
})

const detail = {
    canonical_id: 'CVE-2026-7',
    gcve0_id: 'GCVE-0-2026-7',
    source: 'cvelistv5',
    state: 'PUBLISHED',
    title: 'Out-of-Bounds Write in Google Brotli Decoder',
    description: 'A buffer overflow vulnerability in the Brotli decoder.',
    published: '2026-10-22T13:35:41+00:00',
    updated: '2026-11-06T15:39:57+00:00',
    assigner: 'Google',
    cvss_metrics: [{ version: '4.0', score: 9.2, severity: 'CRITICAL', vector: 'CVSS:4.0/AV:N', source: 'cna', provider: 'Google' }],
    ssvc: { exploitation: 'active', automatable: 'no', technical_impact: 'total', role: 'CISA Coordinator', provider: 'CISA-ADP' },
    cwes: [{ id: 'CWE-787', name: 'Out-of-bounds Write' }],
    products: [{ vendor: 'Google', product: 'Brotli', versions: [{ status: 'affected', version: '1.0.3', lessThan: '1.0.10' }] }],
    references: [{ url: 'https://example.org/advisory', tags: ['patch'] }],
    solutions: ['Update Brotli.'],
    credits: [],
    other_ids: [{ id: 'GHSA-9v8h-qqgm-4m35', url: 'https://db.gcve.eu/vuln/GHSA-9v8h-qqgm-4m35' }],
    web_url: 'https://db.gcve.eu/vuln/CVE-2026-7',
    downloaded: false
}

let wrapper = null

const open = async (value = item()) => {
    wrapper = mountWithPlugins(GcveDetailDialog, {
        global: { stubs: { VDialog: VDialogStub, RichTextEditor: EditorStub, AssessItemActions: true } }
    })
    await wrapper.setProps({ modelValue: true, item: value })
    await flushPromises()
    return wrapper
}

// The SSVC decision in the overview: the section with its three chips.
const ssvcSection = () => wrapper.findAll('.gcve-section').find((section) => section.text().includes('Automatable'))

const selectTab = async (value) => {
    const tabs = wrapper.findComponent({ name: 'VTabs' })
    tabs.vm.$emit('update:modelValue', value)
    await flushPromises()
}

beforeEach(() => {
    api.getGcveVulnerability.mockResolvedValue({ data: { item: item(), detail } })
    api.getGcvePart.mockImplementation((_id, part) => {
        if (part === 'timeline') {
            return Promise.resolve({
                data: {
                    events: [
                        { timestamp: '2026-10-16T09:58:17Z', kind: 'milestone', label: 'Reserved', record: 'CVE-2026-7', minor: false },
                        { timestamp: '2026-10-21T00:00:00Z', date_only: true, kind: 'sighting', label: 'Seen', count: 3, minor: false },
                        { timestamp: '2026-10-22T00:00:00Z', kind: 'milestone', label: 'Published', record: 'RHSA-1', minor: true }
                    ],
                    total: 3636,
                    truncated: false
                }
            })
        }
        if (part === 'vex') return Promise.resolve({ data: { statements: [] } })
        if (part === 'related') {
            return Promise.resolve({
                data: {
                    euvd: { id: 'EUVD-2026-108169', url: 'https://euvd.enisa.europa.eu/vulnerability/EUVD-2026-108169' },
                    groups: [
                        {
                            source: 'csaf_redhat',
                            ids: Array.from({ length: 14 }, (_, index) => ({
                                id: `RHSA-2026:${10700 + index}`,
                                url: `https://db.gcve.eu/vuln/RHSA-2026:${10700 + index}`
                            }))
                        }
                    ]
                }
            })
        }
        return Promise.resolve({ data: { available: false } })
    })
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    vi.clearAllMocks()
    vi.useRealTimers()
})

describe('GcveDetailDialog', () => {
    it('loads the detail and shows the overview sections', async () => {
        await open()
        expect(api.getGcveVulnerability).toHaveBeenCalledWith(7)
        const overview = wrapper.find('[data-test="gcve-overview"]').text()
        expect(overview).toContain('GCVE-0-2026-7')
        expect(overview).toContain('Out-of-Bounds Write in Google Brotli Decoder')
        expect(overview).toContain('A buffer overflow vulnerability in the Brotli decoder.')
        expect(overview).toContain('CVSS 4.0')
        expect(overview).toContain('CWE-787')
        expect(overview).toContain('Brotli')
        expect(overview).toContain('1.0.3 to before 1.0.10')
        expect(overview).toContain('GHSA-9v8h-qqgm-4m35')
        expect(overview).toContain('https://example.org/advisory')
    })

    it('shows the EUVD entry and the related records, long groups folded', async () => {
        await open()
        const euvd = wrapper.find('[data-test="gcve-euvd"]')
        expect(euvd.text()).toBe('EUVD-2026-108169')
        expect(euvd.attributes('href')).toBe('https://euvd.enisa.europa.eu/vulnerability/EUVD-2026-108169')
        const related = wrapper.find('[data-test="gcve-related"]')
        expect(related.text()).toContain('csaf_redhat (14)')
        expect(related.text()).toContain('RHSA-2026:10700')
        expect(related.text()).not.toContain('RHSA-2026:10713')
        await related.findAll('button').at(-1).trigger('click')
        expect(wrapper.find('[data-test="gcve-related"]').text()).toContain('RHSA-2026:10713')
    })

    it('fetches the timeline and VEX only when their tab opens, once', async () => {
        await open()
        expect(api.getGcvePart.mock.calls.map(([, part]) => part)).toEqual(['vlai', 'related'])

        await selectTab('timeline')
        expect(wrapper.find('[data-test="gcve-timeline"]').text()).toContain('Sightings: 3')
        // Events of other records are minor and hidden until asked for.
        expect(wrapper.find('[data-test="gcve-timeline"]').text()).not.toContain('RHSA-1')

        await selectTab('vex')
        await selectTab('timeline')
        await selectTab('vex')
        expect(wrapper.find('[data-test="gcve-vex-tab"]').text()).toContain('No vendor has published a VEX statement')

        const parts = api.getGcvePart.mock.calls.map(([, part]) => part)
        expect(parts.filter((part) => part === 'timeline')).toHaveLength(1)
        expect(parts.filter((part) => part === 'vex')).toHaveLength(1)
    })

    it('says when the detail could not be downloaded and keeps what the list knows', async () => {
        api.getGcveVulnerability.mockResolvedValueOnce({ data: { item: item(), detail: null, error: 'download_failed' } })
        await open()
        const overview = wrapper.find('[data-test="gcve-overview"]').text()
        expect(overview).toContain('The data could not be downloaded from GCVE')
        expect(overview).toContain('From the list')
    })

    it('keeps what the list knows when the detail comes without any record', async () => {
        // A vulnerability whose records are gone: the server has only its KEV fields to send.
        api.getGcveVulnerability.mockResolvedValueOnce({
            data: { item: item(), detail: { downloaded: true, source_gna: null, kev: false, kev_date: null, kev_catalogs: 0 } }
        })
        await open()
        const overview = wrapper.find('[data-test="gcve-overview"]').text()
        expect(overview).toContain('CVE-2026-7')
        expect(overview).toContain('GCVE-0-2026-7')
        expect(overview).toContain('Out-of-Bounds Write')
        expect(overview).toContain('From the list')
        expect(overview).toContain('CWE-787')
        // Nothing was downloaded, so nothing says it was.
        expect(overview).not.toContain('downloaded from GCVE again')
        // And the detail is not asked for again when the list refreshes the item.
        await wrapper.setProps({ item: item(7, { read: true }) })
        await flushPromises()
        expect(api.getGcveVulnerability).toHaveBeenCalledTimes(1)
    })

    it('shows an SSVC value it has no name for as the record gives it, without a colour', async () => {
        api.getGcveVulnerability.mockResolvedValueOnce({
            data: {
                item: item(),
                detail: { ...detail, ssvc: { exploitation: 'public poc', automatable: 'maybe', technical_impact: 'severe' } }
            }
        })
        await open(item(7, { ssvc_exploitation: 'public poc', ssvc_automatable: 'maybe', ssvc_technical_impact: 'severe' }))

        const chip = wrapper.find('[data-test="gcve-ssvc"]')
        expect(chip.text()).toBe('Exploitation: public poc')
        expect(chip.attributes('title')).toContain('Exploitation: public poc')
        expect(chip.attributes('title')).toContain('Automatable: maybe')
        expect(chip.attributes('title')).toContain('Technical impact: severe')
        // Green means "no exploitation known": an unknown value must not look like it.
        expect(chip.classes()).not.toContain('text-success')

        const section = ssvcSection()
        expect(section.text()).toContain('Exploitation: public poc')
        expect(section.text()).toContain('Automatable: maybe')
        expect(section.text()).toContain('Technical impact: severe')
        expect(section.find('.text-success').exists()).toBe(false)
        expect(wrapper.html()).not.toContain('gcve.ssvc.')
    })

    it('names and colours the SSVC values it knows', async () => {
        await open(item(7, { ssvc_exploitation: 'active', ssvc_automatable: 'no', ssvc_technical_impact: 'total' }))
        const chip = wrapper.find('[data-test="gcve-ssvc"]')
        expect(chip.text()).toBe('Exploitation: Active')
        expect(chip.classes()).toContain('text-error')
        expect(chip.attributes('title')).toContain('Technical impact: Total')
        const section = ssvcSection()
        expect(section.text()).toContain('Exploitation: Active')
        expect(section.text()).toContain('Automatable: No')
        expect(section.find('.text-error').exists()).toBe(true)

        await wrapper.setProps({ item: item(7, { ssvc_exploitation: 'none' }) })
        expect(wrapper.find('[data-test="gcve-ssvc"]').classes()).toContain('text-success')
        expect(wrapper.find('[data-test="gcve-ssvc"]').text()).toBe('Exploitation: None')
    })

    it('saves the comment after the user stops typing', async () => {
        vi.useFakeTimers()
        await open()
        wrapper.findComponent({ name: 'RichTextEditor' }).vm.$emit('update:modelValue', '<p>Patch on Monday</p>')
        vi.advanceTimersByTime(1999)
        expect(wrapper.emitted('comment')).toBeUndefined()
        vi.advanceTimersByTime(1)
        expect(wrapper.emitted('comment')?.[0]).toEqual([expect.objectContaining({ id: 7 }), '<p>Patch on Monday</p>'])
    })
})
