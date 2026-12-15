import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type { UserClaims } from '@/types/auth'
import type { PermissionKey } from '@/types/permissions'

const REPORT_PANE_SPLIT_KEY = 'taranis-report-pane-split'
export const REPORT_PANE_SPLIT_MIN = 20
export const REPORT_PANE_SPLIT_MAX = 80

function readReportPaneSplit(): number {
    try {
        const stored = Number(localStorage.getItem(REPORT_PANE_SPLIT_KEY))
        if (stored >= REPORT_PANE_SPLIT_MIN && stored <= REPORT_PANE_SPLIT_MAX) return stored
    } catch {
        // The browser may block access to local storage.
    }
    return 50
}

type UserState = {
    id: string | number
    name: string
    organization_name: string
    permissions: PermissionKey[]
}

const emptyUser = (): UserState => ({
    id: '',
    name: '',
    organization_name: '',
    permissions: []
})

export const useUserStore = defineStore('user', () => {
    // State
    const user = ref<UserState>(emptyUser())

    // Keep the existing key spelling for backward compatibility.
    const verticalView = ref(localStorage.getItem('TNGVericalView') === 'true' || false)
    const reportPaneSplit = ref(readReportPaneSplit())

    // Getters
    const userId = computed(() => user.value.id)
    const userName = computed(() => user.value.name)
    const organizationName = computed(() => user.value.organization_name)
    const permissions = computed(() => user.value.permissions)

    // Actions
    function setUser(userData?: Partial<UserClaims> | null): void {
        if (userData) {
            user.value = {
                id: userData.id || '',
                name: userData.name || '',
                organization_name: userData.organization_name || '',
                permissions: Array.isArray(userData.permissions) ? userData.permissions : []
            }
        }
    }

    function clearUser(): void {
        user.value = emptyUser()
    }

    function setVerticalView(value: boolean): void {
        verticalView.value = value
        localStorage.setItem('TNGVericalView', String(value))
    }

    function setReportPaneSplit(value: number): void {
        reportPaneSplit.value = value
        try {
            localStorage.setItem(REPORT_PANE_SPLIT_KEY, String(value))
        } catch {
            // The new split remains usable for the current page.
        }
    }

    return {
        // State
        user,
        verticalView,
        reportPaneSplit,

        // Getters
        userId,
        userName,
        organizationName,
        permissions,

        // Actions
        setUser,
        clearUser,
        setVerticalView,
        setReportPaneSplit
    }
})
