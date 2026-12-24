import { beforeEach, describe, expect, it, vi } from 'vitest'
import ApiService from '@/services/api_service'
import {
    cancelPendingLogout,
    getLoginMethods,
    getSession,
    login,
    logout,
    mfaTotp,
    mfaTotpEnroll,
    mfaWebauthnBegin,
    mfaWebauthnEnroll,
    mfaWebauthnFinish,
    passkeyLoginBegin,
    passkeyLoginFinish,
    redeemRedirectLogin
} from '@/api/auth'

vi.mock('@/services/api_service', () => ({ default: { get: vi.fn(), post: vi.fn(), csrfHeader: vi.fn() } }))

/**
 * Core's answer to a sign-out deletes the session cookies. When it came late, after somebody had
 * signed in again, it deleted theirs, and they were back on the login page.
 */
describe('a sign-out that core has not answered yet', () => {
    let answer: { resolve: () => void; reject: (error: Error) => void }
    let cancelledWhenSent: boolean | undefined
    const signal = (): AbortSignal => {
        const call = vi.mocked(ApiService.post).mock.calls.find(([resource]) => resource === '/auth/logout')
        return (call?.[2] as { signal: AbortSignal }).signal
    }

    beforeEach(() => {
        cancelPendingLogout()
        cancelledWhenSent = undefined
        vi.clearAllMocks()
        vi.mocked(ApiService.get).mockResolvedValue({ data: {} } as never)
        // As axios does it: the request fails as soon as it is cancelled.
        vi.mocked(ApiService.post).mockImplementation(((resource: string, _data: unknown, config?: { signal: AbortSignal }) => {
            if (resource !== '/auth/logout') {
                cancelledWhenSent = signal().aborted
                return Promise.resolve({ data: {} })
            }
            return new Promise<void>((resolve, reject) => {
                answer = { resolve, reject }
                config?.signal.addEventListener('abort', () => reject(new Error('canceled')))
            })
        }) as never)
    })

    it.each([
        ['a password', () => login({ username: 'alice', password: 'x' })],
        ['a TOTP code', () => mfaTotp('mfa', '123456')],
        ['a confirmed TOTP enrollment', () => mfaTotpEnroll('enroll', '123456')],
        ['an enrolled passkey', () => mfaWebauthnEnroll('enroll', 'challenge', {}, 'key')],
        ['a passkey as the second factor', () => mfaWebauthnFinish('mfa', 'challenge', {})],
        ['a passkey', () => passkeyLoginFinish('challenge', {})]
    ])('is no longer waited for once somebody signs in with %s', async (_name, signIn) => {
        const signedOut = logout()
        expect(signal().aborted).toBe(false)

        await signIn()

        // Before the sign-in is sent, so that its cookies cannot be there first.
        expect(cancelledWhenSent).toBe(true)
        await expect(signedOut).resolves.toBeUndefined() // no error to report: the sign-out was not refused
    })

    it('is left alone by what the login page asks when it opens, and by the first half of a sign-in', async () => {
        const signedOut = logout()

        await Promise.all([
            getLoginMethods(),
            getSession(),
            redeemRedirectLogin(),
            mfaTotpEnroll('enroll'),
            mfaWebauthnEnroll('enroll'),
            mfaWebauthnBegin('mfa'),
            passkeyLoginBegin()
        ])

        expect(signal().aborted).toBe(false)
        answer.resolve()
        await signedOut
    })

    it('still reports that core refused it', async () => {
        const signedOut = logout()
        answer.reject(new Error('Server unavailable'))

        await expect(signedOut).rejects.toThrow('Server unavailable')
    })

    it('is over once core has answered', async () => {
        const signedOut = logout()
        answer.resolve()
        await signedOut

        await login()

        expect(signal().aborted).toBe(false)
    })
})
