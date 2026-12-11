<template>
    <!-- What the dog runs after: a bush on the far side of the screen, and the rabbit that was hiding in it. -->
    <div
        class="bun"
        :style="place"
    >
        <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
        <!-- prettier-ignore -->
        <svg class="bun-drawing" viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="bun-far" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stop-color="#3f9a5c" />
                    <stop offset="1" stop-color="#2b7748" />
                </linearGradient>
                <linearGradient id="bun-near" gradientUnits="userSpaceOnUse" x1="0" y1="196" x2="0" y2="270">
                    <stop offset="0" stop-color="#6cc777" />
                    <stop offset="1" stop-color="#3f9a5c" />
                </linearGradient>
                <linearGradient id="bun-fur" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stop-color="#e2d3c0" />
                    <stop offset="1" stop-color="#c2ad97" />
                </linearGradient>
                <linearGradient id="bun-fur-far" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stop-color="#bfa98f" />
                    <stop offset="1" stop-color="#a48d76" />
                </linearGradient>
                <radialGradient id="bun-eye" cx="0.4" cy="0.3" r="0.8">
                    <stop offset="0" stop-color="#5b3d2a" />
                    <stop offset="0.6" stop-color="#27170f" />
                    <stop offset="1" stop-color="#120a06" />
                </radialGradient>
                <!-- The bush stands on the ground: nothing of it shows below. -->
                <clipPath id="bun-ground">
                    <rect x="0" y="-200" width="400" height="469" />
                </clipPath>
                <path id="bun-body" d="M166 236 C 164 220, 182 210, 204 210 C 220 210, 232 214, 238 222 C 244 208, 262 204, 270 216 C 276 226, 270 240, 256 242 C 248 252, 226 258, 204 258 C 184 258, 168 250, 166 236 Z" />
            </defs>

            <ellipse class="bun-shade" cx="200" cy="270" rx="104" ry="7" fill="#1f5c3a" opacity="0.22" />

            <!-- The bush: it comes up as the dog comes in, shakes when something stirs in it, and goes down at the end -->
            <g class="bun-stage">
                <g class="bun-bush">
                    <g clip-path="url(#bun-ground)">
                    <circle cx="122" cy="246" r="28" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="152" cy="222" r="40" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="200" cy="208" r="44" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="248" cy="222" r="40" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="278" cy="246" r="28" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" />
                    <circle cx="122" cy="246" r="28" fill="url(#bun-far)" /><circle cx="152" cy="222" r="40" fill="url(#bun-far)" /><circle cx="200" cy="208" r="44" fill="url(#bun-far)" /><circle cx="248" cy="222" r="40" fill="url(#bun-far)" /><circle cx="278" cy="246" r="28" fill="url(#bun-far)" />
                    <path d="M123.1 235.4 q 7.4 -8.1 14.8 0 M125 231.8 q 7.8 -8.5 15.5 0 M113.6 240.6 q 7.8 -8.6 15.7 0 M165.1 211.6 q 5.3 -5.9 10.7 0 M134.4 208.7 q 6.6 -7.3 13.3 0 M127.1 216.3 q 5.7 -6.2 11.3 0 M207 201.2 q 7.3 -8 14.6 0 M204.1 199.3 q 5.4 -6 10.8 0 M176.2 195.5 q 5 -5.5 10 0 M225.2 204 q 5.6 -6.2 11.3 0 M264.6 206.5 q 5.9 -6.5 11.7 0 M243.7 196.1 q 7 -7.7 14.1 0 M279.5 243.4 q 7.1 -7.8 14.1 0 M288.3 236.7 q 5.9 -6.5 11.8 0 M264 239.9 q 5.4 -6 10.9 0" fill="none" stroke="#5fb872" stroke-width="2.4" stroke-linecap="round" />
                    </g>

                    <!-- The rabbit in it: first its ears come out, then its eyes -->
                    <g clip-path="url(#bun-ground)">
                    <g class="bun-peek">
                        <g class="bun-flinch">
                            <g transform="translate(186 182) rotate(-9)"><g class="bun-ear bun-ear--left"><path d="M-9 4 C -13 -30, -11 -66, 0 -90 C 11 -66, 13 -30, 9 4 Z" fill="url(#bun-fur)" stroke="#7a6654" stroke-width="2.6" stroke-linejoin="round" /><path d="M-4.4 0 C -7 -28, -5.6 -56, 0 -74 C 5.6 -56, 7 -28, 4.4 0 Z" fill="#f7b9bd" /></g></g>
                            <g transform="translate(214 182) rotate(9)"><g class="bun-ear bun-ear--right"><path d="M-9 4 C -13 -30, -11 -66, 0 -90 C 11 -66, 13 -30, 9 4 Z" fill="url(#bun-fur)" stroke="#7a6654" stroke-width="2.6" stroke-linejoin="round" /><path d="M-4.4 0 C -7 -28, -5.6 -56, 0 -74 C 5.6 -56, 7 -28, 4.4 0 Z" fill="#f7b9bd" /></g></g>
                            <path d="M170 204 C 170 186, 184 174, 200 174 C 216 174, 230 186, 230 204 C 230 222, 216 232, 200 232 C 184 232, 170 222, 170 204 Z" fill="url(#bun-fur)" stroke="#7a6654" stroke-width="2.6" stroke-linejoin="round" />
                            <ellipse cx="178" cy="206" rx="6" ry="4" fill="#ff9d9d" opacity="0.55" />
                            <ellipse cx="222" cy="206" rx="6" ry="4" fill="#ff9d9d" opacity="0.55" />
                            <g class="bun-blink">
                                <ellipse cx="188" cy="194" rx="5.4" ry="6.6" fill="url(#bun-eye)" />
                                <ellipse cx="212" cy="194" rx="5.4" ry="6.6" fill="url(#bun-eye)" />
                                <circle cx="186" cy="191.6" r="2.2" fill="#fff" />
                                <circle cx="210" cy="191.6" r="2.2" fill="#fff" />
                            </g>
                        </g>
                    </g>
                    </g>

                    <g clip-path="url(#bun-ground)">
                    <circle cx="112" cy="256" r="24" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="138" cy="246" r="34" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="175" cy="236" r="40" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="225" cy="236" r="40" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="262" cy="246" r="34" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="288" cy="256" r="24" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" /><circle cx="200" cy="254" r="34" fill="#1f5c3a" stroke="#1f5c3a" stroke-width="5" />
                    <circle cx="112" cy="256" r="24" fill="url(#bun-near)" /><circle cx="138" cy="246" r="34" fill="url(#bun-near)" /><circle cx="175" cy="236" r="40" fill="url(#bun-near)" /><circle cx="225" cy="236" r="40" fill="url(#bun-near)" /><circle cx="262" cy="246" r="34" fill="url(#bun-near)" /><circle cx="288" cy="256" r="24" fill="url(#bun-near)" /><circle cx="200" cy="254" r="34" fill="url(#bun-near)" />
                    <path d="M114.4 254.3 q 5.4 -5.9 10.8 0 M94.4 250.6 q 5.7 -6.3 11.5 0 M93.8 244.9 q 6.9 -7.6 13.9 0 M129.7 232.3 q 6.5 -7.1 13 0 M141.1 240 q 5.3 -5.8 10.5 0 M120.9 243.3 q 5.8 -6.4 11.6 0 M183.6 228.2 q 6.1 -6.8 12.3 0 M160.3 227.9 q 8 -8.8 15.9 0 M172.1 227.3 q 6.1 -6.7 12.3 0 M209.3 217.3 q 7.1 -7.8 14.1 0 M224.2 219.9 q 7.7 -8.5 15.4 0 M203.7 224.6 q 5.2 -5.7 10.4 0 M255.8 224.4 q 5.6 -6.1 11.2 0 M259.3 224.8 q 7.2 -7.9 14.4 0 M244.6 228.4 q 6.1 -6.7 12.1 0 M268.3 248 q 7.3 -8 14.6 0 M284.1 251.7 q 7.1 -7.8 14.2 0 M293.9 246.8 q 6.5 -7.2 13 0 M184.6 248.3 q 6.6 -7.2 13.2 0 M177.9 247.7 q 7.7 -8.5 15.4 0 M202.2 241.4 q 5.7 -6.2 11.3 0" fill="none" stroke="#a5e89c" stroke-width="2.4" stroke-linecap="round" />
                    <circle cx="150" cy="250" r="4.4" fill="#ff6b6b" stroke="#c0392b" stroke-width="1.4" />
                    <circle cx="160" cy="257" r="3.6" fill="#ff6b6b" stroke="#c0392b" stroke-width="1.4" />
                    <circle cx="244" cy="246" r="4.2" fill="#ff6b6b" stroke="#c0392b" stroke-width="1.4" />
                    <circle cx="256" cy="254" r="3.4" fill="#ff6b6b" stroke="#c0392b" stroke-width="1.4" />
                    </g>
                    <path d="M92 268 l 5 -11 l 4 11 M104 268 l 3 -8 l 4 8 M290 268 l 4 -10 l 5 10 M303 268 l 3 -7 l 3 7" fill="#57b56a" stroke="#1f5c3a" stroke-width="1.6" stroke-linejoin="round" />
                </g>

                <!-- Leaves thrown out as the rabbit bolts -->
                <g class="bun-leaves">
                    <g transform="translate(200 214) rotate(-164.2)"><g class="bun-leaf bun-leaf--near"><path d="M-8 0 Q 0 -7 9 0 Q 0 7 -8 0 Z" fill="#8fdc8a" stroke="#1f5c3a" stroke-width="1.6" stroke-linejoin="round" /></g></g>
                    <g transform="translate(200 214) rotate(-136.3)"><g class="bun-leaf bun-leaf--far"><path d="M-8 0 Q 0 -7 9 0 Q 0 7 -8 0 Z" fill="#57b56a" stroke="#1f5c3a" stroke-width="1.6" stroke-linejoin="round" /></g></g>
                    <g transform="translate(200 214) rotate(-116.1)"><g class="bun-leaf bun-leaf--mid"><path d="M-8 0 Q 0 -7 9 0 Q 0 7 -8 0 Z" fill="#8fdc8a" stroke="#1f5c3a" stroke-width="1.6" stroke-linejoin="round" /></g></g>
                    <g transform="translate(200 214) rotate(-89.3)"><g class="bun-leaf bun-leaf--near"><path d="M-8 0 Q 0 -7 9 0 Q 0 7 -8 0 Z" fill="#57b56a" stroke="#1f5c3a" stroke-width="1.6" stroke-linejoin="round" /></g></g>
                    <g transform="translate(200 214) rotate(-66)"><g class="bun-leaf bun-leaf--far"><path d="M-8 0 Q 0 -7 9 0 Q 0 7 -8 0 Z" fill="#8fdc8a" stroke="#1f5c3a" stroke-width="1.6" stroke-linejoin="round" /></g></g>
                    <g transform="translate(200 214) rotate(-52)"><g class="bun-leaf bun-leaf--mid"><path d="M-8 0 Q 0 -7 9 0 Q 0 7 -8 0 Z" fill="#57b56a" stroke="#1f5c3a" stroke-width="1.6" stroke-linejoin="round" /></g></g>
                    <g transform="translate(200 214) rotate(-29.8)"><g class="bun-leaf bun-leaf--near"><path d="M-8 0 Q 0 -7 9 0 Q 0 7 -8 0 Z" fill="#8fdc8a" stroke="#1f5c3a" stroke-width="1.6" stroke-linejoin="round" /></g></g>
                </g>
            </g>

            <!-- The rabbit on the run: out of the bush and off the screen, ears flat, tail up -->
            <g class="bun-runner">
                <g class="bun-hop">
                    <g transform="translate(186 240)">
                        <g class="bun-kick bun-kick--far">
                            <path d="M-10 -6 C -6 -14, 12 -12, 12 0 C 12 8, 4 12, -4 12 L -30 20 C -36 22, -40 16, -34 12 L -14 4 Z" fill="url(#bun-fur-far)" stroke="#7a6654" stroke-width="2.4" stroke-linejoin="round" />
                        </g>
                    </g>
                    <g transform="translate(238 240)">
                        <g class="bun-reach bun-reach--far">
                            <path d="M-5 -4 C -5 -9, 5 -9, 5 -4 L 6 18 C 10 20, 13 23, 9 25 L -4 25 C -7 24, -5 20, -4 18 Z" fill="url(#bun-fur-far)" stroke="#7a6654" stroke-width="2.4" stroke-linejoin="round" />
                        </g>
                    </g>
                    <g class="bun-flop">
                        <path d="M248 206 C 236 192, 218 184, 204 186 C 214 196, 228 208, 240 214 Z" fill="url(#bun-fur-far)" stroke="#7a6654" stroke-width="2.4" stroke-linejoin="round" />
                    </g>
                    <circle cx="164" cy="228" r="10.5" fill="#fff" stroke="#7a6654" stroke-width="2.4" />
                    <use href="#bun-body" fill="#7a6654" stroke="#7a6654" stroke-width="4.6" stroke-linejoin="round" />
                    <use href="#bun-body" fill="url(#bun-fur)" />
                    <path d="M180 250 C 196 258, 224 256, 240 246 C 226 251, 198 252, 180 250 Z" fill="#f8efe2" />
                    <path d="M262 232 C 268 230, 272 224, 272 218 C 268 226, 262 230, 256 232 Z" fill="#f8efe2" />
                    <path d="M158 224 q 4 -4 9 -2 M158 232 q 5 3 10 1" fill="none" stroke="#d9cfc2" stroke-width="1.6" stroke-linecap="round" />
                    <ellipse cx="256" cy="228" rx="5.4" ry="3.6" fill="#ff9d9d" opacity="0.6" />
                    <path d="M269.6 214 q 3.4 1 2.4 4.4 q -3 0.6 -2.4 -4.4 Z" fill="#e88a94" stroke="#7a6654" stroke-width="1.2" stroke-linejoin="round" />
                    <path d="M268 224 q -5 4 -10 1" fill="none" stroke="#7a6654" stroke-width="1.6" stroke-linecap="round" />
                    <ellipse cx="259" cy="216" rx="4.4" ry="5.4" fill="url(#bun-eye)" />
                    <circle cx="260.4" cy="214" r="2" fill="#fff" />
                    <g class="bun-flop bun-flop--near">
                        <path d="M254 206 C 244 190, 226 180, 210 180 C 218 192, 232 206, 246 214 Z" fill="url(#bun-fur)" stroke="#7a6654" stroke-width="2.4" stroke-linejoin="round" />
                        <path d="M248 205 C 240 194, 228 187, 219 185 C 226 194, 236 203, 245 209 Z" fill="#f7b9bd" />
                    </g>
                    <g transform="translate(190 242)">
                        <g class="bun-kick">
                            <path d="M-10 -6 C -6 -14, 12 -12, 12 0 C 12 8, 4 12, -4 12 L -30 20 C -36 22, -40 16, -34 12 L -14 4 Z" fill="url(#bun-fur)" stroke="#7a6654" stroke-width="2.4" stroke-linejoin="round" />
                            <path d="M-2 -6 C 5 -4, 7 4, 2 9" fill="none" stroke="#b39e88" stroke-width="1.8" stroke-linecap="round" />
                        </g>
                    </g>
                    <g transform="translate(242 242)">
                        <g class="bun-reach">
                            <path d="M-5 -4 C -5 -9, 5 -9, 5 -4 L 6 18 C 10 20, 13 23, 9 25 L -4 25 C -7 24, -5 20, -4 18 Z" fill="url(#bun-fur)" stroke="#7a6654" stroke-width="2.4" stroke-linejoin="round" />
                        </g>
                    </g>
                </g>
            </g>
        </svg>
    </div>
</template>

<script setup lang="ts">
    import { computed } from 'vue'
    import type { PropProps } from '../creatures'

    const props = defineProps<PropProps>()

    /** How far across the screen the bush stands, from the edge the dog comes in at: well clear of where the dog stops. */
    const ACROSS = 0.78
    /** The drawing is this many units wide. */
    const DRAWN = 400

    /** Where the bush stands, which way everything faces, and how far the rabbit has to run: read by the styles below. */
    const place = computed(() => {
        const { view, size, direction } = props
        const toEdge = view.width * (1 - ACROSS)
        return {
            '--bun-box': `${size.toFixed(1)}px`,
            '--bun-x': `${(direction === 1 ? view.width - toEdge : toEdge).toFixed(1)}px`,
            '--bun-y': `${view.height.toFixed(1)}px`,
            '--bun-way': String(direction),
            // Past the edge by more than its own length, in the drawing's units.
            '--bun-run': `${(((toEdge + size * 0.4) * DRAWN) / size).toFixed(1)}px`
        }
    })
</script>

<style scoped>
    /*
     * This scene keeps the dog's time: the overlay tells the layer how far the crossing has got
     * (--celebration-progress, 0 to 1), and every animation here that tells the story is paused and
     * delayed by minus that share of its length, so it shows exactly that moment of it.
     *
     * The moments, as the dog (Dog.vue) goes through its stop:
     *   it barks, the bush shakes and two ears come out; it barks again, they flinch;
     *   the rabbit looks over the leaves, the dog sees it, and the rabbit bolts for the far edge.
     */
    .bun {
        position: absolute;
        top: 0;
        left: 0;
        width: var(--bun-box);
        height: calc(var(--bun-box) * 0.75);
        /* On the ground the dog walks on, at its own place across the screen, facing the way the dog goes. */
        transform: translate(calc(var(--bun-x) - var(--bun-box) / 2), calc(var(--bun-y) - var(--bun-box) * 0.75)) scaleX(var(--bun-way));
    }

    .bun-drawing {
        display: block;
        width: 100%;
        height: 100%;
        overflow: visible;
    }

    .bun-stage,
    .bun-shade,
    .bun-bush,
    .bun-peek,
    .bun-flinch,
    .bun-leaf,
    .bun-runner {
        animation-duration: 1s;
        animation-timing-function: linear;
        animation-fill-mode: both;
        animation-play-state: paused;
        animation-delay: calc(var(--celebration-progress, 0) * -1s);
    }

    .bun-stage {
        animation-name: bun-stage;
    }

    .bun-shade {
        animation-name: bun-shade;
    }

    /* The bush shakes around its foot. */
    .bun-bush {
        transform-origin: 200px 268px;
        animation-name: bun-bush;
    }

    .bun-peek {
        transform: translateY(112px);
        animation-name: bun-peek;
    }

    .bun-flinch {
        transform-origin: 200px 232px;
        animation-name: bun-flinch;
    }

    /* A leaf flies out along its own direction (its group is turned to it). */
    .bun-leaf {
        --bun-reach: 96px;
        opacity: 0;
        animation-name: bun-leaf;
    }

    .bun-leaf--near {
        --bun-reach: 70px;
    }

    .bun-leaf--far {
        --bun-reach: 124px;
    }

    .bun-runner {
        opacity: 0;
        animation-name: bun-runner;
    }

    /* The rest goes by the clock: ears that never keep quite still, and the rabbit's bounds. */
    .bun-ear {
        animation: bun-twitch 1.3s ease-in-out infinite;
    }

    .bun-ear--right {
        animation-delay: -500ms;
    }

    .bun-blink {
        transform-origin: 200px 194px;
        animation: bun-blink 2.3s linear infinite;
    }

    .bun-hop {
        transform-origin: 210px 240px;
        animation: bun-hop 270ms ease-in-out infinite;
    }

    /* Legs turn around their joint, the origin of their own group. */
    .bun-kick {
        animation: bun-kick 270ms ease-in-out infinite;
    }

    .bun-reach {
        animation: bun-reach 270ms ease-in-out infinite;
    }

    .bun-kick--far,
    .bun-reach--far {
        animation-delay: -40ms;
    }

    .bun-flop {
        transform-origin: 248px 208px;
        animation: bun-flop 270ms ease-in-out infinite;
    }

    .bun-flop--near {
        animation-delay: -60ms;
    }

    /* Up from under the edge of the screen as the dog comes in, and down again once the chase has passed. */
    @keyframes bun-stage {
        0%,
        3% {
            transform: translateY(150px);
        }

        8% {
            transform: translateY(-7px);
        }

        10%,
        94% {
            transform: none;
        }

        100% {
            transform: translateY(150px);
        }
    }

    @keyframes bun-shade {
        0%,
        4% {
            opacity: 0;
        }

        9%,
        94% {
            opacity: 0.22;
        }

        100% {
            opacity: 0;
        }
    }

    /* It shakes after the first bark, when the rabbit bolts, and when the dog tears past. */
    @keyframes bun-bush {
        0%,
        42.8% {
            transform: none;
        }

        43.8% {
            transform: rotate(-2.6deg);
        }

        44.8% {
            transform: rotate(2.6deg);
        }

        45.8% {
            transform: rotate(-1.4deg);
        }

        46.8%,
        60.4% {
            transform: none;
        }

        61.6% {
            transform: rotate(4deg) scale(1.03, 0.97);
        }

        63.2% {
            transform: rotate(-3deg);
        }

        64.8% {
            transform: rotate(1.6deg);
        }

        66.4%,
        85% {
            transform: none;
        }

        86.5% {
            transform: rotate(4.4deg);
        }

        88.5% {
            transform: rotate(-3deg);
        }

        90.5% {
            transform: rotate(1.4deg);
        }

        92%,
        100% {
            transform: none;
        }
    }

    /* Hidden; ears out after the first bark; eyes over the leaves after the second; gone when it bolts. */
    @keyframes bun-peek {
        0%,
        44.4% {
            transform: translateY(112px);
        }

        46.4% {
            transform: translateY(34px);
        }

        47.2%,
        52.2% {
            transform: translateY(40px);
        }

        54%,
        60.4% {
            transform: none;
        }

        61%,
        100% {
            transform: translateY(112px);
        }
    }

    /* The second bark makes it duck. */
    @keyframes bun-flinch {
        0%,
        46.4% {
            transform: none;
        }

        47.4% {
            transform: translateY(16px) scale(1.06, 0.9);
        }

        50% {
            transform: translateY(12px) scale(1.04, 0.93);
        }

        51.6%,
        100% {
            transform: none;
        }
    }

    @keyframes bun-leaf {
        0%,
        60.4% {
            transform: translateX(8px) rotate(0deg);
            opacity: 0;
        }

        61% {
            opacity: 1;
        }

        66.8% {
            opacity: 1;
        }

        70.4%,
        100% {
            transform: translateX(var(--bun-reach)) rotate(200deg);
            opacity: 0;
        }
    }

    /* One great leap out of the bush, then flat out for the edge of the screen and beyond it. */
    @keyframes bun-runner {
        0%,
        60.4% {
            transform: translate(0, 0);
            opacity: 0;
        }

        60.6% {
            transform: translate(0, -8px);
            opacity: 1;
        }

        62.4% {
            transform: translate(calc(var(--bun-run) * 0.1), -44px);
            opacity: 1;
        }

        64.4% {
            transform: translate(calc(var(--bun-run) * 0.21), 0);
            opacity: 1;
        }

        76.4%,
        100% {
            transform: translate(var(--bun-run), 0);
            opacity: 1;
        }
    }

    @keyframes bun-twitch {
        0%,
        82%,
        100% {
            transform: rotate(0deg);
        }

        88% {
            transform: rotate(9deg);
        }

        94% {
            transform: rotate(-5deg);
        }
    }

    @keyframes bun-blink {
        0%,
        90%,
        100% {
            transform: scaleY(1);
        }

        95% {
            transform: scaleY(0.1);
        }
    }

    @keyframes bun-hop {
        0%,
        100% {
            transform: translateY(0) rotate(5deg);
        }

        50% {
            transform: translateY(-15px) rotate(-7deg);
        }
    }

    /* Gathered under the body on the ground, stretched out behind in the air. */
    @keyframes bun-kick {
        0%,
        100% {
            transform: rotate(-34deg);
        }

        50% {
            transform: rotate(30deg);
        }
    }

    @keyframes bun-reach {
        0%,
        100% {
            transform: rotate(34deg);
        }

        50% {
            transform: rotate(-58deg);
        }
    }

    @keyframes bun-flop {
        0%,
        100% {
            transform: rotate(-5deg);
        }

        50% {
            transform: rotate(7deg);
        }
    }
</style>
