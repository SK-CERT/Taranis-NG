<template>
    <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
    <!-- prettier-ignore -->
    <svg class="otr" viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <radialGradient id="otr-aura">
                <stop offset="0" stop-color="#7fe7f2" stop-opacity="0.55" />
                <stop offset="0.55" stop-color="#4dabf7" stop-opacity="0.26" />
                <stop offset="1" stop-color="#63e6be" stop-opacity="0" />
            </radialGradient>
            <linearGradient id="otr-fur" gradientUnits="userSpaceOnUse" x1="0" y1="84" x2="0" y2="222">
                <stop offset="0" stop-color="#b07a52" />
                <stop offset="0.6" stop-color="#93603d" />
                <stop offset="1" stop-color="#77492c" />
            </linearGradient>
            <linearGradient id="otr-fur-dark" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#8a5837" />
                <stop offset="1" stop-color="#633b23" />
            </linearGradient>
            <linearGradient id="otr-cream" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#fff4e0" />
                <stop offset="1" stop-color="#f0d2a8" />
            </linearGradient>
            <!-- Light from the upper left: it stays put while the ball turns under it. -->
            <radialGradient id="otr-ball-shade" cx="0.34" cy="0.3" r="0.8">
                <stop offset="0" stop-color="#ffffff" stop-opacity="0.5" />
                <stop offset="0.45" stop-color="#ffffff" stop-opacity="0" />
                <stop offset="1" stop-color="#3b2418" stop-opacity="0.34" />
            </radialGradient>
            <radialGradient id="otr-eye" cx="0.4" cy="0.3" r="0.8">
                <stop offset="0" stop-color="#5a3a2a" />
                <stop offset="0.6" stop-color="#2e1a12" />
                <stop offset="1" stop-color="#170c08" />
            </radialGradient>

            <g id="otr-figure">
                <ellipse cx="186" cy="176" rx="100" ry="42" transform="rotate(-4 186 176)" />
                <ellipse cx="262" cy="160" rx="44" ry="40" />
                <ellipse cx="300" cy="126" rx="47" ry="42" />
                <circle cx="262" cy="94" r="12" />
                <circle cx="336" cy="92" r="12" />
            </g>
            <!-- A hind foot, standing on its heel at the origin. -->
            <g id="otr-foot">
                <path d="M-12 2 C -18 -18, -16 -36, -2 -40 C 12 -42, 18 -28, 16 -12 C 15 -4, 13 2, 10 6 Z" />
                <circle cx="-9" cy="-38" r="5.5" />
                <circle cx="1" cy="-43" r="5.5" />
                <circle cx="11" cy="-37" r="5.5" />
            </g>
            <path id="otr-spark" d="M0 -10 Q 1.6 -1.6 10 0 Q 1.6 1.6 0 10 Q -1.6 1.6 -10 0 Q -1.6 -1.6 0 -10 Z" />
            <path id="otr-wave" d="M0 0 q 14 -9 28 0 t 28 0 t 28 0 t 28 0" />
        </defs>

        <ellipse cx="200" cy="158" rx="198" ry="140" fill="url(#otr-aura)" />

        <!-- The water it floats on -->
        <g class="otr-water" fill="none" stroke-linecap="round">
            <use class="otr-wave" href="#otr-wave" x="40" y="226" stroke="#4dc8e0" stroke-width="4" opacity="0.75" />
            <use class="otr-wave otr-wave--b" href="#otr-wave" x="190" y="238" stroke="#74b8f7" stroke-width="3.5" opacity="0.7" />
            <use class="otr-wave otr-wave--c" href="#otr-wave" x="110" y="250" stroke="#63dcc0" stroke-width="3" opacity="0.6" />
        </g>

        <g class="otr-float">
            <!-- Tail -->
            <g class="otr-tail">
                <path d="M112 160 C 82 154, 48 170, 18 200 C 52 204, 88 200, 116 194 Z" fill="url(#otr-fur-dark)" stroke="#55331e" stroke-width="4" stroke-linejoin="round" />
                <path d="M100 168 C 78 168, 56 178, 40 192" fill="none" stroke="#b98a62" stroke-width="3" stroke-linecap="round" opacity="0.6" />
            </g>

            <!-- Hind feet, paddling -->
            <g transform="translate(150 150) rotate(12)">
                <g class="otr-foot otr-foot--b">
                    <use href="#otr-foot" fill="url(#otr-fur-dark)" stroke="#55331e" stroke-width="3" />
                    <ellipse cx="0" cy="-18" rx="6.5" ry="9" fill="#e8a0a0" opacity="0.85" />
                </g>
            </g>

            <!-- Body, head and ears -->
            <use href="#otr-figure" fill="#55331e" stroke="#55331e" stroke-width="5" />
            <use href="#otr-figure" fill="url(#otr-fur)" />
            <circle cx="262" cy="95" r="6" fill="#e8a0a0" opacity="0.8" />
            <circle cx="336" cy="93" r="6" fill="#e8a0a0" opacity="0.8" />

            <!-- Belly, turned up to the sky -->
            <path d="M104 166 C 132 136, 226 130, 268 142 C 290 152, 284 180, 252 186 C 200 196, 140 192, 104 166 Z" fill="url(#otr-cream)" />
            <path d="M150 150 q 6 6 12 0 M176 144 q 6 6 12 0 M164 166 q 6 6 12 0 M192 160 q 6 6 12 0 M140 172 q 6 6 12 0" fill="none" stroke="#dcb88a" stroke-width="2" stroke-linecap="round" opacity="0.8" />

            <g transform="translate(124 156) rotate(-16)">
                <g class="otr-foot">
                    <use href="#otr-foot" fill="url(#otr-fur-dark)" stroke="#55331e" stroke-width="3" />
                    <ellipse cx="0" cy="-18" rx="6.5" ry="9" fill="#e8a0a0" opacity="0.85" />
                    <circle cx="-9" cy="-37" r="2.2" fill="#e8a0a0" opacity="0.85" />
                    <circle cx="1" cy="-42" r="2.2" fill="#e8a0a0" opacity="0.85" />
                    <circle cx="11" cy="-36" r="2.2" fill="#e8a0a0" opacity="0.85" />
                </g>
            </g>

            <!-- Face -->
            <path d="M288 88 q 4 -12 10 -2 q 6 -12 10 2" fill="#b07a52" stroke="#55331e" stroke-width="3" stroke-linejoin="round" />
            <ellipse cx="302" cy="140" rx="34" ry="25" fill="url(#otr-cream)" />
            <circle cx="290" cy="144" r="14" fill="#fff8ea" />
            <circle cx="314" cy="144" r="14" fill="#fff8ea" />
            <ellipse cx="270" cy="140" rx="9" ry="5.5" fill="#ff9a9a" opacity="0.6" />
            <ellipse cx="334" cy="140" rx="9" ry="5.5" fill="#ff9a9a" opacity="0.6" />
            <g class="otr-eye">
                <ellipse cx="280" cy="120" rx="7" ry="9.5" fill="url(#otr-eye)" />
                <circle cx="277.2" cy="116.2" r="2.9" fill="#fff" />
                <circle cx="282.4" cy="124.4" r="1.4" fill="#fff" opacity="0.9" />
            </g>
            <g class="otr-eye otr-eye--b">
                <ellipse cx="324" cy="120" rx="7" ry="9.5" fill="url(#otr-eye)" />
                <circle cx="321.2" cy="116.2" r="2.9" fill="#fff" />
                <circle cx="326.4" cy="124.4" r="1.4" fill="#fff" opacity="0.9" />
            </g>
            <path d="M272 108 q 7 -6 15 -2 M317 106 q 8 -4 15 2" fill="none" stroke="#55331e" stroke-width="2.4" stroke-linecap="round" />
            <path d="M292 131 Q 302 124 312 131 Q 311 141 302 144 Q 293 141 292 131 Z" fill="#3b2418" />
            <ellipse cx="299" cy="131.5" rx="4" ry="2" fill="#fff" opacity="0.55" />
            <path d="M302 144 L 302 150 M302 150 Q 294 158 287 152 M302 150 Q 310 158 317 152" fill="none" stroke="#55331e" stroke-width="2.4" stroke-linecap="round" />
            <g class="otr-whiskers" fill="none" stroke="#55331e" stroke-width="1.6" stroke-linecap="round" opacity="0.75">
                <path d="M280 142 L 256 136 M280 146 L 254 148 M281 150 L 258 158" />
            </g>
            <g class="otr-whiskers otr-whiskers--b" fill="none" stroke="#55331e" stroke-width="1.6" stroke-linecap="round" opacity="0.75">
                <path d="M324 142 L 348 136 M324 146 L 350 148 M323 150 L 346 158" />
            </g>

            <!-- The ball it plays with: tossed up from its paws and caught again -->
            <g class="otr-arms">
                <path d="M252 154 Q 240 136 223 123" fill="none" stroke="#55331e" stroke-width="20" stroke-linecap="round" />
                <path d="M252 154 Q 240 136 223 123" fill="none" stroke="#7d4f30" stroke-width="15" stroke-linecap="round" />
            </g>
            <g transform="translate(236 94)">
                <g class="otr-ball">
                    <circle r="26" fill="#55331e" />
                    <g class="otr-ball__spin">
                        <path d="M-5.3 -7.2 Q-10.1 -16.5 0 -24 A24 24 0 0 1 20.8 -12 Q4.8 -16.5 -5.3 -7.2 Z" fill="#ff5d73" />
                        <path d="M-5.3 -7.2 Q4.8 -16.5 20.8 -12 A24 24 0 0 1 20.8 12 Q12.2 -3.6 -5.3 -7.2 Z" fill="#ffb13d" />
                        <path d="M-5.3 -7.2 Q12.2 -3.6 20.8 12 A24 24 0 0 1 0 24 Q4.8 9.3 -5.3 -7.2 Z" fill="#ffe14d" />
                        <path d="M-5.3 -7.2 Q4.8 9.3 0 24 A24 24 0 0 1 -20.8 12 Q-10.1 9.3 -5.3 -7.2 Z" fill="#5fd97a" />
                        <path d="M-5.3 -7.2 Q-10.1 9.3 -20.8 12 A24 24 0 0 1 -20.8 -12 Q-17.5 -3.6 -5.3 -7.2 Z" fill="#4aa8ff" />
                        <path d="M-5.3 -7.2 Q-17.5 -3.6 -20.8 -12 A24 24 0 0 1 0 -24 Q-10.1 -16.5 -5.3 -7.2 Z" fill="#a78bfa" />
                        <circle cx="-5.3" cy="-7.2" r="4.6" fill="#fff" />
                    </g>
                    <circle r="24" fill="url(#otr-ball-shade)" />
                    <path d="M-15 -10 A 18 18 0 0 1 -4 -17.4" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity="0.85" />
                </g>
            </g>
            <g class="otr-arms otr-arms--near">
                <path d="M270 170 Q 266 142 251 124" fill="none" stroke="#55331e" stroke-width="22" stroke-linecap="round" />
                <path d="M270 170 Q 266 142 251 124" fill="none" stroke="#9a6641" stroke-width="17" stroke-linecap="round" />
                <path d="M246 119 l -4 -4 M251 116.6 l -2.6 -5 M256.4 117.6 l -0.6 -5.4" fill="none" stroke="#55331e" stroke-width="1.8" stroke-linecap="round" />
            </g>
        </g>

        <!-- Bubbles and glitter around it -->
        <g class="otr-bubble"><circle cx="64" cy="120" r="9" fill="#bfefff" fill-opacity="0.3" stroke="#3bc9db" stroke-width="2" /><path d="M59 117 a 6 6 0 0 1 5 -4" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" /></g>
        <g class="otr-bubble otr-bubble--b"><circle cx="366" cy="200" r="7" fill="#bfefff" fill-opacity="0.3" stroke="#4dabf7" stroke-width="2" /><path d="M362 198 a 5 5 0 0 1 4 -3" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" /></g>
        <g class="otr-bubble otr-bubble--c"><circle cx="36" cy="232" r="5.5" fill="#bfefff" fill-opacity="0.3" stroke="#3bc9db" stroke-width="1.8" /></g>
        <g transform="translate(168 84) scale(0.75)"><use class="otr-twinkle" href="#otr-spark" fill="#ffd43b" /></g>
        <g transform="translate(206 30) scale(0.5)"><use class="otr-twinkle otr-twinkle--b" href="#otr-spark" fill="#fff3a8" /></g>
        <g transform="translate(372 76) scale(0.7)"><use class="otr-twinkle otr-twinkle--c" href="#otr-spark" fill="#63e6be" /></g>
        <g transform="translate(94 78) scale(0.6)"><use class="otr-twinkle otr-twinkle--b" href="#otr-spark" fill="#74c0fc" /></g>
    </svg>
</template>

<style scoped>
    .otr-float {
        transform-origin: 200px 170px;
        animation: otr-rock 1500ms ease-in-out infinite;
    }

    .otr-tail {
        transform-origin: 112px 178px;
        animation: otr-sway 900ms ease-in-out infinite;
    }

    /* A foot turns around its heel, the origin of its own group. */
    .otr-foot {
        animation: otr-paddle 640ms ease-in-out infinite;
    }

    .otr-foot--b {
        animation-delay: -320ms;
    }

    /* One toss: the paws push, the ball goes up turning, and comes back down into them. */
    .otr-ball {
        animation: otr-toss 1100ms infinite;
    }

    .otr-ball__spin {
        animation: otr-spin 1100ms linear infinite;
    }

    .otr-arms {
        transform-origin: 256px 160px;
        animation: otr-push 1100ms ease-in-out infinite;
    }

    .otr-arms--near {
        transform-origin: 270px 170px;
    }

    .otr-eye {
        transform-origin: 280px 120px;
        animation: otr-blink 3.6s linear infinite;
    }

    .otr-eye--b {
        transform-origin: 324px 120px;
    }

    .otr-whiskers {
        transform-origin: 282px 146px;
        animation: otr-twitch 520ms ease-in-out infinite;
    }

    .otr-whiskers--b {
        transform-origin: 322px 146px;
        animation-direction: reverse;
    }

    /* The water stays level under an otter that leans into the waves: it turns back by as much as the
       box is turned (--celebration-lean, set by CelebrationOverlay.vue). */
    .otr-water {
        transform-origin: 200px 150px;
        transform: rotate(calc(-1 * var(--celebration-lean, 0deg)));
    }

    .otr-wave {
        animation: otr-drift 1700ms ease-in-out infinite;
    }

    .otr-wave--b {
        animation-delay: -560ms;
    }

    .otr-wave--c {
        animation-delay: -1130ms;
    }

    .otr-bubble {
        animation: otr-rise 1.9s ease-in infinite;
    }

    .otr-bubble--b {
        animation-delay: -630ms;
    }

    .otr-bubble--c {
        animation-delay: -1260ms;
    }

    .otr-twinkle {
        transform-box: fill-box;
        transform-origin: center;
        animation: otr-twinkle 1.1s ease-in-out infinite;
    }

    .otr-twinkle--b {
        animation-delay: -370ms;
    }

    .otr-twinkle--c {
        animation-delay: -730ms;
    }

    @keyframes otr-rock {
        0%,
        100% {
            transform: rotate(-2.5deg) translateY(2px);
        }

        50% {
            transform: rotate(2.5deg) translateY(-3px);
        }
    }

    @keyframes otr-sway {
        0%,
        100% {
            transform: rotate(-9deg);
        }

        50% {
            transform: rotate(10deg);
        }
    }

    @keyframes otr-paddle {
        0%,
        100% {
            transform: rotate(-18deg);
        }

        50% {
            transform: rotate(16deg);
        }
    }

    /* Up fast and slowing, down slow and quickening; squeezed a little as the paws take it. */
    @keyframes otr-toss {
        0%,
        100% {
            transform: translateY(0) scale(1.07, 0.93);
            animation-timing-function: cubic-bezier(0.2, 0.7, 0.4, 1);
        }

        50% {
            transform: translateY(-62px) scale(1, 1);
            animation-timing-function: cubic-bezier(0.6, 0, 0.8, 0.3);
        }
    }

    @keyframes otr-spin {
        0% {
            transform: rotate(0deg);
        }

        100% {
            transform: rotate(360deg);
        }
    }

    @keyframes otr-push {
        0%,
        100% {
            transform: rotate(3deg) translateY(2px);
        }

        14% {
            transform: rotate(-5deg) translateY(-3px);
        }

        50% {
            transform: rotate(0deg) translateY(0);
        }
    }

    @keyframes otr-blink {
        0%,
        91%,
        100% {
            transform: scaleY(1);
        }

        95% {
            transform: scaleY(0.08);
        }
    }

    @keyframes otr-twitch {
        0%,
        100% {
            transform: rotate(-4deg);
        }

        50% {
            transform: rotate(4deg);
        }
    }

    @keyframes otr-drift {
        0%,
        100% {
            transform: translateX(-9px);
            opacity: 0.35;
        }

        50% {
            transform: translateX(9px);
            opacity: 1;
        }
    }

    @keyframes otr-rise {
        0% {
            transform: translateY(14px) scale(0.6);
            opacity: 0;
        }

        30% {
            opacity: 1;
        }

        100% {
            transform: translateY(-30px) scale(1.05);
            opacity: 0;
        }
    }

    @keyframes otr-twinkle {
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
