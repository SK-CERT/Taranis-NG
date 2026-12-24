<template>
    <v-app
        class="taranis"
        :data-theme="isDarkTheme ? 'dark' : 'light'"
        :data-theme-family="themeFamily"
    >
        <!-- Main Menu (top bar) - only shown when authenticated -->
        <MainMenu
            v-if="isAuth"
            :show-nav-toggle="showNavigation"
        />

        <!-- Side navigation drawer - only shown when authenticated -->
        <AppNavigation
            v-if="showNavigation"
            v-model="navVisible"
            :resizable="!isConfigurationRoute"
        >
            <router-view name="nav" />
        </AppNavigation>

        <v-main :class="{ 'configuration-view': isConfigurationRoute }">
            <!-- Never retain a protected view after local credentials disappear. -->
            <ViewLayout
                v-if="isAuth && isConfigurationRoute"
                document-scroll
            >
                <template #content>
                    <v-defaults-provider :defaults="configurationDefaults">
                        <router-view />
                    </v-defaults-provider>
                </template>
            </ViewLayout>
            <router-view v-else-if="isAuth || route.path === '/login'" />
        </v-main>

        <!-- Notification component -->
        <NotificationSnackbar />

        <!-- The creature that crosses the screen when a product is published (opt-in) -->
        <CelebrationOverlay v-if="isAuth" />
    </v-app>
</template>

<script setup lang="ts">
    import { ref, computed, onMounted, onUnmounted, nextTick, watch } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useLocale, useTheme } from 'vuetify'
    import { useRouter } from 'vue-router'
    import { cancelPendingLogout } from '@/api/auth'
    import { SESSION_INVALID_EVENT } from '@/services/api_service'
    import { onSessionMessage, type SessionMessage } from '@/services/session_channel'
    import { useAuthStore } from '@/stores/auth'
    import { useUserStore } from '@/stores/user'
    import { useSettingsStore } from '@/stores/settings'
    import { Settings } from '@/types/settings'
    import { useAppTheme } from '@/composables/useAppTheme'
    import { useAuth } from '@/composables/useAuth'
    import { useSSE } from '@/composables/useSSE'
    import AppNavigation from '@/components/AppNavigation.vue'
    import MainMenu from '@/components/MainMenu.vue'
    import NotificationSnackbar from '@/components/common/NotificationSnackbar.vue'
    import CelebrationOverlay from '@/components/celebration/CelebrationOverlay.vue'
    import ViewLayout from '@/components/layouts/ViewLayout.vue'
    import { resolveLocale, synchronizeLocalePresentation } from '@/i18n'

    const { locale } = useI18n()
    const vuetifyLocale = useLocale()
    const theme = useTheme()
    const router = useRouter()
    const route = computed(() => router.currentRoute?.value ?? { name: undefined, path: '' })
    const authStore = useAuthStore()
    const userStore = useUserStore()
    const settingsStore = useSettingsStore()
    const { isAuthenticated, needTokenRefresh } = useAuth()
    const { family: themeFamily, applyFromSettings, applyBrowserVariant } = useAppTheme()

    // Vuetify resolves this per theme definition, so it stays correct for every
    // family. Comparing the theme *name* against 'dark' would not.
    const isDarkTheme = computed(() => theme.current.value.dark)

    const navVisible = ref(true)
    const isAuth = computed(() => authStore.isAuthenticated)
    const showNavigation = computed(() => isAuth.value && route.value.name !== 'dashboard')
    const isConfigurationRoute = computed(() => route.value.path === '/config' || route.value.path.startsWith('/config/'))
    const configurationDefaults = { VDialog: { transition: 'dialog-transition' } }

    // vue-i18n and Vuetify keep separate locale state. Keep both, as well as the
    // browser's language metadata and writing direction, aligned at runtime.
    watch(
        locale,
        (candidate) => {
            const activeLocale = resolveLocale(candidate)
            synchronizeLocalePresentation(activeLocale, vuetifyLocale)
            if (candidate !== activeLocale) locale.value = activeLocale
        },
        { immediate: true }
    )

    // Watch theme changes and apply dark-mode/light-mode classes to HTML element.
    // These override the prefers-color-scheme CSS fallback once the user's preference is known.
    watch(
        isDarkTheme,
        (dark) => {
            document.documentElement.classList.toggle('dark-mode', dark)
            document.documentElement.classList.toggle('light-mode', !dark)
        },
        { immediate: true }
    )

    // SSE connection
    const { connect, disconnect, reconnect, subscribe, onResync } = useSSE()

    // Events published while this tab had no stream are not replayed, so anything showing
    // live data has to re-read it once the stream is back. Registered once for the app.
    onResync(() => {
        console.log('[SSE] Stream restored - requesting resync')
        window.dispatchEvent(new CustomEvent('sse-resync'))
    })

    // On startup, before the user's saved theme preference is loaded (which
    // happens in initUserSettings after login), follow the browser's
    // prefers-color-scheme so the pre-login Login page renders in the OS theme.
    // The family stays whatever this device last used. Once initUserSettings
    // runs, the saved preference overrides this. The listener keeps the Login
    // page in sync if the user changes the OS theme while sitting on it.
    const browserDarkMedia = window.matchMedia('(prefers-color-scheme: dark)')
    const applyBrowserTheme = (): void => {
        // Only follow the browser if the user hasn't already pinned a preference
        // this session (authStore.isAuthenticated becomes true after login, at
        // which point initUserSettings owns the theme).
        if (!authStore.isAuthenticated) {
            applyBrowserVariant()
        }
    }
    browserDarkMedia.addEventListener('change', applyBrowserTheme)
    applyBrowserTheme()

    const initializeSSE = async (): Promise<void> => {
        // Register the handlers first: they are kept by the composable and re-attached on
        // every (re)connect, so they survive a failed first attempt too.
        setupSSEListeners()

        try {
            await connect()
        } catch {
            console.info('[App] SSE not available - retrying in the background')
        }
    }

    /**
     * Initialize user settings after login
     */
    const initUserSettings = async (): Promise<void> => {
        try {
            // Load all settings
            await settingsStore.loadSettings({ search: '' })
            // console.log('[App] Settings loaded:', settingsStore.getSettings.length, 'items')

            // Defer UI updates to avoid forcing layout before styles load
            requestAnimationFrame(async () => {
                await nextTick()

                // Apply the saved theme family and its light/dark variant
                applyFromSettings(settingsStore)

                // Apply spellcheck setting
                const spellcheckSetting = settingsStore.getSettingBoolean(Settings.SPELLCHECK, true)
                settingsStore.spellcheck = spellcheckSetting

                // Apply language setting
                if (settingsStore.getProfileLanguage) {
                    locale.value = settingsStore.getProfileLanguage
                }
            })

            // Load additional user data (non-blocking)
            await settingsStore.loadUserWordLists()
            await settingsStore.loadUserHotkeys()
            // console.log('[App] User settings initialized successfully')
        } catch (error) {
            console.error('[App] Error initializing user settings:', error)
        }
    }

    const initializeAuthenticatedSession = async (): Promise<void> => {
        await initUserSettings()
        await initializeSSE()
    }

    /**
     * Setup SSE event listeners
     */
    const setupSSEListeners = (): void => {
        subscribe('news-items-updated', (data) => {
            // console.log('[SSE] News items updated:', data)
            window.dispatchEvent(new CustomEvent('news-items-updated', { detail: data }))
        })

        subscribe('gcve-items-updated', (data) => {
            window.dispatchEvent(new CustomEvent('gcve-items-updated', { detail: data }))
        })

        subscribe('report-items-updated', (data) => {
            // console.log('[SSE] Report items updated:', data)
            window.dispatchEvent(new CustomEvent('report-items-updated', { detail: data }))
        })

        subscribe('report-item-updated', (data) => {
            // console.log('[SSE] Report item updated:', data)
            window.dispatchEvent(new CustomEvent('report-item-updated', { detail: data }))
        })

        subscribe('report-item-translation-progress', (data) => {
            window.dispatchEvent(new CustomEvent('report-item-translation-progress', { detail: data }))
        })

        subscribe('report-item-locked', (data) => {
            // console.log('[SSE] Report item locked:', data)
            window.dispatchEvent(new CustomEvent('report-item-locked', { detail: data }))
        })

        subscribe('report-item-unlocked', (data) => {
            // console.log('[SSE] Report item unlocked:', data)
            window.dispatchEvent(new CustomEvent('report-item-unlocked', { detail: data }))
        })
    }

    const handleLoggedIn = (): void => {
        initializeAuthenticatedSession()
    }

    const handleLoggedOut = (): void => {
        disconnect()
        // After logout, fall back to the browser's prefers-color-scheme for the
        // pre-login Login screen, so a user who picked "light" in-app (against a
        // dark OS) gets the OS theme back rather than dragging their in-app
        // choice onto the unauthenticated page.
        applyBrowserTheme()
    }

    const handleNavClicked = (): void => {
        navVisible.value = !navVisible.value
    }

    const navigateToLogin = (loginError?: string): void => {
        if (route.value.path !== '/login') {
            void router.replace(loginError ? { path: '/login', query: { login_error: loginError } } : '/login')
        }
    }

    /**
     * Core refused the session (its password changed, or it was logged out elsewhere):
     * end it here too instead of leaving a page where every call fails.
     */
    const handleSessionInvalid = (): void => {
        if (!authStore.hasSession) return
        authStore.clearSession()
        navigateToLogin()
    }

    /**
     * Another tab signed out, or signed in as somebody else. Everything on this page was loaded for
     * the earlier user, so for a new one it starts over.
     */
    const handleSessionMessage = (message: SessionMessage): void => {
        // The tabs share the cookies, so a late answer to this tab's sign-out would delete the new ones.
        if (message.type === 'signed-in') cancelPendingLogout()
        if (!authStore.hasSession) return
        if (message.type === 'signed-out') {
            authStore.clearSession()
            navigateToLogin()
        } else if (message.userId !== userStore.userId) {
            window.location.reload()
        }
    }
    let stopListening: (() => void) | null = null

    /**
     * This page's session ran out by its own clock. While it slept, another tab may have renewed the
     * session they share: then it goes on, and signing out here would have ended it for both.
     */
    const handleSessionExpired = async (): Promise<void> => {
        const userId = userStore.userId
        if (!(await authStore.restoreSession())) {
            console.log('[App] Session expired')
            handleSessionInvalid()
        } else if (userStore.userId !== userId) {
            window.location.reload()
        } else {
            await reconnect().catch(() => {
                console.info('[App] SSE reconnect failed - real-time updates disabled')
            })
        }
    }

    /**
     * Token refresh interval
     */
    let refreshInterval: ReturnType<typeof setInterval> | null = null

    /**
     * Start token refresh checking
     */
    const startTokenRefresh = (): void => {
        refreshInterval = setInterval(() => {
            if (isAuthenticated()) {
                if (needTokenRefresh()) {
                    console.log('[App] Refreshing token...')
                    authStore
                        .refreshToken()
                        .then(() => {
                            reconnect().catch(() => {
                                console.info('[App] SSE reconnect failed - real-time updates disabled')
                            })
                        })
                        .catch((error) => {
                            console.error('[App] Token refresh failed:', error)
                            // A session that ran its maximum length says so on the login page.
                            const expired = error?.response?.data?.code === 'SESSION_EXPIRED'
                            navigateToLogin(expired ? 'session_expired' : undefined)
                        })
                }
            } else if (authStore.hasSession) {
                void handleSessionExpired()
            }
        }, 5000)
    }

    /**
     * Component mount
     */
    onMounted(async () => {
        stopListening = onSessionMessage(handleSessionMessage)

        console.log('[App] API:', import.meta.env.VITE_APP_TARANIS_NG_CORE_API)
        console.log('[App] SSE:', import.meta.env.VITE_APP_TARANIS_NG_CORE_SSE)

        if (isAuthenticated()) {
            await initializeAuthenticatedSession()
        }

        // Start token refresh checking
        startTokenRefresh()

        window.addEventListener('logged-in', handleLoggedIn)
        window.addEventListener('logged-out', handleLoggedOut)
        window.addEventListener('nav-clicked', handleNavClicked)
        window.addEventListener(SESSION_INVALID_EVENT, handleSessionInvalid)
    })

    /**
     * Component unmount
     */
    onUnmounted(() => {
        disconnect()

        if (refreshInterval) {
            clearInterval(refreshInterval)
        }

        browserDarkMedia.removeEventListener('change', applyBrowserTheme)

        window.removeEventListener('logged-in', handleLoggedIn)
        window.removeEventListener('logged-out', handleLoggedOut)
        window.removeEventListener('nav-clicked', handleNavClicked)
        window.removeEventListener(SESSION_INVALID_EVENT, handleSessionInvalid)
        stopListening?.()
    })
</script>

<style>
    @import './styles/colors.css';

    /* Global styles */
    .taranis {
        --workspace-gutter: clamp(0.4rem, 0.8vw, 0.75rem);
        font-family:
            'Roboto',
            ui-sans-serif,
            system-ui,
            -apple-system,
            BlinkMacSystemFont,
            sans-serif;
        height: 100vh;
        letter-spacing: 0.005em;
        background: rgb(var(--v-theme-background));
    }

    @media (max-width: 700px) {
        .taranis {
            --workspace-gutter: 0.35rem;
        }
    }

    .v-main {
        height: 100%;
        display: flex;
        flex-direction: column;
        background: rgb(var(--v-theme-background));
    }

    .v-main__wrap {
        flex: 1 1 auto;
        display: flex;
        flex-direction: column;
        min-height: 0;
    }

    /* Filled (flat/elevated) colored buttons should use their themed on-color for the
       label. Vuetify 4's base .v-btn color rule otherwise wins over the .bg-{color}
       rule, leaving dark text on colored backgrounds. Only targets buttons that carry
       a bg-{color} class (filled variants); text/outlined/tonal keep their colored label. */
    .v-btn.bg-primary {
        color: rgb(var(--v-theme-on-primary)) !important;
    }
    .v-btn.bg-secondary {
        color: rgb(var(--v-theme-on-secondary)) !important;
    }
    .v-btn.bg-tertiary {
        color: rgb(var(--v-theme-on-tertiary)) !important;
    }
    .v-btn.bg-success {
        color: rgb(var(--v-theme-on-success)) !important;
    }
    .v-btn.bg-error {
        color: rgb(var(--v-theme-on-error)) !important;
    }
    .v-btn.bg-warning {
        color: rgb(var(--v-theme-on-warning)) !important;
    }
    .v-btn.bg-info {
        color: rgb(var(--v-theme-on-info)) !important;
    }

    /* Keep application tooltips readable and consistent in both themes. */
    .v-tooltip > .v-overlay__content {
        padding: 5px 12px;
        border-radius: 4px;
        background: rgb(var(--v-theme-on-surface)) !important;
        color: rgb(var(--v-theme-surface)) !important;
        font-size: 0.875rem;
        line-height: 1.25rem;
        transition: none;
        overflow-wrap: anywhere;
    }

    /* Vuetify fixes the items-per-page select at 90px, which fits English "All" but cuts
       "Všetko", "Wszystkie" or "Бәрі" to one letter. Let it grow to its label instead. */
    .v-data-table-footer__items-per-page > .v-select {
        width: auto;
        min-width: 90px;
    }

    /* Selected tab: primary text and icon. */
    .v-tab.v-tab--selected,
    .v-tab.v-tab--selected .v-icon {
        color: rgb(var(--v-theme-primary)) !important;
    }

    /* Selected tab slider bar (its background defaults to a faint on-surface grey). */
    .v-tab.v-tab--selected .v-tab__slider {
        background-color: rgb(var(--v-theme-primary)) !important;
    }

    /* Configuration is an operational workspace: keep tables dense enough to scan
       without changing the more generous spacing of edit forms and dialogs. */
    /* Configuration pages scroll the document. With the fixed height the other views use, the
       main area's background ended at the first screen and the page colour showed below a tall
       page (the Security tab). Let it grow with its content instead. */
    .v-main.configuration-view {
        height: auto;
        min-height: 100%;
    }

    /* The top tabs of a configuration page stay in view: they stick under the app bar while
       the page scrolls (--v-layout-top is the app bar's height, set by Vuetify on v-main). On a
       narrow screen they still scroll sideways, as Vuetify's tabs do. The solid background hides
       the content passing under them; it overrides the views' bg-color="transparent", which
       Vuetify applies with !important. */
    .config-tabs.v-tabs {
        position: sticky;
        top: var(--v-layout-top, 0px);
        z-index: 10;
        background-color: rgb(var(--v-theme-surface)) !important;
        box-shadow: 0 4px 8px -4px rgba(var(--v-shadow-color), 0.28);
    }

    :is(.configuration-view .v-data-table .v-data-table__th, .config-table.v-table th) {
        height: 36px !important;
        padding-inline: 10px !important;
        font-size: 0.74rem;
    }

    :is(.configuration-view .v-data-table:where(:not(.config-table)) .v-data-table__td, .config-table.v-table td) {
        height: 40px !important;
        padding: 4px 10px !important;
    }

    :is(.configuration-view .v-data-table, .config-table.v-table) thead tr {
        height: 36px !important;
    }

    :is(.configuration-view .v-data-table, .config-table.v-table) tbody tr {
        height: 40px !important;
    }

    :is(.configuration-view .v-data-table, .config-table.v-table) .v-btn--icon {
        width: 30px !important;
        height: 30px !important;
        min-width: 30px !important;
    }

    :is(.configuration-view .v-data-table, .config-table.v-table) .v-btn--icon .v-icon {
        font-size: 20px !important;
    }

    :is(.configuration-view .v-data-table, .config-table.v-table) :is(.v-input, .v-field) {
        --v-input-control-height: 32px;
    }

    .configuration-view .v-data-table:not(.config-table),
    .settings-table {
        overflow: hidden;
        border: 2px solid var(--review-panel-border) !important;
        border-radius: 4px;
        box-shadow: none !important;
    }

    .configuration-view .v-data-table thead,
    .settings-table thead {
        background: var(--filter-controls-bg);
    }

    .configuration-view .v-data-table tbody tr,
    .config-table.v-table tbody tr,
    .settings-table tbody tr {
        background: var(--review-list-row);
    }

    .configuration-view .v-data-table tbody tr:hover,
    .config-table.v-table tbody tr:hover,
    .settings-table tbody tr:hover {
        background: var(--review-list-row-hover);
    }

    /* A table card owns the frame. The table wrapper handles scrolling so wide
       columns and long lists stay inside the card. Collector panels use the same frame. */
    .config-table-card:is(.v-card, .v-expansion-panel) {
        min-width: 0;
        margin-block-start: 8px;
        border: 1px solid var(--review-list-border);
        border-radius: 6px;
        background: var(--review-list-row);
        box-shadow: none;
    }

    .config-table.v-table .v-table__wrapper {
        max-height: min(65dvh, 48rem);
        overflow: auto;
    }

    .config-table.v-table thead th {
        position: sticky;
        top: 0;
        z-index: 1;
        white-space: nowrap;
        background: var(--filter-controls-bg);
    }

    .config-table__actions {
        text-align: end;
        white-space: nowrap;
    }
</style>
