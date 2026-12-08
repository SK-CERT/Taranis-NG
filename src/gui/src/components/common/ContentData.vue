<template>
    <v-container
        fluid
        class="config-card-list pa-0"
    >
        <ContentSkeleton
            v-if="loading && items.length === 0"
            compact
        />
        <component
            :is="cardComponent"
            v-for="item in typedItems"
            :key="item.id"
            :card="item"
            :delete-permission="deletePermission"
            :multi-select-active="multiSelectActive"
            :preselected="selectedIds.includes(item.id)"
            :lock-default="lockDefault"
            :toggle-permission="togglePermission"
            :toggle-hint="toggleHint"
            :toggling="togglingId !== null && togglingId === item.id"
            list-mode
            @delete="handleDelete"
            @edit="handleEdit"
            @selection-change="handleSelectionChange(item, $event)"
            @toggle-enabled="handleToggleEnabled"
        />

        <!-- Empty state -->
        <v-row
            v-if="!loading && items.length === 0"
            justify="center"
            class="mt-8"
        >
            <v-col
                cols="12"
                class="text-center"
            >
                <v-icon
                    size="64"
                    color="grey-lighten-1"
                >
                    {{ ICONS.DATABASE_OFF }}
                </v-icon>
                <p class="text-h6 text-grey-lighten-1 mt-4">
                    {{ t('common.no_data') }}
                </p>
            </v-col>
        </v-row>

        <!-- Loading indicator -->
        <v-row
            v-if="loading && items.length > 0"
            justify="center"
            class="mt-4"
        >
            <v-col
                cols="12"
                class="text-center"
            >
                <v-progress-circular
                    indeterminate
                    color="primary"
                />
            </v-col>
        </v-row>
    </v-container>
</template>

<script setup lang="ts">
    import { computed, type PropType } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { ICONS } from '@/config/ui-constants'
    import { useAuth } from '@/composables/useAuth'
    import type { PermissionKey } from '@/types/permissions'

    // Import available card components
    import ContentSkeleton from './ContentSkeleton.vue'
    import CardCompact from '@/components/common/CardCompact.vue'
    // TODO: Import other card components as they are migrated
    // import CardNode from '@/components/common/CardNode.vue'
    // import CardPreset from '@/components/common/CardPreset.vue'
    // import CardUser from '@/components/config/users/CardUser.vue'
    // import CardProductFormat from '@/components/config/product_formats/CardProductFormat.vue'
    // import CardSource from '@/components/config/osint_sources/CardSource.vue'
    // import CardGroup from '@/components/config/osint_sources/CardGroup.vue'

    type CardItem = {
        id: string | number
        [key: string]: unknown
    }

    const props = defineProps({
        items: {
            type: Array,
            default: () => []
        },
        cardItem: {
            type: String,
            required: true
        },
        deletePermission: {
            type: String,
            default: ''
        },
        loading: {
            type: Boolean,
            default: false
        },
        lockDefault: {
            type: Boolean,
            default: false
        },
        multiSelectActive: {
            type: Boolean,
            default: false
        },
        selectedIds: {
            type: Array,
            default: () => []
        },
        // Set, each card shows an on/off switch (see CardCompact); this permission may use it.
        togglePermission: {
            type: String,
            default: ''
        },
        // What switching off does, shown on each switch.
        toggleHint: {
            type: String,
            default: ''
        },
        // The card whose switch is being saved.
        togglingId: {
            type: [String, Number] as PropType<string | number | null>,
            default: null
        }
    })

    const emit = defineEmits(['delete', 'edit', 'refresh', 'selection-change', 'toggle-enabled'])

    const { t } = useI18n()
    const { checkPermission } = useAuth()

    // Map of card component names to actual components
    const cardComponents: Record<string, any> = {
        CardCompact
        // Add more as they are migrated
    }

    // Get the actual component based on cardItem prop
    const cardComponent = computed(() => {
        return cardComponents[props.cardItem] || CardCompact
    })

    const typedItems = computed<CardItem[]>(() => props.items as CardItem[])

    const handleDelete = (item: CardItem): void => {
        if (!props.deletePermission || !checkPermission(props.deletePermission as PermissionKey)) return
        emit('delete', item)
    }

    const handleEdit = (item: CardItem): void => {
        emit('edit', item)
    }

    const handleSelectionChange = (item: CardItem, selected: boolean): void => {
        emit('selection-change', item, selected)
    }

    const handleToggleEnabled = (item: CardItem, enabled: boolean): void => {
        emit('toggle-enabled', item, enabled)
    }
</script>

<style scoped>
    .config-card-list {
        overflow: hidden;
        margin-block-end: 0.7rem;
        width: auto;
        border: 2px solid var(--review-panel-border);
        border-radius: 4px;
        background: var(--review-list-row);
    }
</style>
