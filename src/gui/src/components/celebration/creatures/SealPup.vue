<template>
    <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
    <!-- prettier-ignore -->
    <svg class="sel" viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <radialGradient id="sel-aura">
                <stop offset="0" stop-color="#9ad8ff" stop-opacity="0.6" />
                <stop offset="0.55" stop-color="#7aa7ff" stop-opacity="0.28" />
                <stop offset="1" stop-color="#b197fc" stop-opacity="0" />
            </radialGradient>
            <!-- Hardly a gradient: each link carries its own, and they must agree where the links meet. -->
            <linearGradient id="sel-coat" gradientUnits="userSpaceOnUse" x1="0" y1="104" x2="0" y2="200">
                <stop offset="0" stop-color="#ffffff" />
                <stop offset="1" stop-color="#eef3fb" />
            </linearGradient>
            <linearGradient id="sel-flipper" x1="1" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#eef3fa" />
                <stop offset="1" stop-color="#a9bbd6" />
            </linearGradient>
            <linearGradient id="sel-flipper-far" x1="1" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#cfdaea" />
                <stop offset="1" stop-color="#93a7c6" />
            </linearGradient>
            <radialGradient id="sel-eye" cx="0.38" cy="0.3" r="0.85">
                <stop offset="0" stop-color="#3b4468" />
                <stop offset="0.55" stop-color="#171b2e" />
                <stop offset="1" stop-color="#07080f" />
            </radialGradient>
            <path id="sel-spark" d="M0 -10 Q 1.6 -1.6 10 0 Q 1.6 1.6 0 10 Q -1.6 1.6 -10 0 Q -1.6 -1.6 0 -10 Z" />
        </defs>

        <ellipse class="sel-act sel-aura" cx="200" cy="158" rx="198" ry="140" fill="url(#sel-aura)" />

        <!-- Its shadow on the rock, left behind when it leaps -->
        <ellipse class="sel-act sel-shadow" cx="196" cy="206" rx="118" ry="6.5" fill="#2c3648" />

        <g class="sel-act sel-pitch"><g class="sel-act sel-pose"><g class="sel-land sel-gal">
            <!-- Behind the body: the hind flippers, two fans at its end, and the far front flipper -->
            <g class="sel-act sel-rump--act"><g class="sel-land sel-rump--land"><g class="sel-swim sel-rump--swim">
            <g class="sel-act sel-fluke--act"><g class="sel-land sel-fluke--land"><g class="sel-swim sel-fluke--swim">
            <path d="M84 170 C 64 150, 40 141, 16 145 C 21 159, 33 172, 52 180 C 63 185, 74 187, 84 185 Z" fill="url(#sel-flipper)" stroke="#8a9fc4" stroke-width="3.6" stroke-linejoin="round" />
            <path d="M30 151 Q 50 160 70 174 M26 160 Q 44 168 60 180" fill="none" stroke="#8a9fc4" stroke-width="1.8" stroke-linecap="round" opacity="0.8" />
            </g></g></g>
            <g class="sel-act sel-fluke-low--act"><g class="sel-land sel-fluke-low--land"><g class="sel-swim sel-fluke-low--swim">
            <path d="M84 180 C 62 184, 40 199, 27 222 C 46 222, 63 213, 77 200 C 85 194, 90 188, 88 182 Z" fill="url(#sel-flipper)" stroke="#8a9fc4" stroke-width="3.6" stroke-linejoin="round" />
            <path d="M38 214 Q 54 204 72 190 M48 218 Q 62 208 78 196" fill="none" stroke="#8a9fc4" stroke-width="1.8" stroke-linecap="round" opacity="0.8" />
            </g></g></g>
            </g></g></g>

            <g class="sel-act sel-chest--act"><g class="sel-land sel-chest--land"><g class="sel-swim sel-chest--swim">
            <g class="sel-act sel-paddle-far--act"><g class="sel-land sel-paddle-far--land"><g class="sel-swim sel-paddle-far--swim">
            <path d="M280 192 C 286 212, 278 232, 260 244 C 253 236, 257 216, 266 198 Z" fill="url(#sel-flipper-far)" stroke="#7f94ba" stroke-width="3.2" stroke-linejoin="round" />
            </g></g></g>
            </g></g></g>

            <!-- The body is drawn three times over: its outline, the shade under its belly, and the coat on top -->
            <g class="sel-act sel-rump--act"><g class="sel-land sel-rump--land"><g class="sel-swim sel-rump--swim">
            <path d="M71.8 175.7 L117.5 148.1 A28 28 0 1 1 131 200 L77.6 198 A12 12 0 0 1 71.8 175.7 Z" fill="#8a9fc4" stroke="#8a9fc4" stroke-width="4.5" stroke-linejoin="round" />
            </g></g></g>
            <path d="M115.6 149.3 L141.6 130.6 A40 40 0 1 1 161.3 202.8 L129.4 199.9 A28 28 0 0 1 115.6 149.3 Z" fill="#8a9fc4" stroke="#8a9fc4" stroke-width="4.5" stroke-linejoin="round" />
            <path d="M153.3 124.8 L191.5 113 A46 46 0 1 1 205 203 L165 203 A40 40 0 0 1 153.3 124.8 Z" fill="#8a9fc4" stroke="#8a9fc4" stroke-width="4.5" stroke-linejoin="round" />
            <g class="sel-act sel-chest--act"><g class="sel-land sel-chest--land"><g class="sel-swim sel-chest--swim">
            <path d="M199.9 111.3 L245 106.3 A45 45 0 0 1 256.9 195.5 L212.1 202.5 A46 46 0 1 1 199.9 111.3 Z" fill="#8a9fc4" stroke="#8a9fc4" stroke-width="4.5" stroke-linejoin="round" />
            <path d="M250 106 L294 106 A40 40 0 0 1 303 185 L260.1 194.9 A45 45 0 1 1 250 106 Z" fill="#8a9fc4" stroke="#8a9fc4" stroke-width="4.5" stroke-linejoin="round" />
            </g></g></g>
            <g class="sel-act sel-rump--act"><g class="sel-land sel-rump--land"><g class="sel-swim sel-rump--swim">
            <path d="M71.8 175.7 L117.5 148.1 A28 28 0 1 1 131 200 L77.6 198 A12 12 0 0 1 71.8 175.7 Z" fill="#c0cee5" />
            </g></g></g>
            <path d="M115.6 149.3 L141.6 130.6 A40 40 0 1 1 161.3 202.8 L129.4 199.9 A28 28 0 0 1 115.6 149.3 Z" fill="#c0cee5" />
            <path d="M153.3 124.8 L191.5 113 A46 46 0 1 1 205 203 L165 203 A40 40 0 0 1 153.3 124.8 Z" fill="#c0cee5" />
            <g class="sel-act sel-chest--act"><g class="sel-land sel-chest--land"><g class="sel-swim sel-chest--swim">
            <path d="M199.9 111.3 L245 106.3 A45 45 0 0 1 256.9 195.5 L212.1 202.5 A46 46 0 1 1 199.9 111.3 Z" fill="#c0cee5" />
            <path d="M250 106 L294 106 A40 40 0 0 1 303 185 L260.1 194.9 A45 45 0 1 1 250 106 Z" fill="#c0cee5" />
            </g></g></g>
            <g class="sel-act sel-rump--act"><g class="sel-land sel-rump--land"><g class="sel-swim sel-rump--swim">
            <path d="M73.1 175.3 L119.9 147.3 A23.5 23.5 0 1 1 132.9 191 L78.3 193 A9.5 9.5 0 0 1 73.1 175.3 Z" fill="url(#sel-coat)" />
            <g fill="#d5dfee" opacity="0.8">
            <ellipse cx="112" cy="168" rx="5.5" ry="3" transform="rotate(-24 112 168)" />
            </g>
            </g></g></g>
            <path d="M118.4 148.3 L145.4 129.3 A34 34 0 1 1 165 191 L132 191 A23.5 23.5 0 0 1 118.4 148.3 Z" fill="url(#sel-coat)" />
            <path d="M155 124.5 L193.4 112.7 A39.5 39.5 0 1 1 206 190 L165.8 191 A34 34 0 0 1 155 124.5 Z" fill="url(#sel-coat)" />
            <g fill="#d5dfee" opacity="0.8">
            <ellipse cx="140" cy="152" rx="7" ry="3.6" transform="rotate(-26 140 152)" />
            <ellipse cx="170" cy="136" rx="9" ry="5" transform="rotate(-22 170 136)" />
            <ellipse cx="190" cy="148" rx="6" ry="3.4" transform="rotate(-18 190 148)" />
            </g>
            <g class="sel-act sel-chest--act"><g class="sel-land sel-chest--land"><g class="sel-swim sel-chest--swim">
            <path d="M200.6 111.2 L245.6 106.2 A39.5 39.5 0 0 1 254.4 184.8 L209.4 189.8 A39.5 39.5 0 0 1 200.6 111.2 Z" fill="url(#sel-coat)" />
            <path d="M250 106 L294 106 A37 37 0 0 1 298.2 179.8 L254.5 184.7 A39.5 39.5 0 1 1 250 106 Z" fill="url(#sel-coat)" />
            <g fill="#d5dfee" opacity="0.8">
            <ellipse cx="204" cy="124" rx="7" ry="4" transform="rotate(-12 204 124)" />
            <ellipse cx="232" cy="120" rx="8" ry="4.4" transform="rotate(-6 232 120)" />
            <ellipse cx="222" cy="140" rx="5" ry="3" transform="rotate(-8 222 140)" />
            </g>
            <g class="sel-act sel-paddle--act"><g class="sel-land sel-paddle--land"><g class="sel-swim sel-paddle--swim">
            <path d="M260 180 C 262 204, 246 230, 218 242 C 209 235, 214 214, 231 194 C 240 184, 250 179, 260 180 Z" fill="url(#sel-flipper)" stroke="#8a9fc4" stroke-width="3.6" stroke-linejoin="round" />
            <path d="M222 234 Q 228 222 238 210 M230 236 Q 236 226 245 214" fill="none" stroke="#8a9fc4" stroke-width="1.8" stroke-linecap="round" opacity="0.8" />
            </g></g></g>
            <!-- Face: big dark eyes, a dark nose, a whiskered muzzle. It keeps its own level whatever the body does. -->
            <g class="sel-level"><g class="sel-act sel-unpitch"><g class="sel-act sel-unchest"><g class="sel-land sel-nod"><g class="sel-act sel-tilt"><g class="sel-act sel-shake">
            <ellipse cx="282" cy="139" rx="14" ry="14.5" fill="#dde6f2" opacity="0.8" />
            <ellipse cx="316" cy="137" rx="12" ry="13.5" fill="#dde6f2" opacity="0.8" />
            <ellipse cx="268" cy="156" rx="8" ry="5" fill="#ffa8b8" opacity="0.5" />
            <ellipse cx="328" cy="153" rx="5.5" ry="4.4" fill="#ffa8b8" opacity="0.5" />
            <g class="sel-act sel-open">
            <g class="sel-eye">
            <ellipse cx="282" cy="138" rx="9.4" ry="10.6" fill="url(#sel-eye)" />
            <path d="M274.6 143.4 Q 282 151 289.4 143.4 Q 282 147.4 274.6 143.4 Z" fill="#6f7fc0" opacity="0.8" />
            <circle cx="278.6" cy="133.6" r="3.5" fill="#fff" />
            <circle cx="285.6" cy="143" r="1.6" fill="#fff" opacity="0.9" />
            </g>
            <g class="sel-eye sel-eye--b">
            <ellipse cx="316" cy="136" rx="8.2" ry="9.8" fill="url(#sel-eye)" />
            <path d="M309.6 141 Q 316 148 322.4 141 Q 316 144.6 309.6 141 Z" fill="#6f7fc0" opacity="0.8" />
            <circle cx="313" cy="132" r="3.1" fill="#fff" />
            <circle cx="319.2" cy="140.6" r="1.4" fill="#fff" opacity="0.9" />
            </g>
            </g>
            <!-- Shut tight for the plunge -->
            <g class="sel-act sel-shut" fill="none" stroke="#232838" stroke-width="3.2" stroke-linecap="round">
            <path d="M273 141 Q 282 131.6 291 141" />
            <path d="M308.4 139 Q 316 130.4 323.6 139" />
            </g>
            <g fill="#4a5368" opacity="0.7">
            <circle cx="275" cy="123" r="1.2" />
            <circle cx="281" cy="121" r="1.2" />
            <circle cx="287" cy="122.4" r="1.2" />
            <circle cx="311" cy="121" r="1.1" />
            <circle cx="317" cy="120" r="1.1" />
            <circle cx="322.6" cy="122" r="1.1" />
            </g>
            <!-- Muzzle -->
            <ellipse cx="291.5" cy="163" rx="12.5" ry="10.5" fill="#ffffff" stroke="#c3d0e4" stroke-width="1.2" />
            <ellipse cx="313" cy="162" rx="11.5" ry="10" fill="#ffffff" stroke="#c3d0e4" stroke-width="1.2" />
            <g class="sel-nose">
            <path d="M294 151 Q 302.6 145.4 311 151 Q 310 158.6 302.6 161 Q 295 158.6 294 151 Z" fill="#232838" />
            <ellipse cx="299.6" cy="150.6" rx="3.4" ry="1.5" fill="#fff" opacity="0.55" />
            </g>
            <path d="M302.6 161 L 302.6 165 M302.6 165 Q 297 171.4 291 167.6 M302.6 165 Q 308.4 171.4 314.4 167.6" fill="none" stroke="#232838" stroke-width="2.2" stroke-linecap="round" />
            <g fill="#4a5368">
            <circle cx="285" cy="160.6" r="1.1" />
            <circle cx="288.6" cy="165" r="1.1" />
            <circle cx="283.6" cy="165.6" r="1.1" />
            <circle cx="318.4" cy="160" r="1.1" />
            <circle cx="320.6" cy="164.6" r="1.1" />
            <circle cx="315.6" cy="165" r="1.1" />
            </g>
            <g class="sel-whiskers" fill="none" stroke="#4a5368" stroke-width="1.3" stroke-linecap="round" opacity="0.75">
            <path d="M283 161 Q 268 156 252 158 M282 165 Q 266 166 250 172 M284 168.6 Q 270 174 258 184" />
            </g>
            <g class="sel-whiskers sel-whiskers--b" fill="none" stroke="#4a5368" stroke-width="1.3" stroke-linecap="round" opacity="0.75">
            <path d="M321 160 Q 334 154 348 154 M322 164 Q 336 164 350 168 M320.6 167.6 Q 332 172 343 180" />
            </g>
            </g></g>
            <!-- Water shaken off as it comes up -->
            <g transform="translate(294 142) rotate(-158)"><g class="sel-act sel-fling"><path d="M-7 0 Q -1 -4 4 -3.4 A 3.6 3.6 0 0 1 4 3.4 Q -1 4 -7 0 Z" fill="#4dabf7" /></g></g>
            <g transform="translate(294 142) rotate(-122)"><g class="sel-act sel-fling sel-fling--far"><path d="M-7 0 Q -1 -4 4 -3.4 A 3.6 3.6 0 0 1 4 3.4 Q -1 4 -7 0 Z" fill="#3bc9db" /></g></g>
            <g transform="translate(294 142) rotate(-88)"><g class="sel-act sel-fling"><path d="M-7 0 Q -1 -4 4 -3.4 A 3.6 3.6 0 0 1 4 3.4 Q -1 4 -7 0 Z" fill="#74c0fc" /></g></g>
            <g transform="translate(294 142) rotate(-52)"><g class="sel-act sel-fling sel-fling--far"><path d="M-7 0 Q -1 -4 4 -3.4 A 3.6 3.6 0 0 1 4 3.4 Q -1 4 -7 0 Z" fill="#4dabf7" /></g></g>
            <g transform="translate(294 142) rotate(-20)"><g class="sel-act sel-fling"><path d="M-7 0 Q -1 -4 4 -3.4 A 3.6 3.6 0 0 1 4 3.4 Q -1 4 -7 0 Z" fill="#3bc9db" /></g></g>
            <g transform="translate(294 142) rotate(196)"><g class="sel-act sel-fling sel-fling--far"><path d="M-7 0 Q -1 -4 4 -3.4 A 3.6 3.6 0 0 1 4 3.4 Q -1 4 -7 0 Z" fill="#74c0fc" /></g></g>
            </g></g></g></g>
            </g></g></g>
        </g></g></g>

        <!-- Glitter around it -->
        <g transform="translate(228 76) scale(0.7)"><use class="sel-twinkle" href="#sel-spark" fill="#66d9e8" /></g>
        <g transform="translate(372 96) scale(0.6)"><use class="sel-twinkle sel-twinkle--b" href="#sel-spark" fill="#ffd43b" /></g>
        <g transform="translate(52 226) scale(0.7)"><use class="sel-twinkle sel-twinkle--c" href="#sel-spark" fill="#ffd43b" /></g>
        <g transform="translate(336 248) scale(0.5)"><use class="sel-twinkle sel-twinkle--b" href="#sel-spark" fill="#b197fc" /></g>
    </svg>
</template>

<style scoped>
    /*
     * What the pup does is told by its box (CelebrationOverlay.vue sets these while it crosses):
     *   --celebration-stride  where it is in a galumph along its rock, and later in a stroke of its swim (0 to 1)
     *   --celebration-act     how far it is through what comes between: 0 on the rock, 1 once it swims for good
     *   --celebration-lean    how far the box is turned: its face turns back by it, and looks where the story says
     * An animation that is paused and delayed by minus a share of its length shows exactly that share
     * of it, so all of these follow the box instead of the clock.
     */
    .sel-act,
    .sel-land,
    .sel-swim {
        animation-duration: 1s;
        animation-fill-mode: both;
        animation-play-state: paused;
    }

    /* The story: every moment of it eases into the next. */
    .sel-act {
        animation-timing-function: cubic-bezier(0.37, 0, 0.63, 1);
        animation-delay: calc(var(--celebration-act, 0) * -1s);
    }

    /*
     * A galumph goes round with the stride while the act has not begun, a stroke once it is over: the
     * stride counts for nothing in between, which leaves either at its start, where it changes nothing.
     */
    .sel-land,
    .sel-swim {
        animation-timing-function: linear;
        animation-iteration-count: infinite;
    }

    .sel-land {
        animation-delay: calc(var(--celebration-stride, 0) * (1 - min(1, var(--celebration-act, 0) * 1000)) * -1s);
    }

    /* Where only the moments of a galumph are told, it eases from each to the next, as the story does. */
    .sel-rump--land,
    .sel-chest--land,
    .sel-nod,
    .sel-fluke--land,
    .sel-fluke-low--land {
        animation-timing-function: cubic-bezier(0.37, 0, 0.63, 1);
    }

    .sel-swim {
        animation-delay: calc(var(--celebration-stride, 0) * max(0, var(--celebration-act, 0) * 1000 - 999) * -1s);
    }

    .sel-aura {
        animation-name: sel-aura;
    }

    .sel-shadow {
        transform-origin: 196px 206px;
        animation-name: sel-shadow;
    }

    /* The whole pup: turned in its box, squeezed and stretched, and bounced along by its galumph. */
    .sel-pitch {
        transform-origin: 200px 150px;
        animation-name: sel-pitch;
    }

    .sel-pose {
        transform-origin: 200px 190px;
        animation-name: sel-pose;
    }

    .sel-gal {
        transform-origin: 200px 204px;
        animation-name: sel-gal;
    }

    /* Links and flippers turn around their joint, each for its part in the story, in a galumph and in a stroke. */
    .sel-rump--act,
    .sel-rump--land,
    .sel-rump--swim {
        transform-origin: 132px 172px;
    }

    .sel-rump--act {
        animation-name: sel-rump-act;
    }

    .sel-rump--land {
        animation-name: sel-rump-land;
    }

    .sel-rump--swim {
        animation-name: sel-rump-swim;
    }

    .sel-chest--act,
    .sel-chest--land,
    .sel-chest--swim {
        transform-origin: 205px 157px;
    }

    .sel-chest--act {
        animation-name: sel-chest-act;
    }

    .sel-chest--land {
        animation-name: sel-chest-land;
    }

    .sel-chest--swim {
        animation-name: sel-chest-swim;
    }

    .sel-fluke--act,
    .sel-fluke--land,
    .sel-fluke--swim {
        transform-origin: 84px 180px;
    }

    .sel-fluke--act {
        animation-name: sel-fluke-act;
    }

    .sel-fluke--land {
        animation-name: sel-fluke-land;
    }

    .sel-fluke--swim {
        animation-name: sel-fluke-swim;
    }

    .sel-fluke-low--act,
    .sel-fluke-low--land,
    .sel-fluke-low--swim {
        transform-origin: 84px 180px;
    }

    .sel-fluke-low--act {
        animation-name: sel-fluke-low-act;
    }

    .sel-fluke-low--land {
        animation-name: sel-fluke-low-land;
    }

    .sel-fluke-low--swim {
        animation-name: sel-fluke-swim;
        animation-direction: reverse;
    }

    .sel-paddle--act,
    .sel-paddle--land,
    .sel-paddle--swim {
        transform-origin: 252px 186px;
    }

    .sel-paddle--act {
        animation-name: sel-paddle-act;
    }

    .sel-paddle--land {
        animation-name: sel-paddle-land;
    }

    .sel-paddle--swim {
        animation-name: sel-paddle-swim;
    }

    .sel-paddle-far--act,
    .sel-paddle-far--land,
    .sel-paddle-far--swim {
        transform-origin: 274px 196px;
    }

    .sel-paddle-far--act {
        animation-name: sel-paddle-far-act;
    }

    .sel-paddle-far--land {
        animation-name: sel-paddle-land;
    }

    .sel-paddle-far--swim {
        animation-name: sel-paddle-swim;
        animation-direction: reverse;
    }

    /*
     * The face turns around the middle of the head. It undoes what turns the body under it - the box,
     * the pup in its box, the chest - and then looks where the story says.
     */
    .sel-level,
    .sel-unpitch,
    .sel-unchest,
    .sel-nod,
    .sel-tilt,
    .sel-shake {
        transform-origin: 294px 146px;
    }

    .sel-level {
        transform: rotate(calc(var(--celebration-lean, 0deg) * -1));
    }

    .sel-unpitch {
        animation-name: sel-unpitch;
    }

    .sel-unchest {
        animation-name: sel-unchest;
    }

    .sel-nod {
        animation-name: sel-nod;
    }

    .sel-tilt {
        animation-name: sel-tilt;
    }

    .sel-shake {
        animation-name: sel-shake;
    }

    .sel-open {
        animation-name: sel-open;
    }

    .sel-shut {
        opacity: 0;
        animation-name: sel-shut;
    }

    .sel-fling {
        --sel-flung: 78px;
        opacity: 0;
        animation-name: sel-fling;
    }

    .sel-fling--far {
        --sel-flung: 100px;
    }

    /* The rest goes by the clock. */
    .sel-eye {
        transform-origin: 282px 138px;
        animation: sel-blink 3.5s linear infinite;
    }

    .sel-eye--b {
        transform-origin: 316px 136px;
    }

    .sel-nose {
        transform-origin: 302px 153px;
        animation: sel-sniff 900ms ease-in-out infinite;
    }

    .sel-whiskers {
        transform-origin: 284px 164px;
        animation: sel-twitch 520ms ease-in-out infinite;
    }

    .sel-whiskers--b {
        transform-origin: 320px 163px;
        animation-direction: reverse;
    }

    .sel-twinkle {
        transform-box: fill-box;
        transform-origin: center;
        animation: sel-twinkle 1.1s ease-in-out infinite;
    }

    .sel-twinkle--b {
        animation-delay: -370ms;
    }

    .sel-twinkle--c {
        animation-delay: -730ms;
    }

    @keyframes sel-aura {
        0%,
        7.6% {
            opacity: 0.5;
        }

        16.3%,
        25% {
            opacity: 1;
        }

        31.5%,
        44.6% {
            opacity: 0;
        }

        52.2%,
        100% {
            opacity: 1;
        }
    }

    @keyframes sel-shadow {
        0%,
        7.6% {
            transform: none;
            opacity: 0.24;
        }

        13%,
        100% {
            transform: scale(0.5, 0.7);
            opacity: 0;
        }
    }

    @keyframes sel-pitch {
        0%,
        7.6% {
            transform: rotate(0deg);
        }

        12.4%,
        42.4% {
            transform: rotate(9deg);
        }

        52.2%,
        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-unpitch {
        0%,
        7.6% {
            transform: rotate(0deg);
        }

        12.4%,
        42.4% {
            transform: rotate(-9deg);
        }

        52.2%,
        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-pose {
        0% {
            transform: none;
        }

        4.8%,
        7% {
            transform: translateX(-7px) scale(0.93, 1.08);
        }

        10.2% {
            transform: scale(1.08, 0.93);
        }

        17.4%,
        22.4% {
            transform: none;
        }

        27.6% {
            transform: scale(1.05, 0.96);
        }

        35.9%,
        45.7% {
            transform: none;
        }

        52.2% {
            transform: scale(1.05, 0.96);
        }

        56.1% {
            transform: scale(0.96, 1.05);
        }

        62%,
        100% {
            transform: none;
        }
    }

    @keyframes sel-rump-act {
        0% {
            transform: rotate(0deg);
        }

        4.8%,
        7% {
            transform: rotate(-9deg);
        }

        10.2% {
            transform: rotate(5deg);
        }

        15.4% {
            transform: rotate(-8deg);
        }

        22.8% {
            transform: rotate(-15deg);
        }

        29.3% {
            transform: rotate(-6deg);
        }

        35.9% {
            transform: rotate(10deg);
        }

        45.7% {
            transform: rotate(16deg);
        }

        54.8% {
            transform: rotate(4deg);
        }

        63%,
        84.8% {
            transform: rotate(-4deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-chest-act {
        0% {
            transform: rotate(0deg);
        }

        4.8%,
        7% {
            transform: rotate(7deg);
        }

        10.2% {
            transform: rotate(-9deg);
        }

        16.3% {
            transform: rotate(4deg);
        }

        22.8% {
            transform: rotate(10deg);
        }

        29.3% {
            transform: rotate(6deg);
        }

        35.9% {
            transform: rotate(-4deg);
        }

        45.7% {
            transform: rotate(-12deg);
        }

        54.8% {
            transform: rotate(-5deg);
        }

        63%,
        84.8% {
            transform: rotate(0deg);
        }

        100% {
            transform: rotate(-16deg);
        }
    }

    @keyframes sel-unchest {
        0% {
            transform: rotate(0deg);
        }

        4.8%,
        7% {
            transform: rotate(-7deg);
        }

        10.2% {
            transform: rotate(9deg);
        }

        16.3% {
            transform: rotate(-4deg);
        }

        22.8% {
            transform: rotate(-10deg);
        }

        29.3% {
            transform: rotate(-6deg);
        }

        35.9% {
            transform: rotate(4deg);
        }

        45.7% {
            transform: rotate(12deg);
        }

        54.8% {
            transform: rotate(5deg);
        }

        63%,
        84.8% {
            transform: rotate(0deg);
        }

        100% {
            transform: rotate(16deg);
        }
    }

    @keyframes sel-tilt {
        0% {
            transform: rotate(0deg);
        }

        4.8%,
        7% {
            transform: rotate(16deg);
        }

        10.9% {
            transform: rotate(-10deg);
        }

        16.3% {
            transform: rotate(14deg);
        }

        22.4% {
            transform: rotate(48deg);
        }

        31.5% {
            transform: rotate(30deg);
        }

        40.2% {
            transform: rotate(8deg);
        }

        45.7% {
            transform: rotate(-38deg);
        }

        51.1% {
            transform: rotate(-28deg);
        }

        56.5% {
            transform: rotate(-6deg);
        }

        59.8%,
        73.9% {
            transform: rotate(0deg);
        }

        77.2%,
        80.4% {
            transform: rotate(9deg);
        }

        84.8% {
            transform: rotate(0deg);
        }

        91.3% {
            transform: rotate(-4deg);
        }

        100% {
            transform: rotate(-3deg);
        }
    }

    @keyframes sel-shake {
        0%,
        58.7% {
            transform: rotate(0deg);
        }

        60.9% {
            transform: rotate(-13deg);
        }

        63% {
            transform: rotate(13deg);
        }

        65.2% {
            transform: rotate(-11deg);
        }

        67.4% {
            transform: rotate(9deg);
        }

        69.6%,
        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-paddle-act {
        0% {
            transform: rotate(34deg) scale(0.8);
        }

        4.3%,
        7% {
            transform: rotate(-26deg) scale(0.8);
        }

        10.9%,
        31.5% {
            transform: rotate(44deg) scale(1);
        }

        38% {
            transform: rotate(-6deg) scale(1);
        }

        43.5%,
        51.1% {
            transform: rotate(40deg) scale(1);
        }

        58.7%,
        70.7% {
            transform: rotate(-48deg) scale(1);
        }

        73.9% {
            transform: rotate(-114deg) scale(1.1);
        }

        76.1% {
            transform: rotate(-92deg) scale(1.1);
        }

        78.3% {
            transform: rotate(-116deg) scale(1.1);
        }

        80.4% {
            transform: rotate(-92deg) scale(1.1);
        }

        82.6% {
            transform: rotate(-114deg) scale(1.1);
        }

        83.9% {
            transform: rotate(-60deg) scale(1);
        }

        93.5% {
            transform: rotate(10deg) scale(1);
        }

        100% {
            transform: rotate(30deg) scale(1);
        }
    }

    @keyframes sel-paddle-far-act {
        0% {
            transform: rotate(34deg) scale(0.8);
        }

        4.3%,
        7% {
            transform: rotate(-26deg) scale(0.8);
        }

        10.9%,
        31.5% {
            transform: rotate(44deg) scale(1);
        }

        38% {
            transform: rotate(-6deg) scale(1);
        }

        43.5%,
        51.1% {
            transform: rotate(40deg) scale(1);
        }

        58.7%,
        83.9% {
            transform: rotate(-44deg) scale(1);
        }

        93.5% {
            transform: rotate(10deg) scale(1);
        }

        100% {
            transform: rotate(30deg) scale(1);
        }
    }

    @keyframes sel-fluke-act {
        0%,
        7.6% {
            transform: rotate(-12deg);
        }

        10.9%,
        31.5% {
            transform: rotate(-16deg);
        }

        35.9% {
            transform: rotate(6deg);
        }

        40.2% {
            transform: rotate(-18deg);
        }

        44.6% {
            transform: rotate(6deg);
        }

        47.8% {
            transform: rotate(-14deg);
        }

        58.7%,
        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-fluke-low-act {
        0%,
        7.6% {
            transform: rotate(30deg);
        }

        10.9%,
        31.5% {
            transform: rotate(32deg);
        }

        35.9% {
            transform: rotate(-6deg);
        }

        40.2% {
            transform: rotate(30deg);
        }

        44.6% {
            transform: rotate(-6deg);
        }

        47.8% {
            transform: rotate(28deg);
        }

        58.7%,
        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-open {
        0%,
        20.7% {
            opacity: 1;
        }

        21.3%,
        49.6% {
            opacity: 0;
        }

        50.2%,
        56.5% {
            opacity: 1;
        }

        57.2%,
        58.5% {
            opacity: 0;
        }

        59.1%,
        62.2% {
            opacity: 1;
        }

        62.8%,
        64.1% {
            opacity: 0;
        }

        64.8%,
        100% {
            opacity: 1;
        }
    }

    @keyframes sel-shut {
        0%,
        20.7% {
            opacity: 0;
        }

        21.3%,
        49.6% {
            opacity: 1;
        }

        50.2%,
        56.5% {
            opacity: 0;
        }

        57.2%,
        58.5% {
            opacity: 1;
        }

        59.1%,
        62.2% {
            opacity: 0;
        }

        62.8%,
        64.1% {
            opacity: 1;
        }

        64.8%,
        100% {
            opacity: 0;
        }
    }

    @keyframes sel-fling {
        0%,
        58.7% {
            transform: translateX(34px) scale(0.6);
            opacity: 0;
        }

        60% {
            transform: translateX(42px) scale(1);
            opacity: 1;
        }

        67.4% {
            transform: translateX(calc(var(--sel-flung) * 0.86)) scale(1);
            opacity: 1;
        }

        71.7%,
        100% {
            transform: translateX(var(--sel-flung)) scale(0.8);
            opacity: 0;
        }
    }

    @keyframes sel-gal {
        0% {
            transform: translateY(0px) rotate(0deg) scale(1, 1);
        }

        8.3% {
            transform: translateY(0px) rotate(-0.8deg) scale(0.987, 1.013);
        }

        16.7% {
            transform: translateY(-0.8px) rotate(-2.4deg) scale(0.982, 1.018);
        }

        25% {
            transform: translateY(-5.1px) rotate(-3.4deg) scale(1.014, 0.986);
        }

        33.3% {
            transform: translateY(-8.7px) rotate(-2.6deg) scale(1.056, 0.944);
        }

        41.7% {
            transform: translateY(-7.5px) rotate(-0.3deg) scale(1.069, 0.931);
        }

        50% {
            transform: translateY(-2.6px) rotate(2.1deg) scale(1.031, 0.969);
        }

        58.3% {
            transform: translateY(-1.3px) rotate(3deg) scale(0.974, 1.026);
        }

        66.7% {
            transform: translateY(-4.5px) rotate(2.3deg) scale(0.95, 1.05);
        }

        75% {
            transform: translateY(-4.3px) rotate(1deg) scale(0.965, 1.035);
        }

        83.3% {
            transform: translateY(-1.2px) rotate(0.1deg) scale(0.991, 1.009);
        }

        91.7% {
            transform: translateY(0px) rotate(0deg) scale(1, 1);
        }

        100% {
            transform: translateY(0px) rotate(0deg) scale(1, 1);
        }
    }

    @keyframes sel-rump-land {
        0% {
            transform: rotate(0deg);
        }

        30% {
            transform: rotate(6deg);
        }

        68% {
            transform: rotate(-12deg);
        }

        95%,
        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-chest-land {
        0% {
            transform: rotate(0deg);
        }

        25% {
            transform: rotate(-14deg);
        }

        56% {
            transform: rotate(7deg);
        }

        76% {
            transform: rotate(-2deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-nod {
        0% {
            transform: rotate(0deg);
        }

        25% {
            transform: rotate(7deg);
        }

        56% {
            transform: rotate(-3.5deg);
        }

        76% {
            transform: rotate(1deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-paddle-land {
        0% {
            transform: rotate(0deg) scale(1);
        }

        8.3% {
            transform: rotate(-13.9deg) scale(0.95);
        }

        16.7% {
            transform: rotate(-45.8deg) scale(0.84);
        }

        25% {
            transform: rotate(-72.8deg) scale(0.74);
        }

        33.3% {
            transform: rotate(-76.8deg) scale(0.72);
        }

        41.7% {
            transform: rotate(-67.1deg) scale(0.76);
        }

        50% {
            transform: rotate(-62.5deg) scale(0.78);
        }

        58.3% {
            transform: rotate(-51deg) scale(0.81);
        }

        66.7% {
            transform: rotate(-29deg) scale(0.89);
        }

        75% {
            transform: rotate(-6.5deg) scale(0.97);
        }

        83.3% {
            transform: rotate(6.2deg) scale(1.02);
        }

        91.7% {
            transform: rotate(4.5deg) scale(1.01);
        }

        100% {
            transform: rotate(0deg) scale(1);
        }
    }

    @keyframes sel-fluke-land {
        0% {
            transform: rotate(0deg);
        }

        34% {
            transform: rotate(-8deg);
        }

        70% {
            transform: rotate(4deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-fluke-low-land {
        0% {
            transform: rotate(0deg);
        }

        34% {
            transform: rotate(-4deg);
        }

        70% {
            transform: rotate(2deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-rump-swim {
        0% {
            transform: rotate(0deg);
        }

        12.5% {
            transform: rotate(3.5deg);
        }

        25% {
            transform: rotate(5deg);
        }

        37.5% {
            transform: rotate(3.5deg);
        }

        50% {
            transform: rotate(0deg);
        }

        62.5% {
            transform: rotate(-3.5deg);
        }

        75% {
            transform: rotate(-5deg);
        }

        87.5% {
            transform: rotate(-3.5deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-chest-swim {
        0% {
            transform: rotate(0deg);
        }

        12.5% {
            transform: rotate(-1.4deg);
        }

        25% {
            transform: rotate(-2deg);
        }

        37.5% {
            transform: rotate(-1.4deg);
        }

        50% {
            transform: rotate(0deg);
        }

        62.5% {
            transform: rotate(1.4deg);
        }

        75% {
            transform: rotate(2deg);
        }

        87.5% {
            transform: rotate(1.4deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-fluke-swim {
        0% {
            transform: rotate(0deg);
        }

        12.5% {
            transform: rotate(-10.6deg);
        }

        25% {
            transform: rotate(-15deg);
        }

        37.5% {
            transform: rotate(-10.6deg);
        }

        50% {
            transform: rotate(0deg);
        }

        62.5% {
            transform: rotate(10.6deg);
        }

        75% {
            transform: rotate(15deg);
        }

        87.5% {
            transform: rotate(10.6deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-paddle-swim {
        0% {
            transform: rotate(0deg);
        }

        12.5% {
            transform: rotate(7.8deg);
        }

        25% {
            transform: rotate(11deg);
        }

        37.5% {
            transform: rotate(7.8deg);
        }

        50% {
            transform: rotate(0deg);
        }

        62.5% {
            transform: rotate(-7.8deg);
        }

        75% {
            transform: rotate(-11deg);
        }

        87.5% {
            transform: rotate(-7.8deg);
        }

        100% {
            transform: rotate(0deg);
        }
    }

    @keyframes sel-blink {
        0%,
        91%,
        100% {
            transform: scaleY(1);
        }

        95% {
            transform: scaleY(0.08);
        }
    }

    @keyframes sel-sniff {
        0%,
        100% {
            transform: translateY(0);
        }

        50% {
            transform: translateY(-1.2px);
        }
    }

    @keyframes sel-twitch {
        0%,
        100% {
            transform: rotate(-4deg);
        }

        50% {
            transform: rotate(4deg);
        }
    }

    @keyframes sel-twinkle {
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
