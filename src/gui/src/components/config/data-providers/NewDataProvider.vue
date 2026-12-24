<template>
    <v-dialog
        v-model="dialog"
        max-width="600"
        persistent
        scrollable
        @keydown.esc.stop="requestClose"
    >
        <template #activator="{ props: activatorProps }">
            <AddNewButton
                :show="canCreate"
                v-bind="activatorProps"
            />
        </template>

        <v-card>
            <DialogToolbar
                :title="isEdit ? t('data_providers.data.edit') : t('data_providers.data.add_new')"
                :saving="saving"
                :show-save="canSave"
                @cancel="requestClose"
                @save="saveAndClose"
            />

            <v-card-text>
                <v-form
                    ref="formRef"
                    :disabled="!canSave"
                    @submit.prevent="saveAndClose"
                >
                    <v-text-field
                        v-model="localItem.name"
                        :spellcheck="spellcheck"
                        :label="t('data_providers.data.name')"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :rules="[(v) => !!v || t('error.required')]"
                        :disabled="saving"
                    />

                    <v-select
                        v-model="localItem.api_type"
                        :label="t('data_providers.data.api_type')"
                        :items="['CVE', 'CWE', 'CPE', 'EUVD', 'EPSS', 'GCVE', 'CVE_SERVICES']"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :rules="[(v) => !!v || t('error.required')]"
                        :disabled="saving"
                    />

                    <v-text-field
                        v-model="localItem.api_url"
                        :spellcheck="false"
                        :label="t('data_providers.data.api_url')"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :rules="[(v) => !!v || t('error.required')]"
                        :disabled="saving"
                    />

                    <v-row class="mb-2">
                        <v-col cols="6">
                            <v-text-field
                                v-model="localItem.api_key"
                                :spellcheck="false"
                                :label="t('settings.api_key')"
                                :placeholder="removeKey ? t('common.stored_secret_removed') : keyStored ? t('common.stored_secret') : ''"
                                :persistent-placeholder="keyStored"
                                variant="outlined"
                                density="comfortable"
                                :type="showApiKey ? 'text' : 'password'"
                                :disabled="saving"
                            >
                                <template #append-inner>
                                    <StoredSecretToggle
                                        v-if="keyStored"
                                        :removing="removeKey"
                                        @toggle="toggleRemoveKey"
                                    />
                                    <v-icon @click="showApiKey = !showApiKey">{{ showApiKey ? 'mdi-eye-off' : 'mdi-eye' }}</v-icon>
                                </template>
                            </v-text-field>
                        </v-col>
                        <v-col cols="6">
                            <v-text-field
                                v-model="localItem.user_agent"
                                :spellcheck="false"
                                :label="t('data_providers.data.user_agent')"
                                variant="outlined"
                                density="comfortable"
                                :disabled="saving"
                            />
                        </v-col>
                    </v-row>

                    <v-text-field
                        v-model="localItem.web_url"
                        :spellcheck="false"
                        :label="t('data_providers.data.web_url')"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :disabled="saving"
                    />

                    <GcveProviderSettings
                        v-if="isGcve"
                        v-model="gcveConfig"
                        :provider-id="localItem.id"
                        :sync-status="localItem.sync_status ?? null"
                        :disabled="saving"
                    />
                </v-form>

                <v-alert
                    v-if="showValidationError"
                    type="error"
                    variant="tonal"
                    class="mt-4"
                    closable
                    @click:close="showValidationError = false"
                >
                    {{ t('error.validation') }}
                </v-alert>

                <v-alert
                    v-if="showError"
                    type="error"
                    variant="tonal"
                    class="mt-4"
                    closable
                    @click:close="showError = false"
                >
                    {{ t('data_providers.data.error') }}
                </v-alert>
            </v-card-text>
        </v-card>

        <UnsavedChangesDialog
            v-model="confirmVisible"
            @continue="continueEditing"
            @save="saveAndClose"
            @discard="discardAndClose"
        />
    </v-dialog>
</template>

<script setup lang="ts">
    import { ref, computed, watch } from 'vue'
    import StoredSecretToggle from '@/components/common/StoredSecretToggle.vue'
    import { useI18n } from 'vue-i18n'
    import { useSpellcheck } from '@/composables/useSpellcheck'
    import AddNewButton from '@/components/common/buttons/AddNewButton.vue'
    import DialogToolbar from '@/components/common/dialogs/DialogToolbar.vue'
    import UnsavedChangesDialog from '@/components/common/dialogs/UnsavedChangesDialog.vue'
    import { useAuth } from '@/composables/useAuth'
    import { useUnsavedChanges } from '@/composables/useUnsavedChanges'
    import { createNewDataProvider, updateDataProvider } from '@/api/config'
    import GcveProviderSettings from '@/components/config/data-providers/GcveProviderSettings.vue'
    import { defaultGcveConfig, type GcveProviderConfig } from '@/components/config/data-providers/gcve-provider'

    type DataProviderItem = {
        id: string | number | null
        name: string
        api_type: string
        api_url: string
        api_key: string
        user_agent: string
        web_url: string
        config?: Record<string, unknown> | null
        sync_status?: Record<string, unknown> | null
        [key: string]: unknown
    }

    type FormValidationResult = {
        valid: boolean
    }

    const props = withDefaults(
        defineProps<{
            editItem?: Partial<DataProviderItem> | null
        }>(),
        {
            editItem: null
        }
    )

    const emit = defineEmits(['update:modelValue', 'saved'])

    const { t } = useI18n()
    const spellcheck = useSpellcheck()
    const { checkPermission } = useAuth()

    const formRef = ref<any>(null)
    const showValidationError = ref(false)
    const showError = ref(false)
    const saving = ref(false)
    const dialog = ref(false)
    const showApiKey = ref(false)

    const defaultItem: DataProviderItem = {
        id: null,
        name: 'ENISA EUVD',
        api_type: 'EUVD',
        api_url: 'https://euvdservices.enisa.europa.eu/api/',
        api_key: '',
        user_agent: '',
        web_url: ''
    }

    const localItem = ref<DataProviderItem>({ ...defaultItem })

    // The GCVE feed's settings live in the provider's config.
    const isGcve = computed(() => localItem.value.api_type === 'GCVE')
    const gcveConfig = computed<GcveProviderConfig>({
        get: () => ({ ...defaultGcveConfig(), ...((localItem.value.config as Partial<GcveProviderConfig> | null) ?? {}) }),
        set: (value) => {
            localItem.value = { ...localItem.value, config: { ...value } }
        }
    })

    // Picking the GCVE type on a new provider fills in db.gcve.eu, which needs no key.
    watch(
        () => localItem.value.api_type,
        (type, previous) => {
            if (type !== 'GCVE' || previous === undefined || isEdit.value) return
            localItem.value = {
                ...localItem.value,
                name: 'GCVE (db.gcve.eu)',
                api_url: 'https://db.gcve.eu/api/',
                web_url: 'https://db.gcve.eu/vuln/',
                user_agent: localItem.value.user_agent || 'Taranis-NG (+https://github.com/SK-CERT/Taranis-NG)',
                config: { ...defaultGcveConfig() }
            }
        }
    )

    const canCreate = computed(() => checkPermission('CONFIG_DATA_PROVIDER_CREATE'))
    const isEdit = computed(() => !!localItem.value.id)
    // Core never sends a stored key back (only api_key_set); saved empty, it keeps the stored one.
    const keyStored = computed(() => isEdit.value && (localItem.value as { api_key_set?: boolean }).api_key_set === true)
    // The key is optional: the remove button asks core to drop the stored one on save.
    const removeKey = ref(false)
    const toggleRemoveKey = (): void => {
        removeKey.value = !removeKey.value
        if (removeKey.value) localItem.value.api_key = ''
    }
    const canSave = computed(() => checkPermission(isEdit.value ? 'CONFIG_DATA_PROVIDER_UPDATE' : 'CONFIG_DATA_PROVIDER_CREATE'))

    // Persists the form. Returns true on success so the guard can decide whether to close.
    async function persist(): Promise<boolean> {
        if (!canSave.value) return false
        showValidationError.value = false
        showError.value = false

        const { valid } = (await formRef.value.validate()) as FormValidationResult
        if (!valid) {
            showValidationError.value = true
            return false
        }

        saving.value = true
        try {
            // What the server reports about the sync is not part of the provider.
            const { sync_status: _syncStatus, updated_by: _updatedBy, updated_at: _updatedAt, ...item } = localItem.value
            if (!isGcve.value && !item.config) delete item.config
            if (isEdit.value) {
                const removing = removeKey.value && !String(localItem.value.api_key ?? '').trim()
                await updateDataProvider({ ...item, ...(removing ? { clear_api_key: true } : {}) })
            } else {
                // Backend create schema has no id field for the constructor; omit it (null fails validation).
                const payload: Record<string, unknown> = { ...item }
                delete payload['id']
                await createNewDataProvider(payload)
            }
            emit('saved')
            return true
        } catch (error) {
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'error', loc: 'common.error_saving' }
                })
            )
            showError.value = true
            return false
        } finally {
            saving.value = false
        }
    }

    function closeDialog(): void {
        showValidationError.value = false
        showError.value = false
        formRef.value?.reset()
        localItem.value = { ...defaultItem }
        dialog.value = false
        showApiKey.value = false
    }

    const { confirmVisible, capture, requestClose, continueEditing, saveAndClose, discardAndClose } = useUnsavedChanges({
        getState: () => ({ item: localItem.value, removeKey: removeKey.value }),
        save: persist,
        close: closeDialog
    })

    watch(
        () => props.editItem,
        (newItem) => {
            removeKey.value = false
            if (newItem && Object.keys(newItem).length > 0) {
                localItem.value = { ...defaultItem, ...newItem }
                // Opening the dialog automatically when an item to edit is provided.
                dialog.value = true
            } else {
                localItem.value = { ...defaultItem }
            }
        },
        { immediate: true, deep: true }
    )

    watch(
        () => dialog.value,
        (newVal) => {
            if (!newVal) {
                showValidationError.value = false
                showError.value = false
                saving.value = false
                showApiKey.value = false
            } else {
                // Snapshot the freshly-loaded form as the clean baseline for dirty-tracking.
                capture()
            }
            emit('update:modelValue', newVal)
        }
    )
</script>
