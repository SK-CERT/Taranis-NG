import { describe, it, expect, vi } from 'vitest'
import { mountWithPlugins } from '../helpers/mount-helpers'
import CardGcve from '@/components/gcve/CardGcve.vue'
import { SEVERITY_COLORS } from '@/components/common/cvss-utils'

/**
 * A GCVE card shows what a vulnerability is at a glance: its identifiers, the CVSS score in its
 * severity colour, EPSS, KEV, SSVC and VEX, the products. Its actions are those of a news item
 * without delete, and "create analysis" is shown but not available yet.
 */

vi.mock('@/composables/useAuth', () => ({
    useAuth: () => ({ checkPermission: () => true })
}))

const card = (overrides = {}) => ({
    id: 7,
    canonical_id: 'CVE-2026-111497',
    gcve0_id: 'GCVE-0-2026-111497',
    kind: 'CVE',
    source: 'cvelistv5',
    state: 'PUBLISHED',
    title: 'Out-of-Bounds Write in Google Brotli Decoder',
    description: 'A buffer overflow vulnerability in the Brotli decoder.',
    published: '2026-10-22T13:35:41+00:00',
    updated: '2026-11-06T15:39:57+00:00',
    assigner: 'Google',
    cvss_score: 9.2,
    cvss_severity: 'CRITICAL',
    cvss_version: '4.0',
    cvss_vector: 'CVSS:4.0/AV:N/AC:L/AT:P/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N',
    epss: 0.82641,
    epss_percentile: 0.99669,
    ssvc_exploitation: 'active',
    ssvc_automatable: 'no',
    ssvc_technical_impact: 'total',
    kev: true,
    kev_date: '2026-10-27T00:00:00+00:00',
    vex_vendors: ['microsoft', 'redhat'],
    vex_severity: 'IMPORTANT',
    vex_known_affected: 42,
    cwe_ids: ['CWE-787'],
    read: false,
    important: false,
    likes: 0,
    dislikes: 0,
    relevance: 0,
    comments: '',
    is_slim: false,
    web_url: 'https://db.gcve.eu/vuln/CVE-2026-111497',
    me_like: false,
    me_dislike: false,
    products: [
        { vendor: 'Google', product: 'Brotli' },
        { vendor: 'Siemens', product: 'SICHARGE UC' },
        { vendor: 'Siemens', product: 'VersiCloud' },
        { vendor: 'Siemens', product: 'RUGGEDCOM APE1808' }
    ],
    products_count: 24,
    other_ids: ['GHSA-9v8h-qqgm-4m35'],
    ...overrides
})

const mountCard = (overrides) =>
    mountWithPlugins(CardGcve, {
        props: { card: card(overrides) }
    })

describe('CardGcve', () => {
    it('shows the comment icon only when there is a comment', () => {
        const icon = '[title="Comments"]'
        const without = mountCard()
        const commented = mountCard({ comments: '<p>Patched on Monday</p>' })
        try {
            expect(without.find(icon).exists()).toBe(false)
            expect(commented.find(icon).exists()).toBe(true)
        } finally {
            without.unmount()
            commented.unmount()
        }
    })

    it('shows the identifiers, title and scores', () => {
        const wrapper = mountCard()
        try {
            const text = wrapper.text()
            expect(text).toContain('CVE-2026-111497')
            expect(text).toContain('GCVE-0-2026-111497')
            expect(text).toContain('Out-of-Bounds Write in Google Brotli Decoder')
            const cvss = wrapper.find('[data-test="gcve-cvss"]')
            expect(cvss.text()).toContain('9.2')
            expect(cvss.text()).toContain('Critical')
            expect(cvss.attributes('style')).toContain('background-color')
            expect(wrapper.find('[data-test="gcve-epss"]').text()).toContain('82.6%')
            expect(wrapper.find('[data-test="gcve-kev"]').exists()).toBe(true)
            expect(wrapper.find('[data-test="gcve-ssvc"]').text()).toContain('Active')
            expect(wrapper.find('[data-test="gcve-vex"]').text()).toContain('Important')
        } finally {
            wrapper.unmount()
        }
    })

    it('spells out the scores in their tooltips instead of repeating the abbreviations', () => {
        const wrapper = mountCard()
        try {
            const title = (selector) => wrapper.find(selector).attributes('title')
            expect(title('[data-test="gcve-cvss"]')).toMatch(/^Common Vulnerability Scoring System\n4\.0\nCVSS:4\.0\//)
            expect(title('[data-test="gcve-epss"]')).toMatch(/^Exploit Prediction Scoring System\nProbability of exploitation/)
            expect(title('[data-test="gcve-ssvc"]')).toMatch(/^Stakeholder-Specific Vulnerability Categorization\nExploitation: Active/)
            expect(title('[data-test="gcve-vex"]')).toMatch(/^Vulnerability Exploitability eXchange\nStatements by Microsoft and Red Hat/)
        } finally {
            wrapper.unmount()
        }
    })

    it('names the GNA a GCVE-native record comes from', () => {
        const wrapper = mountCard({
            kind: 'GCVE',
            canonical_id: 'GCVE-1-2026-20054',
            gcve0_id: null,
            source: 'gna-1',
            source_gna: { id: 1, short_name: 'CIRCL', full_name: 'Computer Incident Response Center Luxembourg', url: null }
        })
        try {
            const title = wrapper
                .findAll('.v-chip')
                .find((chip) => chip.text() === 'GCVE')
                ?.attributes('title')
            expect(title).toContain('CIRCL (gna-1)')
            expect(title).toContain('Computer Incident Response Center Luxembourg')
        } finally {
            wrapper.unmount()
        }
    })

    it('lists the first products and how many more there are', () => {
        const wrapper = mountCard()
        try {
            expect(wrapper.text()).toContain('Google · Brotli')
            expect(wrapper.text()).toContain('and 22 more')
        } finally {
            wrapper.unmount()
        }
    })

    it('says when a vulnerability has no score yet', () => {
        const wrapper = mountCard({
            cvss_score: null,
            cvss_severity: null,
            epss: null,
            kev: false,
            ssvc_exploitation: null,
            vex_severity: null
        })
        try {
            expect(wrapper.find('[data-test="gcve-cvss"]').text()).toContain('Not scored')
            expect(wrapper.find('[data-test="gcve-epss"]').exists()).toBe(false)
            expect(wrapper.find('[data-test="gcve-kev"]').exists()).toBe(false)
            expect(wrapper.find('[data-test="gcve-vex"]').exists()).toBe(false)
        } finally {
            wrapper.unmount()
        }
    })

    it('opens the vulnerability on the GCVE site, cannot delete, and has analysis disabled', () => {
        const wrapper = mountCard()
        try {
            const open = wrapper.find('[data-action="OPEN"]')
            expect(open.attributes('href')).toBe('https://db.gcve.eu/vuln/CVE-2026-111497')
            expect(wrapper.find('[data-action="DELETE"]').exists()).toBe(false)
            const analysis = wrapper.find('[data-action="CREATE-REPORT"]')
            expect(analysis.exists()).toBe(true)
            expect(analysis.attributes('disabled')).toBeDefined()
        } finally {
            wrapper.unmount()
        }
    })

    it('emits the actions with the card', async () => {
        const wrapper = mountCard()
        try {
            await wrapper.find('[data-action="IMPORTANT"]').trigger('click')
            expect(wrapper.emitted('action')?.[0]).toEqual(['IMPORTANT', expect.objectContaining({ id: 7 })])
        } finally {
            wrapper.unmount()
        }
    })

    it('colours its edge by the CVSS severity', () => {
        const wrapper = mountCard()
        try {
            expect(wrapper.attributes('style')).toContain(SEVERITY_COLORS.critical)
        } finally {
            wrapper.unmount()
        }
    })
})
