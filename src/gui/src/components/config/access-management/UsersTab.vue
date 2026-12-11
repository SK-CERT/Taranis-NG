<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <ToolbarFilter
            v-model:search="search"
            :total-count="configStore.users.total_count"
            total-count-title="access_management.users.total_count"
        >
            <template #filters>
                <v-select
                    v-model="statusFilter"
                    :items="statusFilterOptions"
                    :label="t('access_management.users.status')"
                    density="compact"
                    variant="outlined"
                    class="users-status-filter"
                    hide-details
                    clearable
                />
            </template>
            <template #addbutton>
                <NewUser
                    :edit-item="editItem"
                    @saved="handleSaved"
                    @update:model-value="onDialogChange"
                />
            </template>
        </ToolbarFilter>

        <v-card class="config-table-card">
            <v-data-table
                ref="tableRef"
                :headers="headers"
                :aria-busy="loading"
                :items="filteredUsers"
                :items-per-page="-1"
                :search="search"
                :row-props="rowProps"
                item-key="id"
                density="compact"
                class="config-table"
                v-on="canUpdate ? { 'click:row': handleRowEdit } : {}"
            >
                <template
                    v-if="loading"
                    #body
                >
                    <TableSkeletonRows
                        :columns="headers"
                        :cells="{
                            username: { width: 120 },
                            name: { width: 140 },
                            roles: { type: 'chip', width: 64 },
                            organizations: { type: 'chip', width: 100 },
                            last_login_at: { width: 170 },
                            login_methods: { type: 'chip', width: 64 },
                            actions: { type: 'actions', width: 90 }
                        }"
                        :action-count="3"
                    />
                </template>
                <template #item.username="{ item }">
                    <strong>{{ asUserItem(item).username }}</strong>
                </template>

                <template #item.name="{ item }">
                    {{ asUserItem(item).name }}
                </template>

                <template #item.roles="{ item }">
                    <v-chip
                        v-for="role in asUserItem(item).roles || []"
                        :key="role.id"
                        size="small"
                        class="me-1"
                        variant="tonal"
                    >
                        {{ role.name }}
                    </v-chip>
                </template>

                <template #item.last_login_at="{ item }">
                    <v-tooltip
                        v-if="asUserItem(item).last_login_at"
                        :text="asUserItem(item).last_login_at || ''"
                        :open-delay="150"
                    >
                        <template #activator="{ props: tooltipProps }">
                            <span v-bind="tooltipProps">
                                {{ formatDateTime(asUserItem(item).last_login_at as string) }}
                            </span>
                        </template>
                    </v-tooltip>
                    <span
                        v-else
                        class="text-medium-emphasis"
                        >&ndash;</span
                    >
                </template>

                <template #item.organizations="{ item }">
                    <v-chip
                        v-for="org in asUserItem(item).organizations || []"
                        :key="org.id"
                        size="small"
                        class="me-1"
                    >
                        {{ org.name }}
                    </v-chip>
                </template>

                <template #item.login_methods="{ item }">
                    <v-chip
                        v-if="asUserItem(item).has_password"
                        size="small"
                        class="me-1"
                        color="primary"
                        variant="tonal"
                    >
                        {{ t('access_management.users.local_password') }}
                    </v-chip>
                    <v-chip
                        v-for="identity in asUserItem(item).identities || []"
                        :key="identity.id"
                        size="small"
                        class="me-1"
                        variant="tonal"
                    >
                        {{ identity.provider_name }}
                    </v-chip>
                    <!-- Second factors: TOTP, then each passkey by its authenticator's icon; the
                         browser tooltip names the authenticator, or gives its AAGUID. -->
                    <v-tooltip
                        v-if="asUserItem(item).mfa?.totp"
                        :text="t('security.totp_title')"
                        :open-delay="150"
                    >
                        <template #activator="{ props: tooltipProps }">
                            <v-icon
                                v-bind="tooltipProps"
                                size="20"
                                color="success"
                                class="me-1"
                                :aria-label="t('security.totp_title')"
                                role="img"
                                data-test="user-mfa-totp"
                                >mdi-cellphone-key</v-icon
                            >
                        </template>
                    </v-tooltip>
                    <PasskeyAuthenticator
                        v-for="passkey in asUserItem(item).mfa?.passkey_details || []"
                        :key="passkey.id"
                        class="me-1 user-passkey"
                        :aaguid="passkey.aaguid"
                        :authenticator="passkey.authenticator"
                        :lookup="passkey.authenticator_lookup !== false"
                        icon-only
                        data-test="user-mfa-passkey"
                    />
                </template>

                <template #item.actions="{ item }">
                    <v-btn
                        v-if="asUserItem(item).status === 'pending'"
                        color="success"
                        size="small"
                        variant="flat"
                        prepend-icon="mdi-account-check"
                        class="me-1"
                        @click="setStatus(asUserItem(item), 'active')"
                    >
                        {{ t('access_management.users.approve') }}
                    </v-btn>
                    <ActionButton
                        v-if="asUserItem(item).status === 'active'"
                        icon="mdi-account-off"
                        color="warning"
                        :title="t('access_management.users.disable')"
                        class="me-1"
                        @click="setStatus(asUserItem(item), 'disabled')"
                    />
                    <ActionButton
                        v-if="asUserItem(item).status === 'disabled'"
                        icon="mdi-account-reactivate"
                        color="success"
                        :title="t('access_management.users.enable')"
                        class="me-1"
                        @click="setStatus(asUserItem(item), 'active')"
                    />
                    <ActionButton
                        action="edit"
                        :title="t('common.edit')"
                        class="me-1"
                        @click="handleEdit(asUserItem(item))"
                    />
                    <ActionButton
                        v-if="canDelete"
                        action="delete"
                        :title="t('common.delete')"
                        @click="handleDelete(asUserItem(item))"
                    />
                </template>
            </v-data-table>
        </v-card>

        <ConfirmationDialog
            v-model="deleteDialog"
            :message="itemToDelete?.username || ''"
            @confirm="confirmDelete"
        />
    </v-container>
</template>

<script setup lang="ts">
    import { computed, ref, onMounted } from 'vue'
    import TableSkeletonRows from '@/components/common/TableSkeletonRows.vue'
    import { useI18n } from 'vue-i18n'
    import { useConfigStore } from '@/stores/config'
    import { deleteUser, updateUserStatus } from '@/api/config'
    import NewUser from '@/components/config/access-management/NewUser.vue'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import ToolbarFilter from '@/components/common/ToolbarFilter.vue'
    import PasskeyAuthenticator from '@/components/common/PasskeyAuthenticator.vue'
    import { useAuth } from '@/composables/useAuth'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import { notifyDeleteError } from '@/utils/deleteError'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'
    import type { PasskeySummary } from '@/types/auth'

    type HeaderEntry = {
        title: string
        key: string
        sortable?: boolean
        align?: 'start' | 'end' | 'center'
        cellProps?: { class: string }
    }

    type OrganizationItem = {
        id: string | number
        name?: string
    }

    type UserIdentity = {
        id: string | number
        auth_provider_id?: number
        provider_name?: string
        provider_kind?: string
        external_username?: string
        last_login_at?: string | null
    }

    type RoleItem = {
        id: string | number
        name?: string
    }

    type UserItem = {
        id: string | number
        username?: string
        name?: string
        status?: string
        roles?: RoleItem[]
        last_login_at?: string | null
        organizations?: OrganizationItem[]
        identities?: UserIdentity[]
        has_password?: boolean
        mfa?: { totp?: boolean; passkeys?: number; passkey_details?: PasskeySummary[] }
        [key: string]: unknown
    }

    const { t } = useI18n()
    const configStore = useConfigStore()
    const { checkPermission } = useAuth()
    const canUpdate = computed(() => checkPermission('CONFIG_USER_UPDATE'))
    const { formatDateTime } = useLocaleFormatters()
    const canDelete = computed(() => checkPermission('CONFIG_USER_DELETE'))

    const search = ref('')
    const statusFilter = ref<string | null>(null)
    const editItem = ref<UserItem | null>(null)
    const deleteDialog = ref(false)
    const itemToDelete = ref<UserItem | null>(null)

    const headers: HeaderEntry[] = [
        { title: t('access_management.users.username'), key: 'username' },
        { title: t('access_management.users.name'), key: 'name' },
        { title: t('access_management.users.roles'), key: 'roles', sortable: false },
        { title: t('access_management.users.organizations'), key: 'organizations' },
        { title: t('access_management.users.last_login'), key: 'last_login_at' },
        { title: t('access_management.users.login_methods'), key: 'login_methods', sortable: false },
        { title: t('settings.actions'), key: 'actions', sortable: false, align: 'end', cellProps: { class: 'config-table__actions' } }
    ]

    const statusFilterOptions = computed(() => [
        { title: t('access_management.users.statuses.pending'), value: 'pending' },
        { title: t('access_management.users.statuses.active'), value: 'active' },
        { title: t('access_management.users.statuses.disabled'), value: 'disabled' }
    ])

    const asUserItem = (item: unknown): UserItem => item as UserItem

    const filteredUsers = computed(() => {
        const items = configStore.users.items as UserItem[]
        if (!statusFilter.value) {
            return items
        }
        return items.filter((user) => (user.status || 'active') === statusFilter.value)
    })

    // A disabled account is dimmed rather than labelled, the same treatment disabled OSINT
    // sources get: the row stays readable on hover, and the enable action is still in reach.
    const rowProps = ({ item }: { item: unknown }): Record<string, unknown> => ({
        class: (item as UserItem).status === 'disabled' ? 'user-disabled' : ''
    })

    const loading = ref(true)
    let pendingLoads = 0

    const loadData = async (): Promise<void> => {
        pendingLoads++
        loading.value = true
        try {
            await configStore.loadUsers({ search: search.value })
        } catch (error) {
            console.error('Error loading users:', error)
        } finally {
            pendingLoads--
            loading.value = pendingLoads > 0
        }
    }

    const setStatus = async (item: UserItem, status: string): Promise<void> => {
        try {
            await updateUserStatus(item.id, status)
            window.dispatchEvent(new CustomEvent('notification', { detail: { type: 'success', loc: 'common.updated_successfully' } }))
            await loadData()
        } catch (error) {
            console.error('Error changing user status:', error)
            window.dispatchEvent(new CustomEvent('notification', { detail: { type: 'error', loc: 'access_management.users.status_error' } }))
        }
    }

    const handleRowEdit = (event: MouseEvent, { item }: { item: UserItem }): void => {
        if (shouldOpenOnRowClick(event)) handleEdit(item)
    }

    const handleEdit = (item: UserItem): void => {
        // Setting editItem triggers NewUser's watcher to open its dialog in edit mode.
        editItem.value = item
    }

    const handleDelete = (item: UserItem): void => {
        if (!canDelete.value) return
        itemToDelete.value = item
        deleteDialog.value = true
    }

    const confirmDelete = async (): Promise<void> => {
        if (!canDelete.value || !itemToDelete.value) {
            return
        }
        try {
            await deleteUser(itemToDelete.value)
            await loadData()
        } catch (error) {
            console.error('Error deleting user:', error)
            notifyDeleteError(error, { inUse: 'access_management.users.removed_error' })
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

<style scoped>
    .users-status-filter {
        flex: 0 1 10rem;
        min-width: min(10rem, 100%);
    }

    /* Matches the disabled OSINT source rows: dimmed at rest, full contrast under the pointer
       so a disabled account can still be read and acted on. */
    :deep(.user-disabled) {
        opacity: 0.55;
    }

    :deep(.user-disabled:hover) {
        opacity: 1;
    }
</style>
