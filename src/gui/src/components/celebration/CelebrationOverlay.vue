<template>
    <!-- Decoration only: above everything, out of the way of every click and every screen reader. -->
    <Teleport to="body">
        <div
            v-if="running"
            ref="layerRef"
            class="celebration-layer"
            aria-hidden="true"
            data-test="celebration-layer"
        >
            <canvas
                ref="canvasRef"
                class="celebration-layer__trail"
            />
            <div
                ref="actorRef"
                class="celebration-layer__actor"
                :data-creature="running.creature.id"
                :style="{ width: `${running.width}px`, height: `${running.height}px` }"
            >
                <component :is="running.drawing" />
            </div>
            <!-- What the creature let go of, or the scene it plays in: on its own, after the creature (in front of it, unless it says otherwise). -->
            <component
                :is="running.prop"
                v-if="running.prop && shown"
                v-bind="shown"
                data-test="celebration-prop"
            />
        </div>
    </Teleport>
</template>

<script setup lang="ts">
    import { markRaw, nextTick, onMounted, onUnmounted, ref, shallowRef, type Component } from 'vue'
    import { CELEBRATION_EVENT, useCelebrationsAllowed, type CelebrationDetail } from '@/composables/useCelebration'
    import { CREATURES, pickCreature, type Creature, type CreatureId, type PropProps } from './creatures'
    import { pointOn, poseAt, poseTransform, type Direction } from './choreography'
    import { createTrail } from './trail'

    /** A creature's box is 4:3. */
    const BOX_RATIO = 0.75
    /** How long the trail may go on fading once the creature has left, in milliseconds. */
    const LINGER_MS = 1600
    /** A frame that took longer than this (a busy tab) moves the trail as if it took this long. */
    const LONGEST_STEP_S = 0.05

    type Running = { creature: Creature; drawing: Component; prop: Component | null; width: number; height: number }

    /*
     * What a drawing can read from its box while it crosses, as CSS custom properties:
     *   --celebration-lean    how far the box is turned (an angle): what has to stay level under or on a creature turns back by it
     *   --celebration-stride  where the creature is in a stride (0 to 1): its feet follow the ground it covers
     *   --celebration-act     how far it is through what it stops to do on the way (0 before, 1 after)
     * And what everything on the layer can read, a prop too:
     *   --celebration-progress  how far the crossing has got (0 to 1): a scene keeps the creature's time by it
     */

    const running = shallowRef<Running | null>(null)
    /** Set once the creature's prop has come on: where the creature was, which way it goes, and how big things are. */
    const shown = shallowRef<PropProps | null>(null)
    const layerRef = ref<HTMLElement | null>(null)
    const canvasRef = ref<HTMLCanvasElement | null>(null)
    const actorRef = ref<HTMLElement | null>(null)
    const allowed = useCelebrationsAllowed()

    let busy = false
    let gone = false
    let last: CreatureId | null = null
    let frame = 0
    let watchdog: ReturnType<typeof setTimeout> | undefined

    const wantsStillness = (): boolean => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

    /** Big enough to enjoy, small enough to cross a phone's screen. */
    const boxWidth = (creature: Creature): number => {
        const fitted = Math.min(window.innerWidth, window.innerHeight * 1.2) * 0.34
        return Math.round(Math.min(380, Math.max(180, fitted)) * creature.scale)
    }

    const finish = (): void => {
        cancelAnimationFrame(frame)
        clearTimeout(watchdog)
        running.value = null
        shown.value = null
        busy = false
    }

    const fly = (creature: Creature, width: number, height: number, direction: Direction): void => {
        const trail = createTrail(creature.trail, canvasRef.value)
        let started: number | null = null
        let previous = 0

        // A hidden tab gets no frames: do not leave the creature waiting for when it comes back.
        watchdog = setTimeout(finish, creature.duration + LINGER_MS + 1000)

        const tick = (now: number): void => {
            const dt = started === null ? 0 : Math.min(LONGEST_STEP_S, Math.max(0, (now - previous) / 1000))
            started ??= now
            const elapsed = now - started
            previous = now

            const view = { width: window.innerWidth, height: window.innerHeight }
            trail.resize(view.width, view.height)

            const actor = actorRef.value
            layerRef.value?.style.setProperty('--celebration-progress', Math.min(1, elapsed / creature.duration).toFixed(4))
            if (elapsed <= creature.duration) {
                const pose = poseAt(elapsed / creature.duration, {
                    kind: creature.path,
                    view,
                    size: width,
                    duration: creature.duration,
                    direction
                })
                if (actor) {
                    actor.style.transform = poseTransform(pose, width, height, direction)
                    actor.style.setProperty('--celebration-lean', `${pose.angle.toFixed(2)}deg`)
                    actor.style.setProperty('--celebration-stride', pose.stride.toFixed(3))
                    // Never rounded up: a drawing changes for good at 1, and the act is over only when it is.
                    actor.style.setProperty('--celebration-act', (Math.floor(pose.act * 1000) / 1000).toFixed(3))
                    actor.style.visibility = 'visible'
                }
                const { prop } = creature
                if (prop && !shown.value && pose.act >= (prop.at ?? 0)) {
                    const from = pointOn(pose, { x: (prop.from?.x ?? 0) * width, y: (prop.from?.y ?? 0) * width }, direction)
                    shown.value = { from, view, size: width, direction }
                }
                trail.step({
                    dt,
                    emitter: pointOn(pose, { x: creature.emitter.x * width, y: creature.emitter.y * width }, direction),
                    centre: { x: pose.x, y: pose.y },
                    size: width,
                    direction
                })
            } else {
                if (actor) actor.style.visibility = 'hidden'
                trail.step({ dt, emitter: null, centre: null, size: width, direction })
                if (!trail.alive || elapsed > creature.duration + LINGER_MS) {
                    finish()
                    return
                }
            }
            frame = requestAnimationFrame(tick)
        }
        frame = requestAnimationFrame(tick)
    }

    const play = async (detail: CelebrationDetail): Promise<void> => {
        // One at a time: a second publish while a creature is crossing just shares it.
        if (busy) return
        if (!detail.force && (!allowed.value || wantsStillness() || document.visibilityState === 'hidden')) return

        const creature = (detail.creature && CREATURES[detail.creature]) || pickCreature(last)
        busy = true
        try {
            // The prop comes with the drawing: there is no waiting for it when its moment comes.
            const [drawing, prop] = await Promise.all([creature.load(), creature.prop?.load()])
            // The application went while the drawing was loading (signing out): nowhere left to show it.
            if (gone) return
            const width = boxWidth(creature)
            const height = Math.round(width * BOX_RATIO)
            running.value = { creature, drawing: markRaw(drawing.default), prop: prop ? markRaw(prop.default) : null, width, height }
            last = creature.id
            await nextTick()
            fly(creature, width, height, Math.random() < 0.5 ? 1 : -1)
        } catch (error) {
            // Decoration must never get in the way of the work it celebrates.
            console.error('[Celebration] could not show the creature:', error)
            finish()
        }
    }

    const onCelebration = (event: Event): void => {
        void play((event as CustomEvent<CelebrationDetail | undefined>).detail ?? {})
    }

    onMounted(() => window.addEventListener(CELEBRATION_EVENT, onCelebration))

    onUnmounted(() => {
        gone = true
        window.removeEventListener(CELEBRATION_EVENT, onCelebration)
        finish()
    })
</script>

<style scoped>
    .celebration-layer {
        position: fixed;
        inset: 0;
        /* Above Vuetify's overlays (dialogs, menus and snackbars stack from 2000). */
        z-index: 100000;
        overflow: hidden;
        contain: layout paint style;
        pointer-events: none;
    }

    .celebration-layer__trail {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
    }

    .celebration-layer__actor {
        position: absolute;
        top: 0;
        left: 0;
        /* Shown by the first frame, once it is in its place off the edge. */
        visibility: hidden;
        will-change: transform;
    }

    .celebration-layer__actor :deep(svg) {
        display: block;
        width: 100%;
        height: 100%;
        overflow: visible;
    }
</style>
