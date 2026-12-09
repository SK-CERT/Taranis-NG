<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <!-- Toolbar -->
        <ToolbarFilter
            :total-count="configStore.remoteNodes.total_count"
            total-count-title="remote.nodes.total_count"
            @update-filter="handleFilterUpdate"
        >
            <template #addbutton>
                <NewRemoteNode
                    :edit-item="editItem"
                    @saved="handleSaved"
                />
            </template>
        </ToolbarFilter>

        <!-- Content -->
        <ContentData
            :items="configStore.remoteNodes.items as RemoteNodeItem[]"
            update-permission="CONFIG_REMOTE_NODE_UPDATE"
            delete-permission="CONFIG_REMOTE_NODE_DELETE"
            :loading="loading"
            @delete="handleDelete"
            @edit="handleEdit"
        />
    </v-container>
</template>

<script setup lang="ts">
    import { ref, onMounted, nextTick } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useConfigStore } from '@/stores/config'
    import { deleteRemoteNode } from '@/api/config'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import ContentData from '@/components/common/ContentData.vue'
    import NewRemoteNode from '@/components/config/remote/NewRemoteNode.vue'
    import { notifyDeleteError } from '@/utils/deleteError'

    const { t } = useI18n()
    const configStore = useConfigStore()

    type RemoteFilter = {
        search: string
    }

    type RemoteNodeItem = {
        id?: string | number | null
        name?: string
        description?: string
        url?: string
        enabled?: boolean
        [key: string]: unknown
    }

    const loading = ref(false)
    const filter = ref<RemoteFilter>({ search: '' })
    const editItem = ref<RemoteNodeItem | null>(null)

    const loadData = async (): Promise<void> => {
        loading.value = true
        try {
            await configStore.loadRemoteNodes(filter.value)
        } catch (error) {
            console.error('Error loading remote nodes:', error)
        } finally {
            loading.value = false
        }
    }

    const handleFilterUpdate = (newFilter: RemoteFilter): void => {
        filter.value = newFilter
        loadData()
    }

    const handleDelete = async (node: RemoteNodeItem): Promise<void> => {
        try {
            await deleteRemoteNode(node)
            console.log('Remote node deleted successfully')
            await loadData()
        } catch (error) {
            console.error('Error deleting remote node:', error)
            notifyDeleteError(error, { inUse: 'remote.nodes.removed_error' })
        }
    }

    const handleEdit = async (item: RemoteNodeItem): Promise<void> => {
        // Reset first so re-selecting the same row reopens the dialog. The dialog
        // watches `editItem` by reference; assigning the same object again is not a
        // change, so after closing without saving a second click would do nothing.
        editItem.value = null
        await nextTick()
        editItem.value = item
    }

    const handleSaved = (): void => {
        editItem.value = null
        loadData()
    }

    onMounted(() => {
        loadData()
    })
</script>
