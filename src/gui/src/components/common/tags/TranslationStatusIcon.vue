<template>
    <span
        v-if="tag && tag.icon"
        :aria-label="tagName(tag)"
        :data-test="`tab-status-${status}`"
    >
        <v-tooltip
            activator="parent"
            :text="tagName(tag)"
            :open-delay="150"
        />
        <v-icon
            :color="tag.color || undefined"
            size="small"
            >{{ tag.icon }}</v-icon
        >
    </span>
</template>

<script setup lang="ts">
    import { computed, onMounted } from 'vue'
    import type { TagEntityType } from '@/api/tags'
    import { useTagLabels } from '@/composables/useTagLabels'
    import { useTagsStore } from '@/stores/tags'

    /** The translation status of one language as its built-in tag's icon, e.g. on a language tab. */

    const props = defineProps<{ entityType: TagEntityType; status: string | null | undefined }>()

    const tagsStore = useTagsStore()
    const { tagName } = useTagLabels()

    const tag = computed(() => (props.status ? tagsStore.system(props.entityType, props.status) : undefined))

    onMounted(() => void tagsStore.load(props.entityType))
</script>
