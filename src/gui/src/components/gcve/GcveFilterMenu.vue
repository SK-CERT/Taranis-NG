<template>
    <v-menu
        v-model="open"
        :close-on-content-click="false"
        location="bottom"
    >
        <template #activator="{ props: menuProps }">
            <v-chip
                v-bind="menuProps"
                size="small"
                :color="activeCount > 0 ? 'primary' : 'default'"
                :variant="activeCount > 0 ? 'flat' : 'outlined'"
                :title="tooltip || label"
                :data-test="`gcve-filter-${name}`"
            >
                <v-icon start>{{ icon }}</v-icon>
                {{ label }}
                <span
                    v-if="activeCount > 0"
                    class="ms-1"
                    >({{ activeCount }})</span
                >
            </v-chip>
        </template>
        <v-card
            :min-width="minWidth"
            :data-test="`gcve-filter-menu-${name}`"
        >
            <v-card-text class="d-flex flex-column ga-3">
                <slot />
            </v-card-text>
            <v-card-actions>
                <v-spacer />
                <v-btn
                    variant="text"
                    :disabled="activeCount === 0"
                    @click="emit('clear')"
                >
                    {{ t('tags.clear_filter') }}
                </v-btn>
            </v-card-actions>
        </v-card>
    </v-menu>
</template>

<script setup lang="ts">
    import { ref } from 'vue'
    import { useI18n } from 'vue-i18n'

    /** A chip of the GCVE toolbar that opens a small form of related filters. */
    withDefaults(
        defineProps<{
            name: string
            label: string
            // What the chip stands for when its label is an abbreviation (CVSS, EPSS, VEX, SSVC).
            tooltip?: string
            icon: string
            activeCount?: number
            minWidth?: number | string
        }>(),
        { activeCount: 0, minWidth: 320 }
    )
    const emit = defineEmits<{ (e: 'clear'): void }>()

    const { t } = useI18n()
    const open = ref(false)
</script>
