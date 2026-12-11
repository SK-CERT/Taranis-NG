<template>
    <!-- The "Add value" button under every repeatable attribute and link list. It spans the width
         its container gives it, the label centred; clicks, classes and data-test fall through. -->
    <v-btn
        class="attribute-add-button"
        variant="text"
        size="small"
        color="primary"
        :prepend-icon="ICONS.PLUS"
        :aria-label="title || t('report_item.tooltip.add_value')"
    >
        <v-tooltip
            activator="parent"
            :text="title || t('report_item.tooltip.add_value')"
            :disabled="!(title || t('report_item.tooltip.add_value'))"
            :open-delay="150"
        />
        {{ t('attribute.add_value') }}
    </v-btn>
</template>

<script setup lang="ts">
    import { useI18n } from 'vue-i18n'
    import { ICONS } from '@/config/ui-constants'

    defineProps<{
        /** The tooltip; the general "add a value to this attribute" without one. */
        title?: string
    }>()

    const { t } = useI18n()
</script>
