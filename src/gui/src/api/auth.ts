import ApiService from '@/services/api_service'

/** The sign-out that core has not answered yet. */
let pendingLogout: AbortController | null = null

/**
 * Stops waiting for the answer to a sign-out. That answer deletes the session cookies, and one that
 * comes late would delete those of a sign-in made in the meantime. Core has the request by then and
 * ends the earlier session all the same.
 */
export function cancelPendingLogout(): void {
    pendingLogout?.abort()
    pendingLogout = null
}

/**
 * Sends the step that completes a sign-in. It asks core to put the token into the session cookie;
 * without that, the answer carries the token itself.
 */
const completeSignIn = (resource: string, data: Record<string, unknown>) => {
    cancelPendingLogout()
    return ApiService.post(resource, { ...data, session: 'cookie' })
}

export function login(userData: Record<string, unknown> = {}) {
    return completeSignIn('/auth/login', userData)
}

/** The session this browser holds, if any: 204 with an empty body without one. */
export function getSession() {
    return ApiService.get('/auth/session', { timeout: 10000 })
}

export function getLoginMethods() {
    return ApiService.get('/auth/methods')
}

/**
 * Redeem the HttpOnly, one-time handle left by a redirect-based login. The login page asks on every
 * visit, also right after a sign-out, so this must not cancel that one.
 */
export function redeemRedirectLogin() {
    return ApiService.post('/auth/redeem', null)
}

export function mfaTotp(mfa_token: string, code: string) {
    return completeSignIn('/auth/mfa/totp', { mfa_token, code })
}

export function mfaTotpEnroll(enroll_token: string, code?: string) {
    const resource = '/auth/mfa/totp/enroll'
    return code ? completeSignIn(resource, { enroll_token, code }) : ApiService.post(resource, { enroll_token })
}

/** Register a passkey as the second factor during a forced enrollment (mid-login, no session yet). */
export function mfaWebauthnEnroll(enroll_token: string, challenge_id?: string, credential?: unknown, name?: string) {
    const resource = '/auth/mfa/webauthn/enroll'
    return credential
        ? completeSignIn(resource, { enroll_token, challenge_id, credential, name })
        : ApiService.post(resource, { enroll_token })
}

export function mfaWebauthnBegin(mfa_token: string) {
    return ApiService.post('/auth/mfa/webauthn/begin', { mfa_token })
}

export function mfaWebauthnFinish(mfa_token: string, challenge_id: string, credential: unknown) {
    return completeSignIn('/auth/mfa/webauthn/finish', { mfa_token, challenge_id, credential })
}

export function passkeyLoginBegin() {
    return ApiService.post('/auth/webauthn/login/begin', {})
}

export function passkeyLoginFinish(challenge_id: string, credential: unknown) {
    return completeSignIn('/auth/webauthn/login/finish', { challenge_id, credential })
}

/** Settles when core has answered, or quietly when a new sign-in no longer waits for that. */
export async function logout(): Promise<void> {
    const request = new AbortController()
    pendingLogout = request
    try {
        await ApiService.post('/auth/logout', null, { signal: request.signal, headers: ApiService.csrfHeader() })
    } catch (error) {
        if (!request.signal.aborted) throw error
    } finally {
        if (pendingLogout === request) pendingLogout = null
    }
}

export function refresh() {
    return ApiService.get('/auth/refresh')
}

export function initSSE() {
    return ApiService.post('/sse-init', null)
}
