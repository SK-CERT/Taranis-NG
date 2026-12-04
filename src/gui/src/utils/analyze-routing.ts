import type { RouteLocationNormalized, RouteLocationNormalizedLoaded, RouteLocationRaw } from 'vue-router'

const LOCAL_SCOPE = 'local'
const REMOTE_SCOPE_PREFIX = 'group-'

type AnalyzeRoute = Pick<RouteLocationNormalizedLoaded, 'params'>

const routeScope = (route: AnalyzeRoute): string => {
    const scope = route.params['scope']
    if (typeof scope === 'string') return scope
    if (Array.isArray(scope)) return scope[0] || LOCAL_SCOPE
    return LOCAL_SCOPE
}

export const LOCAL_ANALYZE_SCOPE = LOCAL_SCOPE

export const createRemoteAnalyzeScope = (groupName: string): string => `${REMOTE_SCOPE_PREFIX}${groupName}`

/** The Analyze list of a scope (local, or a remote group's), narrowed to one report type when given. */
export const createAnalyzePath = (scope: string, reportTypeId?: number | string | null): string => {
    const path = `/analyze/${encodeURIComponent(scope)}`
    return reportTypeId ? `${path}/${encodeURIComponent(String(reportTypeId))}` : path
}

export const createRemoteAnalyzePath = (groupName: string, reportTypeId?: number | string | null): string =>
    createAnalyzePath(createRemoteAnalyzeScope(groupName), reportTypeId)

/** The scope of an Analyze route: `local`, or `group-<name>` for a remote group. */
export const analyzeScope = (route: AnalyzeRoute): string => routeScope(route)

/** The report type an Analyze route narrows the list to (/analyze/:scope/:reportTypeId, picked in the sidebar); null for all. */
export const routeReportTypeId = (route: AnalyzeRoute): number | null => {
    const value = route.params['reportTypeId']
    return Number(Array.isArray(value) ? value[0] : value) || null
}

export const isRemoteAnalyzeRoute = (route: AnalyzeRoute): boolean => routeScope(route) !== LOCAL_SCOPE

export const getAnalyzeGroupName = (route: AnalyzeRoute): string => {
    const scope = routeScope(route)
    if (scope === LOCAL_SCOPE) return ''
    return scope.startsWith(REMOTE_SCOPE_PREFIX) ? scope.slice(REMOTE_SCOPE_PREFIX.length) : scope
}

// Older bookmarks replaced spaces with dashes in the group name. Preserve
// that historical interpretation while new links retain the exact group name.
export const getLegacyAnalyzeGroupName = (groupName: string): string => groupName.replaceAll('-', ' ')

export const createLegacyAnalyzeRedirect = (route: Pick<RouteLocationNormalized, 'params' | 'query' | 'hash'>): RouteLocationRaw => ({
    name: 'analyze',
    params: {
        scope: createRemoteAnalyzeScope(getLegacyAnalyzeGroupName(String(route.params['groupName'])))
    },
    query: route.query,
    hash: route.hash
})
