<template>
    <BaseToolbarFilter
        :title="'gcve.title'"
        total-count-title="gcve.total_count"
        :total-count="totalCount"
        :currently-showing-count="currentlyShowingCount"
        :initial-filter="filter"
        :show-day-ranges="true"
        :show-sort="true"
        @update-filter="handleBaseUpdate"
    >
        <template #custom-filters>
            <div class="gcve-toolbar-filters">
                <v-chip
                    v-for="name in THREE_STATE"
                    :key="name"
                    size="small"
                    :color="filter[name] === 'ALL' ? 'default' : 'primary'"
                    :variant="filter[name] === 'ALL' ? 'outlined' : 'flat'"
                    :title="threeStateTooltip(name)"
                    :data-test="`gcve-filter-${name}`"
                    @click="cycle(name)"
                >
                    <v-icon>{{ threeStateIcon(name) }}</v-icon>
                </v-chip>

                <v-chip
                    size="small"
                    :color="filter.kev === true ? 'error' : 'default'"
                    :variant="filter.kev === true ? 'flat' : 'outlined'"
                    :title="filter.kev === true ? t('gcve.filter.kev_only') : t('gcve.filter.kev_any')"
                    data-test="gcve-filter-kev"
                    @click="set({ kev: filter.kev === true ? 'ALL' : true })"
                >
                    <v-icon start>mdi-alert-octagon</v-icon>
                    {{ t('gcve.kev') }}
                </v-chip>

                <GcveFilterMenu
                    name="cvss"
                    :label="t('gcve.filter.cvss')"
                    :tooltip="t('gcve.full_name.cvss')"
                    icon="mdi-gauge"
                    :active-count="cvssCount"
                    @clear="set({ severity: [], cvss_min: null, cvss_max: null })"
                >
                    <div class="text-label-medium">{{ t('gcve.filter.cvss_range', { min: cvssRange[0], max: cvssRange[1] }) }}</div>
                    <v-range-slider
                        v-model="cvssRange"
                        :min="0"
                        :max="10"
                        :step="0.1"
                        density="compact"
                        hide-details
                        thumb-label
                        data-test="gcve-cvss-range"
                        @end="applyCvssRange"
                        @keydown="keepSliderKey"
                        @keyup="applyCvssRange(cvssRange)"
                    />
                    <div class="d-flex flex-wrap ga-1">
                        <v-chip
                            v-for="severity in [...SEVERITIES, 'UNSCORED']"
                            :key="severity"
                            size="small"
                            :variant="(filter.severity ?? []).includes(severity) ? 'flat' : 'outlined'"
                            :color="(filter.severity ?? []).includes(severity) ? 'primary' : 'default'"
                            @click="toggleIn('severity', severity)"
                        >
                            <span
                                v-if="severity !== 'UNSCORED'"
                                class="gcve-swatch me-1"
                                :style="{ backgroundColor: severityColor(severity) }"
                            />
                            {{ severity === 'UNSCORED' ? t('gcve.unscored') : t(`cvss_calculator.${severity.toLowerCase()}`) }}
                        </v-chip>
                    </div>
                </GcveFilterMenu>

                <GcveFilterMenu
                    name="epss"
                    :label="t('gcve.filter.epss')"
                    :tooltip="t('gcve.full_name.epss')"
                    icon="mdi-chart-bell-curve"
                    :active-count="epssCount"
                    @clear="set({ epss_min: null, epss_max: null })"
                >
                    <div class="text-label-medium">{{ t('gcve.filter.epss_range', { min: epssRange[0], max: epssRange[1] }) }}</div>
                    <v-range-slider
                        v-model="epssRange"
                        :min="0"
                        :max="100"
                        :step="1"
                        density="compact"
                        hide-details
                        thumb-label
                        data-test="gcve-epss-range"
                        @end="applyEpssRange"
                        @keydown="keepSliderKey"
                        @keyup="applyEpssRange(epssRange)"
                    />
                </GcveFilterMenu>

                <GcveFilterMenu
                    name="vex"
                    :label="t('gcve.filter.vex')"
                    :tooltip="t('gcve.full_name.vex')"
                    icon="mdi-shield-check-outline"
                    :active-count="vexCount"
                    @clear="set({ vex_vendor: [], vex_severity: [], vex_known_affected: 'ALL' })"
                >
                    <v-select
                        :model-value="filter.vex_vendor ?? []"
                        :items="VEX_VENDORS.map((value) => ({ title: t(`gcve.vex_vendor.${value}`), value }))"
                        :label="t('gcve.filter.vex_vendor')"
                        multiple
                        chips
                        closable-chips
                        density="compact"
                        variant="outlined"
                        hide-details
                        @update:model-value="(value: string[]) => set({ vex_vendor: value })"
                    />
                    <v-select
                        :model-value="filter.vex_severity ?? []"
                        :items="VEX_SEVERITIES.map((value) => ({ title: t(`gcve.vex_severity.${value}`), value }))"
                        :label="t('gcve.filter.vex_severity')"
                        multiple
                        chips
                        closable-chips
                        density="compact"
                        variant="outlined"
                        hide-details
                        @update:model-value="(value: string[]) => set({ vex_severity: value })"
                    />
                    <v-select
                        :model-value="filter.vex_known_affected ?? 'ALL'"
                        :items="anyYesNo"
                        :label="t('gcve.filter.vex_known_affected')"
                        density="compact"
                        variant="outlined"
                        hide-details
                        @update:model-value="(value: boolean | 'ALL') => set({ vex_known_affected: value })"
                    />
                </GcveFilterMenu>

                <GcveFilterMenu
                    name="ssvc"
                    :label="t('gcve.filter.ssvc')"
                    :tooltip="t('gcve.full_name.ssvc')"
                    icon="mdi-sitemap-outline"
                    :active-count="ssvcCount"
                    @clear="set({ ssvc_exploitation: [], ssvc_automatable: [], ssvc_technical_impact: [] })"
                >
                    <v-select
                        :model-value="filter.ssvc_exploitation ?? []"
                        :items="SSVC_EXPLOITATION.map((value) => ({ title: t(`gcve.ssvc.exploitation_${value}`), value }))"
                        :label="t('gcve.ssvc.exploitation_label')"
                        multiple
                        chips
                        closable-chips
                        density="compact"
                        variant="outlined"
                        hide-details
                        @update:model-value="(value: string[]) => set({ ssvc_exploitation: value })"
                    />
                    <v-select
                        :model-value="filter.ssvc_automatable ?? []"
                        :items="SSVC_AUTOMATABLE.map((value) => ({ title: t(`gcve.ssvc.automatable_${value}`), value }))"
                        :label="t('gcve.ssvc.automatable_label')"
                        multiple
                        chips
                        closable-chips
                        density="compact"
                        variant="outlined"
                        hide-details
                        @update:model-value="(value: string[]) => set({ ssvc_automatable: value })"
                    />
                    <v-select
                        :model-value="filter.ssvc_technical_impact ?? []"
                        :items="SSVC_TECHNICAL_IMPACT.map((value) => ({ title: t(`gcve.ssvc.technical_impact_${value}`), value }))"
                        :label="t('gcve.ssvc.technical_impact_label')"
                        multiple
                        chips
                        closable-chips
                        density="compact"
                        variant="outlined"
                        hide-details
                        @update:model-value="(value: string[]) => set({ ssvc_technical_impact: value })"
                    />
                </GcveFilterMenu>

                <GcveFilterMenu
                    name="products"
                    :label="t('gcve.filter.products')"
                    icon="mdi-package-variant-closed"
                    :active-count="(filter.vendor?.length ?? 0) + (filter.product?.length ?? 0)"
                    :min-width="380"
                    @clear="set({ vendor: [], product: [] })"
                >
                    <GcveFacetSelect
                        field="vendor"
                        :model-value="filter.vendor ?? []"
                        :label="t('gcve.filter.vendor')"
                        @update:model-value="(value: string[]) => set({ vendor: value })"
                    />
                    <GcveFacetSelect
                        field="product"
                        :model-value="filter.product ?? []"
                        :vendors="filter.vendor ?? []"
                        :label="t('gcve.filter.product')"
                        @update:model-value="(value: string[]) => set({ product: value })"
                    />
                </GcveFilterMenu>

                <GcveFilterMenu
                    name="kind"
                    :label="t('gcve.filter.kind')"
                    icon="mdi-identifier"
                    :active-count="filter.kind?.length ?? 0"
                    @clear="set({ kind: [] })"
                >
                    <div class="d-flex flex-wrap ga-1">
                        <v-chip
                            v-for="kind in KINDS"
                            :key="kind"
                            size="small"
                            :variant="(filter.kind ?? []).includes(kind) ? 'flat' : 'outlined'"
                            :color="(filter.kind ?? []).includes(kind) ? 'primary' : 'default'"
                            @click="toggleIn('kind', kind)"
                        >
                            {{ kind }}
                        </v-chip>
                    </div>
                </GcveFilterMenu>
            </div>
        </template>

        <template #sort-buttons>
            <v-menu location="bottom">
                <template #activator="{ props: menuProps }">
                    <v-chip
                        v-bind="menuProps"
                        size="small"
                        color="primary"
                        variant="flat"
                        :title="t('gcve.sort.choose')"
                        data-test="gcve-sort"
                    >
                        <v-icon start>mdi-sort</v-icon>
                        {{ t(`gcve.sort.${sortField}`) }}
                    </v-chip>
                </template>
                <v-list density="compact">
                    <v-list-item
                        v-for="field in SORT_FIELDS"
                        :key="field"
                        :active="field === sortField"
                        :title="t(`gcve.sort.${field}`)"
                        @click="setSort(field, sortDirection)"
                    />
                </v-list>
            </v-menu>
            <v-chip
                size="small"
                variant="outlined"
                :title="sortDirection === 'DESC' ? t('gcve.sort.descending') : t('gcve.sort.ascending')"
                data-test="gcve-sort-direction"
                @click="setSort(sortField, sortDirection === 'DESC' ? 'ASC' : 'DESC')"
            >
                <v-icon>{{ sortDirection === 'DESC' ? 'mdi-arrow-down' : 'mdi-arrow-up' }}</v-icon>
            </v-chip>
        </template>
    </BaseToolbarFilter>
</template>

<script setup lang="ts">
    import { computed, onMounted, ref } from 'vue'
    import { useI18n } from 'vue-i18n'
    import BaseToolbarFilter from '@/components/common/BaseToolbarFilter.vue'
    import GcveFacetSelect from '@/components/gcve/GcveFacetSelect.vue'
    import GcveFilterMenu from '@/components/gcve/GcveFilterMenu.vue'
    import {
        KINDS,
        SEVERITIES,
        SORT_FIELDS,
        SSVC_AUTOMATABLE,
        SSVC_EXPLOITATION,
        SSVC_TECHNICAL_IMPACT,
        VEX_SEVERITIES,
        VEX_VENDORS,
        severityColor,
        type SortField
    } from '@/components/gcve/gcve-format'
    import { DEFAULT_GCVE_SORT, type GcveFilter } from '@/api/gcve'

    type ThreeStateName = 'read' | 'important' | 'relevant'
    type ListName = 'severity' | 'kind'

    const THREE_STATE: ThreeStateName[] = ['read', 'important', 'relevant']
    const ICONS: Record<ThreeStateName, [string, string, string]> = {
        read: ['mdi-eye-outline', 'mdi-eye', 'mdi-eye-off'],
        important: ['mdi-star-outline', 'mdi-star', 'mdi-star-off'],
        relevant: ['mdi-thumbs-up-down-outline', 'mdi-thumb-up', 'mdi-thumb-down']
    }
    const TOOLTIPS: Record<ThreeStateName, [string, string]> = {
        read: ['assess.tooltip.filter_read', 'assess.tooltip.filter_unread'],
        important: ['assess.tooltip.filter_important', 'assess.tooltip.filter_unimportant'],
        relevant: ['assess.tooltip.filter_relevant', 'assess.tooltip.filter_irrelevant']
    }

    const emit = defineEmits<{ (e: 'update-filter', filter: GcveFilter): void }>()

    const { t } = useI18n()

    // As in the news items list, unread vulnerabilities are shown first.
    const filter = ref<GcveFilter>({
        search: '',
        range: 'ALL',
        sort: DEFAULT_GCVE_SORT,
        read: false,
        important: 'ALL',
        relevant: 'ALL',
        kev: 'ALL',
        kind: [],
        severity: [],
        cvss_min: null,
        cvss_max: null,
        epss_min: null,
        epss_max: null,
        vex_vendor: [],
        vex_severity: [],
        vex_known_affected: 'ALL',
        ssvc_exploitation: [],
        ssvc_automatable: [],
        ssvc_technical_impact: [],
        vendor: [],
        product: []
    })
    const totalCount = ref(0)
    const currentlyShowingCount = ref(0)

    const cvssRange = ref<[number, number]>([0, 10])
    const epssRange = ref<[number, number]>([0, 100])

    const anyYesNo = computed(() => [
        { title: t('toolbar_filter.all'), value: 'ALL' },
        { title: t('common.yes'), value: true },
        { title: t('common.no'), value: false }
    ])

    const emitFilter = (): void => emit('update-filter', { ...filter.value })

    const set = (change: Partial<GcveFilter>): void => {
        filter.value = { ...filter.value, ...change }
        if ('cvss_min' in change || 'cvss_max' in change) {
            cvssRange.value = [filter.value.cvss_min ?? 0, filter.value.cvss_max ?? 10]
        }
        if ('epss_min' in change || 'epss_max' in change) {
            epssRange.value = [Math.round((filter.value.epss_min ?? 0) * 100), Math.round((filter.value.epss_max ?? 1) * 100)]
        }
        emitFilter()
    }

    // The base toolbar owns search, the day range and its own sort; merge what it reports.
    const handleBaseUpdate = (update: Partial<GcveFilter>): void => {
        set({ search: update.search ?? '', range: update.range ?? 'ALL' })
    }

    const cycle = (name: ThreeStateName): void => {
        const value = filter.value[name]
        set({ [name]: value === 'ALL' ? true : value === true ? false : 'ALL' })
    }

    const threeStateIcon = (name: ThreeStateName): string => {
        const value = filter.value[name]
        return ICONS[name][value === 'ALL' ? 0 : value === true ? 1 : 2]
    }

    const threeStateTooltip = (name: ThreeStateName): string => {
        const value = filter.value[name]
        if (value === 'ALL') return t('assess.tooltip.filter_all')
        return t(TOOLTIPS[name][value === true ? 0 : 1])
    }

    const toggleIn = (name: ListName, value: string): void => {
        const current = filter.value[name] ?? []
        set({ [name]: current.includes(value) ? current.filter((entry) => entry !== value) : [...current, value] })
    }

    // A slider says `end` when a pointer lets go of a thumb, and only then. A thumb moved with the
    // keyboard changes the range without one, so the range is applied when a key is released as
    // well: once for a key held down, and not at all for a key that changed nothing.
    const applyCvssRange = (value: [number, number]): void => {
        const cvss_min = value[0] > 0 ? value[0] : null
        const cvss_max = value[1] < 10 ? value[1] : null
        if (cvss_min !== filter.value.cvss_min || cvss_max !== filter.value.cvss_max) set({ cvss_min, cvss_max })
    }

    const applyEpssRange = (value: [number, number]): void => {
        const epss_min = value[0] > 0 ? value[0] / 100 : null
        const epss_max = value[1] < 100 ? value[1] / 100 : null
        if (epss_min !== filter.value.epss_min || epss_max !== filter.value.epss_max) set({ epss_min, epss_max })
    }

    // A key a thumb used (the slider prevents the default of those: the arrows, Home, End, Page Up
    // and Page Down) goes no further. The list shortcuts listen on window for the same keys and
    // would open, close or walk the cards behind the menu, taking the focus off the thumb.
    const keepSliderKey = (event: KeyboardEvent): void => {
        if (event.defaultPrevented) event.stopPropagation()
    }

    const cvssCount = computed(
        () => (filter.value.severity?.length ?? 0) + (filter.value.cvss_min !== null || filter.value.cvss_max !== null ? 1 : 0)
    )
    const epssCount = computed(() => (filter.value.epss_min !== null || filter.value.epss_max !== null ? 1 : 0))
    const vexCount = computed(
        () =>
            (filter.value.vex_vendor?.length ?? 0) +
            (filter.value.vex_severity?.length ?? 0) +
            (filter.value.vex_known_affected !== 'ALL' ? 1 : 0)
    )
    const ssvcCount = computed(
        () =>
            (filter.value.ssvc_exploitation?.length ?? 0) +
            (filter.value.ssvc_automatable?.length ?? 0) +
            (filter.value.ssvc_technical_impact?.length ?? 0)
    )

    const sortField = computed<SortField>(() => {
        const field = (filter.value.sort || DEFAULT_GCVE_SORT).replace(/_(ASC|DESC)$/, '') as SortField
        return SORT_FIELDS.includes(field) ? field : 'PUBLISHED'
    })
    const sortDirection = computed<'ASC' | 'DESC'>(() => ((filter.value.sort || '').endsWith('_ASC') ? 'ASC' : 'DESC'))

    const setSort = (field: SortField, direction: 'ASC' | 'DESC'): void => set({ sort: `${field}_${direction}` })

    onMounted(() => emitFilter())

    defineExpose({
        filter,
        updateDataCount: (count: number) => (totalCount.value = count),
        updateCurrentlyShowingCount: (count: number) => (currentlyShowingCount.value = count)
    })
</script>

<style scoped>
    .gcve-toolbar-filters {
        display: flex;
        flex-wrap: wrap;
        gap: 4px;
    }

    .gcve-swatch {
        display: inline-block;
        width: 10px;
        height: 10px;
        border-radius: 50%;
    }
</style>
