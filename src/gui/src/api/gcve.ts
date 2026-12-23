import ApiService from '@/services/api_service'

/** The filters of the GCVE vulnerability list, as the toolbar and the quick views set them. */
export type GcveFilter = {
    search?: string
    range?: string
    sort?: string
    read?: boolean | 'ALL'
    important?: boolean | 'ALL'
    relevant?: boolean | 'ALL'
    kev?: boolean | 'ALL'
    commented?: boolean | 'ALL'
    rejected?: boolean | 'ALL'
    kind?: string[]
    severity?: string[]
    cvss_min?: number | null
    cvss_max?: number | null
    epss_min?: number | null
    epss_max?: number | null
    vex_vendor?: string[]
    vex_severity?: string[]
    vex_known_affected?: boolean | 'ALL'
    ssvc_exploitation?: string[]
    ssvc_automatable?: string[]
    ssvc_technical_impact?: string[]
    vendor?: string[]
    product?: string[]
}

/** A GCVE Numbering Authority, as the GCVE directory names it (gna-1 is CIRCL). */
export type GcveGna = { id: number; short_name: string; full_name: string; url: string | null }

export type GcveListItem = {
    id: number
    canonical_id: string
    gcve0_id: string | null
    kind: string
    source: string | null
    state: string | null
    title: string | null
    description: string | null
    published: string | null
    updated: string | null
    assigner: string | null
    cvss_score: number | null
    cvss_severity: string | null
    cvss_version: string | null
    cvss_vector: string | null
    epss: number | null
    epss_percentile: number | null
    ssvc_exploitation: string | null
    ssvc_automatable: string | null
    ssvc_technical_impact: string | null
    kev: boolean
    kev_date: string | null
    vex_vendors: string[]
    vex_severity: string | null
    vex_known_affected: number | null
    cwe_ids: string[]
    read: boolean
    important: boolean
    likes: number
    dislikes: number
    relevance: number
    comments: string
    is_slim: boolean
    web_url: string | null
    link?: string | null
    me_like: boolean
    me_dislike: boolean
    products: Array<{ vendor: string | null; product: string }>
    products_count: number
    other_ids: string[]
    source_gna?: GcveGna | null
    [key: string]: unknown
}

/** Newest first by publication: an old CVE that GCVE touches again does not jump to the top. */
export const DEFAULT_GCVE_SORT = 'PUBLISHED_DESC'

const LIST_KEYS: Array<keyof GcveFilter> = [
    'kind',
    'severity',
    'vex_vendor',
    'vex_severity',
    'ssvc_exploitation',
    'ssvc_automatable',
    'ssvc_technical_impact',
    'vendor',
    'product'
]
const THREE_STATE_KEYS: Array<keyof GcveFilter> = ['read', 'important', 'relevant', 'kev', 'commented', 'rejected', 'vex_known_affected']
const NUMBER_KEYS: Array<keyof GcveFilter> = ['cvss_min', 'cvss_max', 'epss_min', 'epss_max']

/** The query string of a list request: only what narrows the list is sent. */
export function buildGcveQuery(filter: GcveFilter, offset: number, limit: number): URLSearchParams {
    const params = new URLSearchParams()
    params.set('offset', String(offset))
    params.set('limit', String(limit))
    params.set('sort', filter.sort || DEFAULT_GCVE_SORT)
    if (filter.search) params.set('search', filter.search)
    if (filter.range && filter.range !== 'ALL') params.set('range', filter.range)
    for (const key of THREE_STATE_KEYS) {
        const value = filter[key]
        if (value === true || value === false) params.set(key, String(value))
    }
    for (const key of NUMBER_KEYS) {
        const value = filter[key]
        if (typeof value === 'number' && Number.isFinite(value)) params.set(key, String(value))
    }
    for (const key of LIST_KEYS) {
        for (const value of (filter[key] as string[] | undefined) ?? []) params.append(key, value)
    }
    return params
}

export function getGcveVulnerabilities(filter: GcveFilter, offset: number, limit: number) {
    return ApiService.getWithCancel('gcveList', '/gcve/vulnerabilities?' + buildGcveQuery(filter, offset, limit).toString())
}

export function getGcveStatus() {
    return ApiService.get('/gcve/status')
}

export function getGcveVulnerability(id: number | string) {
    return ApiService.get('/gcve/vulnerabilities/' + id)
}

export type GcvePart = 'timeline' | 'vex' | 'vlai' | 'related'

export function getGcvePart(id: number | string, part: GcvePart) {
    return ApiService.get('/gcve/vulnerabilities/' + id + '/' + part)
}

/** Explicit values, not toggles: `{read: true}`, `{important: false}`, `{vote: 1}`, `{comments}`. */
export function updateGcveVulnerability(id: number | string, data: Record<string, unknown>) {
    return ApiService.put('/gcve/vulnerabilities/' + id, data)
}

export function gcveGroupAction(action: string, ids: Array<number | string>) {
    return ApiService.put('/gcve/group-action', { action, ids })
}

export function getGcveFacets(field: 'vendor' | 'product', search: string, vendors: string[] = []) {
    const params = new URLSearchParams({ field, search, limit: '50' })
    for (const vendor of vendors) params.append('vendor', vendor)
    return ApiService.get('/gcve/facets?' + params.toString())
}

export function requestGcveSync() {
    return ApiService.post('/config/data-providers/gcve/sync', {})
}

export function getGcveSources() {
    return ApiService.get('/config/data-providers/gcve/sources')
}
