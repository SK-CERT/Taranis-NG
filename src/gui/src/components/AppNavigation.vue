<script setup lang="ts">
    import { computed, ref, shallowRef, watch } from 'vue'
    import { useDisplay, useLocale } from 'vuetify'

    const MIN_WIDTH = 160
    const KEYBOARD_STEP = 16
    const WIDTH_STORAGE_KEY = 'taranis-navigation-width'

    const props = withDefaults(defineProps<{ resizable?: boolean }>(), { resizable: true })
    const visible = defineModel<boolean>({ required: true })
    const { width: viewportWidth } = useDisplay()
    const { isRtl } = useLocale()

    const preferredWidth = shallowRef(loadWidth())
    const drag = ref<{ pointerId: number; startX: number; startWidth: number; width: number } | null>(null)
    const maxWidth = computed(() => (props.resizable ? Math.max(MIN_WIDTH, Math.floor(viewportWidth.value / 4)) : MIN_WIDTH))
    const drawerWidth = computed(() => clampWidth(drag.value?.width ?? preferredWidth.value))
    const canResize = computed(() => visible.value && maxWidth.value > MIN_WIDTH)

    watch(canResize, (enabled) => {
        if (!enabled) drag.value = null
    })

    function loadWidth(): number {
        try {
            const stored = Number(localStorage.getItem(WIDTH_STORAGE_KEY))
            if (Number.isFinite(stored) && stored >= MIN_WIDTH) return Math.round(stored)
        } catch {
            // The browser may block access to local storage.
        }
        return MIN_WIDTH
    }

    function clampWidth(width: number): number {
        return Math.min(maxWidth.value, Math.max(MIN_WIDTH, Math.round(width)))
    }

    function saveWidth(width: number): void {
        const nextWidth = clampWidth(width)
        if (nextWidth === clampWidth(preferredWidth.value)) return

        preferredWidth.value = nextWidth
        try {
            localStorage.setItem(WIDTH_STORAGE_KEY, String(nextWidth))
        } catch {
            // The new width remains usable for the current page.
        }
    }

    function startResize(event: PointerEvent): void {
        if (event.button !== 0 || drag.value) return

        const handle = event.currentTarget as HTMLElement
        handle.setPointerCapture(event.pointerId)
        const width = drawerWidth.value
        drag.value = { pointerId: event.pointerId, startX: event.clientX, startWidth: width, width }
    }

    function moveResize(event: PointerEvent): void {
        if (drag.value?.pointerId !== event.pointerId) return

        const delta = event.clientX - drag.value.startX
        drag.value.width = drag.value.startWidth + (isRtl.value ? -delta : delta)
    }

    function finishResize(event: PointerEvent): void {
        if (drag.value?.pointerId !== event.pointerId) return

        saveWidth(drawerWidth.value)
        drag.value = null
    }

    function cancelResize(event: PointerEvent): void {
        if (drag.value?.pointerId === event.pointerId) drag.value = null
    }

    function resizeWithKeyboard(event: KeyboardEvent): void {
        if (drag.value) return

        const step = isRtl.value ? -KEYBOARD_STEP : KEYBOARD_STEP
        switch (event.key) {
            case 'ArrowLeft':
                saveWidth(drawerWidth.value - step)
                break
            case 'ArrowRight':
                saveWidth(drawerWidth.value + step)
                break
            case 'Home':
                saveWidth(MIN_WIDTH)
                break
            case 'End':
                saveWidth(maxWidth.value)
                break
            default:
                return
        }
        event.preventDefault()
        // The key was the handle's. The list shortcuts listen for the same keys on window
        // (ArrowRight opens the current item, ArrowLeft closes it, Home and End move through
        // the list) and must not act on it as well.
        event.stopPropagation()
    }
</script>

<template>
    <v-navigation-drawer
        id="app-navigation"
        v-model="visible"
        :width="drawerWidth"
        class="app-navigation"
        :class="{ 'app-navigation--resizing': drag }"
    >
        <slot />

        <div
            v-if="canResize"
            class="app-navigation__resize"
            role="separator"
            tabindex="0"
            aria-orientation="vertical"
            aria-controls="app-navigation"
            :aria-label="$t('main_menu.resize_sidebar')"
            :aria-valuemin="MIN_WIDTH"
            :aria-valuemax="maxWidth"
            :aria-valuenow="drawerWidth"
            @pointerdown="startResize"
            @pointermove="moveResize"
            @pointerup="finishResize"
            @pointercancel="cancelResize"
            @lostpointercapture="cancelResize"
            @touchstart.stop
            @keydown="resizeWithKeyboard"
        />
    </v-navigation-drawer>
</template>

<style scoped>
    .app-navigation {
        background-color: var(--color-drawer-bg) !important;
    }

    .app-navigation--resizing,
    :global(.app-navigation--resizing ~ .v-main) {
        transition: none;
    }

    .app-navigation__resize {
        position: absolute;
        z-index: 1;
        inset-block-start: 50%;
        /* Inset starts at the inner edge of Vuetify's 1px drawer border. */
        inset-inline-end: calc(-9px - var(--workspace-gutter) / 2);
        translate: 0 -50%;
        display: grid;
        place-items: center;
        width: 16px;
        height: 48px;
        cursor: ew-resize;
        touch-action: none;
        user-select: none;
    }

    .app-navigation__resize::before {
        width: 4px;
        height: 32px;
        border-radius: 2px;
        background-color: rgba(var(--v-theme-on-surface), 0.45);
        content: '';
    }

    .app-navigation__resize:hover::before,
    .app-navigation__resize:focus-visible::before,
    .app-navigation--resizing .app-navigation__resize::before {
        background-color: rgb(var(--v-theme-primary));
    }

    .app-navigation__resize:focus-visible {
        outline: 2px solid rgb(var(--v-theme-primary));
        outline-offset: -2px;
    }
</style>
