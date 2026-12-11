import { computed, type ComputedRef } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { Settings, type SettingKey } from '@/types/settings'
import type { CreatureId } from '@/components/celebration/creatures'

/** The window event a celebration is asked for with; CelebrationOverlay plays it. */
export const CELEBRATION_EVENT = 'celebration'

export type CelebrationDetail = {
    /** A particular creature; otherwise one is picked at random. */
    creature?: CreatureId
    /**
     * Somebody asked to see one (the preview beside the setting): it plays whatever the settings
     * and the system's motion preference say.
     */
    force?: boolean
}

/** Ask for a celebration. Whether one plays is the overlay's decision (see `useCelebrationsAllowed`). */
export function celebrate(detail: CelebrationDetail = {}): void {
    window.dispatchEvent(new CustomEvent<CelebrationDetail>(CELEBRATION_EVENT, { detail }))
}

/**
 * Whether this user gets celebrations: the application allows them (off until an administrator
 * says so) and the user has not switched theirs off.
 */
export function useCelebrationsAllowed(): ComputedRef<boolean> {
    const settingsStore = useSettingsStore()

    // Read from the list, not through getSetting(): that one reports a missing key as an error, and
    // a database that has not been migrated yet simply has no celebrations.
    const isOn = (key: SettingKey, fallback: boolean): boolean => {
        const entry = settingsStore.getSettings.find((setting) => setting?.key === key)
        return entry ? String(entry.value).trim().toLowerCase() === 'true' : fallback
    }

    return computed(() => isOn(Settings.CELEBRATIONS_ENABLED, false) && isOn(Settings.CELEBRATIONS, true))
}
