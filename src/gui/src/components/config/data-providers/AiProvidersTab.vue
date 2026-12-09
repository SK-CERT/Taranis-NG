<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <ToolbarFilter
            v-model:search="search"
            :total-count="configStore.aiProviders.total_count"
        >
            <template #addbutton>
                <NewAiProvider
                    :edit-item="editItem"
                    @saved="handleSaved"
                    @update:model-value="onDialogChange"
                />
            </template>
        </ToolbarFilter>

        <v-card class="config-table-card">
            <v-data-table
                :headers="headers"
                :items="configStore.aiProviders.items"
                :items-per-page="-1"
                :search="search"
                :row-props="editRowProps"
                item-key="id"
                density="compact"
                class="config-table"
            >
                <template #item.name="{ item }">
                    <strong
                        ><bdi dir="auto">{{ asAiProviderItem(item).name }}</bdi></strong
                    >
                </template>

                <template #item.api_type="{ item }">
                    <v-chip size="small">
                        {{ asAiProviderItem(item).api_type }}
                    </v-chip>
                </template>

                <template #item.model="{ item }">
                    {{ asAiProviderItem(item).model }}
                </template>

                <template #item.api_key="{ item }">
                    {{ asAiProviderItem(item).api_key_set ? '••••••••' : '-' }}
                </template>

                <template #item.updated_at="{ item }">
                    <bdi dir="auto">{{ formatUpdatedAt(asAiProviderItem(item).updated_at) }}</bdi>
                </template>

                <template #item.actions="{ item }">
                    <ActionButton
                        action="edit"
                        :title="t('common.edit')"
                        class="me-1"
                        @click="handleEdit(asAiProviderItem(item))"
                    />
                    <ActionButton
                        v-if="canDelete"
                        action="delete"
                        :title="t('common.delete')"
                        @click="handleDelete(asAiProviderItem(item))"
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
    import { deleteAiProvider } from '@/api/config'
    import NewAiProvider from '@/components/config/data-providers/NewAiProvider.vue'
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

    type AiProviderItem = {
        id: string | number
        name?: string
        api_type?: string
        model?: string
        api_key?: string
        api_key_set?: boolean
        updated_by?: string
        updated_at?: string
        [key: string]: unknown
    }

    const { t } = useI18n()
    const { formatDateTime } = useLocaleFormatters()
    const configStore = useConfigStore()
    const { checkPermission } = useAuth()
    const canUpdate = computed(() => checkPermission('CONFIG_AI_UPDATE'))
    const canDelete = computed(() => checkPermission('CONFIG_AI_DELETE'))

    const search = ref('')
    const editItem = ref<AiProviderItem | null>(null)
    const deleteDialog = ref(false)
    const itemToDelete = ref<AiProviderItem | null>(null)

    const headers: HeaderEntry[] = [
        { title: t('data_providers.ai.name'), key: 'name' },
        { title: t('data_providers.ai.api_type'), key: 'api_type' },
        { title: t('data_providers.ai.model'), key: 'model' },
        { title: t('settings.api_key'), key: 'api_key', sortable: false },
        { title: t('settings.updated_by'), key: 'updated_by' },
        { title: t('settings.updated_at'), key: 'updated_at', sortable: false },
        { title: t('settings.actions'), key: 'actions', sortable: false, align: 'end', cellProps: { class: 'config-table__actions' } }
    ]

    const asAiProviderItem = (item: unknown): AiProviderItem => item as AiProviderItem

    const formatUpdatedAt = (value: unknown): string => {
        if (typeof value !== 'string' && typeof value !== 'number') return ''
        const rawValue = String(value).trim()
        return rawValue ? formatDateTime(value) || rawValue : ''
    }

    const loadData = async (): Promise<void> => {
        try {
            await configStore.loadAiProviders({ search: search.value })
        } catch (error) {
            console.error('Error loading AI providers:', error)
        }
    }

    const handleEdit = (item: AiProviderItem): void => {
        // Setting editItem triggers NewAiProvider's watcher to open its dialog in edit mode.
        editItem.value = item
    }

    function editRowProps({ item }: { item: unknown }) {
        if (!canUpdate.value) return {}
        return {
            onClick: (event: MouseEvent) => {
                if (shouldOpenOnRowClick(event)) handleEdit(asAiProviderItem(item))
            }
        }
    }

    const handleDelete = (item: AiProviderItem): void => {
        if (!canDelete.value) return
        itemToDelete.value = item
        deleteDialog.value = true
    }

    const confirmDelete = async (): Promise<void> => {
        if (!canDelete.value || !itemToDelete.value) {
            return
        }
        try {
            await deleteAiProvider(itemToDelete.value)
            await loadData()
        } catch (error) {
            console.error('Error deleting AI provider:', error)
            notifyDeleteError(error, { inUse: 'data_providers.ai.removed_error' })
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
