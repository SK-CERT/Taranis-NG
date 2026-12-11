<template>
    <v-card class="config-table-card">
        <v-table
            density="compact"
            class="config-table"
            :aria-busy="loading"
        >
            <thead>
                <tr>
                    <th
                        v-if="multiSelectActive"
                        scope="col"
                    >
                        <span class="d-sr-only">{{ t('common.select') }}</span>
                    </th>
                    <th
                        v-if="togglePermission"
                        scope="col"
                    >
                        {{ t('collectors.sources.enabled') }}
                    </th>
                    <th scope="col">{{ t(nameLabel) }}</th>
                    <th
                        v-if="!hideDescription"
                        scope="col"
                    >
                        {{ t('card_item.description') }}
                    </th>
                    <th
                        v-for="column in extraColumns"
                        :key="column.key"
                        scope="col"
                    >
                        {{ t(column.label) }}
                    </th>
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
                    <td :colspan="columnCount">
                        <v-progress-linear
                            color="primary"
                            indeterminate
                        />
                    </td>
                </tr>
                <tr
                    v-for="item in items"
                    :key="item.id ?? undefined"
                    class="cursor-pointer"
                    :class="{ 'config-list-row--off': togglePermission && item.enabled === false }"
                    @click="shouldOpenOnRowClick($event) && emit('edit', item)"
                >
                    <td
                        v-if="multiSelectActive"
                        @click.stop
                    >
                        <v-tooltip
                            :text="item.locked ? t('gna.shipped') : undefined"
                            :disabled="!item.locked"
                            :open-delay="150"
                        >
                            <template #activator="{ props: tooltipProps }">
                                <span
                                    v-bind="tooltipProps"
                                    class="d-inline-flex"
                                >
                                    <v-checkbox
                                        :model-value="item.id != null && selectedIds.includes(item.id)"
                                        :aria-label="itemName(item)"
                                        :disabled="item.locked === true"
                                        density="compact"
                                        hide-details
                                        data-test="card-select"
                                        @update:model-value="(value) => selectItem(item, value === true)"
                                    />
                                </span>
                            </template>
                        </v-tooltip>
                    </td>
                    <td
                        v-if="togglePermission"
                        class="config-list-row__toggle"
                        @click.stop
                    >
                        <v-tooltip
                            :text="toggleHint"
                            :disabled="!toggleHint"
                            :open-delay="150"
                        >
                            <template #activator="{ props: tooltipProps }">
                                <span
                                    v-bind="tooltipProps"
                                    class="d-inline-flex px-1"
                                >
                                    <v-switch
                                        :model-value="item.enabled !== false"
                                        :aria-label="itemName(item)"
                                        :disabled="!canToggle || isToggling(item)"
                                        :loading="isToggling(item)"
                                        color="primary"
                                        density="compact"
                                        hide-details
                                        data-test="card-enabled"
                                        @update:model-value="(value) => toggleItem(item, value === true)"
                                    />
                                </span>
                            </template>
                        </v-tooltip>
                    </td>
                    <td class="config-list-row__name">
                        <div class="d-flex align-center ga-2">
                            <v-icon
                                :icon="item.tag || ICONS.FILE_DOCUMENT"
                                color="primary"
                                size="small"
                            />
                            <bdi dir="auto">{{ itemName(item) }}</bdi>
                            <v-chip
                                v-if="!togglePermission && item.enabled === false"
                                size="x-small"
                                data-test="card-disabled"
                            >
                                {{ t('gna.switched_off') }}
                            </v-chip>
                        </div>
                    </td>
                    <td
                        v-if="!hideDescription"
                        class="config-list-row__description"
                    >
                        <bdi dir="auto">{{ item.subtitle || item.description || '—' }}</bdi>
                    </td>
                    <td
                        v-for="column in extraColumns"
                        :key="column.key"
                        class="config-list-row__extra"
                        :class="{ 'config-list-row__extra--url': column.key === 'api_url' }"
                    >
                        <bdi :dir="column.dir || 'auto'">{{ String(item[column.key] ?? '') || '—' }}</bdi>
                    </td>
                    <td
                        class="config-table__actions"
                        @click.stop
                    >
                        <ActionButton
                            v-if="canEdit && !isProtected(item)"
                            action="edit"
                            @click="emit('edit', item)"
                        />
                        <ActionButton
                            v-else
                            icon="mdi-eye-outline"
                            :title="t('common.details')"
                            @click="emit('edit', item)"
                        />
                        <ActionButton
                            v-if="item.locked"
                            action="lock"
                            :title="t('gna.shipped')"
                            data-test="card-locked"
                        />
                        <ActionButton
                            v-else-if="canDelete"
                            action="delete"
                            :disabled="isProtected(item)"
                            @click="askDelete(item)"
                        />
                    </td>
                </tr>
                <tr v-if="!loading && !items.length">
                    <td
                        :colspan="columnCount"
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
        <bdi dir="auto">{{ itemToDelete ? itemName(itemToDelete) : '' }}</bdi>
    </ConfirmationDialog>
</template>

<script lang="ts">
    type Id = string | number
    type ListItem = {
        id?: Id | null
        name?: string | null
        title?: string | null
        title_prefix?: string | null
        subtitle?: string | null
        description?: string | null
        tag?: string | null
        default?: boolean
        locked?: boolean
        enabled?: boolean
        [key: string]: unknown
    }
</script>

<script setup lang="ts" generic="Row extends ListItem">
    import { computed, ref, shallowRef } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useAuth } from '@/composables/useAuth'
    import { ICONS } from '@/config/ui-constants'
    import type { PermissionKey } from '@/types/permissions'
    import { shouldOpenOnRowClick } from '@/utils/tableRowClick'
    import ActionButton from './buttons/ActionButton.vue'
    import ConfirmationDialog from './dialogs/ConfirmationDialog.vue'

    type ExtraColumn = { key: string; label: string; dir?: 'ltr' | 'rtl' }

    const props = withDefaults(
        defineProps<{
            items: Row[]
            nameLabel?: string
            hideDescription?: boolean
            extraColumns?: ExtraColumn[]
            updatePermission?: string
            deletePermission?: string
            loading?: boolean
            lockDefault?: boolean
            multiSelectActive?: boolean
            selectedIds?: Id[]
            togglePermission?: string
            toggleHint?: string
            togglingId?: Id | null
        }>(),
        {
            nameLabel: 'card_item.name',
            extraColumns: () => [],
            selectedIds: () => [],
            togglingId: null
        }
    )

    const emit = defineEmits<{
        'edit': [item: Row]
        'delete': [item: Row]
        'selection-change': [item: Row, selected: boolean]
        'toggle-enabled': [item: Row, enabled: boolean]
    }>()

    const { t } = useI18n()
    const { checkPermission } = useAuth()
    const canEdit = computed(() => Boolean(props.updatePermission && checkPermission(props.updatePermission as PermissionKey)))
    const canDelete = computed(() => Boolean(props.deletePermission && checkPermission(props.deletePermission as PermissionKey)))
    const canToggle = computed(() => Boolean(props.togglePermission && checkPermission(props.togglePermission as PermissionKey)))
    const columnCount = computed(
        () =>
            2 +
            Number(!props.hideDescription) +
            props.extraColumns.length +
            Number(!!props.togglePermission) +
            Number(props.multiSelectActive)
    )

    const itemName = (item: ListItem): string => {
        const name = item.title || item.name || ''
        return item.title_prefix ? `${item.title_prefix} — ${name}` : name
    }

    const isProtected = (item: ListItem): boolean => item.locked === true || (props.lockDefault && item.default === true)
    const isToggling = (item: ListItem): boolean => props.togglingId != null && props.togglingId === item.id

    function selectItem(item: Row, selected: boolean): void {
        if (props.multiSelectActive && !item.locked) emit('selection-change', item, selected)
    }

    function toggleItem(item: Row, enabled: boolean): void {
        if (canToggle.value && !isToggling(item)) emit('toggle-enabled', item, enabled)
    }

    const deleteDialog = ref(false)
    const itemToDelete = shallowRef<Row | null>(null)

    function askDelete(item: Row): void {
        if (!canDelete.value || isProtected(item)) return
        itemToDelete.value = item
        deleteDialog.value = true
    }

    function confirmDelete(): void {
        const item = itemToDelete.value
        itemToDelete.value = null
        if (item && canDelete.value && !isProtected(item)) emit('delete', item)
    }
</script>

<style scoped>
    .config-list-row__name {
        min-width: 10rem;
        overflow-wrap: anywhere;
    }

    .config-list-row__description {
        min-width: 12rem;
        overflow-wrap: anywhere;
    }

    .config-list-row__extra {
        min-width: 8rem;
        max-width: 22rem;
        overflow-wrap: anywhere;
    }

    .config-list-row__extra--url {
        min-width: 16rem;
    }

    .config-list-row--off:not(:hover, :focus-within) > :not(.config-list-row__toggle) {
        opacity: 0.55;
    }
</style>
