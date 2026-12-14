<template>
    <div
        v-if="cited.length > 0"
        class="reference-preview d-flex flex-wrap ga-1 pt-1"
        role="list"
        :aria-label="t('links.citations')"
        data-test="reference-preview"
    >
        <template
            v-for="entry in cited"
            :key="entry.key"
        >
            <v-chip
                v-if="entry.link"
                role="listitem"
                size="x-small"
                :variant="entry.key === activeKey ? 'flat' : 'tonal'"
                :color="entry.key === activeKey ? 'primary' : ''"
                :aria-current="entry.key === activeKey ? 'true' : undefined"
                :href="isHttpUrl(entry.link.url) ? entry.link.url : ''"
                target="_blank"
                rel="noopener noreferrer"
                data-test="reference-chip"
            >
                <v-tooltip
                    activator="parent"
                    :text="entry.link.url"
                    :disabled="!entry.link.url"
                />
                <bdi
                    dir="ltr"
                    class="reference-preview__token"
                    >{{ linkToken(entry.key) }}</bdi
                >
                <bdi dir="ltr">{{ shortUrl(entry.link.url) }}</bdi>
            </v-chip>
            <v-chip
                v-else
                role="listitem"
                size="x-small"
                :variant="entry.key === activeKey ? 'flat' : 'tonal'"
                :aria-current="entry.key === activeKey ? 'true' : undefined"
                color="error"
                :prepend-icon="ICONS.LINK_OFF"
                data-test="reference-missing"
            >
                <v-tooltip
                    activator="parent"
                    :text="t('links.missing_hint')"
                    :disabled="!t('links.missing_hint')"
                />
                <bdi
                    dir="ltr"
                    class="reference-preview__token"
                    >{{ linkToken(entry.key) }}</bdi
                >
                {{ t('links.missing') }}
            </v-chip>
        </template>
    </div>
</template>

<script setup lang="ts">
    import { computed } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { ICONS } from '@/config/ui-constants'
    import { citedKeys, isHttpUrl, linkToken, shortUrl, type CitableLink } from '@/utils/linkReferences'

    /** Shows each citation's token with the link it resolves to, and flags citations of removed links. */
    const props = defineProps<{
        text: unknown
        activeKey?: string | undefined
        resolve: (key: string) => CitableLink | undefined
    }>()

    const { t } = useI18n()

    // Each cited link once, in order of first citation.
    const cited = computed(() =>
        [...new Set(citedKeys(props.text))].map((key) => ({
            key,
            link: props.resolve(key)
        }))
    )
</script>

<style scoped>
    .reference-preview__token {
        margin-inline-end: 4px;
        font-weight: 600;
    }
</style>
