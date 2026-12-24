import { test, expect } from '@playwright/test'
import { login, logout, sessionHeaders } from '../helpers/test-helpers'

/**
 * The session as the browser keeps it. Only a real browser decides what a script may read and which
 * cookies go along with a request, so neither half's unit tests can show that this works.
 */

const ME = '/api/v1/auth/session'
const SETTINGS = '/api/v1/config/settings'

const sessionCookie = async (page) => (await page.context().cookies()).find((cookie) => cookie.name === 'taranis_session')

test.describe('Session cookie', () => {
    test('keeps the token out of reach of the scripts on the page', async ({ page }) => {
        await login(page)

        const cookie = await sessionCookie(page)
        expect(cookie).toMatchObject({ httpOnly: true, sameSite: 'Strict', path: '/api/' })

        const readable = await page.evaluate(() =>
            [document.cookie, ...Object.entries(localStorage).flat(), ...Object.entries(sessionStorage).flat()].join('\n')
        )
        expect(readable).not.toContain(cookie.value)
        expect(readable).not.toContain('taranis_session')
    })

    test('is refused without the header that only this origin can send', async ({ page }) => {
        await login(page)

        expect((await page.request.get(SETTINGS)).status()).toBe(401)
        expect((await page.request.get(SETTINGS, { headers: await sessionHeaders(page) })).status()).toBe(200)
    })

    test('ends in every tab when one signs out', async ({ page, context }) => {
        await login(page)
        const other = await context.newPage()
        await other.goto('/dashboard')
        await expect(other.getByRole('heading', { name: 'Dashboard' })).toBeVisible()

        const cookie = await sessionCookie(page)
        const headers = await sessionHeaders(page)
        const answered = page.waitForResponse('**/api/v1/auth/logout')
        await logout(page)
        expect((await answered).ok()).toBe(true)

        await expect(other).toHaveURL(/\/login/)
        expect(await sessionCookie(page)).toBeUndefined()

        // Nor does a copy of the cookies made earlier work any more.
        const replayed = await page.request.get(SETTINGS, {
            headers: { ...headers, Cookie: `taranis_session=${cookie.value}; taranis_csrf=${headers['X-CSRF-TOKEN']}` }
        })
        expect(replayed.status()).toBe(401)
        expect((await page.request.get(ME)).status()).toBe(204)
    })
})
