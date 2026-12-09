<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <ToolbarFilter
            v-model:search="search"
            :total-count="configStore.acls.total_count"
            total-count-title="access_management.acls.total_count"
        >
            <template #addbutton>
                <NewACL
                    :edit-item="editItem"
                    @saved="handleSaved"
                    @update:model-value="onDialogChange"
                />
            </template>
        </ToolbarFilter>

        <v-card class="config-table-card">
            <v-data-table
                class="config-table"
                density="compact"
                :headers="headers"
                :aria-busy="loading"
                :items="configStore.acls.items"
                :items-per-page="-1"
                :search="search"
                item-key="id"
                v-on="canUpdate ? { 'click:row': handleRowEdit } : {}"
            >
                <template
                    v-if="loading"
                    #body
                >
                    <TableSkeletonRows
                        :columns="headers"
                        :cells="{
                            name: { width: 130 },
                            description: { width: 260 },
                            item_type: { width: 100 },
                            actions: { type: 'actions', width: 60 }
                        }"
                        :action-count="2"
                    />
                </template>
                <template #item.name="{ item }">
                    <strong>{{ asACLItem(item).name }}</strong>
                </template>

                <template #item.description="{ item }">
                    {{ asACLItem(item).description }}
                </template>

                <template #item.item_type="{ item }">
                    {{ aclItemTypeLabel(asACLItem(item).item_type) }}
                </template>

                <template #item.actions="{ item }">
                    <div class="d-inline-flex flex-nowrap">
                        <ActionButton
                            action="edit"
                            :title="t('common.edit')"
                            class="me-1"
                            @click="handleEdit(asACLItem(item))"
                        />
                        <ActionButton
                            v-if="canDelete"
                            action="delete"
                            :title="t('common.delete')"
                            @click="handleDelete(asACLItem(item))"
                        />
                    </div>
                </template>
            </v-data-table>
        </v-card>

        <ConfirmationDialog
            v-model="deleteDialog"
            :message="itemToDelete?.name || ''"
            @confirm="confirmDelete"
        />
    </v-container>
</template>

<script setup lang="ts">
    import { computed, ref, onMounted } from 'vue'
    import TableSkeletonRows from '@/components/common/TableSkeletonRows.vue'
    import { useI18n } from 'vue-i18n'
    import { useConfigStore } from '@/stores/config'
    import { deleteACLEntry } from '@/api/config'
    import NewACL from '@/components/config/access-management/NewACL.vue'
    import { aclItemTypeLabel } from '@/components/config/access-management/aclItemTypes'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import { useAuth } from '@/composables/useAuth'
    import { notifyDeleteError } from '@/utils/deleteError'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'

    type HeaderEntry = {
        title: string
        key: string
        sortable?: boolean
        align?: 'start' | 'end' | 'center'
    }

    type ACLItem = {
        id: string | number
        name?: string
        description?: string
        item_type?: string
        [key: string]: unknown
    }

    const { t } = useI18n()
    const configStore = useConfigStore()
    const { checkPermission } = useAuth()
    const canUpdate = computed(() => checkPermission('CONFIG_ACL_UPDATE'))
    const canDelete = computed(() => checkPermission('CONFIG_ACL_DELETE'))

    const search = ref('')
    const editItem = ref<ACLItem | null>(null)
    const deleteDialog = ref(false)
    const itemToDelete = ref<ACLItem | null>(null)

    const headers: HeaderEntry[] = [
        { title: t('access_management.acls.name'), key: 'name' },
        { title: t('access_management.acls.description'), key: 'description' },
        { title: t('access_management.acls.item_type'), key: 'item_type' },
        { title: t('settings.actions'), key: 'actions', sortable: false, align: 'end' }
    ]

    const asACLItem = (item: unknown): ACLItem => item as ACLItem

    const loading = ref(true)
    let pendingLoads = 0

    const loadData = async (): Promise<void> => {
        pendingLoads++
        loading.value = true
        try {
            await configStore.loadACLEntries({ search: search.value })
        } catch (error) {
            console.error('Error loading ACL entries:', error)
        } finally {
            pendingLoads--
            loading.value = pendingLoads > 0
        }
    }

    const handleRowEdit = (event: MouseEvent, { item }: { item: ACLItem }): void => {
        if (shouldOpenOnRowClick(event)) handleEdit(item)
    }

    const handleEdit = (item: ACLItem): void => {
        // Setting editItem triggers NewACL's watcher to open its dialog in edit mode.
        editItem.value = item
    }

    const handleDelete = (item: ACLItem): void => {
        if (!canDelete.value) return
        itemToDelete.value = item
        deleteDialog.value = true
    }

    const confirmDelete = async (): Promise<void> => {
        if (!canDelete.value || !itemToDelete.value) {
            return
        }
        try {
            await deleteACLEntry(itemToDelete.value)
            await loadData()
        } catch (error) {
            console.error('Error deleting ACL entry:', error)
            notifyDeleteError(error, { inUse: 'access_management.acls.removed_error' })
        } finally {
            itemToDelete.value = null
        }
    }

    const handleSaved = (): void => {
        editItem.value = null
        loadData()
    }

    // Reset editItem when the dialog closes so the same row can be edited again,
    // and so the Add New button opens a blank form.
    const onDialogChange = (open: boolean): void => {
        if (!open) {
            editItem.value = null
        }
    }

    onMounted(() => {
        loadData()
    })
</script>
