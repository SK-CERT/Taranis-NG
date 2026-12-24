<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <ToolbarFilter
            v-model:search="search"
            :total-count="configStore.dataProviders.total_count"
            total-count-title="data_providers.data.total_count"
        >
            <template #addbutton>
                <NewDataProvider
                    :edit-item="editItem"
                    @saved="handleSaved"
                    @update:model-value="onDialogChange"
                />
            </template>
        </ToolbarFilter>

        <v-card class="config-table-card">
            <v-data-table
                :headers="headers"
                :items="configStore.dataProviders.items"
                :items-per-page="-1"
                :search="search"
                :row-props="editRowProps"
                item-key="id"
                density="compact"
                class="config-table"
            >
                <template #item.name="{ item }">
                    <strong
                        ><bdi dir="auto">{{ asDataProviderItem(item).name }}</bdi></strong
                    >
                </template>

                <template #item.api_key="{ item }">
                    {{ asDataProviderItem(item).api_key_set ? '••••••••' : '' }}
                </template>

                <template #item.sync_status="{ item }">
                    <template v-if="asDataProviderItem(item).api_type === 'GCVE'">
                        <v-chip
                            size="small"
                            :color="gcveEnabled(asDataProviderItem(item)) ? 'success' : 'default'"
                            variant="tonal"
                            data-test="gcve-sync-state"
                        >
                            {{ gcveEnabled(asDataProviderItem(item)) ? t('data_providers.gcve.on') : t('data_providers.gcve.off') }}
                        </v-chip>
                        <div
                            v-if="lastSync(asDataProviderItem(item))"
                            class="text-body-small text-grey"
                        >
                            <bdi dir="auto">{{ formatUpdatedAt(lastSync(asDataProviderItem(item))) }}</bdi>
                        </div>
                        <v-icon
                            v-if="syncErrors(asDataProviderItem(item)) > 0"
                            color="error"
                            size="small"
                            :title="t('data_providers.gcve.sync_errors', { count: syncErrors(asDataProviderItem(item)) })"
                            >mdi-alert-circle</v-icon
                        >
                    </template>
                </template>

                <template #item.updated_at="{ item }">
                    <bdi dir="auto">{{ formatUpdatedAt(asDataProviderItem(item).updated_at) }}</bdi>
                </template>

                <template #item.actions="{ item }">
                    <ActionButton
                        action="edit"
                        :title="t('common.edit')"
                        class="me-1"
                        @click="handleEdit(asDataProviderItem(item))"
                    />
                    <ActionButton
                        v-if="canDelete"
                        action="delete"
                        :title="t('common.delete')"
                        @click="handleDelete(asDataProviderItem(item))"
                    />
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
    import { useI18n } from 'vue-i18n'
    import { useConfigStore } from '@/stores/config'
    import { deleteDataProvider } from '@/api/config'
    import NewDataProvider from '@/components/config/data-providers/NewDataProvider.vue'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import { useAuth } from '@/composables/useAuth'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import { notifyDeleteError } from '@/utils/deleteError'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'

    type HeaderEntry = {
        title: string
        key: string
        sortable?: boolean
        align?: 'end'
        cellProps?: { class: string }
    }

    type DataProviderItem = {
        id: string | number
        name?: string
        api_type?: string
        api_url?: string
        api_key?: string
        api_key_set?: boolean
        user_agent?: string
        web_url?: string
        updated_by?: string
        updated_at?: string
        [key: string]: unknown
    }

    const { t } = useI18n()
    const { formatDateTime } = useLocaleFormatters()
    const configStore = useConfigStore()
    const { checkPermission } = useAuth()
    const canUpdate = computed(() => checkPermission('CONFIG_DATA_PROVIDER_UPDATE'))
    const canDelete = computed(() => checkPermission('CONFIG_DATA_PROVIDER_DELETE'))

    const search = ref('')
    const editItem = ref<DataProviderItem | null>(null)
    const deleteDialog = ref(false)
    const itemToDelete = ref<DataProviderItem | null>(null)

    const headers: HeaderEntry[] = [
        { title: t('data_providers.data.name'), key: 'name' },
        { title: t('data_providers.data.api_type'), key: 'api_type' },
        { title: t('data_providers.data.api_url'), key: 'api_url' },
        { title: t('settings.api_key'), key: 'api_key', sortable: false },
        { title: t('data_providers.data.user_agent'), key: 'user_agent' },
        { title: t('data_providers.data.web_url'), key: 'web_url' },
        { title: t('data_providers.gcve.sync_column'), key: 'sync_status', sortable: false },
        { title: t('settings.updated_by'), key: 'updated_by' },
        { title: t('settings.updated_at'), key: 'updated_at', sortable: false },
        { title: t('settings.actions'), key: 'actions', sortable: false, align: 'end', cellProps: { class: 'config-table__actions' } }
    ]

    const asDataProviderItem = (item: unknown): DataProviderItem => item as DataProviderItem

    // The GCVE provider is the one that runs on its own; the table says whether it does.
    const gcveEnabled = (item: DataProviderItem): boolean => Boolean((item['config'] as { enabled?: boolean } | null)?.enabled)
    const lastSync = (item: DataProviderItem): string =>
        String(((item['sync_status'] as { last_success_at?: string } | null) ?? {}).last_success_at ?? '')
    const syncErrors = (item: DataProviderItem): number =>
        (((item['sync_status'] as { errors?: unknown[] } | null) ?? {}).errors ?? []).length

    const formatUpdatedAt = (value: unknown): string => {
        if (typeof value !== 'string' && typeof value !== 'number') return ''
        const rawValue = String(value).trim()
        return rawValue ? formatDateTime(value) || rawValue : ''
    }

    const loadData = async (): Promise<void> => {
        try {
            await configStore.loadDataProviders({ search: search.value })
        } catch (error) {
            console.error('Error loading data providers:', error)
        }
    }

    const handleEdit = (item: DataProviderItem): void => {
        // Setting editItem triggers NewDataProvider's watcher to open its dialog in edit mode.
        editItem.value = item
    }

    function editRowProps({ item }: { item: unknown }) {
        if (!canUpdate.value) return {}
        return {
            onClick: (event: MouseEvent) => {
                if (shouldOpenOnRowClick(event)) handleEdit(asDataProviderItem(item))
            }
        }
    }

    const handleDelete = (item: DataProviderItem): void => {
        if (!canDelete.value) return
        itemToDelete.value = item
        deleteDialog.value = true
    }

    const confirmDelete = async (): Promise<void> => {
        if (!canDelete.value || !itemToDelete.value) {
            return
        }
        try {
            await deleteDataProvider(itemToDelete.value)
            await loadData()
        } catch (error) {
            console.error('Error deleting data provider:', error)
            notifyDeleteError(error, { inUse: 'data_providers.data.removed_error' })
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
