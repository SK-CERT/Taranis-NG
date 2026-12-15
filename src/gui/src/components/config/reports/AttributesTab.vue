<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <ToolbarFilter
            v-model:search="search"
            :total-count="configStore.attributes.total_count"
            total-count-title="reports.attributes.total_count"
        >
            <template #addbutton>
                <NewAttribute
                    :edit-item="editItem"
                    @saved="handleSaved"
                />
            </template>
        </ToolbarFilter>

        <v-card class="config-table-card">
            <v-data-table
                :headers="headers"
                :items="configStore.attributes.items"
                :items-per-page="-1"
                :search="search"
                :row-props="editRowProps"
                :loading="loading"
                item-key="id"
                density="compact"
                class="config-table"
            >
                <template #item.name="{ item }">
                    <v-icon
                        :icon="typeIcon(asAttributeItem(item).type)"
                        size="small"
                        class="me-2 text-medium-emphasis"
                    />
                    <strong>{{ asAttributeItem(item).name }}</strong>
                </template>

                <template #item.actions="{ item }">
                    <ActionButton
                        action="edit"
                        :title="t('common.edit')"
                        class="me-1"
                        @click="handleEdit(asAttributeItem(item))"
                    />
                    <ActionButton
                        v-if="canDelete"
                        action="delete"
                        :title="t('common.delete')"
                        @click="handleDelete(asAttributeItem(item))"
                    />
                </template>
            </v-data-table>
        </v-card>
    </v-container>
</template>

<script setup lang="ts">
    import { computed, ref, onMounted, nextTick } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useConfigStore } from '@/stores/config'
    import { deleteAttribute } from '@/api/config'
    import { ICONS } from '@/config/ui-constants'
    import NewAttribute from '@/components/config/reports/NewAttribute.vue'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import { useAuth } from '@/composables/useAuth'
    import { notifyDeleteError } from '@/utils/deleteError'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'

    // Representative icon per attribute type.
    const TYPE_ICONS: Record<string, string> = {
        STRING: 'mdi-format-text',
        NUMBER: 'mdi-numeric',
        BOOLEAN: 'mdi-toggle-switch-outline',
        DATE: 'mdi-calendar',
        TIME: 'mdi-clock-outline',
        DATE_TIME: 'mdi-calendar-clock',
        TEXT: 'mdi-text-long',
        RICH_TEXT: 'mdi-text-box-outline',
        ENUM: 'mdi-format-list-bulleted',
        RADIO: 'mdi-radiobox-marked',
        MULTI_CHOICE: 'mdi-checkbox-multiple-marked-outline',
        CVSS: 'mdi-calculator',
        CPE: 'mdi-laptop',
        CVE: 'mdi-bug-outline',
        CWE: 'mdi-shield-alert-outline',
        TLP: 'mdi-traffic-light',
        ATTACHMENT: 'mdi-paperclip',
        AFFECTED: 'mdi-package-variant-closed',
        CREDIT: 'mdi-account-star-outline',
        TIMELINE: 'mdi-timeline-clock-outline',
        RELATIONSHIP: 'mdi-link-variant',
        REFERENCE: 'mdi-bookmark-outline',
        JSON: 'mdi-code-json'
    }
    const typeIcon = (type?: string): string => (type && TYPE_ICONS[type]) || ICONS.FILE_DOCUMENT

    type AttributeItem = {
        id: string | number
        name?: string
        description?: string
        type?: string
        [key: string]: unknown
    }

    const { t } = useI18n()
    const configStore = useConfigStore()
    const { checkPermission } = useAuth()
    const canDelete = computed(() => checkPermission('CONFIG_ATTRIBUTE_DELETE'))
    const canUpdate = computed(() => checkPermission('CONFIG_ATTRIBUTE_UPDATE'))

    const search = ref('')
    const loading = ref(false)
    const editItem = ref<AttributeItem | null>(null)

    const headers = computed(() => [
        { title: t('reports.attributes.name'), key: 'name' },
        { title: t('reports.attributes.type'), key: 'type' },
        { title: t('reports.attributes.description'), key: 'description' },
        {
            title: t('settings.actions'),
            key: 'actions',
            sortable: false,
            align: 'end' as const,
            cellProps: { class: 'config-table__actions' }
        }
    ])

    const asAttributeItem = (item: unknown): AttributeItem => item as AttributeItem

    const loadData = async (): Promise<void> => {
        loading.value = true
        try {
            await configStore.loadAttributes({ search: '' })
        } catch (error) {
            console.error('Error loading attributes:', error)
        } finally {
            loading.value = false
        }
    }

    const handleEdit = async (item: AttributeItem): Promise<void> => {
        // Reset first so re-selecting the same row reopens the dialog.
        editItem.value = null
        await nextTick()
        editItem.value = item
    }

    function editRowProps({ item }: { item: unknown }) {
        if (!canUpdate.value) return {}
        return {
            onClick: (event: MouseEvent) => {
                if (shouldOpenOnRowClick(event)) handleEdit(asAttributeItem(item))
            }
        }
    }

    const handleDelete = async (item: AttributeItem): Promise<void> => {
        if (!canDelete.value) return
        try {
            await deleteAttribute(item)
            await loadData()
        } catch (error) {
            console.error('Error deleting attribute:', error)
            // The backend refuses to delete an attribute that report types still build fields
            // on, and names them. Say so instead of leaving the row silently undeleted.
            const data = (error as { response?: { data?: { report_types?: string[]; error?: string } } })?.response?.data
            if (data?.report_types?.length) {
                const detail = { type: 'error', loc: 'reports.attributes.in_use', params: { types: data.report_types.join(', ') } }
                window.dispatchEvent(new CustomEvent('notification', { detail }))
            } else {
                notifyDeleteError(error, { inUse: 'attribute.removed_error' })
            }
        }
    }

    const handleSaved = (): void => {
        editItem.value = null
        loadData()
    }

    onMounted(loadData)
</script>
