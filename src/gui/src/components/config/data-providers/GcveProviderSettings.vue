<template>
    <v-card
        variant="outlined"
        class="mb-3"
        data-test="gcve-provider-settings"
    >
        <v-card-title class="text-title-medium">{{ t('data_providers.gcve.title') }}</v-card-title>
        <v-card-text>
            <v-switch
                :model-value="modelValue.enabled"
                :label="t('data_providers.gcve.enabled')"
                color="primary"
                density="compact"
                hide-details
                class="mb-3"
                :disabled="disabled"
                data-test="gcve-enabled"
                @update:model-value="(value: boolean | null) => update({ enabled: Boolean(value) })"
            />

            <v-combobox
                :model-value="modelValue.sources"
                :items="sourceItems"
                item-title="title"
                item-value="value"
                :return-object="false"
                :label="t('data_providers.gcve.sources')"
                :hint="t('data_providers.gcve.sources_hint')"
                persistent-hint
                multiple
                chips
                closable-chips
                density="comfortable"
                variant="outlined"
                class="mb-3"
                :loading="loadingSources"
                :disabled="disabled"
                data-test="gcve-sources"
                @update:model-value="(value: string[]) => update({ sources: value.map((entry) => String(entry).trim()).filter(Boolean) })"
            />

            <v-row dense>
                <v-col
                    v-for="field in NUMBER_FIELDS"
                    :key="field"
                    cols="6"
                >
                    <v-text-field
                        :model-value="modelValue[field]"
                        type="number"
                        :min="GCVE_LIMITS[field][0]"
                        :max="GCVE_LIMITS[field][1]"
                        :label="t(`data_providers.gcve.${field}`)"
                        :rules="rulesFor(field)"
                        density="comfortable"
                        variant="outlined"
                        :disabled="disabled"
                        :data-test="`gcve-${field}`"
                        @update:model-value="(value: string) => update({ [field]: Number(value) })"
                    />
                </v-col>
            </v-row>
            <div class="text-body-small text-grey mb-3">{{ t('data_providers.gcve.retention_hint') }}</div>
            <div class="text-body-small text-grey mb-3">{{ t('data_providers.gcve.api_key_hint') }}</div>

            <div
                v-if="providerId"
                class="d-flex flex-wrap align-center ga-3"
            >
                <span class="text-body-medium">
                    <template v-if="lastSuccess">{{ t('data_providers.gcve.last_sync', { date: formatDateTime(lastSuccess) }) }}</template>
                    <template v-else>{{ t('data_providers.gcve.never_synced') }}</template>
                </span>
                <v-chip
                    v-for="error in errors"
                    :key="error.source"
                    size="small"
                    color="error"
                    variant="tonal"
                    :title="error.error || ''"
                >
                    {{ t('data_providers.gcve.sync_error', { source: error.source }) }}
                </v-chip>
                <v-spacer />
                <v-btn
                    v-if="canUpdate"
                    variant="tonal"
                    color="primary"
                    :disabled="disabled || !modelValue.enabled || syncRequested"
                    :title="modelValue.enabled ? t('data_providers.gcve.sync_now_hint') : t('data_providers.gcve.sync_disabled_hint')"
                    data-test="gcve-sync-now"
                    @click="syncNow"
                >
                    <v-icon start>mdi-sync</v-icon>
                    {{ syncRequested ? t('data_providers.gcve.sync_requested') : t('data_providers.gcve.sync_now') }}
                </v-btn>
            </div>
        </v-card-text>
    </v-card>
</template>

<script setup lang="ts">
    import { computed, onMounted, ref } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { getGcveSources, requestGcveSync, type GcveGna } from '@/api/gcve'
    import { sourceLabel } from '@/components/gcve/gcve-format'
    import { useAuth } from '@/composables/useAuth'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import { GCVE_LIMITS, type GcveNumberSetting, type GcveProviderConfig } from '@/components/config/data-providers/gcve-provider'

    /** The settings of the GCVE feed, shown in the data provider dialog for the GCVE type. */
    const props = withDefaults(
        defineProps<{
            modelValue: GcveProviderConfig
            providerId?: string | number | null
            syncStatus?: Record<string, unknown> | null
            disabled?: boolean
        }>(),
        { providerId: null, syncStatus: null, disabled: false }
    )
    const emit = defineEmits<{ (e: 'update:modelValue', value: GcveProviderConfig): void }>()

    const NUMBER_FIELDS: GcveNumberSetting[] = ['sync_interval_minutes', 'backfill_days', 'full_retention_days', 'cache_ttl_hours']

    const { t } = useI18n()
    const { formatDateTime, formatNumber } = useLocaleFormatters()
    const { checkPermission } = useAuth()
    const canUpdate = computed(() => checkPermission('CONFIG_DATA_PROVIDER_UPDATE'))

    const available = ref<Array<{ source: string; records: number; gna?: GcveGna | null }>>([])
    const loadingSources = ref(false)
    const syncRequested = ref(false)

    const PATTERNS = ['gna-*', 'osv_*']
    const sourceItems = computed(() => [
        ...PATTERNS.map((value) => ({ title: t('data_providers.gcve.pattern', { pattern: value }), value })),
        ...available.value.map((entry) => ({
            title: t('data_providers.gcve.source_count', {
                source: sourceLabel(entry.source, entry.gna),
                count: formatNumber(entry.records)
            }),
            value: entry.source
        }))
    ])

    const lastSuccess = computed(() => (props.syncStatus?.['last_success_at'] as string | undefined) ?? null)
    const errors = computed(() => (props.syncStatus?.['errors'] as Array<{ source: string; error: string | null }> | undefined) ?? [])

    const update = (change: Partial<GcveProviderConfig>): void => emit('update:modelValue', { ...props.modelValue, ...change })

    const inRange = (field: GcveNumberSetting, value: string | number): boolean => {
        const number = Number(value)
        return Number.isInteger(number) && number >= GCVE_LIMITS[field][0] && number <= GCVE_LIMITS[field][1]
    }

    const rulesFor = (field: GcveNumberSetting) => [
        (value: string | number): boolean | string =>
            inRange(field, value) || t('data_providers.gcve.out_of_range', { min: GCVE_LIMITS[field][0], max: GCVE_LIMITS[field][1] })
    ]

    const syncNow = async (): Promise<void> => {
        try {
            await requestGcveSync()
            syncRequested.value = true
            window.dispatchEvent(
                new CustomEvent('notification', { detail: { type: 'success', loc: 'data_providers.gcve.sync_requested_notice' } })
            )
        } catch {
            window.dispatchEvent(new CustomEvent('notification', { detail: { type: 'error', loc: 'data_providers.gcve.sync_failed' } }))
        }
    }

    onMounted(async () => {
        if (!props.providerId) return
        loadingSources.value = true
        try {
            const response = await getGcveSources()
            available.value = (response?.data?.items ?? []) as Array<{ source: string; records: number }>
        } catch {
            // Without the instance's list the sources are still typed in by name.
        } finally {
            loadingSources.value = false
        }
    })
</script>
