<template>
    <v-container
        fluid
        :class="globalSetting ? 'py-2 px-0' : 'pa-0'"
    >
        <ToolbarFilter
            v-if="globalSetting"
            v-model:search="search"
            :total-count="records.length"
        />
        <v-card
            :flat="!globalSetting"
            :class="{ 'config-table-card': globalSetting }"
        >
            <v-card-text v-if="!globalSetting">
                <v-row class="settings-search-row">
                    <v-col
                        cols="12"
                        md="7"
                    >
                        <SearchField
                            v-model="search"
                            :width="350"
                        />
                    </v-col>
                </v-row>
            </v-card-text>

            <v-data-table
                :headers="headers"
                :items="records"
                :search="search"
                :row-props="settingsRowProps"
                :items-per-page="-1"
                item-key="id"
                :sort-by="globalSetting ? [{ key: 'description', order: 'asc' }] : []"
                density="compact"
                hide-default-footer
                :class="globalSetting ? 'config-table settings-table--global' : 'settings-table settings-table--personal'"
            >
                <template #item.value="{ item }">
                    <!-- Boolean setting (switch) -->
                    <template v-if="item.type === 'B'">
                        <div class="setting-switch">
                            <v-switch
                                :model-value="item.value === 'true'"
                                color="primary"
                                hide-details
                                density="compact"
                                :disabled="!canEditSettings"
                                @update:model-value="(val) => updateSetting(item, val ? 'true' : 'false')"
                            />
                            <!-- Shows what the setting switches on, whatever it is set to. -->
                            <v-btn
                                v-if="isCelebrationSetting(item.key)"
                                icon
                                variant="text"
                                size="small"
                                color="primary"
                                :aria-label="t('settings.celebration_preview')"
                                data-test="celebration-preview"
                                @click="previewCelebration"
                            >
                                <v-icon icon="mdi-play-circle-outline" />
                                <v-tooltip
                                    activator="parent"
                                    :text="t('settings.celebration_preview')"
                                />
                            </v-btn>
                        </div>
                    </template>

                    <!-- Select with options -->
                    <template v-else-if="hasOptions(item)">
                        <v-select
                            :model-value="item.value"
                            :items="getDisplayOptions(item)"
                            item-title="txt"
                            item-value="id"
                            variant="outlined"
                            density="compact"
                            hide-details
                            :prepend-inner-icon="getSelectIcon(item) || ''"
                            :disabled="!canEditSettings"
                            @update:model-value="(val) => updateSetting(item, val)"
                        />
                    </template>

                    <!-- Text input with edit dialog -->
                    <template v-else>
                        <v-chip
                            :color="getColor(item.value, item.default_val)"
                            label
                            :class="{ 'settings-value-chip': globalSetting }"
                            :clickable="canEditSettings"
                            @click="openEditDialog(item)"
                        >
                            {{ item.value }}
                        </v-chip>
                    </template>
                </template>

                <template #item.description="{ item }">
                    <span
                        v-if="globalSetting"
                        class="setting-label__text"
                    >
                        {{ settingDescription(item) }}
                    </span>
                    <div
                        v-else
                        class="setting-label"
                    >
                        <span class="setting-label__icon">
                            <v-icon size="20">{{ getSettingIcon(item.key) }}</v-icon>
                        </span>
                        <v-tooltip :text="formatDefaultValue(item.default_val)">
                            <template #activator="{ props: tooltipProps }">
                                <span
                                    v-bind="tooltipProps"
                                    class="setting-label__text"
                                    style="cursor: help"
                                >
                                    {{ settingDescription(item) }}
                                </span>
                            </template>
                        </v-tooltip>
                    </div>
                </template>

                <template #item.updated_at="{ item }">
                    <span>{{ formatDate(item.updated_at) }}</span>
                </template>

                <template #item.actions="{ item }">
                    <ActionButton
                        :icon="ICONS.RESTORE"
                        :title="t('settings.reset_to_default')"
                        :disabled="getResetValue(item) === undefined"
                        @click.stop="requestReset(item)"
                    />
                </template>
            </v-data-table>
        </v-card>
    </v-container>

    <ConfirmationDialog
        v-if="globalSetting"
        v-model="resetDialog"
        title-key="settings.reset_to_default"
        confirm-label-key="settings.reset_to_default"
        :icon="ICONS.RESTORE"
        @confirm="confirmReset"
    >
        <template v-if="resetItem">
            <div class="font-weight-medium">
                <bdi dir="auto">{{ settingDescription(resetItem) || resetItem.key }}</bdi>
            </div>
            <div>{{ formatDefaultValue(resetItem.default_val) }}</div>
        </template>
    </ConfirmationDialog>

    <!-- Edit Dialog for text values -->
    <v-dialog
        v-model="editDialog"
        max-width="500"
        persistent
    >
        <v-card>
            <v-card-title>{{ t('settings.update_value') }}</v-card-title>
            <v-card-text>
                <v-text-field
                    v-model="editValue"
                    :label="t('settings.value')"
                    :rules="[maxCharsRule, valueRule]"
                    variant="outlined"
                    counter="150"
                    autofocus
                    @keydown.enter="saveEdit"
                />
            </v-card-text>
            <v-card-actions>
                <v-spacer />
                <v-btn
                    variant="text"
                    @click="editDialog = false"
                >
                    {{ t('common.cancel') }}
                </v-btn>
                <v-btn
                    v-if="canEditSettings"
                    color="primary"
                    variant="text"
                    @click="saveEdit"
                >
                    {{ t('common.save') }}
                </v-btn>
            </v-card-actions>
        </v-card>
    </v-dialog>
</template>

<script setup lang="ts">
    import { ref, computed, onMounted, watch } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { getLanguageName as languageDisplayName } from '@/composables/useContentLanguages'
    import { useAuth } from '@/composables/useAuth'
    import { useAppTheme } from '@/composables/useAppTheme'
    import { useSettingsStore } from '@/stores/settings'
    import { supportedLocales } from '@/i18n'
    import { resolveFamily, themeFamilies } from '@/themes'
    import { Settings, type SettingKey } from '@/types/settings'
    import { checkSettingValue, type SettingType, type SettingValueProblem } from '@/utils/settingValue'
    import { celebrate } from '@/composables/useCelebration'
    import { nextCreature, type CreatureId } from '@/components/celebration/creatures'
    import { ICONS } from '@/config/ui-constants'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import SearchField from '@/components/common/SearchField.vue'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'
    import { format } from 'date-fns'

    type SettingOption = {
        id: string | number
        txt: string
        [key: string]: unknown
    }

    type SettingsRecord = {
        id?: string | number
        key: SettingKey
        value: string
        type?: SettingType
        description?: string
        default_val?: string
        updated_by?: string
        updated_at?: string
        options?: string
        is_global?: boolean
        [key: string]: unknown
    }

    type HeaderEntry = {
        title: string
        key: string
        sortable?: boolean
        width?: string
        align?: 'end'
        cellProps?: { class: string }
    }

    const props = defineProps<{
        globalSetting: boolean
    }>()

    const { t, te, locale } = useI18n()
    const { checkPermission } = useAuth()
    const { applyVariant, applyFamily } = useAppTheme()
    const settingsStore = useSettingsStore()

    const search = ref('')
    let date_format: string
    const records = ref<SettingsRecord[]>([])
    const editDialog = ref(false)
    const editValue = ref('')
    const editItem = ref<SettingsRecord | null>(null)
    const resetDialog = ref(false)
    const resetKey = ref<SettingKey | null>(null)
    const resetItem = computed(() => records.value.find((item) => item.key === resetKey.value))
    const savingGlobalSetting = ref(false)
    const canEditSettings = computed(() => !props.globalSetting || (checkPermission('CONFIG_SETTINGS_UPDATE') && !savingGlobalSetting.value))

    const hasOptions = (item: SettingsRecord): boolean =>
        item.key === Settings.UI_LANGUAGE || item.key === Settings.UI_THEME || Boolean(item.options)

    function settingsRowProps({ item }: { item: SettingsRecord }): Record<string, unknown> {
        if (!props.globalSetting || !canEditSettings.value || item.type === 'B' || hasOptions(item)) return {}
        return {
            onClick: (event: MouseEvent) => {
                if (shouldOpenOnRowClick(event)) openEditDialog(item)
            }
        }
    }

    const MAX_SETTING_VALUE_LENGTH = 150
    const FIRST_STRONG_ISOLATE = '\u2068'
    const LEFT_TO_RIGHT_ISOLATE = '\u2066'
    const POP_DIRECTIONAL_ISOLATE = '\u2069'

    const isolateAuto = (value: unknown): string => `${FIRST_STRONG_ISOLATE}${String(value ?? '')}${POP_DIRECTIONAL_ISOLATE}`
    const isolateLtr = (value: unknown): string => `${LEFT_TO_RIGHT_ISOLATE}${String(value ?? '')}${POP_DIRECTIONAL_ISOLATE}`

    const formatDefaultValue = (value?: string): string => t('settings.default_value_with_value', { value: isolateAuto(value) })
    const settingDescription = (item: SettingsRecord): string | undefined => {
        const key = `settings_enum.${item.key}`
        return te(key) ? t(key) : item.description
    }

    const maxCharsRule = (value: string | null | undefined): true | string =>
        !value ||
        value.length <= MAX_SETTING_VALUE_LENGTH ||
        t('settings.input_too_long', { count: value.length, max: MAX_SETTING_VALUE_LENGTH })

    const headers = computed<HeaderEntry[]>(() => {
        const description = { title: t('settings.description'), key: 'description' }
        const value = { title: t('settings.value'), key: 'value', sortable: false }
        if (!props.globalSetting) return [description, value]

        return [
            { ...description, width: '34%' },
            { ...value, width: '30%' },
            { title: t('settings.updated_by'), key: 'updated_by', width: '13%' },
            { title: t('settings.updated_at'), key: 'updated_at', sortable: true, width: '13%' },
            {
                title: t('settings.actions'),
                key: 'actions',
                sortable: false,
                align: 'end',
                width: '10%',
                cellProps: { class: 'config-table__actions' }
            }
        ]
    })

    const getColor = (value: string, defaultValue?: string): string => {
        return value === defaultValue ? 'grey' : 'success'
    }

    const settingIcons: Record<SettingKey, string> = {
        [Settings.DATE_FORMAT]: 'mdi-calendar-range',
        [Settings.REPORT_SELECTOR_READ_ONLY]: 'mdi-eye-lock-outline',
        [Settings.TIME_FORMAT]: 'mdi-clock-outline',
        [Settings.CASCADE_STATES_ENABLED]: 'mdi-state-machine',
        [Settings.TAG_CLOUD_RETENTION_DAYS]: 'mdi-calendar-clock',
        [Settings.PASSKEY_AUTHENTICATOR_LOOKUP]: 'mdi-key-variant',
        [Settings.PASSKEY_AUTHENTICATOR_LIST_URL]: 'mdi-link-variant',
        [Settings.GCVE_GNA_DIRECTORY_URL]: 'mdi-domain',
        [Settings.CELEBRATIONS_ENABLED]: 'mdi-party-popper',
        [Settings.CELEBRATIONS]: 'mdi-party-popper',
        [Settings.CONTENT_DEFAULT_LANGUAGE]: 'mdi-file-document-edit-outline',
        [Settings.DARK_THEME]: 'mdi-theme-light-dark',
        [Settings.HOTKEYS]: 'mdi-keyboard-outline',
        [Settings.SPELLCHECK]: 'mdi-spellcheck',
        [Settings.TAG_COLOR]: 'mdi-palette-outline',
        [Settings.UI_LANGUAGE]: 'mdi-web',
        [Settings.UI_THEME]: 'mdi-palette',
        [Settings.CUSTOM_THEME]: 'mdi-palette-swatch'
    }

    const getSettingIcon = (key: SettingKey): string => settingIcons[key] || 'mdi-tune-variant'

    const isCelebrationSetting = (key: SettingKey): boolean => key === Settings.CELEBRATIONS_ENABLED || key === Settings.CELEBRATIONS

    // The preview goes through the cast one creature at a time, so a few clicks show them all.
    let previewed: CreatureId | null = null
    const previewCelebration = (): void => {
        previewed = nextCreature(previewed).id
        celebrate({ creature: previewed, force: true })
    }

    const getSelectIcon = (item: SettingsRecord): string | undefined => {
        if (item.key === Settings.UI_LANGUAGE) return 'mdi-web'
        if (item.key === Settings.CONTENT_DEFAULT_LANGUAGE) return 'mdi-translate'
        if (item.key === Settings.UI_THEME) return 'mdi-palette'
        return undefined
    }

    const formatDate = (dateString?: string): string => {
        if (!dateString) return ''
        try {
            const date = new Date(dateString)
            return format(date, date_format)
        } catch {
            return dateString
        }
    }

    const getDisplayOptions = (item: SettingsRecord): SettingOption[] => {
        if (item.key === Settings.UI_LANGUAGE) {
            return supportedLocales.map((code) => ({
                id: code,
                txt: t('settings.language_name_with_code', {
                    name: isolateAuto(getLanguageName(code, undefined, true)),
                    code: isolateLtr(code)
                })
            }))
        }

        if (item.key === Settings.UI_THEME) {
            return themeFamilies.map((family) => ({
                id: family.id,
                txt: te('themes.' + family.id) ? t('themes.' + family.id) : family.label
            }))
        }

        try {
            const options = JSON.parse(item.options || '[]') as SettingOption[]

            // Content languages remain configured by the backend.
            if (item.key === Settings.CONTENT_DEFAULT_LANGUAGE) {
                return options.map((opt) => ({
                    ...opt,
                    txt: getLanguageName(String(opt.id), opt.txt)
                }))
            }

            return options
        } catch {
            return []
        }
    }

    const getLanguageName = (code: string, defaultName?: string, native = false): string =>
        languageDisplayName(code, locale.value, defaultName, native)

    const initRecords = (): void => {
        const allSettings = settingsStore.getSettings || []

        if (!Array.isArray(allSettings)) {
            console.warn('[SettingsTable] allSettings is not an array:', typeof allSettings)
            records.value = []
            return
        }
        date_format = settingsStore.getDateTimeFormat

        const settingsRecords = allSettings as SettingsRecord[]
        const celebrationsEnabled = settingsRecords.some((item) => item.key === Settings.CELEBRATIONS_ENABLED && item.value === 'true')
        const filtered = settingsRecords.filter((item) => {
            const settingsItem = item as SettingsRecord
            // Edited in the Theme tab; its value is a JSON blob, useless as a text row.
            if (settingsItem.key === Settings.CUSTOM_THEME) return false
            // A user's own switch means nothing until the application allows celebrations.
            if (settingsItem.key === Settings.CELEBRATIONS && !celebrationsEnabled) return false
            return settingsItem.is_global === props.globalSetting
        })

        if (props.globalSetting) {
            records.value = filtered as SettingsRecord[]
            return
        }

        const personalSettingOrder: Partial<Record<SettingKey, number>> = {
            [Settings.UI_LANGUAGE]: 0,
            [Settings.CONTENT_DEFAULT_LANGUAGE]: 1,
            [Settings.UI_THEME]: 2,
            [Settings.DARK_THEME]: 3
        }

        records.value = [...filtered].sort((left, right) => {
            const priorityDifference = (personalSettingOrder[left.key] ?? 10) - (personalSettingOrder[right.key] ?? 10)
            if (priorityDifference !== 0) return priorityDifference

            const leftLabel = te('settings_enum.' + left.key) ? t('settings_enum.' + left.key) : left.description || ''
            const rightLabel = te('settings_enum.' + right.key) ? t('settings_enum.' + right.key) : right.description || ''
            return leftLabel.localeCompare(rightLabel, locale.value)
        })
    }

    const problemText = (problem: SettingValueProblem): string => t(problem.message, problem)

    const validateValue = (item: SettingsRecord, value: string): string => {
        const checked = checkSettingValue(item.key, item.type, value)
        if (checked.problem) throw new Error(problemText(checked.problem))
        return checked.value
    }

    // Shown in the edit dialog, so a value that cannot be stored says why before it is saved.
    const valueRule = (value: string | null | undefined): true | string => {
        if (!editItem.value) return true
        const checked = checkSettingValue(editItem.value.key, editItem.value.type, value ?? '')
        return checked.problem ? problemText(checked.problem) : true
    }

    const updateSetting = async (item: SettingsRecord, value: string): Promise<void> => {
        if (!canEditSettings.value) return
        const isGlobal = props.globalSetting
        if (isGlobal) savingGlobalSetting.value = true
        try {
            const validatedValue = validateValue(item, value)
            const settingData = {
                ...item,
                value: validatedValue
            }

            await settingsStore.saveSettings({ data: settingData, is_global: isGlobal })
            initRecords()

            // Apply special settings immediately
            if (item.key === Settings.DARK_THEME) {
                applyVariant(validatedValue === 'true')
            } else if (item.key === Settings.UI_THEME) {
                applyFamily(resolveFamily(validatedValue))
            } else if (item.key === Settings.UI_LANGUAGE) {
                locale.value = validatedValue
            } else if (item.key === Settings.SPELLCHECK) {
                settingsStore.spellcheck = validatedValue === 'true'
            }

            // Show success notification
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'success', loc: 'settings.successful_edit' }
                })
            )
        } catch (error) {
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'error', loc: 'settings.error' }
                })
            )
        } finally {
            if (isGlobal) savingGlobalSetting.value = false
        }
    }

    const getResetValue = (item: SettingsRecord): string | undefined => {
        if (!props.globalSetting || !canEditSettings.value || typeof item.default_val !== 'string' || item.value === item.default_val) return
        return item.default_val
    }

    const requestReset = (item: SettingsRecord): void => {
        if (getResetValue(item) === undefined) return
        resetKey.value = item.key
        resetDialog.value = true
    }

    const confirmReset = (): void => {
        const item = resetItem.value
        if (!item) return
        const value = getResetValue(item)
        if (value !== undefined) void updateSetting(item, value)
    }

    const openEditDialog = (item: SettingsRecord): void => {
        if (!canEditSettings.value) return
        editItem.value = item
        editValue.value = item.value
        editDialog.value = true
    }

    const saveEdit = (): void => {
        if (!canEditSettings.value) return
        if (editItem.value && editValue.value !== null) {
            // Keep the dialog open: the field already says what is wrong.
            if (valueRule(editValue.value) !== true) return
            updateSetting(editItem.value, editValue.value)
        }
        editDialog.value = false
    }

    onMounted(async () => {
        await settingsStore.loadSettings({ search: '' })
        initRecords()
    })

    // Re-filter records whenever globalSetting prop changes
    watch(
        () => props.globalSetting,
        () => {
            initRecords()
        }
    )
</script>

<style scoped>
    .settings-search-row {
        margin-bottom: 0.25rem;
    }

    /* A switch, and beside it whatever goes with the setting (the celebration preview). */
    .setting-switch {
        display: flex;
        align-items: center;
        gap: 0.5rem;
    }

    .setting-switch :deep(.v-switch) {
        flex: 0 0 auto;
    }

    .settings-table--global :deep(.v-table__wrapper > table) {
        table-layout: fixed;
        min-width: 42rem;
        overflow-wrap: anywhere;
    }

    .settings-table--global :deep(.v-table__wrapper thead th) {
        white-space: normal;
    }

    .settings-value-chip {
        height: auto;
        min-height: var(--v-chip-height);
        padding-block: 4px;
        white-space: normal;
    }

    .settings-value-chip :deep(.v-chip__content) {
        display: block;
    }

    .settings-table--personal {
        overflow: hidden;
        border: 1px solid var(--review-panel-border);
        border-radius: 5px;
        background: rgb(var(--v-theme-surface));
        box-shadow: 0 4px 14px rgba(16, 43, 67, 0.1);
    }

    .settings-table--personal :deep(thead) {
        background: rgba(var(--v-theme-surface-variant), 0.42);
    }

    .settings-table--personal :deep(th) {
        height: 44px;
        font-weight: 700;
    }

    .settings-table--personal :deep(td) {
        height: 66px;
        padding-block: 0.55rem;
        border-bottom-color: var(--review-list-border) !important;
    }

    .settings-table--personal :deep(td:last-child) {
        width: 42%;
    }

    .settings-table--personal :deep(.v-select) {
        width: min(100%, 330px);
    }

    .setting-label {
        display: flex;
        align-items: center;
        gap: 0.8rem;
        min-width: 0;
    }

    .setting-label__icon {
        display: grid;
        width: 36px;
        height: 36px;
        flex: 0 0 36px;
        place-items: center;
        border: 1px solid rgba(var(--v-theme-primary), 0.2);
        border-radius: 4px;
        background: rgba(var(--v-theme-primary), 0.08);
        color: rgb(var(--v-theme-primary));
    }

    .setting-label__text {
        min-width: 0;
        font-weight: 550;
    }

    .wrap-text-cell {
        white-space: normal;
        word-wrap: break-word;
        word-break: break-word;
    }

    @media (max-width: 700px) {
        .settings-table--personal :deep(td:last-child) {
            width: 48%;
        }

        .setting-label {
            gap: 0.5rem;
        }
    }
</style>
