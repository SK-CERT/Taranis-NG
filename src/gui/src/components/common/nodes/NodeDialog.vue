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
                :label="addButtonLabel"
                v-bind="activatorProps"
            />
        </template>

        <v-card>
            <DialogToolbar
                :title="isEdit ? t(`${config.i18nPrefix}.edit`) : t(`${config.i18nPrefix}.add_new`)"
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
                        :label="t(`${config.i18nPrefix}.name`)"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :rules="[(v) => !!v || t('error.required')]"
                        :disabled="saving"
                    />

                    <v-textarea
                        v-model="localItem.description"
                        :label="t(`${config.i18nPrefix}.description`)"
                        variant="outlined"
                        density="comfortable"
                        rows="3"
                        class="mb-3"
                        :disabled="saving"
                    />

                    <v-text-field
                        v-model="localItem.api_url"
                        :label="t(`${config.i18nPrefix}.api_url`)"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :rules="[(v) => !!v || t('error.required')]"
                        :disabled="saving"
                    />

                    <v-text-field
                        v-model="localItem.api_key"
                        :label="t(`${config.i18nPrefix}.api_key`)"
                        variant="outlined"
                        density="comfortable"
                        :type="showApiKey ? 'text' : 'password'"
                        :rules="config.apiKeyRequired && !keyStored ? [(v) => isNonBlankNodeApiKey(v) || t('error.required')] : []"
                        :placeholder="keyStored ? t('common.stored_secret') : undefined"
                        :persistent-placeholder="keyStored"
                        :append-inner-icon="showApiKey ? 'mdi-eye-off' : 'mdi-eye'"
                        :disabled="saving"
                        @click:append-inner="showApiKey = !showApiKey"
                    />

                    <v-textarea
                        v-if="config.allowedPrivateTargets"
                        v-model="localItem.allowed_private_targets"
                        :label="t(`${config.i18nPrefix}.allowed_private_targets`)"
                        :hint="t(`${config.i18nPrefix}.allowed_private_targets_hint`)"
                        persistent-hint
                        variant="outlined"
                        density="comfortable"
                        rows="3"
                        auto-grow
                        class="mt-3"
                        data-test="node-allowed-private-targets"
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
                    {{ errorDetail || t(`${config.i18nPrefix}.error`) }}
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
    import { useI18n } from 'vue-i18n'
    import AddNewButton from '@/components/common/buttons/AddNewButton.vue'
    import DialogToolbar from '@/components/common/dialogs/DialogToolbar.vue'
    import UnsavedChangesDialog from '@/components/common/dialogs/UnsavedChangesDialog.vue'
    import { useAuth } from '@/composables/useAuth'
    import { useUnsavedChanges } from '@/composables/useUnsavedChanges'
    import type { PermissionKey } from '@/types/permissions'
    import { isNonBlankNodeApiKey, NODE_TYPES, type NodeType } from './nodeTypes'

    type NodeItem = {
        id: string | number | null
        name: string
        description: string
        api_url: string
        api_key: string
        /** Collectors nodes only: internal hosts and networks its sources may be fetched from, one per line. */
        allowed_private_targets?: string
        [key: string]: unknown
    }

    type FormValidationResult = {
        valid: boolean
    }

    const props = withDefaults(
        defineProps<{
            type: NodeType
            addButtonLabel?: string
            editItem?: Partial<NodeItem> | null
        }>(),
        {
            addButtonLabel: 'common.add_btn',
            editItem: null
        }
    )

    const emit = defineEmits<{
        (e: 'saved'): void
    }>()

    const { t } = useI18n()
    const { checkPermission } = useAuth()

    const config = computed(() => NODE_TYPES[props.type])

    const formRef = ref<any>(null)
    const showValidationError = ref(false)
    const showError = ref(false)
    // Why core refused the node, when it said so (e.g. an entry of the allowed targets it cannot read).
    const errorDetail = ref('')
    const saving = ref(false)
    const dialog = ref(false)
    const showApiKey = ref(false)

    const defaultItem: NodeItem = {
        // Empty string (not null): the backend requires a string id even on create (it is ignored
        // and replaced by a generated UUID), and a null id fails schema validation.
        id: '',
        name: '',
        description: '',
        api_url: '',
        api_key: '',
        allowed_private_targets: ''
    }

    const localItem = ref<NodeItem>({ ...defaultItem })
    const isEdit = computed(() => !!localItem.value.id)
    // Core never sends a stored key back (only api_key_set); saved empty, it keeps the stored one.
    const keyStored = computed(() => isEdit.value && localItem.value['api_key_set'] === true)

    const canCreate = computed(() => checkPermission(`${config.value.permissionPrefix}_CREATE` as PermissionKey))
    const canSave = computed(() => checkPermission(`${config.value.permissionPrefix}_${isEdit.value ? 'UPDATE' : 'CREATE'}` as PermissionKey))

    // Persists the form. Returns true on success so the unsaved-changes guard can
    // decide whether to close the dialog (it closes only on a successful save).
    async function persist(): Promise<boolean> {
        if (!canSave.value) return false
        showValidationError.value = false
        showError.value = false
        errorDetail.value = ''

        const { valid } = (await formRef.value?.validate()) as FormValidationResult
        if (!valid) {
            showValidationError.value = true
            return false
        }

        saving.value = true
        try {
            if (isEdit.value) {
                await config.value.updateFn(localItem.value)
            } else {
                await config.value.createFn(localItem.value)
            }
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'success', loc: isEdit.value ? 'common.updated_successfully' : 'common.created_successfully' }
                })
            )
            emit('saved')
            return true
        } catch (error) {
            console.error(`Error saving ${props.type} node:`, error)
            errorDetail.value = (error as { response?: { data?: { error?: string } } })?.response?.data?.error ?? ''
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

    function handleCancel(): void {
        showValidationError.value = false
        showError.value = false
        showApiKey.value = false
        formRef.value?.reset()
        localItem.value = { ...defaultItem }
        dialog.value = false
    }

    // Unsaved-changes guard. capture() snapshots the freshly-loaded form as the clean
    // baseline on open; requestClose() shows the prompt only when real edits exist.
    // Without capture() the baseline stays null and isDirty() always returns false, so
    // the prompt never shows — even after the user edits fields then clicks cancel.
    const { confirmVisible, capture, requestClose, continueEditing, saveAndClose, discardAndClose } = useUnsavedChanges({
        getState: () => localItem.value,
        save: persist,
        close: handleCancel
    })

    watch(
        () => props.editItem,
        (newItem) => {
            if (newItem && Object.keys(newItem).length > 0) {
                localItem.value = { ...defaultItem, ...newItem }
                dialog.value = true
            } else {
                localItem.value = { ...defaultItem }
            }
        },
        { immediate: true, deep: true }
    )

    watch(
        () => dialog.value,
        (newVal: boolean) => {
            if (!newVal) {
                showValidationError.value = false
                showError.value = false
                showApiKey.value = false
                saving.value = false
            } else {
                // Snapshot the freshly-loaded form as the clean baseline for dirty-tracking.
                // Without this capture(), baseline stays null and isDirty() always returns false,
                // so the "Unsaved Changes" prompt never shows — even after real edits.
                capture()
            }
        }
    )
</script>
