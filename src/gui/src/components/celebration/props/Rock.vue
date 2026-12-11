<template>
    <!--
        The seal pup's rock, and what it throws up going into the water and coming out of it. The water is
        the screen itself: none of it is drawn. Nothing here may gather the two halves into one layer: the
        pup goes between them.
    -->
    <div
        class="rck"
        :style="place"
    >
        <!-- Behind the pup: the rock it comes in along -->
        <div class="rck-half rck-half--back">
            <div class="rck-tide">
                <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
                <!-- prettier-ignore -->
                <svg class="rck-rock" viewBox="-3000 -40 3030 245" xmlns="http://www.w3.org/2000/svg">
                    <defs>
                        <linearGradient id="rck-face" gradientUnits="userSpaceOnUse" x1="0" y1="9" x2="0" y2="130">
                            <stop offset="0" stop-color="#9ea8b9" />
                            <stop offset="1" stop-color="#6f7a90" />
                        </linearGradient>
                        <linearGradient id="rck-top" gradientUnits="userSpaceOnUse" x1="0" y1="-9" x2="0" y2="9">
                            <stop offset="0" stop-color="#bcc5d2" />
                            <stop offset="1" stop-color="#d6dce5" />
                        </linearGradient>
                    </defs>
                    <!-- The face of the rock, undercut below its lip, down past the bottom of the screen -->
                    <path d="M-3000 -9 L-22 -9 C -6 -9, 10 -6, 12 1 C 13 8, 9 14, 4 22 C -4 34, -12 50, -12 70 C -12 84, -8 96, -4 110 L -4 205 L -3000 205 Z" fill="url(#rck-face)" stroke="#56607a" stroke-width="4.5" stroke-linejoin="round" />
                    <!-- Wet and dark where the water reaches -->
                    <path d="M-3000 62 L-420 62 C -380 62, -360 66, -320 64 C -240 60, -160 66, -90 63 C -60 62, -30 64, -12.6 62 C -12 84, -8 96, -4 110 L -4 205 L -3000 205 Z" fill="#4a556b" opacity="0.5" />
                    <g fill="none" stroke="#5d6880" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.75">
                        <path d="M-3000 34 L-2787.1 34 L-2773.1 34.6 L-2480 34.6 L-2466 33.7 L-2243.6 33.7 L-2229.6 34.9 L-2062.3 34.9 L-2048.3 34.1 L-1805.2 34.1 L-1791.2 36.9 L-1639.2 36.9 L-1625.2 32 L-1473.8 32 L-1459.8 37.1 L-1205.9 37.1 L-1191.9 29.4 L-888.9 29.4 L-874.9 38.6 L-627.7 38.6 L-613.7 35.2 L-451 35.2 L-437 29.2 L-211.1 29.2 L-197.1 29.6 L-60 29.6 L-46 31.4" />
                        <path d="M-3000 52 L-2610.5 52 L-2596.5 56.5 L-2214.2 56.5 L-2200.2 47.8 L-1883.9 47.8 L-1869.9 51.2 L-1567.3 51.2 L-1553.3 48.3 L-1325.1 48.3 L-1311.1 51.4 L-1076.5 51.4 L-1062.5 51.6 L-871 51.6 L-857 47.9 L-514.8 47.9 L-500.8 51.2 L-202 51.2 L-188 54.3 L-60 54.3 L-46 47.6" />
                        <path d="M-64 9 l -6.2 13 l 5.8 10.5 M-312.3 9 l -6.8 8.2 l 4.6 8.8 M-439.3 9 l -5.2 11.8 l 4.3 7.5 M-444.3 20.8 l -8.1 3.8 M-686.8 9 l -6.2 14.1 l 2.6 7 M-815.8 9 l -3.8 8 l 2.9 11.2 M-1056.6 9 l -5.2 10.3 l 4.7 11.8 M-1061.6 19.3 l -11.7 5.1 M-1311.6 9 l -4.4 15.1 l 2.7 7.8 M-1316.6 24.1 l -7.3 3.9 M-1512.1 9 l -4.4 8 l 3.2 10.1 M-1694.2 9 l -5.8 10.5 l 2.2 8.9 M-1807.6 9 l -3.1 14 l 5.2 11.1 M-1812.6 23 l -9.9 3 M-1924.6 9 l -3.8 9.4 l 5 11.7 M-2176 9 l -5.1 10.8 l 5.1 8.1 M-2181 19.8 l -10.7 5.4 M-2414.9 9 l -3.4 8.3 l 3.4 11.7 M-2662.6 9 l -5.2 10.7 l 3.2 11.5 M-2667.6 19.7 l -7.9 3.2 M-2795 9 l -3.6 13.5 l 2.2 12 M-2985 9 l -5.4 11.2 l 5.3 7.4 M-2990 20.2 l -9.1 3.2" />
                    </g>
                    <g fill="none" stroke="#c3ccd9" stroke-width="1.8" stroke-linecap="round" opacity="0.7">
                        <path d="M-3000 37.4 L-2787.1 37.4 L-2773.1 38 L-2480 38 L-2466 37.1 L-2243.6 37.1 L-2229.6 38.3 L-2062.3 38.3 L-2048.3 37.5 L-1805.2 37.5 L-1791.2 40.3 L-1639.2 40.3 L-1625.2 35.4 L-1473.8 35.4 L-1459.8 40.5 L-1205.9 40.5 L-1191.9 32.8 L-888.9 32.8 L-874.9 42 L-627.7 42 L-613.7 38.6 L-451 38.6 L-437 32.6 L-211.1 32.6 L-197.1 33 L-60 33 L-46 34.8" />
                    </g>
                    <!-- Barnacles and a starfish near the water -->
                    <g fill="#e9edf3" stroke="#56607a" stroke-width="1.4">
                        <circle cx="-44" cy="54" r="3.4" />
                        <circle cx="-52" cy="58" r="2.6" />
                        <circle cx="-37" cy="59" r="2.4" />
                        <circle cx="-236" cy="56" r="3" />
                        <circle cx="-244" cy="60" r="2.2" />
                    </g>
                    <path d="M-131.8 38 Q-129.3 34.3 -128.5 38.7 Q-127.7 43.2 -123.4 44.4 Q-119.1 45.6 -123.1 47.8 Q-127 49.9 -126.9 54.4 Q-126.7 58.9 -130 55.7 Q-133.2 52.6 -137.4 54.1 Q-141.7 55.7 -139.7 51.6 Q-137.7 47.6 -140.5 44 Q-143.3 40.5 -138.8 41.1 Q-134.3 41.8 -131.8 38 Z" fill="#ff9668" stroke="#c9532b" stroke-width="1.8" stroke-linejoin="round" />
                    <g fill="#ffd0b5">
                        <circle cx="-132" cy="47" r="1.5" />
                        <circle cx="-131" cy="40.6" r="1" />
                        <circle cx="-126" cy="45.4" r="1" />
                        <circle cx="-128" cy="52" r="1" />
                        <circle cx="-136.4" cy="51.6" r="1" />
                        <circle cx="-138" cy="45" r="1" />
                    </g>
                    <!-- Moss on the far edge of the top -->
                    <g fill="#7cc48a" stroke="#3f8a55" stroke-width="2">
                        <ellipse cx="-118" cy="-13.2" rx="15" ry="9.3" />
                <ellipse cx="-96" cy="-12.1" rx="11" ry="6.8" />
                <ellipse cx="-138" cy="-11.8" rx="10" ry="6.2" />
                <ellipse cx="-420" cy="-11.6" rx="9.1" ry="5.7" />
                <ellipse cx="-712.8" cy="-12.2" rx="11.5" ry="7.1" />
                <ellipse cx="-695.4" cy="-11.5" rx="9" ry="5.6" />
                <ellipse cx="-1027.3" cy="-12.1" rx="11.2" ry="6.9" />
                <ellipse cx="-1008.6" cy="-11.1" rx="7.5" ry="4.6" />
                <ellipse cx="-1337.3" cy="-12.4" rx="12.2" ry="7.5" />
                <ellipse cx="-1319.9" cy="-10.7" rx="6.1" ry="3.8" />
                <ellipse cx="-1666.6" cy="-11.8" rx="10" ry="6.2" />
                <ellipse cx="-2025.2" cy="-11.4" rx="8.6" ry="5.3" />
                <ellipse cx="-2003.2" cy="-10.7" rx="6.2" ry="3.8" />
                <ellipse cx="-2446.4" cy="-11.8" rx="9.9" ry="6.1" />
                <ellipse cx="-2794.4" cy="-12.2" rx="11.5" ry="7.1" />
                <ellipse cx="-2774.5" cy="-11.4" rx="8.7" ry="5.4" />
                    </g>
                    <!-- The top: flat, and where the pup lies -->
                    <path d="M-3000 -9 L-22 -9 C -6 -9, 10 -6, 12 1 C 12.6 5.6, 8 9, 0 9 L -3000 9 Z" fill="url(#rck-top)" stroke="#56607a" stroke-width="4.5" stroke-linejoin="round" />
                    <path d="M-3000 5.6 L-2 5.6" fill="none" stroke="#f1f4f8" stroke-width="2" stroke-linecap="round" opacity="0.85" />
                    <g fill="#a9dcf7" opacity="0.85">
                        <ellipse cx="-262" cy="1.6" rx="30" ry="3.4" />
                <ellipse cx="-300" cy="4.2" rx="12" ry="1.8" />
                <ellipse cx="-760" cy="0.2" rx="17.9" ry="2.6" />
                <ellipse cx="-1189.6" cy="-0.7" rx="23.2" ry="3.5" />
                <ellipse cx="-1825.7" cy="2.8" rx="20" ry="2.9" />
                <ellipse cx="-2294.3" cy="-0.1" rx="17.9" ry="2.3" />
                <ellipse cx="-2971.1" cy="3.1" rx="30.5" ry="3.3" />
                    </g>
                    <!-- Weed hanging from under the lip -->
                    <g fill="none" stroke="#3f8a55" stroke-width="3" stroke-linecap="round">
                        <path d="M3 24 q 5 9 -1 19 q -4 7 1 13" />
                        <path d="M-5 36 q -5 8 0 16 q 3 6 -1 11" />
                    </g>
                    <g fill="none" stroke="#7cc48a" stroke-width="1.4" stroke-linecap="round">
                        <path d="M3 25 q 5 9 -1 18" />
                        <path d="M-5 37 q -5 8 0 15" />
                    </g>
                </svg>
            </div>
        </div>

        <!-- In front of the pup: what it throws up going in and coming out, and the rings it leaves -->
        <div class="rck-half rck-half--front">
            <!-- prettier-ignore -->
            <svg class="rck-crown rck-crown--in" viewBox="-170 -150 340 180" xmlns="http://www.w3.org/2000/svg">
            <g><g class="rck-play rck-in rck-sheet"><path d="M-74 4 C -81.1 -10.3, -83.4 -26.3, -91.8 -43.1 A 6.5 6.5 0 0 1 -80.2 -48.9 C -71.8 -32.1, -63.1 -26.3, -56 -12 C -58.7 -35.5, -52.3 -57.5, -55.5 -85.1 A 7.5 7.5 0 0 1 -40.5 -86.9 C -37.3 -59.3, -26.7 -45.5, -24 -22 C -23 -55.3, -6.7 -81.1, -5.5 -120.3 A 8.5 8.5 0 0 1 11.5 -119.7 C 10.3 -80.5, 25 -55.3, 24 -22 C 26 -47.5, 36.1 -62.6, 38.5 -92.6 A 7.5 7.5 0 0 1 53.5 -91.4 C 51.1 -61.4, 58 -37.5, 56 -12 C 62.5 -27.6, 70.4 -34.1, 78 -52.5 A 6.5 6.5 0 0 1 90 -47.5 C 82.4 -29.1, 80.5 -11.6, 74 4 Q 0 13 -74 4 Z" fill="#bfe7fb" stroke="#4dabf7" stroke-width="3" stroke-linejoin="round" /><path d="M-41.4 4 C -48.2 -6, -56 -16.7, -64 -28.5 A 4.5 4.5 0 0 1 -56.4 -33.5 C -48.5 -21.8, -46 -17.2, -39.2 -7.2 C -41.1 -23.6, -36.6 -39.1, -38.8 -58.4 A 5.2 5.2 0 0 1 -28.4 -59.6 C -26.1 -40.3, -18.7 -30.6, -16.8 -14.2 C -16.1 -37.5, -4.7 -55.5, -3.8 -83 A 5.9 5.9 0 0 1 8 -82.6 C 7.2 -55.2, 17.5 -37.5, 16.8 -14.2 C 18.2 -32, 25.3 -42.6, 27 -63.6 A 5.2 5.2 0 0 1 37.4 -62.8 C 35.8 -41.8, 40.6 -25, 39.2 -7.2 C 45.5 -18.1, 47.5 -23.2, 54.9 -36.1 A 4.5 4.5 0 0 1 62.7 -31.5 C 55.4 -18.7, 47.7 -6.9, 41.4 4 Q 0 10.3 -41.4 4 Z" fill="#f2fbff" /></g></g>
                <g transform="rotate(-160)"><g class="rck-play rck-in rck-drop" style="--rck-reach: 112px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#4dabf7" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="rotate(-128)"><g class="rck-play rck-in rck-drop" style="--rck-reach: 150px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#3bc9db" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="rotate(-104)"><g class="rck-play rck-in rck-drop" style="--rck-reach: 132px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#74c0fc" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="rotate(-76)"><g class="rck-play rck-in rck-drop" style="--rck-reach: 150px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#4dabf7" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="rotate(-52)"><g class="rck-play rck-in rck-drop" style="--rck-reach: 146px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#3bc9db" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="rotate(-20)"><g class="rck-play rck-in rck-drop" style="--rck-reach: 114px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#74c0fc" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="rotate(-90)"><g class="rck-play rck-in rck-drop" style="--rck-reach: 172px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#4dabf7" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <ellipse class="rck-play rck-in rck-ring rck-ring--1" cx="0" cy="4" rx="104" ry="9" fill="none" stroke="#74c0fc" stroke-width="3" />
                <ellipse class="rck-play rck-in rck-ring rck-ring--2" cx="0" cy="4" rx="104" ry="9" fill="none" stroke="#74c0fc" stroke-width="3" />
            </svg>
            <!-- prettier-ignore -->
            <svg class="rck-crown rck-crown--up" viewBox="-170 -150 340 180" xmlns="http://www.w3.org/2000/svg">
            <g transform="translate(-66 0)"><g class="rck-play rck-up rck-sheet"><path d="M-24 4 C -28.8 -4.5, -33.2 -13.3, -38.8 -23.3 A 5.5 5.5 0 0 1 -29.2 -28.7 C -23.6 -18.7, -20.8 -14.5, -16 -6 C -19.4 -22.7, -8.4 -29.1, -12.4 -48.7 A 6.5 6.5 0 0 1 0.4 -51.3 C 4.4 -31.7, 20.6 -12.7, 24 4 Q 0 13 -24 4 Z" fill="#bfe7fb" stroke="#4dabf7" stroke-width="3" stroke-linejoin="round" /><path d="M-13.4 4 C -17.3 -1.9, -22.4 -7.9, -27 -14.9 A 3.8 3.8 0 0 1 -20.6 -19.1 C -16 -12.1, -15.1 -8.9, -11.2 -3 C -13 -14.7, -6.6 -19.4, -8.7 -33.1 A 4.5 4.5 0 0 1 0.3 -34.5 C 2.4 -20.8, 11.6 -7.7, 13.4 4 Q 0 10.3 -13.4 4 Z" fill="#f2fbff" /></g></g>
                <g transform="translate(66 0)"><g class="rck-play rck-up rck-sheet"><path d="M-24 4 C -20.6 -12.7, -4.4 -31.7, -0.4 -51.3 A 6.5 6.5 0 0 1 12.4 -48.7 C 8.4 -29.1, 19.4 -22.7, 16 -6 C 20.8 -14.5, 23.6 -18.7, 29.2 -28.7 A 5.5 5.5 0 0 1 38.8 -23.3 C 33.2 -13.3, 28.8 -4.5, 24 4 Q 0 13 -24 4 Z" fill="#bfe7fb" stroke="#4dabf7" stroke-width="3" stroke-linejoin="round" /><path d="M-13.4 4 C -11.6 -7.7, -2.4 -20.8, -0.3 -34.5 A 4.5 4.5 0 0 1 8.7 -33.1 C 6.6 -19.4, 13 -14.7, 11.2 -3 C 15.1 -8.9, 16 -12.1, 20.6 -19.1 A 3.8 3.8 0 0 1 27 -14.9 C 22.4 -7.9, 17.3 -1.9, 13.4 4 Q 0 10.3 -13.4 4 Z" fill="#f2fbff" /></g></g>
                <g transform="translate(-70 0) rotate(-156)"><g class="rck-play rck-up rck-drop" style="--rck-reach: 74px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#4dabf7" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="translate(-66 0) rotate(-122)"><g class="rck-play rck-up rck-drop" style="--rck-reach: 96px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#3bc9db" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="translate(66 0) rotate(-58)"><g class="rck-play rck-up rck-drop" style="--rck-reach: 96px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#74c0fc" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <g transform="translate(70 0) rotate(-24)"><g class="rck-play rck-up rck-drop" style="--rck-reach: 74px"><path d="M-8 0 Q -1 -4.6 4.6 -4 A 4.2 4.2 0 0 1 4.6 4 Q -1 4.6 -8 0 Z" fill="#4dabf7" /><circle cx="4" cy="-1.4" r="1.3" fill="#fff" opacity="0.9" /></g></g>
                <ellipse class="rck-play rck-up rck-ring rck-ring--1" cx="0" cy="4" rx="104" ry="9" fill="none" stroke="#74c0fc" stroke-width="3" />
            <ellipse class="rck-play rck-bob rck-ring rck-bob--1" cx="0" cy="4" rx="96" ry="8" fill="none" stroke="#74c0fc" stroke-width="3" />
            <ellipse class="rck-play rck-bob rck-ring rck-bob--2" cx="0" cy="4" rx="96" ry="8" fill="none" stroke="#74c0fc" stroke-width="3" />
            <ellipse class="rck-play rck-bob rck-ring rck-bob--3" cx="0" cy="4" rx="96" ry="8" fill="none" stroke="#74c0fc" stroke-width="3" />
            </svg>
        </div>
    </div>
</template>

<script setup lang="ts">
    import { computed } from 'vue'
    import { PLUNGE, plungeMarks } from '../choreography'
    import type { PropProps } from '../creatures'

    const props = defineProps<PropProps>()

    /** How long before its middle is through the surface the pup's nose is, as a share of its crossing: the splash starts then. */
    const NOSE_FIRST = 0.022
    /** Its head comes up a little before it has come to rest, and a little ahead of its middle (in widths of its box). */
    const HEAD_FIRST = 0.016
    const HEAD_AHEAD = 0.07

    /**
     * Where everything is, measured from the edge the pup comes in at, and when the pup goes in and
     * comes up, as shares of its crossing: read by the styles below.
     */
    const place = computed(() => {
        const { view, size, direction } = props
        const { water, rock, lip, entry, surface } = plungeMarks(view, size)
        return {
            '--rck-box': `${size.toFixed(1)}px`,
            '--rck-way': String(direction),
            '--rck-water': `${water.toFixed(1)}px`,
            '--rck-top': `${rock.toFixed(1)}px`,
            '--rck-lip': `${lip.toFixed(1)}px`,
            '--rck-entry': `${entry.toFixed(1)}px`,
            '--rck-surface': `${(surface + HEAD_AHEAD * size).toFixed(1)}px`,
            '--rck-in': (PLUNGE.splash - NOSE_FIRST).toFixed(4),
            '--rck-up': (PLUNGE.surface - HEAD_FIRST).toFixed(4)
        }
    })
</script>

<style scoped>
    /*
     * This scene keeps the pup's time: the overlay tells the layer how far the crossing has got
     * (--celebration-progress, 0 to 1), and every animation here that tells the story is paused and
     * delayed by minus a share of its length, so it shows exactly that moment of it.
     *
     * It is drawn for a pup that goes from left to right, and mirrored as a whole for one that goes the
     * other way. Its two halves are stacked around the pup: the rock behind it, its splashes in front.
     */
    .rck-half {
        position: absolute;
        inset: 0;
        transform: scaleX(var(--rck-way));
    }

    .rck-half--back {
        z-index: -1;
    }

    .rck-half--front {
        z-index: 1;
    }

    /* The rock comes up from under the edge of the screen before the pup is in sight, and goes down again once it has left. */
    .rck-tide {
        position: absolute;
        inset: 0;
        animation: rck-tide 1s linear both paused;
        animation-delay: calc(var(--celebration-progress, 0) * -1s);
    }

    .rck-rock,
    .rck-crown {
        position: absolute;
        display: block;
        overflow: visible;
        --rck-unit: calc(var(--rck-box) / 400);
    }

    .rck-rock {
        left: calc(var(--rck-lip) + var(--rck-unit) * -3000);
        top: calc(var(--rck-top) - var(--rck-unit) * 40);
        width: calc(var(--rck-unit) * 3030);
        height: calc(var(--rck-unit) * 245);
    }

    .rck-crown {
        top: calc(var(--rck-water) - var(--rck-unit) * 150);
        width: calc(var(--rck-unit) * 340);
        height: calc(var(--rck-unit) * 180);
    }

    .rck-crown--in {
        left: calc(var(--rck-entry) - var(--rck-unit) * 170);
    }

    .rck-crown--up {
        left: calc(var(--rck-surface) - var(--rck-unit) * 170);
    }

    /* A splash is played from its own moment (--rck-at) over its own time (--rck-for), both shares of the crossing. */
    .rck-play {
        animation-duration: 1s;
        animation-timing-function: linear;
        animation-fill-mode: both;
        animation-play-state: paused;
        animation-delay: calc((var(--celebration-progress, 0) - var(--rck-at)) / var(--rck-for) * -1s);
    }

    .rck-in {
        --rck-at: var(--rck-in);
        --rck-for: 0.1;
    }

    .rck-up {
        --rck-at: var(--rck-up);
        --rck-for: 0.085;
    }

    /* Rings go on spreading from where it hangs and bobs. */
    .rck-bob {
        --rck-for: 0.1;
    }

    .rck-bob--1 {
        --rck-at: calc(var(--rck-up) + 0.04);
    }

    .rck-bob--2 {
        --rck-at: calc(var(--rck-up) + 0.085);
    }

    .rck-bob--3 {
        --rck-at: calc(var(--rck-up) + 0.13);
    }

    .rck-sheet {
        transform-origin: 0 3px;
        transform: scale(0);
        animation-name: rck-sheet;
    }

    /* A drop flies out along its own direction (its group is turned to it). */
    .rck-drop {
        opacity: 0;
        animation-name: rck-drop;
    }

    .rck-ring {
        transform-origin: 0 4px;
        opacity: 0;
        animation-name: rck-ring;
    }

    .rck-ring--2 {
        animation-name: rck-ring-late;
    }

    @keyframes rck-tide {
        0% {
            transform: translateY(calc(var(--rck-box) * 0.34));
        }

        5.5% {
            transform: translateY(calc(var(--rck-box) * -0.012));
        }

        7%,
        95.5% {
            transform: none;
        }

        100% {
            transform: translateY(calc(var(--rck-box) * 0.34));
        }
    }

    @keyframes rck-sheet {
        0% {
            transform: scale(0.3, 0);
            opacity: 1;
        }

        24% {
            transform: scale(0.86, 1);
            opacity: 1;
        }

        40% {
            transform: scale(1, 0.96);
            opacity: 1;
        }

        64% {
            transform: scale(1.18, 0.5);
            opacity: 0.9;
        }

        84%,
        100% {
            transform: scale(1.3, 0);
            opacity: 0;
        }
    }

    @keyframes rck-drop {
        0%,
        8% {
            transform: translateX(14px) scale(0.6);
            opacity: 0;
        }

        16% {
            transform: translateX(calc(var(--rck-reach) * 0.4)) scale(1);
            opacity: 1;
        }

        52% {
            transform: translateX(calc(var(--rck-reach) * 0.92)) scale(1);
            opacity: 1;
        }

        74%,
        100% {
            transform: translateX(var(--rck-reach)) scale(0.7);
            opacity: 0;
        }
    }

    @keyframes rck-ring {
        0%,
        6% {
            transform: scale(0.1, 0.3);
            opacity: 0;
        }

        16% {
            opacity: 0.95;
        }

        100% {
            transform: scale(1);
            opacity: 0;
        }
    }

    @keyframes rck-ring-late {
        0%,
        30% {
            transform: scale(0.1, 0.3);
            opacity: 0;
        }

        40% {
            opacity: 0.8;
        }

        100% {
            transform: scale(0.82);
            opacity: 0;
        }
    }
</style>
