import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { useUserStore } from '@/stores/user'
import AuthService from '@/services/auth_service'
import ApiService from '@/services/api_service'
import { announceSession } from '@/services/session_channel'
import * as authApi from '@/api/auth'

vi.mock('@/api/auth', () => ({
    getSession: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    refresh: vi.fn()
}))

vi.mock('@/services/api_service', () => ({
    default: { dropSession: vi.fn() }
}))

vi.mock('@/services/session_channel', () => ({ announceSession: vi.fn() }))

const NOW = new Date('2026-12-24T10:00:00Z')

const session = (user = {}, expires_in = 3600) => ({
    expires_in,
    user: { id: 1, name: 'Admin User', organization_name: 'Test Org', permissions: ['ASSESS_ACCESS'], ...user }
})

const listenTo = (event) => {
    const listener = vi.fn()
    window.addEventListener(event, listener)
    cleanups.push(() => window.removeEventListener(event, listener))
    return listener
}
let cleanups = []

describe('Auth Store', () => {
    beforeEach(() => {
        vi.useFakeTimers()
        vi.setSystemTime(NOW)
        vi.resetAllMocks()
        localStorage.clear()
        setActivePinia(createPinia())
    })

    afterEach(() => {
        cleanups.forEach((cleanup) => cleanup())
        cleanups = []
        vi.useRealTimers()
    })

    it('starts without a session, and forgets the token an earlier version stored', () => {
        localStorage.setItem('ACCESS_TOKEN', 'a.stored.token')

        const store = useAuthStore()

        expect(store.hasSession).toBe(false)
        expect(store.isAuthenticated).toBe(false)
        expect(localStorage.getItem('ACCESS_TOKEN')).toBe(null)
    })

    describe('how long a session holds', () => {
        it('counts from the seconds core gave, not from its clock', () => {
            useAuthStore().setSession(session({}, 3600))

            expect(AuthService.isAuthenticated()).toBe(true)
            expect(AuthService.needTokenRefresh()).toBe(false)

            vi.setSystemTime(NOW.getTime() + 3301_000)
            expect(AuthService.isAuthenticated()).toBe(true)
            expect(AuthService.needTokenRefresh()).toBe(true)

            vi.setSystemTime(NOW.getTime() + 3600_000)
            expect(AuthService.isAuthenticated()).toBe(false)
        })

        it('needs no renewal without a session', () => {
            expect(AuthService.isAuthenticated()).toBe(false)
            expect(AuthService.needTokenRefresh()).toBe(false)
        })
    })

    describe('login', () => {
        it('takes the user and the lifetime from the answer, and tells the app and the other tabs', async () => {
            const loggedIn = listenTo('logged-in')
            authApi.login.mockResolvedValue({ data: session({ id: 42, name: 'Alice' }) })
            const store = useAuthStore()

            await store.login({ username: 'alice', password: 'pass' })

            expect(store.isAuthenticated).toBe(true)
            expect(useUserStore().user).toMatchObject({ id: 42, name: 'Alice', permissions: ['ASSESS_ACCESS'] })
            expect(loggedIn).toHaveBeenCalledTimes(1)
            expect(announceSession).toHaveBeenCalledExactlyOnceWith({ type: 'signed-in', userId: 42 })
        })

        it('leaves nobody signed in when it is refused', async () => {
            const loggedIn = listenTo('logged-in')
            authApi.login.mockRejectedValue(new Error('401'))
            const store = useAuthStore()

            await expect(store.login({ username: 'bad', password: 'bad' })).rejects.toThrow('401')

            expect(store.hasSession).toBe(false)
            expect(loggedIn).not.toHaveBeenCalled()
        })
    })

    describe('restoreSession', () => {
        it('takes over the session the browser holds, without announcing a sign-in', async () => {
            const loggedIn = listenTo('logged-in')
            authApi.getSession.mockResolvedValue({ status: 200, data: session({ id: 7 }, 600) })
            const store = useAuthStore()

            expect(await store.restoreSession()).toBe(true)

            expect(store.isAuthenticated).toBe(true)
            expect(useUserStore().userId).toBe(7)
            expect(loggedIn).not.toHaveBeenCalled()
            expect(announceSession).not.toHaveBeenCalled()
        })

        it('finds none when core answers with an empty 204', async () => {
            authApi.getSession.mockResolvedValue({ status: 204, data: '' })
            const store = useAuthStore()

            expect(await store.restoreSession()).toBe(false)
            expect(store.hasSession).toBe(false)
        })

        it('does not keep the app from starting while core does not answer', async () => {
            vi.spyOn(console, 'error').mockImplementation(() => {})
            authApi.getSession.mockRejectedValue(new Error('Network Error'))

            expect(await useAuthStore().restoreSession()).toBe(false)
        })
    })

    describe('logout', () => {
        it('ends the session here and in the other tabs before core has answered', async () => {
            const order = []
            authApi.logout.mockImplementation(() => {
                order.push('request')
                return Promise.reject(new Error('Server unavailable'))
            })
            ApiService.dropSession.mockImplementation(() => order.push('drop'))
            const loggedOut = listenTo('logged-out')
            const store = useAuthStore()
            store.setSession(session())

            const request = store.logout()

            // The request needs the cookie that is then dropped, so that a reload does not bring back
            // a session core could not be told to end.
            expect(order).toEqual(['request', 'drop'])
            expect(store.hasSession).toBe(false)
            expect(useUserStore().userId).toBe('')
            expect(loggedOut).toHaveBeenCalledTimes(1)
            expect(announceSession).toHaveBeenCalledExactlyOnceWith({ type: 'signed-out' })
            await expect(request).rejects.toThrow('Server unavailable')
        })
    })

    describe('refreshToken', () => {
        it('goes on with the renewed lifetime and the current permissions', async () => {
            authApi.refresh.mockResolvedValue({ data: session({ permissions: ['PUBLISH_ACCESS'] }, 7200) })
            const store = useAuthStore()
            store.setSession(session({}, 60))

            await store.refreshToken()

            expect(store.expiresAt).toBe(NOW.getTime() + 7200_000)
            expect(useUserStore().permissions).toEqual(['PUBLISH_ACCESS'])
        })

        it('ends the session of this page when it fails, but not that of the other tabs', async () => {
            const loggedOut = listenTo('logged-out')
            authApi.refresh.mockRejectedValue(new Error('Network Error'))
            const store = useAuthStore()
            store.setSession(session())

            await expect(store.refreshToken()).rejects.toThrow('Network Error')

            expect(store.hasSession).toBe(false)
            expect(useUserStore().userId).toBe('')
            expect(loggedOut).toHaveBeenCalledTimes(1)
            expect(announceSession).not.toHaveBeenCalled()
            expect(ApiService.dropSession).not.toHaveBeenCalled()
        })
    })
})
