import { test, expect } from '@playwright/test'
import { login } from '../helpers/test-helpers'

/**
 * Assess E2E Tests
 *
 * Exercises the Today filter and multi-select mode.
 * These assertions target the toolbar (always rendered) so they don't depend on
 * news-item data being present in the environment.
 */

test.describe('Assess', () => {
    test.beforeEach(async ({ page }) => {
        await login(page)
        await page.goto('/assess')
        await expect(page).toHaveURL(/\/assess/)
    })

    test('should request today’s news items when the Today filter is clicked', async ({ page }) => {
        const filtered = page.waitForResponse((response) => {
            const url = new URL(response.url())
            return url.pathname.includes('/assess/news-item-aggregates-by-group/') && url.searchParams.get('range') === 'TODAY'
        })

        await page.locator('.toolbar-filter__ranges').getByText('Today', { exact: true }).click()
        expect((await filtered).ok()).toBe(true)
    })

    test('should reveal selection actions after entering multi-select mode', async ({ page }) => {
        const selectAll = page.getByRole('button', { name: 'Select All', exact: true })
        const markAsRead = page.getByRole('button', { name: 'Mark news items as read', exact: true })
        // Select All keeps its place in the toolbar at all times so the row does not change
        // shape, but stays inactive until selection mode is on. The actions that need an actual
        // selection are the ones that appear.
        await expect(selectAll).toBeDisabled()
        await expect(markAsRead).toHaveCount(0)

        await page.getByRole('button', { name: 'Toggle news items selection mode', exact: true }).click()

        await expect(selectAll).toBeEnabled()
        await expect(markAsRead).toBeVisible()
    })
})
