<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <!-- Toolbar -->
        <ToolbarFilter
            :total-count="configStore.osintSourceGroups.total_count"
            total-count-title="collectors.groups.total_count"
            @update-filter="handleFilterUpdate"
        >
            <template #addbutton>
                <NewOSINTSourceGroup
                    :edit-item="editItem"
                    @saved="handleSaved"
                />
            </template>
        </ToolbarFilter>

        <v-card class="config-table-card">
            <v-table
                class="config-table"
                density="compact"
                :aria-label="t('nav_menu.osint_source_groups')"
                :aria-busy="loading"
            >
                <thead>
                    <tr>
                        <th scope="col">{{ t('collectors.groups.name') }}</th>
                        <th scope="col">{{ t('collectors.groups.description') }}</th>
                        <th
                            scope="col"
                            class="config-table__actions"
                        >
                            {{ t('common.actions') }}
                        </th>
                    </tr>
                </thead>
                <tbody>
                    <tr v-if="loading">
                        <td colspan="3">
                            <v-progress-linear
                                color="primary"
                                indeterminate
                            />
                        </td>
                    </tr>
                    <tr
                        v-for="group in groupItems"
                        :key="group.id"
                        class="cursor-pointer"
                        @click="shouldOpenOnRowClick($event) && openGroup(group)"
                    >
                        <td class="text-break">
                            <bdi dir="auto">{{ group.name }}</bdi>
                        </td>
                        <td class="text-break">
                            <bdi dir="auto">{{ group.description || '—' }}</bdi>
                        </td>
                        <td
                            class="config-table__actions"
                            @click.stop
                        >
                            <ActionButton
                                v-if="canUpdate && !group.default"
                                action="edit"
                                @click="openGroup(group)"
                            />
                            <ActionButton
                                v-else
                                icon="mdi-eye-outline"
                                :title="t('common.details')"
                                @click="openGroup(group)"
                            />
                            <ActionButton
                                v-if="canDelete"
                                action="delete"
                                :disabled="group.default === true"
                                @click="askDelete(group)"
                            />
                        </td>
                    </tr>
                    <tr v-if="!loading && !groupItems.length">
                        <td
                            colspan="3"
                            class="text-center text-medium-emphasis"
                        >
                            {{ t('common.no_data') }}
                        </td>
                    </tr>
                </tbody>
            </v-table>
        </v-card>

        <ConfirmationDialog
            v-model="deleteDialog"
            @confirm="confirmDelete"
        >
            <bdi dir="auto">{{ groupToDelete?.name }}</bdi>
        </ConfirmationDialog>
    </v-container>
</template>

<script setup lang="ts">
    import { ref, computed, onMounted, nextTick } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useConfigStore } from '@/stores/config'
    import { deleteOSINTSourceGroup } from '@/api/config'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import NewOSINTSourceGroup from '@/components/config/collectors/NewOSINTSourceGroup.vue'
    import { useAuth } from '@/composables/useAuth'
    import { notifyDeleteError } from '@/utils/deleteError'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'

    const { t } = useI18n()
    const configStore = useConfigStore()
    const { checkPermission } = useAuth()
    const canUpdate = computed(() => checkPermission('CONFIG_OSINT_SOURCE_GROUP_UPDATE'))
    const canDelete = computed(() => checkPermission('CONFIG_OSINT_SOURCE_GROUP_DELETE'))

    type FilterState = {
        search: string
    }

    type OSINTSourceGroupItem = {
        id: string | number
        name?: string
        description?: string
        default?: boolean
        [key: string]: unknown
    }

    const loading = ref(false)
    const filter = ref<FilterState>({ search: '' })
    const editItem = ref<OSINTSourceGroupItem | null>(null)
    const deleteDialog = ref(false)
    const groupToDelete = ref<OSINTSourceGroupItem | null>(null)

    // The default group is seeded with the name "Default"; show it as the translated
    // "Uncategorized" (matching the Assess sidebar).
    const groupItems = computed<OSINTSourceGroupItem[]>(() =>
        (configStore.osintSourceGroups.items as OSINTSourceGroupItem[]).map((item) =>
            item.default === true ? { ...item, name: t('collectors.groups.default_group') } : item
        )
    )

    const loadData = async (): Promise<void> => {
        loading.value = true
        try {
            await configStore.loadOSINTSourceGroups(filter.value)
        } catch (error) {
            console.error('Error loading OSINT source groups:', error)
        } finally {
            loading.value = false
        }
    }

    const handleFilterUpdate = (newFilter: FilterState): void => {
        filter.value = newFilter
        loadData()
    }

    const askDelete = (group: OSINTSourceGroupItem): void => {
        if (!canDelete.value || group.default) return
        groupToDelete.value = group
        deleteDialog.value = true
    }

    const confirmDelete = async (): Promise<void> => {
        if (!canDelete.value || !groupToDelete.value || groupToDelete.value.default) return
        const group = groupToDelete.value
        groupToDelete.value = null
        try {
            await deleteOSINTSourceGroup(group)
            await loadData()
        } catch (error) {
            console.error('Error deleting OSINT source group:', error)
            notifyDeleteError(error, { inUse: 'collectors.groups.removed_error' })
        }
    }

    const openGroup = async (group: OSINTSourceGroupItem): Promise<void> => {
        // Reset first so reopening the same group still updates the dialog.
        editItem.value = null
        await nextTick()
        editItem.value = group
    }

    const handleSaved = (): void => {
        editItem.value = null
        loadData()
    }

    onMounted(() => {
        loadData()
    })
</script>
