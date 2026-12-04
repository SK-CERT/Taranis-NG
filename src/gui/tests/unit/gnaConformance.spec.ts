import { describe, expect, it } from 'vitest'
import { emptyValues, isConformanceJson, joinConformance, splitConformance } from '@/components/config/access-management/gnaConformance'

// The GNA conformance details: the form's answers (governance, disclosure process) and the JSON
// of everything else, split for editing and joined again for storing.

describe('GNA conformance details', () => {
    it('splits the fields the form asks for from everything else', () => {
        const { values, extra } = splitConformance({
            governance: { has_security_contact: false, security_contact_type: 'pgp', note: 'kept' },
            disclosure_process: { disclosure_model: 'cvd', average_embargo_duration_days: 90 },
            allocation_quality: { uses_permalinks: false }
        })

        expect(values['governance.has_security_contact']).toBe(false)
        expect(values['governance.security_contact_type']).toBe('pgp')
        expect(values['disclosure_process.disclosure_model']).toBe('cvd')
        expect(values['disclosure_process.average_embargo_duration_days']).toBe(90)
        expect(values['governance.has_public_disclosure_policy']).toBeNull()
        expect(JSON.parse(extra)).toEqual({ governance: { note: 'kept' }, allocation_quality: { uses_permalinks: false } })
    })

    it('keeps a value the form cannot show in the JSON, as it is', () => {
        const stored = {
            governance: { has_security_contact: 'yes', security_contact_type: 'fax' },
            disclosure_process: { review_sla_days: -1 }
        }
        const { values, extra } = splitConformance(stored)

        expect(values['governance.has_security_contact']).toBeNull()
        expect(JSON.parse(extra)).toEqual(stored)
        expect(joinConformance(values, extra)).toEqual(stored)
    })

    it('starts empty without details', () => {
        expect(splitConformance(null)).toEqual({ values: emptyValues(), extra: '' })
        expect(joinConformance(emptyValues(), '')).toBeNull()
    })

    it('lays the answers over the JSON and leaves the unanswered out', () => {
        const values = { ...emptyValues(), 'governance.scope_defined': true, 'disclosure_process.review_sla_days': 0 }

        expect(joinConformance(values, '{"governance": {"scope_defined": false, "note": "kept"}, "extra": 1}')).toEqual({
            governance: { scope_defined: true, note: 'kept' },
            disclosure_process: { review_sla_days: 0 },
            extra: 1
        })
    })

    it('round-trips what it split', () => {
        const stored = {
            governance: { has_public_disclosure_policy: true, disclosure_policy_last_updated: '2026-11-01' },
            disclosure_process: { supports_embargo_process: false },
            evaluation_metadata: { overall_score: 82 }
        }
        const { values, extra } = splitConformance(stored)

        expect(joinConformance(values, extra)).toEqual(stored)
    })

    it('takes only a JSON object as the rest', () => {
        expect(isConformanceJson('')).toBe(true)
        expect(isConformanceJson('{"a": 1}')).toBe(true)
        expect(isConformanceJson('[1]')).toBe(false)
        expect(isConformanceJson('{')).toBe(false)
        expect(() => joinConformance(emptyValues(), '[1]')).toThrow(SyntaxError)
    })
})
