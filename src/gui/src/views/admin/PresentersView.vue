<template>
    <v-container
        fluid
        class="pa-0"
    >
        <v-tabs
            v-model="activeTab"
            class="config-tabs"
            bg-color="transparent"
            color="primary"
        >
            <v-tab
                v-for="tab in availableTabs"
                :key="tab.value"
                :value="tab.value"
            >
                <v-icon
                    :icon="tab.icon"
                    start
                />
                {{ t(tab.title) }}
                <v-tooltip
                    activator="parent"
                    location="bottom"
                    :text="t(tab.description)"
                    :open-delay="150"
                />
            </v-tab>
        </v-tabs>

        <v-window v-model="activeTab">
            <v-window-item
                v-for="tab in availableTabs"
                :key="tab.value"
                :value="tab.value"
            >
                <component
                    :is="tab.component"
                    v-if="activeTab === tab.value"
                />
            </v-window-item>
        </v-window>
    </v-container>
</template>

<script setup lang="ts">
    import { useI18n } from 'vue-i18n'
    import { usePermissionTabs } from '@/composables/usePermissionTabs'
    import { ICONS } from '@/config/ui-constants'
    import PresentersNodesView from './PresentersNodesView.vue'
    import ProductFormatsView from './ProductFormatsView.vue'

    const { t } = useI18n()
    const tabs = [
        {
            value: 'formats',
            title: 'nav_menu.product_formats',
            description: 'presenters.formats.tab_description',
            icon: ICONS.FILE_DOCUMENT_OUTLINE,
            component: ProductFormatsView,
            permission: 'CONFIG_PRODUCT_FORMAT_ACCESS'
        },
        {
            value: 'nodes',
            title: 'nav_menu.presenters_nodes',
            description: 'presenters.nodes.tab_description',
            icon: ICONS.SERVER_NETWORK,
            component: PresentersNodesView,
            permission: 'CONFIG_PRESENTERS_NODE_ACCESS'
        }
    ] as const

    const { availableTabs, activeTab } = usePermissionTabs(tabs)
</script>
