<template>
    <div class="gcve-scores">
        <span
            class="gcve-cvss"
            :style="{ backgroundColor: cvssColor, color: cvssTextColor }"
            :title="cvssTooltip"
            data-test="gcve-cvss"
        >
            <template v-if="item.cvss_score !== null && item.cvss_score !== undefined">
                <strong>{{ formatNumber(item.cvss_score, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) }}</strong>
                <span class="ms-1">{{ severityLabel }}</span>
            </template>
            <template v-else>{{ t('gcve.unscored') }}</template>
        </span>

        <v-chip
            v-if="item.epss !== null && item.epss !== undefined"
            size="small"
            variant="outlined"
            :title="epssTooltip"
            data-test="gcve-epss"
        >
            {{ t('gcve.epss_value', { value: epssValue }) }}
        </v-chip>

        <v-chip
            v-if="item.kev"
            size="small"
            color="error"
            variant="flat"
            :title="kevTooltip"
            data-test="gcve-kev"
        >
            <v-icon start>mdi-alert-octagon</v-icon>
            {{ t('gcve.kev') }}
        </v-chip>

        <v-chip
            v-if="item.ssvc_exploitation"
            size="small"
            :color="ssvcExploitationColor(item.ssvc_exploitation)"
            variant="tonal"
            :title="ssvcTooltip"
            data-test="gcve-ssvc"
        >
            {{ t('gcve.ssvc_exploitation_value', { value: ssvcValueLabel(t, 'exploitation', item.ssvc_exploitation) }) }}
        </v-chip>

        <span
            v-if="item.vex_severity"
            class="gcve-vex"
            :style="{ borderColor: vexColor, color: vexColor }"
            :title="vexTooltip"
            data-test="gcve-vex"
        >
            {{ t('gcve.vex_value', { value: t(`gcve.vex_severity.${item.vex_severity}`) }) }}
        </span>
    </div>
</template>

<script setup lang="ts">
    import { computed } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import {
        epssDigits,
        severityColor,
        severityKey,
        severityTextColor,
        ssvcExploitationColor,
        ssvcValueLabel,
        vexSeverityColor
    } from '@/components/gcve/gcve-format'

    type ScoredItem = {
        cvss_score?: number | null
        cvss_severity?: string | null
        cvss_version?: string | null
        cvss_vector?: string | null
        epss?: number | null
        epss_percentile?: number | null
        kev?: boolean
        kev_date?: string | null
        ssvc_exploitation?: string | null
        ssvc_automatable?: string | null
        ssvc_technical_impact?: string | null
        vex_severity?: string | null
        vex_vendors?: string[]
        vex_known_affected?: number | null
    }

    const props = defineProps<{ item: ScoredItem }>()

    const { t, te } = useI18n()
    const { formatNumber, formatDate, formatList } = useLocaleFormatters()

    const cvssColor = computed(() => severityColor(props.item.cvss_severity, props.item.cvss_score))
    const cvssTextColor = computed(() => severityTextColor(props.item.cvss_severity, props.item.cvss_score))
    const severityLabel = computed(() => {
        const key = severityKey(props.item.cvss_severity, props.item.cvss_score)
        return key === 'na' ? '' : t(`cvss_calculator.${key}`)
    })
    // The tooltips spell out what the abbreviation on the chip stands for, then the details.
    const tooltip = (name: 'cvss' | 'epss' | 'vex' | 'ssvc', ...details: string[]): string =>
        [t(`gcve.full_name.${name}`), ...details].filter(Boolean).join('\n')

    const cvssTooltip = computed(() => {
        if (props.item.cvss_score === null || props.item.cvss_score === undefined) return tooltip('cvss', t('gcve.unscored_tooltip'))
        return tooltip('cvss', props.item.cvss_version || '', props.item.cvss_vector || '')
    })

    const epssValue = computed(() => {
        const epss = Number(props.item.epss || 0)
        return formatNumber(epss, { style: 'percent', maximumFractionDigits: epssDigits(epss) })
    })
    const epssTooltip = computed(() =>
        tooltip(
            'epss',
            t('gcve.epss_tooltip', {
                percentile: formatNumber(Number(props.item.epss_percentile || 0), { style: 'percent', maximumFractionDigits: 1 })
            })
        )
    )

    const kevTooltip = computed(() =>
        props.item.kev_date ? t('gcve.kev_since', { date: formatDate(props.item.kev_date) }) : t('gcve.kev_tooltip')
    )

    const ssvcTooltip = computed(() => {
        const parts = [t('gcve.ssvc.exploitation_label') + ': ' + ssvcValueLabel(t, 'exploitation', props.item.ssvc_exploitation)]
        if (props.item.ssvc_automatable) {
            parts.push(t('gcve.ssvc.automatable_label') + ': ' + ssvcValueLabel(t, 'automatable', props.item.ssvc_automatable))
        }
        if (props.item.ssvc_technical_impact) {
            parts.push(t('gcve.ssvc.technical_impact_label') + ': ' + ssvcValueLabel(t, 'technical_impact', props.item.ssvc_technical_impact))
        }
        return tooltip('ssvc', ...parts)
    })

    const vexColor = computed(() => vexSeverityColor(props.item.vex_severity))
    const vexTooltip = computed(() =>
        tooltip(
            'vex',
            t('gcve.vex_tooltip', {
                vendors: formatList(
                    (props.item.vex_vendors || []).map((vendor) =>
                        te(`gcve.vex_vendor.${vendor}`) ? t(`gcve.vex_vendor.${vendor}`) : vendor
                    )
                ),
                count: formatNumber(Number(props.item.vex_known_affected || 0))
            })
        )
    )
</script>

<style scoped>
    .gcve-scores {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 6px;
    }

    .gcve-cvss {
        display: inline-flex;
        align-items: center;
        min-height: 24px;
        padding: 0 10px;
        border-radius: 12px;
        font-size: 0.8125rem;
        white-space: nowrap;
    }

    .gcve-vex {
        display: inline-flex;
        align-items: center;
        min-height: 24px;
        padding: 0 10px;
        border: 1px solid;
        border-radius: 12px;
        font-size: 0.8125rem;
        font-weight: 600;
        white-space: nowrap;
    }
</style>
