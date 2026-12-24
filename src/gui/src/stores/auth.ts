import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import ApiService from '@/services/api_service'
import { announceSession } from '@/services/session_channel'
import { getLoginMethods, getSession, login as loginApi, logout as logoutApi, refresh } from '@/api/auth'
import { useUserStore } from './user'
import type { LoginMethod, LoginMethodsResponse, LoginPayload, SessionResponse } from '@/types/auth'

type ApiResponse<T> = {
    data: T
}

/**
 * The signed-in session as far as a page may know it: until when it holds, and (in the user store)
 * whose it is. The access token is in an HttpOnly cookie, which the browser adds to every request.
 */
export const useAuthStore = defineStore('auth', () => {
    // Versions before the session cookie kept the token here.
    localStorage.removeItem('ACCESS_TOKEN')

    // When the session runs out unless it is renewed, in milliseconds since the epoch; 0 without one.
    const expiresAt = ref(0)

    // Enabled login methods (providers) fetched from the backend for the login page
    const loginMethods = ref<LoginMethod[]>([])
    const loginMethodsLoaded = ref(false)
    const loginMethodsError = ref(false)
    // Passkeys are a site-wide capability (a security setting), not a provider.
    // Whether one may *start* a login is a switch of its own: an installation can
    // offer passkeys purely as a second factor.
    const passkeyEnabled = ref(false)
    const passkeyLoginEnabled = ref(false)

    // Getters
    const hasSession = computed(() => expiresAt.value > 0)
    const isAuthenticated = computed(() => Date.now() < expiresAt.value)

    // Actions
    function setSession(session: SessionResponse): void {
        expiresAt.value = Date.now() + session.expires_in * 1000
        useUserStore().setUser(session.user)
    }

    function clearSession(): void {
        expiresAt.value = 0
        useUserStore().clearUser()
        window.dispatchEvent(new Event('logged-out'))
    }

    /** Take over the session a completed sign-in (password, second factor, passkey, redirect) opened. */
    function finishLogin(session: SessionResponse): void {
        setSession(session)
        announceSession({ type: 'signed-in', userId: session.user.id })

        // Dispatch event to trigger settings initialization in App.vue
        window.dispatchEvent(new Event('logged-in'))
    }

    async function login(userData: LoginPayload): Promise<ApiResponse<SessionResponse>> {
        const response = (await loginApi(userData)) as ApiResponse<SessionResponse>
        finishLogin(response.data)
        return response
    }

    /**
     * Ask core for the session this browser holds. A page that was just loaded does not know, and in
     * one that slept for hours another tab may have renewed it.
     */
    async function restoreSession(): Promise<boolean> {
        try {
            const response = (await getSession()) as ApiResponse<SessionResponse | ''>
            if (!response.data) return false
            setSession(response.data)
            return true
        } catch (error) {
            console.error('[Auth] Failed to restore the session:', error)
            return false
        }
    }

    async function logout(): Promise<void> {
        // Start the request while it can still be authenticated, but end the session in this browser
        // immediately. A slow or failed server logout must never leave protected UI mounted, or a
        // session that a reload would bring back.
        const logoutRequest = logoutApi()
        ApiService.dropSession()
        clearSession()
        announceSession({ type: 'signed-out' })
        await logoutRequest
    }

    async function refreshToken(): Promise<ApiResponse<SessionResponse>> {
        try {
            const response = (await refresh()) as ApiResponse<SessionResponse>
            setSession(response.data)
            return response
        } catch (error) {
            clearSession()
            throw error
        }
    }

    async function loadLoginMethods(): Promise<LoginMethod[]> {
        loginMethodsError.value = false
        try {
            const response = (await getLoginMethods()) as ApiResponse<LoginMethodsResponse>
            loginMethods.value = response.data?.items || []
            passkeyEnabled.value = !!response.data?.passkey_enabled
            passkeyLoginEnabled.value = !!response.data?.passkey_login_enabled
        } catch (error) {
            console.error('[Auth] Failed to load login methods:', error)
            loginMethods.value = []
            passkeyEnabled.value = false
            passkeyLoginEnabled.value = false
            loginMethodsError.value = true
        } finally {
            loginMethodsLoaded.value = true
        }
        return loginMethods.value
    }

    return {
        // State
        expiresAt,
        loginMethods,
        loginMethodsLoaded,
        loginMethodsError,
        passkeyEnabled,
        passkeyLoginEnabled,

        // Getters
        hasSession,
        isAuthenticated,

        // Actions
        login,
        finishLogin,
        restoreSession,
        refreshToken,
        setSession,
        clearSession,
        logout,
        loadLoginMethods
    }
})
