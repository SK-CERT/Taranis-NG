import { describe, expect, it } from 'vitest'
import { buildGcveQuery } from '@/api/gcve'
import { applyView, GCVE_VIEWS } from '@/views/users/gcve-views'
import { epssDigits, severityColor, severityKey, severityTextColor, vexSeverityColor, cweUrl } from '@/components/gcve/gcve-format'
import { SEVERITY_COLORS } from '@/components/common/cvss-utils'

/**
 * The GCVE list only sends what narrows it: three-state chips left on "all" and empty menus stay
 * out of the query, so the server applies its defaults (rejected CVEs hidden, newest publications first).
 */
describe('GCVE list query', () => {
    it('sends only the filters that are set', () => {
        const query = buildGcveQuery(
            {
                search: 'brotli',
                range: 'ALL',
                sort: 'CVSS_DESC',
                read: false,
                important: 'ALL',
                kev: true,
                severity: ['CRITICAL', 'HIGH'],
                cvss_min: 7,
                cvss_max: null,
                epss_min: 0.1,
                vex_vendor: [],
                vex_known_affected: 'ALL',
                vendor: ['Google']
            },
            20,
            40
        )
        expect(query.get('offset')).toBe('20')
        expect(query.get('limit')).toBe('40')
        expect(query.get('sort')).toBe('CVSS_DESC')
        expect(query.get('search')).toBe('brotli')
        expect(query.has('range')).toBe(false)
        expect(query.get('read')).toBe('false')
        expect(query.has('important')).toBe(false)
        expect(query.get('kev')).toBe('true')
        expect(query.getAll('severity')).toEqual(['CRITICAL', 'HIGH'])
        expect(query.get('cvss_min')).toBe('7')
        expect(query.has('cvss_max')).toBe(false)
        expect(query.get('epss_min')).toBe('0.1')
        expect(query.has('vex_vendor')).toBe(false)
        expect(query.has('vex_known_affected')).toBe(false)
        expect(query.getAll('vendor')).toEqual(['Google'])
    })

    it('defaults to the newest publications first', () => {
        expect(buildGcveQuery({}, 0, 20).get('sort')).toBe('PUBLISHED_DESC')
    })
})

describe('GCVE quick views', () => {
    it('narrow the toolbar filters and win where both set something', () => {
        const toolbar = { search: 'x', read: false as const, important: false as const, severity: ['LOW'] }
        expect(applyView(toolbar, 'starred')).toMatchObject({ search: 'x', read: false, important: true })
        expect(applyView(toolbar, 'critical').severity).toEqual(['CRITICAL'])
        expect(applyView(toolbar, 'exploited').kev).toBe(true)
        expect(applyView(toolbar, 'commented').commented).toBe(true)
        expect(applyView(toolbar, 'rejected').rejected).toBe(true)
    })

    it('leave the filters alone for "all" and unknown views', () => {
        const toolbar = { search: 'x', read: false as const }
        expect(applyView(toolbar, 'all')).toEqual(toolbar)
        expect(applyView(toolbar, 'nonsense')).toEqual(toolbar)
        expect(applyView(toolbar, null)).toEqual(toolbar)
        expect(GCVE_VIEWS[0]?.id).toBe('all')
    })
})

describe('GCVE colours and formats', () => {
    it('colours severities the way the CVSS calculator does', () => {
        expect(severityKey('CRITICAL')).toBe('critical')
        expect(severityKey(null, 9.8)).toBe('critical')
        expect(severityKey(null, 7.5)).toBe('high')
        expect(severityKey(null, 5)).toBe('medium')
        expect(severityKey(null, 2)).toBe('low')
        expect(severityKey(null, 0)).toBe('none')
        expect(severityKey(null, null)).toBe('na')
        expect(severityColor('HIGH')).toBe(SEVERITY_COLORS.high)
    })

    it('keeps light severity chips readable', () => {
        expect(severityTextColor('LOW')).toBe('#1f1f1f')
        expect(severityTextColor('CRITICAL')).toBe('#ffffff')
    })

    it('maps vendor VEX ratings onto CVSS colours', () => {
        expect(vexSeverityColor('Important')).toBe(SEVERITY_COLORS.high)
        expect(vexSeverityColor('Moderate')).toBe(SEVERITY_COLORS.medium)
        expect(vexSeverityColor('whatever')).toBe(SEVERITY_COLORS.na)
    })

    it('shows small EPSS probabilities with more digits', () => {
        expect(epssDigits(0.00121)).toBe(2)
        expect(epssDigits(0.82)).toBe(1)
    })

    it('links CWEs to MITRE', () => {
        expect(cweUrl('CWE-787')).toBe('https://cwe.mitre.org/data/definitions/787.html')
        expect(cweUrl('nonsense')).toBeNull()
    })
})
