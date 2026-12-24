import { useAuthStore } from '@/stores/auth'
import { useUserStore } from '@/stores/user'
import type { PermissionKey } from '@/types/permissions'

const AuthService = {
    /**
     * Check if user is authenticated.
     */
    isAuthenticated(): boolean {
        return Date.now() < useAuthStore().expiresAt
    },

    /**
     * Check if the session needs a renewal (within 5 minutes of expiry).
     */
    needTokenRefresh(): boolean {
        const { hasSession, expiresAt } = useAuthStore()
        return hasSession && Date.now() > expiresAt - 300_000
    },

    hasPermission(permission: PermissionKey): boolean {
        const userStore = useUserStore()
        const permissions = userStore.permissions
        return Boolean(permissions && permissions.includes(permission))
    },

    hasAnyPermission(permissionList: PermissionKey[] | undefined | null): boolean {
        if (!permissionList || permissionList.length === 0) {
            return true
        }
        return permissionList.some((permission) => this.hasPermission(permission))
    },

    hasAllPermissions(permissionList: PermissionKey[] | undefined | null): boolean {
        if (!permissionList || permissionList.length === 0) {
            return true
        }
        return permissionList.every((permission) => this.hasPermission(permission))
    }
}

export default AuthService
