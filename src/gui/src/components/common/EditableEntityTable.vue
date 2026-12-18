<template>
    <ToolbarFilter
        v-if="listToolbar"
        v-model:search="search"
        :total-count="server ? itemsLength : rows.length"
    >
        <template #addbutton>
            <AddNewButton
                :show="canAdd"
                :label="addButtonLabel"
                @click="openDialog()"
            />
        </template>
    </ToolbarFilter>

    <v-card
        :variant="listToolbar ? 'flat' : 'outlined'"
        :class="listToolbar ? 'config-table-card' : 'editable-entity-table mt-2 mb-4'"
    >
        <v-card-title
            v-if="!listToolbar"
            class="editable-entity-table__title text-subtitle-1 d-flex align-center"
        >
            <span>{{ title }}</span>
            <v-spacer />
            <SearchField
                v-if="searchable"
                v-model="search"
                :width="350"
                :disabled="disabled"
                class="flex-grow-0"
                bg-color="surface"
            />
            <div
                v-if="canAdd"
                class="ms-3"
            >
                <AddNewButton
                    :label="addButtonLabel"
                    @click="openDialog()"
                />
            </div>
        </v-card-title>

        <component
            :is="server ? 'v-data-table-server' : 'v-data-table'"
            v-bind="tableProps"
            density="compact"
            :class="listToolbar ? 'config-table' : 'editable-entity-table__table'"
            @update:options="(o: TableOptions) => emit('update:options', o)"
        >
            <!-- Forward any cell/template slots the caller defined (e.g. #item.name). -->
            <template
                v-for="name in passthroughSlots"
                #[name]="slotData"
            >
                <slot
                    :name="name"
                    v-bind="slotData"
                />
            </template>

            <template #item.actions="{ item, index }">
                <ActionButton
                    v-if="reorderable && canEdit"
                    icon="mdi-arrow-up-bold"
                    :title="t('common.up')"
                    :disabled="rowActionsDisabled"
                    @click="move(index, -1)"
                />
                <ActionButton
                    v-if="reorderable && canEdit"
                    icon="mdi-arrow-down-bold"
                    :title="t('common.down')"
                    :disabled="rowActionsDisabled"
                    @click="move(index, 1)"
                />
                <ActionButton
                    v-if="canEdit"
                    action="edit"
                    :title="t('common.edit')"
                    :disabled="rowActionsDisabled"
                    class="me-1"
                    @click="openDialog(item as Row)"
                />
                <ActionButton
                    v-if="canDelete"
                    action="delete"
                    :title="t('common.delete')"
                    :disabled="rowActionsDisabled"
                    @click="remove(item as Row, index)"
                />
            </template>

            <template #no-data>
                <div class="text-center pa-4 text-grey">
                    {{ noDataText || t('common.no_data') }}
                </div>
            </template>
        </component>
    </v-card>

    <!-- Add / edit dialog -->
    <v-dialog
        v-model="dialog"
        :max-width="dialogMaxWidth"
        persistent
        scrollable
        @keydown.esc.stop="requestClose"
    >
        <v-card>
            <DialogToolbar
                :title="editedIndex === -1 ? addTitle : editTitle"
                :saving="saving"
                :save-disabled="saveDisabled"
                :show-save="editedIndex === -1 ? canAdd : canEdit"
                @cancel="requestClose"
                @save="save"
            />
            <v-card-text>
                <v-form
                    ref="formRef"
                    :disabled="editedIndex === -1 ? !canAdd : !canEdit"
                    @submit.prevent="save"
                >
                    <!-- Caller supplies the edit fields, bound to the working copy. -->
                    <slot
                        name="form"
                        :item="editedItem"
                        :is-new="editedIndex === -1"
                    />
                </v-form>
            </v-card-text>
        </v-card>

        <UnsavedChangesDialog
            v-model="confirmVisible"
            @continue="continueEditing"
            @save="confirmSaveAndClose"
            @discard="discardAndClose"
        />
    </v-dialog>
</template>

<script setup lang="ts" generic="Row extends Record<string, unknown>">
    import { ref, computed, useSlots, type Ref } from 'vue'
    import { useI18n } from 'vue-i18n'
    import DialogToolbar from '@/components/common/dialogs/DialogToolbar.vue'
    import UnsavedChangesDialog from '@/components/common/dialogs/UnsavedChangesDialog.vue'
    import { useUnsavedChanges } from '@/composables/useUnsavedChanges'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import AddNewButton from '@/components/common/buttons/AddNewButton.vue'
    import SearchField from '@/components/common/SearchField.vue'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'

    type TableHeader = {
        title: string
        key: string
        sortable?: boolean
        align?: 'start' | 'end' | 'center'
        width?: string
    }

    type TableOptions = {
        page: number
        itemsPerPage: number
        [key: string]: unknown
    }

    const props = withDefaults(
        defineProps<{
            title: string
            headers: TableHeader[]
            /** Factory for a blank row used by "Add new". */
            defaultItem: () => Row
            addTitle: string
            editTitle: string
            addButtonLabel?: string
            dialogMaxWidth?: string | number
            disabled?: boolean
            /** Fine-grained row permissions; `disabled` still overrides all three. */
            allowAdd?: boolean
            allowEdit?: boolean
            allowDelete?: boolean
            /** Temporarily disable existing-row controls while keeping the Add button usable. */
            rowActionsDisabled?: boolean
            reorderable?: boolean
            searchable?: boolean
            /** Use the configuration toolbar and card for a top-level settings list. */
            listToolbar?: boolean
            /** Let the caller save and delete while using a locally filtered table. */
            managed?: boolean
            noDataText?: string
            /** Disable the dialog's Save button (e.g. a required selection is empty). */
            saveDisabled?: boolean
            /** Spinner on the dialog Save button while the caller persists. */
            saving?: boolean
            // --- server / controlled mode ---
            server?: boolean
            items?: Row[]
            itemsLength?: number
            loading?: boolean
            itemsPerPageOptions?: number[]
        }>(),
        {
            addButtonLabel: 'common.add_btn',
            dialogMaxWidth: 600,
            disabled: false,
            allowAdd: true,
            allowEdit: true,
            allowDelete: true,
            rowActionsDisabled: false,
            reorderable: false,
            searchable: false,
            listToolbar: false,
            managed: false,
            noDataText: '',
            saveDisabled: false,
            saving: false,
            server: false,
            itemsLength: 0,
            loading: false,
            itemsPerPageOptions: () => [25, 50, 100]
        }
    )

    const emit = defineEmits<{
        (e: 'update:options', options: TableOptions): void
        // Controlled mode: caller persists the row and closes the dialog (via v-model:dialog).
        (e: 'save', item: Row, ctx: { isNew: boolean }): void
        (e: 'delete', item: Row, index: number): void
    }>()

    // Local table rows. Ignored when `server` is set.
    const model = defineModel<Row[]>({ default: () => [] })
    // Dialog open state; callers may bind it (v-model:dialog) to close after async save.
    const dialog = defineModel<boolean>('dialog', { default: false })
    // Search text; client-filtered in uncontrolled mode, emitted for the caller in server mode.
    const search = defineModel<string>('search', { default: '' })
    const page = defineModel<number>('page', { default: 1 })
    const itemsPerPage = defineModel<number>('itemsPerPage', { default: 25 })

    const { t } = useI18n()
    const slots = useSlots()

    const formRef = ref<{ validate: () => Promise<{ valid: boolean }>; resetValidation?: () => void } | null>(null)
    const editedIndex = ref(-1)
    const editedItem = ref(props.defaultItem()) as Ref<Row>

    const rows = computed<Row[]>(() => (props.server ? (props.items ?? []) : model.value))
    const managedWrites = computed(() => props.server || props.managed)
    const canAdd = computed(() => !props.disabled && props.allowAdd)
    const canEdit = computed(() => !props.disabled && props.allowEdit)
    const canDelete = computed(() => !props.disabled && props.allowDelete)

    // Forward every "item.*"/cell slot the caller passes, except the actions column
    // (which this component renders) and the form slot (used by the dialog).
    const passthroughSlots = computed(() =>
        Object.keys(slots).filter((name) => name !== 'item.actions' && name !== 'form' && name !== 'no-data')
    )

    const tableProps = computed(() => {
        const base: Record<string, unknown> = {
            headers: props.listToolbar
                ? props.headers.map((header) =>
                      header.key === 'actions' ? { ...header, align: 'end', cellProps: { class: 'config-table__actions' } } : header
                  )
                : props.headers,
            items: rows.value,
            loading: props.loading,
            rowProps: canEdit.value && !props.rowActionsDisabled ? editRowProps : undefined
        }
        if (props.server) {
            base['itemsLength'] = props.itemsLength
            base['page'] = page.value
            base['onUpdate:page'] = (v: number) => (page.value = v)
            base['itemsPerPage'] = itemsPerPage.value
            base['onUpdate:itemsPerPage'] = (v: number) => (itemsPerPage.value = v)
            base['itemsPerPageOptions'] = props.itemsPerPageOptions
        } else {
            base['itemsPerPage'] = -1
            base['hideDefaultFooter'] = true
            if (props.searchable || props.listToolbar) {
                base['search'] = search.value
            }
        }
        return base
    })

    function editRowProps({ item }: { item: Row }): Record<string, unknown> {
        return {
            onClick: (event: MouseEvent) => {
                if (shouldOpenOnRowClick(event)) openDialog(item)
            }
        }
    }

    const openDialog = (item?: Row): void => {
        if (item ? !canEdit.value || props.rowActionsDisabled : !canAdd.value) return
        // The displayed index can change when the table is searched or sorted.
        const index = item ? rows.value.indexOf(item) : -1
        if (item && index < 0) return
        editedIndex.value = index
        editedItem.value = item ? ({ ...item } as Row) : props.defaultItem()
        formRef.value?.resetValidation?.()
        // Snapshot the freshly-loaded working copy as the clean baseline for dirty-tracking.
        capture()
        dialog.value = true
    }

    // Managed saves leave the dialog open until the caller finishes persisting the row.
    const { confirmVisible, capture, requestClose, continueEditing, discardAndClose } = useUnsavedChanges({
        getState: () => editedItem.value,
        close: () => {
            dialog.value = false
        }
    })

    const confirmSaveAndClose = async (): Promise<void> => {
        confirmVisible.value = false
        await save()
    }

    const save = async (): Promise<void> => {
        if (props.saving || props.saveDisabled) return
        if (editedIndex.value === -1 ? !canAdd.value : !canEdit.value) return
        const result = await formRef.value?.validate()
        if (result && !result.valid) {
            return
        }
        const isNew = editedIndex.value === -1

        if (managedWrites.value) {
            // Caller persists and closes the dialog.
            emit('save', editedItem.value, { isNew })
            return
        }

        const list = [...model.value]
        if (isNew) {
            list.push({ ...editedItem.value })
        } else {
            list[editedIndex.value] = { ...editedItem.value }
        }
        model.value = list
        emit('save', editedItem.value, { isNew })
        dialog.value = false
    }

    const remove = (item: Row, index: number): void => {
        if (!canDelete.value || props.rowActionsDisabled) return
        if (managedWrites.value) {
            emit('delete', item, index)
            return
        }
        const list = [...model.value]
        list.splice(index, 1)
        model.value = list
        emit('delete', item, index)
    }

    const move = (index: number, offset: number): void => {
        if (!canEdit.value || props.rowActionsDisabled) return
        const target = index + offset
        const list = [...model.value]
        if (target < 0 || target >= list.length) {
            return
        }
        const [moved] = list.splice(index, 1)
        if (!moved) {
            return
        }
        list.splice(target, 0, moved)
        model.value = list
    }
</script>

<style scoped>
    .editable-entity-table {
        overflow: hidden;
        border: 1px solid rgb(var(--v-theme-outline));
        border-radius: 4px;
        box-shadow: none;
    }

    .editable-entity-table__title {
        min-height: 48px;
        padding: 0.4rem 0.65rem;
        border-bottom: 1px solid rgb(var(--v-theme-outline));
        color: rgb(var(--v-theme-primary));
        background: var(--filter-controls-bg);
    }

    .editable-entity-table__table :deep(.v-data-table__th) {
        height: 36px !important;
        padding-inline: 10px !important;
        background: var(--filter-controls-bg);
    }

    .editable-entity-table__table :deep(.v-data-table__td) {
        height: 40px !important;
        padding: 4px 10px !important;
        background: var(--review-list-row);
    }

    .editable-entity-table__table :deep(tbody tr:hover .v-data-table__td) {
        background: var(--review-list-row-hover);
    }

    .editable-entity-table__table :deep(.v-btn--icon) {
        width: 30px !important;
        height: 30px !important;
        min-width: 30px !important;
    }
</style>
