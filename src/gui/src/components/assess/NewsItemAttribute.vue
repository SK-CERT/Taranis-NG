<template>
    <v-container class="ma-0 pa-0">
        <v-row>
            <v-col>
                <span class="pe-6 font-weight-bold text-medium-emphasis">
                    <bdi dir="auto">{{ attribute.key }}</bdi>
                </span>
                <!-- add space to allow copy formatted -->
                <span>&nbsp;</span>
                <span v-if="!attribute.binary_mime_type">
                    <bdi dir="auto">{{ attribute.value }}</bdi>
                    <v-tooltip
                        v-if="attribute.value"
                        :text="t('assess.copy_value')"
                        :open-delay="150"
                    >
                        <template #activator="{ props: tooltipProps }">
                            <v-btn
                                v-bind="tooltipProps"
                                :icon="copied ? 'mdi-check' : 'mdi-content-copy'"
                                :color="copied ? 'success' : undefined"
                                :aria-label="t('assess.copy_value')"
                                variant="text"
                                size="x-small"
                                class="ms-1 news-item-attribute__copy"
                                data-test="news-item-attribute-copy"
                                @click="copyValue"
                            />
                        </template>
                    </v-tooltip>
                </span>
                <span
                    v-else
                    class="align-center"
                >
                    <v-icon class="pe-6">mdi-file-document</v-icon>
                    <bdi
                        class="pe-6"
                        dir="auto"
                        >{{ attribute.value }}</bdi
                    >
                    <v-btn
                        prepend-icon="mdi-cloud-download"
                        variant="outlined"
                        size="large"
                        @click="downloadFile"
                    >
                        {{ t('assess.download') }}
                    </v-btn>
                </span>
            </v-col>
        </v-row>
    </v-container>
</template>

<script setup lang="ts">
    import { onBeforeUnmount, ref } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useAuthStore } from '@/stores/auth'
    import { downloadAttachment } from '@/api/analyze'

    type NewsAttribute = {
        id: number | string
        key?: string
        value?: string
        binary_mime_type?: string
        [key: string]: unknown
    }

    type NewsItemData = {
        id?: number | string
        [key: string]: unknown
    }

    const { t } = useI18n()
    const authStore = useAuthStore()

    const props = withDefaults(
        defineProps<{
            attribute: NewsAttribute
            newsItemData?: NewsItemData
        }>(),
        {
            newsItemData: () => ({})
        }
    )

    const copied = ref(false)
    let copiedTimer: ReturnType<typeof setTimeout> | undefined

    async function copyValue() {
        clearTimeout(copiedTimer)
        try {
            await navigator.clipboard.writeText(props.attribute.value ?? '')
            copied.value = true
            copiedTimer = setTimeout(() => (copied.value = false), 2000)
            window.dispatchEvent(new CustomEvent('notification', { detail: { type: 'success', loc: 'assess.value_copied' } }))
        } catch {
            copied.value = false
            window.dispatchEvent(new CustomEvent('notification', { detail: { type: 'error', loc: 'assess.copy_failed' } }))
        }
    }

    onBeforeUnmount(() => clearTimeout(copiedTimer))

    async function downloadFile() {
        const apiBase = import.meta.env.VITE_APP_TARANIS_NG_CORE_API || ''
        downloadAttachment(`${apiBase}/assess/news-item-data/${props.newsItemData.id}/attributes/${props.attribute.id}/file`, undefined)
    }
</script>
