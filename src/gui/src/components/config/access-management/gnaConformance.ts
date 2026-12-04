/**
 * The conformance details of a GNA: what its conformance document (GCVE-BCP-06, a draft) says
 * about how it is run. The public web works out allocation quality, interoperability and
 * synchronization from the published records; governance and the disclosure process are for
 * people to declare. The form asks for the fields of those two sections; everything else stored
 * (other keys, overrides of computed ones) is kept as JSON beside them.
 *
 * Fields: https://gcve.eu/bcp/gcve-bcp-06/ (version 1.1).
 */

export type ConformanceSection = 'governance' | 'disclosure_process'

export type ConformanceKind = 'boolean' | 'url' | 'date' | 'days' | 'choice'

export type ConformanceField = {
    section: ConformanceSection
    key: string
    kind: ConformanceKind
    /** The values a choice offers. */
    choices?: readonly string[]
}

/** A field's answer; null while not stated (it is then left out of the document). */
export type ConformanceValue = boolean | string | number | null

/** The answers, keyed by `section.key`. */
export type ConformanceValues = Record<string, ConformanceValue>

export type ConformanceForm = { values: ConformanceValues; extra: string }

export const CONFORMANCE_SECTIONS: readonly ConformanceSection[] = ['governance', 'disclosure_process']

export const CONFORMANCE_FIELDS: readonly ConformanceField[] = [
    { section: 'governance', key: 'has_public_disclosure_policy', kind: 'boolean' },
    { section: 'governance', key: 'disclosure_policy_url', kind: 'url' },
    { section: 'governance', key: 'disclosure_policy_last_updated', kind: 'date' },
    { section: 'governance', key: 'has_security_contact', kind: 'boolean' },
    { section: 'governance', key: 'security_contact_type', kind: 'choice', choices: ['email', 'webform', 'pgp', 'other'] },
    { section: 'governance', key: 'security_contact_pgp_available', kind: 'boolean' },
    { section: 'governance', key: 'operator_publicly_identified', kind: 'boolean' },
    { section: 'governance', key: 'scope_defined', kind: 'boolean' },
    { section: 'governance', key: 'conflict_of_interest_statement', kind: 'boolean' },
    {
        section: 'disclosure_process',
        key: 'disclosure_model',
        kind: 'choice',
        choices: ['cvd', 'partial_cvd', 'immediate_full_disclosure', 'automated_publication', 'private_publication']
    },
    { section: 'disclosure_process', key: 'supports_embargo_process', kind: 'boolean' },
    { section: 'disclosure_process', key: 'embargo_policy_public', kind: 'boolean' },
    { section: 'disclosure_process', key: 'average_embargo_duration_days', kind: 'days' },
    { section: 'disclosure_process', key: 'human_review_required', kind: 'boolean' },
    { section: 'disclosure_process', key: 'review_sla_days', kind: 'days' }
]

export const fieldId = (field: ConformanceField): string => `${field.section}.${field.key}`

const isObject = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === 'object' && !Array.isArray(value)

/** Whether `value` is an answer the field takes as it is (anything else stays in the JSON). */
const fits = (field: ConformanceField, value: unknown): value is ConformanceValue => {
    switch (field.kind) {
        case 'boolean':
            return typeof value === 'boolean'
        case 'days':
            return typeof value === 'number' && Number.isInteger(value) && value >= 0
        case 'choice':
            return typeof value === 'string' && (field.choices ?? []).includes(value)
        default:
            return typeof value === 'string'
    }
}

/** No field answered. */
export const emptyValues = (): ConformanceValues => Object.fromEntries(CONFORMANCE_FIELDS.map((field) => [fieldId(field), null]))

/**
 * Split stored conformance details into the form's answers and the JSON of everything else: other
 * keys, unknown keys of the two sections, and values the fields cannot show (kept as they are).
 */
export function splitConformance(stored: unknown): ConformanceForm {
    const values = emptyValues()
    if (!isObject(stored)) {
        return { values, extra: '' }
    }
    // A copy (JSON, so that a reactive proxy is copied as well): the stored details stay as they are.
    const rest = JSON.parse(JSON.stringify(stored)) as Record<string, unknown>
    for (const field of CONFORMANCE_FIELDS) {
        const section = rest[field.section]
        if (!isObject(section) || !(field.key in section) || !fits(field, section[field.key])) {
            continue
        }
        values[fieldId(field)] = section[field.key] as ConformanceValue
        delete section[field.key]
    }
    for (const section of CONFORMANCE_SECTIONS) {
        const left = rest[section]
        if (isObject(left) && Object.keys(left).length === 0) {
            delete rest[section]
        }
    }
    return { values, extra: Object.keys(rest).length ? JSON.stringify(rest, null, 2) : '' }
}

/** Whether `text` is empty or a JSON object, as the extra details must be. */
export function isConformanceJson(text: string): boolean {
    const trimmed = (text ?? '').trim()
    if (!trimmed) return true
    try {
        return isObject(JSON.parse(trimmed))
    } catch {
        return false
    }
}

/**
 * The conformance details to store: the extra JSON with the answered fields laid over it. A field
 * not stated is left out; nothing at all gives null. Throws a SyntaxError on JSON that is no object.
 */
export function joinConformance(values: ConformanceValues, extra: string): Record<string, unknown> | null {
    const trimmed = (extra ?? '').trim()
    const result: unknown = trimmed ? JSON.parse(trimmed) : {}
    if (!isObject(result)) {
        throw new SyntaxError('The conformance details are a JSON object')
    }
    for (const field of CONFORMANCE_FIELDS) {
        const value = values[fieldId(field)]
        if (value === null || value === undefined || value === '') {
            continue
        }
        const section = isObject(result[field.section]) ? (result[field.section] as Record<string, unknown>) : {}
        section[field.key] = value
        result[field.section] = section
    }
    return Object.keys(result).length ? result : null
}
