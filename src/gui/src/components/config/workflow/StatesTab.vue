<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <ToolbarFilter
            v-model:search="search"
            :total-count="filteredRecords.length"
        >
            <template #addbutton>
                <AddNewButton
                    :show="canCreate"
                    @click="addItem"
                />
            </template>
        </ToolbarFilter>

        <v-card class="config-table-card">
            <v-data-table
                :headers="headers"
                :items="filteredRecords"
                :items-per-page="-1"
                :search="search"
                :row-props="editRowProps"
                item-key="id"
                density="compact"
                class="config-table"
            >
                <template #item.display_name="{ item }">
                    {{ $te(`workflow.states.${item.display_name}`) ? $t(`workflow.states.${item.display_name}`) : item.display_name }}
                </template>

                <template #item.color="{ item }">
                    <v-chip
                        :color="item.color"
                        label
                        :text-color="getContrastColor(item.color)"
                    >
                        {{ item.color }}
                    </v-chip>
                </template>

                <template #item.icon="{ item }">
                    <v-icon :color="item.color">
                        {{ item.icon }}
                    </v-icon>
                </template>

                <template #item.actions="{ item }">
                    <template v-if="item.editable">
                        <ActionButton
                            action="edit"
                            :title="t('common.edit')"
                            class="me-1"
                            @click="editItem(item)"
                        />
                        <ActionButton
                            v-if="canDelete"
                            action="delete"
                            :title="t('common.delete')"
                            @click="deleteItem(item)"
                        />
                    </template>
                    <template v-else>
                        <ActionButton
                            v-if="canUpdate"
                            action="edit"
                            :title="t('common.edit')"
                            class="me-1"
                            @click="editItem(item)"
                        />
                        <ActionButton
                            action="lock"
                            :title="t('workflow.states.cannot_edit_system_state')"
                        />
                    </template>
                </template>
            </v-data-table>
        </v-card>

        <!-- Delete Dialog -->
        <ConfirmationDialog
            v-model="dialogDelete"
            :message="editedItem.display_name"
            @confirm="deleteRecord"
        />

        <!-- Edit Dialog - Simplified for now -->
        <!-- `persistent`: blocks Vuetify's native close-on-Escape so Escape routes only
             through @keydown.esc.stop="requestClose" (the unsaved-changes guard). Without it,
             Escape both opens the prompt AND closes this dialog — the prompt (rendered
             inside this dialog) unmounts mid-click, so "Close without saving" detaches. -->
        <v-dialog
            v-model="dialogEdit"
            max-width="700"
            persistent
            scrollable
            @keydown.esc.stop="requestClose"
        >
            <v-card>
                <DialogToolbar
                    :title="editedIndex === -1 ? t('workflow.states.add_new') : t('workflow.states.edit')"
                    :show-save="canSave"
                    :saving="saving"
                    @cancel="requestClose"
                    @save="saveAndClose"
                />
                <v-card-text>
                    <v-form
                        ref="formRef"
                        :disabled="!canSave"
                    >
                        <v-text-field
                            v-model="editedItem.display_name"
                            :spellcheck="spellcheck"
                            :label="t('workflow.states.display_name')"
                            :disabled="fieldsLocked"
                            variant="outlined"
                            density="comfortable"
                            class="mb-3"
                            :rules="[(v) => !!v || t('error.required')]"
                        />

                        <v-textarea
                            v-model="editedItem.description"
                            :spellcheck="spellcheck"
                            :label="t('workflow.states.description')"
                            :disabled="fieldsLocked"
                            variant="outlined"
                            density="comfortable"
                            rows="3"
                            class="mb-3"
                        />

                        <v-row>
                            <v-col cols="6">
                                <div class="text-caption text-medium-emphasis mb-1 px-3">
                                    {{ t('workflow.states.color') }}
                                </div>
                                <v-text-field
                                    v-model="editedItem.color"
                                    :spellcheck="false"
                                    :aria-label="t('workflow.states.color')"
                                    :disabled="!canSave"
                                    variant="outlined"
                                    type="color"
                                    density="comfortable"
                                    hide-details
                                />
                            </v-col>
                            <v-col cols="6">
                                <MdiIconPicker
                                    v-model="editedItem.icon"
                                    :label="t('workflow.states.icon')"
                                    :disabled="!canSave"
                                />
                            </v-col>
                        </v-row>
                    </v-form>
                </v-card-text>
            </v-card>

            <UnsavedChangesDialog
                v-model="confirmVisible"
                @continue="continueEditing"
                @save="saveAndClose"
                @discard="discardAndClose"
            />
        </v-dialog>
    </v-container>
</template>

<script setup lang="ts">
    import { ref, computed, onMounted, watch } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useSpellcheck } from '@/composables/useSpellcheck'
    import AddNewButton from '@/components/common/buttons/AddNewButton.vue'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import DialogToolbar from '@/components/common/dialogs/DialogToolbar.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import UnsavedChangesDialog from '@/components/common/dialogs/UnsavedChangesDialog.vue'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import MdiIconPicker from '@/components/common/MdiIconPicker.vue'
    import { useConfigStore } from '@/stores/config'
    import { useAuth } from '@/composables/useAuth'
    import { useUnsavedChanges } from '@/composables/useUnsavedChanges'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'
    import { createNewStateDefinition, updateStateDefinition, deleteStateDefinition } from '@/api/config'
    import { notifyDeleteError } from '@/utils/deleteError'

    type StateDefinition = {
        id: string | number
        display_name: string
        description: string
        color: string
        icon: string
        editable: boolean
        [key: string]: unknown
    }

    type HeaderEntry = {
        title: string
        key: string
        sortable?: boolean
        align?: 'end'
        cellProps?: { class: string }
    }

    type FormValidationResult = {
        valid: boolean
    }

    const { t } = useI18n()
    const spellcheck = useSpellcheck()
    const configStore = useConfigStore()
    const { checkPermission } = useAuth()

    const search = ref('')
    const dialogEdit = ref(false)
    const dialogDelete = ref(false)
    const editedIndex = ref(-1)
    const formRef = ref<any>(null)
    const saving = ref(false)

    const defaultItem: StateDefinition = {
        id: -1,
        display_name: '',
        description: '',
        // A data default stored on the new state, not theme paint - it must not
        // shift when the user switches theme.
        color: '#2196F3',
        icon: 'mdi-circle',
        editable: true
    }

    const editedItem = ref<StateDefinition>({ ...defaultItem })

    const headers: HeaderEntry[] = [
        { title: t('workflow.states.display_name'), key: 'display_name' },
        { title: t('workflow.states.description'), key: 'description' },
        { title: t('workflow.states.color'), key: 'color' },
        { title: t('workflow.states.icon'), key: 'icon' },
        { title: t('settings.actions'), key: 'actions', sortable: false, align: 'end', cellProps: { class: 'config-table__actions' } }
    ]

    const canCreate = computed(() => checkPermission('CONFIG_WORKFLOW_CREATE'))
    const canUpdate = computed(() => checkPermission('CONFIG_WORKFLOW_UPDATE'))
    const canDelete = computed(() => checkPermission('CONFIG_WORKFLOW_DELETE'))

    // System states (editable === false) are locked as to identity, but their
    // presentation (color/icon) is still customizable.
    const appearanceOnly = computed(() => editedIndex.value > -1 && !editedItem.value.editable)
    const canSave = computed(() => (editedIndex.value === -1 ? canCreate.value : canUpdate.value))
    const fieldsLocked = computed(() => !canSave.value || appearanceOnly.value)

    const filteredRecords = computed<StateDefinition[]>(() =>
        Array.isArray(configStore.stateDefinitions.items) ? (configStore.stateDefinitions.items as StateDefinition[]) : []
    )

    function getContrastColor(hexColor?: string): 'white' | 'black' {
        if (!hexColor || hexColor.length < 7) return 'white'
        const r = parseInt(hexColor.slice(1, 3), 16)
        const g = parseInt(hexColor.slice(3, 5), 16)
        const b = parseInt(hexColor.slice(5, 7), 16)
        const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        return luminance > 0.5 ? 'black' : 'white'
    }

    function addItem(): void {
        if (!canCreate.value) return
        editedIndex.value = -1
        editedItem.value = { ...defaultItem }
        dialogEdit.value = true
    }

    function editItem(item: StateDefinition): void {
        const records = filteredRecords.value
        editedIndex.value = records.indexOf(item)
        editedItem.value = { ...item }
        dialogEdit.value = true
    }

    function editRowProps({ item }: { item: StateDefinition }) {
        if (!canUpdate.value) return {}
        return {
            onClick: (event: MouseEvent) => {
                if (shouldOpenOnRowClick(event)) editItem(item)
            }
        }
    }

    function deleteItem(item: StateDefinition): void {
        if (!canDelete.value || !item.editable) return
        const records = filteredRecords.value
        editedIndex.value = records.indexOf(item)
        editedItem.value = { ...item }
        dialogDelete.value = true
    }

    // No close-time reset: addItem/editItem/deleteItem fully set editedItem/editedIndex
    // before opening, so resetting here is unnecessary. A deferred reset (to avoid the
    // close-animation flicker) would also race the next dialog open and clobber its state.
    function closeEdit(): void {
        dialogEdit.value = false
    }

    function closeDelete(): void {
        dialogDelete.value = false
    }

    // Persists the form. Returns true on success so the unsaved-changes guard can
    // decide whether to close the dialog (it closes only on a successful save).
    async function persist(): Promise<boolean> {
        if (!canSave.value) return false
        const { valid } = (await formRef.value?.validate()) as FormValidationResult
        if (!valid) {
            return false
        }

        saving.value = true
        try {
            // Send only editable fields. On create, omit id entirely so the backend
            // assigns a real auto-increment id; sending id (e.g. -1) inserts a row with
            // that id, which the delete route (/<int>) can then never match -> 404.
            const payload = {
                display_name: editedItem.value.display_name,
                description: editedItem.value.description,
                color: editedItem.value.color,
                icon: editedItem.value.icon,
                editable: editedItem.value.editable
            }
            if (editedIndex.value > -1) {
                await updateStateDefinition({ ...payload, id: editedItem.value.id })
            } else {
                await createNewStateDefinition(payload)
            }
            await configStore.loadStateDefinitions({ search: '' })
            return true
        } catch (error) {
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'error', loc: 'common.error_saving' }
                })
            )
            return false
        } finally {
            saving.value = false
        }
    }

    // Unsaved-changes guard. capture() snapshots the freshly-loaded form as the clean
    // baseline on open; requestClose() shows the prompt only when real edits exist.
    // Without capture() the baseline stays null and isDirty() always returns false, so
    // the prompt never shows — even after the user edits fields then clicks cancel.
    const { confirmVisible, capture, requestClose, continueEditing, saveAndClose, discardAndClose } = useUnsavedChanges({
        getState: () => editedItem.value,
        save: persist,
        close: closeEdit
    })

    watch(
        () => dialogEdit.value,
        (newVal: boolean) => {
            if (!newVal) {
                saving.value = false
            } else {
                // Snapshot the form as the clean baseline for dirty-tracking.
                capture()
            }
        }
    )

    async function deleteRecord(): Promise<void> {
        if (!canDelete.value || !editedItem.value.editable) {
            closeDelete()
            return
        }

        try {
            await deleteStateDefinition(editedItem.value)
            await configStore.loadStateDefinitions({ search: '' })
            closeDelete()
        } catch (error) {
            console.error('Error deleting state:', error)
            notifyDeleteError(error, { inUse: 'workflow.states.removed_error' })
        }
    }

    onMounted(() => {
        if (checkPermission('CONFIG_WORKFLOW_ACCESS')) {
            configStore.loadStateDefinitions({ search: '' })
        }
    })
</script>
