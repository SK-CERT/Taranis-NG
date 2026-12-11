<template>
    <!-- What the penguin chick throws at whoever is watching: it comes at the screen and bursts on it. -->
    <div
        class="snb"
        :style="flight"
    >
        <div class="snb-near">
            <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
            <!-- prettier-ignore -->
            <svg class="snb-drawing" viewBox="-110 -110 220 220" xmlns="http://www.w3.org/2000/svg">
                <defs>
                    <radialGradient id="snb-snow" cx="0.38" cy="0.32" r="0.8">
                        <stop offset="0" stop-color="#ffffff" />
                        <stop offset="0.6" stop-color="#eef5fd" />
                        <stop offset="1" stop-color="#c7dcf3" />
                    </radialGradient>
                    <radialGradient id="snb-splat" gradientUnits="userSpaceOnUse" cx="-8" cy="-12" r="104">
                        <stop offset="0" stop-color="#ffffff" />
                        <stop offset="0.45" stop-color="#eaf2fc" />
                        <stop offset="0.8" stop-color="#cfe0f5" />
                        <stop offset="1" stop-color="#b3cdee" />
                    </radialGradient>
                    <radialGradient id="snb-lump" cx="0.36" cy="0.3" r="0.85">
                        <stop offset="0" stop-color="#ffffff" />
                        <stop offset="0.5" stop-color="#e1ecfa" />
                        <stop offset="1" stop-color="#a9c5ea" />
                    </radialGradient>
                    <path id="snb-spark" d="M0 -10 Q 1.6 -1.6 10 0 Q 1.6 1.6 0 10 Q -1.6 1.6 -10 0 Q -1.6 -1.6 0 -10 Z" />
                </defs>

                <!-- On its way: the same lumpy ball the chick held, turning as it comes -->
                <g class="snb-ball">
                    <path d="M44.1 -12 Q46.6 0 44.3 12.1 T32.8 32.6 T11.8 44.9 T-12.2 45.6 T-31.9 32.6 T-42.3 11.4 T-44.4 -12.6 T-33.5 -32.8 T-11.7 -43.5 T12.8 -45.5 T33.6 -34.2 T44.1 -12 Z" fill="url(#snb-snow)" stroke="#8fb2dc" stroke-width="4" stroke-linejoin="round" />
                    <path d="M-27 16 Q -4 37 27 20" fill="none" stroke="#b9d3f0" stroke-width="6" stroke-linecap="round" opacity="0.9" />
                    <circle cx="-15" cy="-17" r="8.6" fill="#fff" />
                    <circle cx="12" cy="8" r="4" fill="#dcebfb" />
                    <circle cx="18" cy="-18" r="3.2" fill="#dcebfb" />
                    <path d="M-6 26 q 5 4 10 0 M-30 -2 q 2 6 7 8" fill="none" stroke="#dcebfb" stroke-width="2.4" stroke-linecap="round" />
                </g>

                <!-- On the screen: a flash, lumps flying off, and the splat itself -->
                <circle class="snb-ring" r="58" fill="none" stroke="#a5d8ff" stroke-width="7" />

                <g class="snb-fall">
                    <g class="snb-fling">
                        <g transform="rotate(-83.2)"><g class="snb-chunk snb-chunk--near"><path d="M6.7 -1.8 Q7.1 0 6.6 1.7 T4.8 4.8 T1.8 6.6 T-1.6 6.4 T-4.6 4.6 T-6.5 1.7 T-6.6 -1.8 T-4.8 -4.7 T-1.7 -6.2 T1.7 -6.1 T4.8 -4.7 T6.7 -1.8 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-1.9" cy="-1.9" r="1.6" fill="#fff" /></g></g>
                        <g transform="rotate(-44.6)"><g class="snb-chunk snb-chunk--far snb-chunk--late"><path d="M5.8 -1.6 Q6.1 0 5.9 1.6 T4.5 4.4 T1.6 6 T-1.5 5.8 T-4.4 4.3 T-6.2 1.7 T-6.1 -1.6 T-4.4 -4.4 T-1.6 -5.8 T1.5 -5.7 T4.2 -4.2 T5.8 -1.6 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-1.7" cy="-1.7" r="1.5" fill="#fff" /></g></g>
                        <g transform="rotate(-13.9)"><g class="snb-chunk snb-chunk--mid"><path d="M7.5 -1.9 Q8.3 0 7.4 1.9 T5.1 5 T1.8 7.3 T-1.9 7.4 T-5.1 5.1 T-7.2 1.9 T-7.3 -1.9 T-5.4 -5.5 T-2.1 -7.3 T2.1 -7.4 T5.4 -5.5 T7.5 -1.9 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-2.1" cy="-2.1" r="1.9" fill="#fff" /></g></g>
                        <g transform="rotate(10.2)"><g class="snb-chunk snb-chunk--far"><path d="M8.2 -2.1 Q9 0 8.4 2.3 T6.1 6.1 T2.2 7.9 T-2.2 7.8 T-5.8 5.8 T-7.9 2.1 T-7.8 -2 T-5.6 -5.6 T-2 -7.8 T2.1 -7.8 T5.7 -5.7 T8.2 -2.1 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-2.3" cy="-2.3" r="2" fill="#fff" /></g></g>
                        <g transform="rotate(42.6)"><g class="snb-chunk snb-chunk--near snb-chunk--late"><path d="M7.8 -2.1 Q8.4 0 7.9 2.1 T5.6 5.5 T2 7.7 T-2 7.7 T-5.6 5.5 T-7.5 2.1 T-7.5 -2.1 T-5.6 -5.5 T-1.9 -7.6 T2.1 -7.8 T5.8 -5.7 T7.8 -2.1 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-2.2" cy="-2.2" r="1.9" fill="#fff" /></g></g>
                        <g transform="rotate(75.9)"><g class="snb-chunk snb-chunk--mid"><path d="M6 -1.6 Q6.4 0 6.1 1.7 T4.6 4.6 T1.7 6 T-1.7 6.1 T-4.5 4.6 T-5.9 1.6 T-6 -1.7 T-4.5 -4.4 T-1.6 -5.9 T1.6 -5.9 T4.4 -4.4 T6 -1.6 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-1.8" cy="-1.8" r="1.5" fill="#fff" /></g></g>
                        <g transform="rotate(115)"><g class="snb-chunk snb-chunk--far"><path d="M9.8 -2.7 Q10.4 0 9.4 2.4 T6.6 6.6 T2.4 9.3 T-2.4 9.2 T-6.9 6.7 T-9.8 2.6 T-9.3 -2.4 T-6.7 -6.9 T-2.6 -9.5 T2.6 -9.5 T7.2 -7.1 T9.8 -2.7 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-2.8" cy="-2.8" r="2.4" fill="#fff" /></g></g>
                        <g transform="rotate(142.3)"><g class="snb-chunk snb-chunk--mid snb-chunk--late"><path d="M6.7 -1.8 Q7.3 0 6.8 1.8 T5.1 5.1 T1.9 6.7 T-1.7 6.3 T-4.9 4.8 T-6.7 1.9 T-6.5 -1.8 T-4.9 -5 T-1.9 -6.6 T1.9 -6.7 T5 -5 T6.7 -1.8 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-2" cy="-2" r="1.7" fill="#fff" /></g></g>
                        <g transform="rotate(184.1)"><g class="snb-chunk snb-chunk--near"><path d="M9.5 -2.6 Q10.2 0 9.5 2.5 T7.1 7.2 T2.7 9.8 T-2.5 9.5 T-7.2 7.1 T-9.9 2.7 T-9.8 -2.6 T-7.1 -7.1 T-2.6 -10.2 T2.5 -10 T7 -7 T9.5 -2.6 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-2.9" cy="-2.9" r="2.5" fill="#fff" /></g></g>
                        <g transform="rotate(215.9)"><g class="snb-chunk snb-chunk--far"><path d="M7.4 -2 Q8 0 7.4 2 T5.5 5.6 T2.1 7.5 T-2 7.3 T-5.4 5.4 T-7.3 2 T-7.6 -2.1 T-5.6 -5.4 T-1.9 -7.2 T1.9 -7.3 T5.3 -5.3 T7.4 -2 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-2.2" cy="-2.2" r="1.9" fill="#fff" /></g></g>
                        <g transform="rotate(255.8)"><g class="snb-chunk snb-chunk--mid snb-chunk--late"><path d="M6 -1.7 Q6.3 0 5.8 1.5 T4.1 4.1 T1.5 5.7 T-1.5 5.8 T-4.1 4.1 T-5.7 1.5 T-5.8 -1.6 T-4.4 -4.5 T-1.7 -6 T1.7 -6 T4.5 -4.5 T6 -1.7 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2" stroke-linejoin="round" /><circle cx="-1.7" cy="-1.7" r="1.5" fill="#fff" /></g></g>
                    </g>
                </g>

                <g class="snb-slide">
                    <g class="snb-splat">
                        <path d="M52.1 -28.8 Q43.2 -18.1 59.6 -16.9 T82.8 -11.6 T83.6 -2.3 T61.8 8.1 T60.6 24.9 T77.5 45.3 T70.6 55.4 T44.5 47.8 T29 53.5 T28 75.1 T19.7 77.7 T3.6 60.2 T-15.5 63.5 T-33.3 83.5 T-44.4 78.1 T-37.5 56.5 T-41.6 52.6 T-64.4 61 T-72.3 51.4 T-56.9 31.3 T-50.3 20.1 T-63.8 14.5 T-65.4 2.4 T-54.2 -9.7 T-61.9 -26.8 T-78.3 -48 T-70.8 -58.5 T-47.2 -49.8 T-36.8 -54.6 T-37.3 -77.7 T-26 -82.2 T-8.9 -62.8 T7.5 -63.3 T21.9 -83.9 T32 -80.6 T31 -57.6 T38.7 -47.4 T57.5 -52.9 T62.9 -46.4 T52.1 -28.8 Z" transform="translate(0 7)" fill="#3b6fb5" opacity="0.22" />
                        <g transform="translate(-35.5 73.8)"><g class="snb-drip "><path d="M-6.5 0 C -6.5 15, -8.1 21.6, 0 30 C 8.1 21.6, 6.5 15, 6.5 0 Z" fill="#f1f7fe" stroke="#8fb2dc" stroke-width="3" stroke-linejoin="round" /><path d="M-1.9 9 v 9" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" /></g></g>
                        <g transform="translate(-62.3 51.3)"><g class="snb-drip snb-drip--b"><path d="M-5.5 0 C -5.5 12.5, -6.9 18, 0 25 C 6.9 18, 5.5 12.5, 5.5 0 Z" fill="#f1f7fe" stroke="#8fb2dc" stroke-width="3" stroke-linejoin="round" /><path d="M-1.6 7.5 v 7.5" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" /></g></g>
                        <g transform="translate(21.4 68.5)"><g class="snb-drip snb-drip--c"><path d="M-4.5 0 C -4.5 10, -5.6 14.4, 0 20 C 5.6 14.4, 4.5 10, 4.5 0 Z" fill="#f1f7fe" stroke="#8fb2dc" stroke-width="3" stroke-linejoin="round" /><path d="M-1.3 6 v 6" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" /></g></g>
                        <path d="M52.1 -28.8 Q43.2 -18.1 59.6 -16.9 T82.8 -11.6 T83.6 -2.3 T61.8 8.1 T60.6 24.9 T77.5 45.3 T70.6 55.4 T44.5 47.8 T29 53.5 T28 75.1 T19.7 77.7 T3.6 60.2 T-15.5 63.5 T-33.3 83.5 T-44.4 78.1 T-37.5 56.5 T-41.6 52.6 T-64.4 61 T-72.3 51.4 T-56.9 31.3 T-50.3 20.1 T-63.8 14.5 T-65.4 2.4 T-54.2 -9.7 T-61.9 -26.8 T-78.3 -48 T-70.8 -58.5 T-47.2 -49.8 T-36.8 -54.6 T-37.3 -77.7 T-26 -82.2 T-8.9 -62.8 T7.5 -63.3 T21.9 -83.9 T32 -80.6 T31 -57.6 T38.7 -47.4 T57.5 -52.9 T62.9 -46.4 T52.1 -28.8 Z" fill="url(#snb-splat)" stroke="#8fb2dc" stroke-width="4.5" stroke-linejoin="round" />
                        <path d="M105.9 -18.9 Q106.3 -17.3 105.9 -15.7 T104.4 -13 T101.5 -11.2 T98.4 -11.2 T95.6 -12.9 T93.9 -15.7 T93.7 -19 T95.4 -21.9 T98.3 -23.5 T101.5 -23.3 T104.3 -21.6 T105.9 -18.9 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2.4" stroke-linejoin="round" />
                        <path d="M36.1 90.7 Q37 92.5 36.1 94.4 T34.1 98 T30.9 99.8 T26.9 99.6 T23.3 97.9 T21.5 94.6 T21.6 90.6 T23.6 87.4 T27 85.2 T30.9 84.8 T34.1 87.1 T36.1 90.7 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2.4" stroke-linejoin="round" />
                        <path d="M-75.7 64.5 Q-75.2 66.5 -75.7 68.5 T-77.7 71.8 T-81.1 74 T-84.9 73.8 T-88.5 71.8 T-90.7 68.6 T-90.7 64.4 T-88.7 60.9 T-85.1 59.1 T-81 59.1 T-77.5 60.9 T-75.7 64.5 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2.4" stroke-linejoin="round" />
                        <path d="M-34.5 -96 Q-34.1 -94.4 -34.4 -92.7 T-36 -89.7 T-38.9 -88 T-42.3 -88 T-45.5 -89.6 T-47.3 -92.6 T-47.2 -96.2 T-45.6 -99.4 T-42.5 -101 T-38.9 -100.9 T-36 -99 T-34.5 -96 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2.4" stroke-linejoin="round" />
                        <path d="M84.9 -59.3 Q85.6 -57.5 85.2 -55.6 T83.3 -52.4 T80 -50.5 T76.4 -50.7 T73.2 -52.7 T71.4 -55.7 T71.5 -59.3 T73.2 -62.5 T76.2 -64.3 T80.1 -64.4 T83.1 -62.6 T84.9 -59.3 Z" fill="url(#snb-lump)" stroke="#8fb2dc" stroke-width="2.4" stroke-linejoin="round" />
                        <path d="M51.4 -13.5 Q56.9 0 53.4 14.7 T39.2 40.3 T13.8 55.7 T-15.7 55.5 T-41.7 40.5 T-53.8 15 T-52.3 -14.2 T-40.6 -40.3 T-16.1 -55.1 T14 -55 T37.4 -39.5 T51.4 -13.5 Z" fill="#c5d9f2" opacity="0.55" />
                        <path d="M43.3 -14.7 Q48.1 -3 45.1 9.7 T32.8 31.9 T10.8 45.2 T-14.7 45.1 T-37.2 32 T-47.7 10 T-46.4 -15.3 T-36.3 -37.8 T-15 -50.7 T11 -50.6 T31.2 -37.2 T43.3 -14.7 Z" fill="#ffffff" />
                        <path d="M14 34 Q 36 24 40 0" fill="none" stroke="#c5d9f2" stroke-width="5.5" stroke-linecap="round" opacity="0.7" />
                        <path d="M-62 -6 q 3 8 10 10 M52 -34 q 6 2 8 9 M-8 -64 q 7 -3 13 1 M44 50 q 6 -1 9 -7 M-46 46 q -6 -2 -8 -8" fill="none" stroke="#c5d9f2" stroke-width="3" stroke-linecap="round" opacity="0.95" />
                        <circle cx="-22" cy="22" r="3.4" fill="#dbe8f9" />
                        <circle cx="-13" cy="29" r="2.4" fill="#dbe8f9" />
                        <circle cx="-27" cy="12" r="2" fill="#dbe8f9" />
                        <g transform="translate(-52 -44) scale(0.9)"><use class="snb-twinkle" href="#snb-spark" fill="#74c0fc" /></g>
                        <g transform="translate(60 -8) scale(0.7)"><use class="snb-twinkle snb-twinkle--b" href="#snb-spark" fill="#91a7ff" /></g>
                        <g transform="translate(-14 62) scale(0.6)"><use class="snb-twinkle snb-twinkle--c" href="#snb-spark" fill="#66d9e8" /></g>
                    </g>
                </g>
            </svg>
        </div>
    </div>
</template>

<script setup lang="ts">
    import { computed } from 'vue'
    import type { PropProps } from '../creatures'

    const props = defineProps<PropProps>()

    /** The ball in the chick's mitten, in shares of the chick's box; and the ball drawn here, in shares of this box. */
    const HELD = 0.118
    const DRAWN = 0.4

    /** Where it starts, where it bursts and how big it gets there: read by the styles below. */
    const flight = computed(() => {
        // Big enough to make one jump, small enough to leave the work in sight.
        const box = Math.min(420, Math.max(150, Math.min(props.view.width, props.view.height) * 0.44))
        return {
            '--snb-box': `${box.toFixed(1)}px`,
            '--snb-from-x': `${props.from.x.toFixed(1)}px`,
            '--snb-from-y': `${props.from.y.toFixed(1)}px`,
            '--snb-to-x': `${(props.view.width * 0.5).toFixed(1)}px`,
            '--snb-to-y': `${(props.view.height * 0.42).toFixed(1)}px`,
            '--snb-held': ((HELD * props.size) / (DRAWN * box)).toFixed(4)
        }
    })
</script>

<style scoped>
    /*
     * The show goes by the clock, from the moment the overlay puts the snowball in the page:
     *   0 to 520 ms  it comes from the mitten to the middle of the screen, growing as it nears
     *   then           it bursts: a flash, lumps flying off, the splat popping up
     *   and            the splat slides down, drips and fades
     * Where from, where to and how big come from the box (--snb-*), set by the script above.
     */
    .snb {
        position: absolute;
        top: 0;
        left: 0;
        width: var(--snb-box);
        height: var(--snb-box);
        /* Centred on the layer's corner: the two translations below are where its centre goes. */
        margin: calc(var(--snb-box) / -2) 0 0 calc(var(--snb-box) / -2);
        animation: snb-come 520ms cubic-bezier(0.25, 0.6, 0.5, 1) both;
    }

    /* Something coming straight at you hardly grows at first, and then all at once. */
    .snb-near {
        width: 100%;
        height: 100%;
        animation: snb-near 520ms cubic-bezier(0.6, 0, 0.9, 0.45) both;
    }

    .snb-drawing {
        display: block;
        width: 100%;
        height: 100%;
        overflow: visible;
    }

    .snb-ball {
        animation: snb-ball 520ms linear both;
    }

    .snb-ring {
        animation: snb-ring 420ms 520ms ease-out both;
    }

    /* A lump flies out along its own direction (its group is turned to it) while all of them fall. */
    .snb-chunk {
        --snb-reach: 142px;
        animation: snb-chunk 640ms 520ms cubic-bezier(0.15, 0.7, 0.4, 1) both;
    }

    .snb-chunk--near {
        --snb-reach: 116px;
    }

    .snb-chunk--far {
        --snb-reach: 172px;
    }

    .snb-chunk--late {
        animation-duration: 760ms;
    }

    .snb-fall {
        animation: snb-fall 760ms 520ms cubic-bezier(0.5, 0, 1, 0.7) both;
    }

    .snb-splat {
        animation: snb-splat 360ms 520ms ease-out both;
    }

    .snb-slide {
        animation: snb-slide 1500ms 1080ms cubic-bezier(0.5, 0, 0.8, 0.6) both;
    }

    /* A drip grows down from where it hangs, the origin of its own group. */
    .snb-drip {
        animation: snb-drip 1700ms 720ms ease-in both;
    }

    .snb-drip--b {
        animation-delay: 940ms;
    }

    .snb-drip--c {
        animation-delay: 1160ms;
    }

    .snb-twinkle {
        transform-box: fill-box;
        transform-origin: center;
        animation: snb-twinkle 900ms 520ms ease-in-out infinite both;
    }

    .snb-twinkle--b {
        animation-delay: 820ms;
    }

    .snb-twinkle--c {
        animation-delay: 1120ms;
    }

    @keyframes snb-come {
        from {
            transform: translate(var(--snb-from-x), var(--snb-from-y));
        }

        to {
            transform: translate(var(--snb-to-x), var(--snb-to-y));
        }
    }

    @keyframes snb-near {
        from {
            transform: scale(var(--snb-held));
        }

        to {
            transform: scale(1);
        }
    }

    @keyframes snb-ball {
        0% {
            transform: rotate(0deg);
            opacity: 1;
        }

        99% {
            opacity: 1;
        }

        100% {
            transform: rotate(80deg);
            opacity: 0;
        }
    }

    @keyframes snb-ring {
        0% {
            transform: scale(0.6);
            opacity: 0;
        }

        12% {
            opacity: 0.85;
        }

        100% {
            transform: scale(1.75);
            opacity: 0;
        }
    }

    @keyframes snb-chunk {
        0% {
            transform: translateX(30px) scale(1);
            opacity: 0;
        }

        6%,
        66% {
            opacity: 1;
        }

        100% {
            transform: translateX(var(--snb-reach)) scale(0.5);
            opacity: 0;
        }
    }

    @keyframes snb-fall {
        from {
            transform: none;
        }

        to {
            transform: translateY(46px);
        }
    }

    @keyframes snb-splat {
        0% {
            transform: scale(0.45);
            opacity: 0;
        }

        4% {
            opacity: 1;
        }

        38% {
            transform: scale(1.1);
        }

        68% {
            transform: scale(0.97);
        }

        100% {
            transform: scale(1);
            opacity: 1;
        }
    }

    @keyframes snb-slide {
        0% {
            transform: none;
            opacity: 1;
        }

        45% {
            opacity: 0.92;
        }

        100% {
            transform: translateY(30px) scale(1, 1.05);
            opacity: 0;
        }
    }

    @keyframes snb-drip {
        from {
            transform: scaleY(0.15);
        }

        to {
            transform: scaleY(1.9);
        }
    }

    @keyframes snb-twinkle {
        0%,
        100% {
            transform: scale(0.25) rotate(0deg);
            opacity: 0.2;
        }

        50% {
            transform: scale(1) rotate(45deg);
            opacity: 1;
        }
    }
</style>
