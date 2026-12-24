import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import ApiService, { CSRF_COOKIE } from '@/services/api_service'
import { logout } from '@/api/auth'

/** What the real axios hands to the browser. */
let sent: { url: string; headers: Record<string, string> }[]

class Request {
    url = ''
    headers: Record<string, string> = {}
    open(_method: string, url: string) {
        this.url = url
    }
    setRequestHeader(name: string, value: string) {
        this.headers[name] = value
    }
    send() {
        sent.push({ url: this.url, headers: this.headers })
    }
    abort() {}
}

const cookieInPage = (name: string) =>
    document.cookie
        .split('; ')
        .map((cookie) => cookie.split('='))
        .find(([key]) => key === name)?.[1]

const cookieStoreReads = (read: (name: string) => string | undefined) =>
    vi.stubGlobal('cookieStore', {
        get: async (name: string) => {
            await Promise.resolve()
            const value = read(name)
            return value === undefined ? null : { name, value }
        }
    })

describe('the CSRF header', () => {
    beforeAll(() => ApiService.init('/api/v1'))

    beforeEach(() => {
        sent = []
        vi.stubGlobal('XMLHttpRequest', Request)
        // As in Firefox: the answer is what the cookie is by then, not what it was at the call.
        cookieStoreReads(cookieInPage)
        document.cookie = 'theme=dark; Path=/'
        document.cookie = `${CSRF_COOKIE}=the-token; Path=/`
    })

    afterEach(() => {
        ApiService.dropSession()
        vi.unstubAllGlobals()
    })

    it('goes with the sign-out, although the cookie is deleted right after the call', async () => {
        void logout()
        ApiService.dropSession()

        await vi.waitFor(() => expect(sent).toHaveLength(1))
        expect(sent[0]).toMatchObject({ url: '/api/v1/auth/logout', headers: { 'X-CSRF-TOKEN': 'the-token' } })
    })

    it('goes with the first request after a sign-in, when document.cookie may still lack it (Safari)', async () => {
        ApiService.dropSession()
        cookieStoreReads(() => 'the-new-token')

        void ApiService.get('/config/settings')

        await vi.waitFor(() => expect(sent).toHaveLength(1))
        expect(sent[0]?.headers).toHaveProperty('X-CSRF-TOKEN', 'the-new-token')
    })

    it('is left out without a session', async () => {
        ApiService.dropSession()
        void ApiService.get('/auth/methods')

        await vi.waitFor(() => expect(sent).toHaveLength(1))
        expect(sent[0]?.headers).not.toHaveProperty('X-CSRF-TOKEN')
    })
})
