<template>
    <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
    <!-- prettier-ignore -->
    <svg class="dog" viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <radialGradient id="dog-aura">
                <stop offset="0" stop-color="#ffd08a" stop-opacity="0.55" />
                <stop offset="0.55" stop-color="#ffb36b" stop-opacity="0.26" />
                <stop offset="1" stop-color="#ff8f6b" stop-opacity="0" />
            </radialGradient>
            <!-- One gradient across body and neck, so that they join without a seam. -->
            <linearGradient id="dog-coat-all" gradientUnits="userSpaceOnUse" x1="0" y1="104" x2="0" y2="204">
                <stop offset="0" stop-color="#f59c55" />
                <stop offset="0.5" stop-color="#e9732f" />
                <stop offset="1" stop-color="#d0501c" />
            </linearGradient>
            <linearGradient id="dog-coat-hind" gradientUnits="userSpaceOnUse" x1="0" y1="-30" x2="0" y2="61">
                <stop offset="17.6%" stop-color="#ec7d38" stop-opacity="0" />
                <stop offset="44%" stop-color="#e36b2a" />
                <stop offset="85.7%" stop-color="#d0501c" />
                <stop offset="1" stop-color="#dc5d22" />
            </linearGradient>
            <linearGradient id="dog-coat-front" gradientUnits="userSpaceOnUse" x1="0" y1="-30" x2="0" y2="54">
                <stop offset="19%" stop-color="#eb7a35" stop-opacity="0" />
                <stop offset="47.6%" stop-color="#e16829" />
                <stop offset="88.1%" stop-color="#d0501c" />
                <stop offset="1" stop-color="#dc5d22" />
            </linearGradient>
            <linearGradient id="dog-coat-shin" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#dc5d22" />
                <stop offset="1" stop-color="#e9732f" />
            </linearGradient>
            <linearGradient id="dog-coat-far" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#b84418" />
                <stop offset="1" stop-color="#9c3712" />
            </linearGradient>
            <linearGradient id="dog-headcoat" gradientUnits="userSpaceOnUse" x1="0" y1="60" x2="0" y2="122">
                <stop offset="0" stop-color="#f7a35c" />
                <stop offset="1" stop-color="#e36a2a" />
            </linearGradient>
            <linearGradient id="dog-tailcoat" x1="1" y1="1" x2="0" y2="0">
                <stop offset="0" stop-color="#d9571f" />
                <stop offset="1" stop-color="#f59c55" />
            </linearGradient>
            <linearGradient id="dog-ear" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#c94c1a" />
                <stop offset="1" stop-color="#e9732f" />
            </linearGradient>
            <linearGradient id="dog-cream" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#fff4e2" />
                <stop offset="1" stop-color="#fbdcb5" />
            </linearGradient>
            <radialGradient id="dog-eye" cx="0.4" cy="0.3" r="0.8">
                <stop offset="0" stop-color="#6b4226" />
                <stop offset="0.6" stop-color="#2e1a10" />
                <stop offset="1" stop-color="#150b06" />
            </radialGradient>
            <linearGradient id="dog-tongue" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#ff8fa8" />
                <stop offset="1" stop-color="#f25c7e" />
            </linearGradient>

            <!--
                A leg hangs from its joint at the origin, so it swings around it. Its top is a thigh or a
                shoulder as broad as the body it belongs to, and stays inside the body however it swings.
            -->
            <path id="dog-upper-hind" d="M-24 -8 C -26 -24, 22 -26, 24 -6 C 25 14, 13 32, 7.5 49 C 7.5 58, -7.5 58, -7.5 49 C -8.5 32, -22 12, -24 -8 Z" />
            <path id="dog-upper-front" d="M-17 -8 C -19 -24, 16 -26, 18 -6 C 19 10, 9.5 28, 6.8 42 C 6.8 51, -6.8 51, -6.8 42 C -7.4 28, -16 10, -17 -8 Z" />
            <path id="dog-muscle-hind" d="M20 -2 C 21 12, 12 28, 8 42" />
            <path id="dog-muscle-front" d="M-14 -2 C -15 10, -9 26, -6.5 38" />
            <path id="dog-lower" d="M-6 -4 C -6 -10, 6 -10, 6 -4 L 5 44 C 5.5 48, 12 50, 14 55 C 15 60, 12 62, 8 62 L -5 62 C -8 62, -8 58, -7 54 C -6 50, -5 48, -5 44 Z" />
            <path id="dog-sock" d="M-5.2 40 L 5.2 40 L 5 44 C 5.5 48, 12 50, 14 55 C 15 60, 12 62, 8 62 L -5 62 C -8 62, -8 58, -7 54 C -6 50, -5 48, -5 44 Z" />

            <path id="dog-torso" d="M262 124 C 244 118, 214 125, 190 126 C 166 127, 146 121, 130 123 C 112 125, 102 139, 104 155 C 106 172, 120 186, 138 186 C 158 186, 172 180, 192 182 C 214 184, 232 198, 252 198 C 272 198, 285 182, 285 162 C 285 144, 276 130, 262 124 Z" />
            <path id="dog-neck" d="M242 130 C 254 114, 266 100, 278 90 C 292 82, 308 90, 313 104 C 305 126, 296 148, 288 170 C 272 176, 250 154, 242 130 Z" />
            <clipPath id="dog-body-clip">
                <use href="#dog-torso" />
                <use href="#dog-neck" />
            </clipPath>
            <path id="dog-skull" d="M286 70 C 298 62, 314 66, 320 80 C 330 84, 342 90, 350 97 C 354 101, 352 108, 346 110 C 336 113, 326 114, 318 114 C 312 120, 300 122, 290 116 C 276 110, 272 86, 286 70 Z" />
            <path id="dog-face" d="M300 62 C 318 62, 331 74, 331 92 C 331 109, 318 121, 300 121 C 282 121, 269 109, 269 92 C 269 74, 282 62, 300 62 Z" />
            <path id="dog-spark" d="M0 -10 Q 1.6 -1.6 10 0 Q 1.6 1.6 0 10 Q -1.6 1.6 -10 0 Q -1.6 -1.6 0 -10 Z" />
        </defs>

        <ellipse cx="200" cy="170" rx="196" ry="128" fill="url(#dog-aura)" />

        <!-- The whole dog: it jolts with every bark and crouches before it runs -->
        <g class="dog-figure">
            <!-- Tail: it wags from its root, and streams out behind in the chase -->
            <g class="dog-tail">
                <g class="dog-tail__wag">
                    <path d="M109.5 150.8 Q98.6 149.1 94.2 148 T86 146.3 T77.4 144.1 T67.9 140.4 T49.6 127.3 L63.4 126 Q59 120.6 56.8 117.9 T52.7 113.5 T48.5 108.9 T39.3 93.3 L52.4 96.5 Q51.8 92 51.4 89.9 T50.1 84.6 T48.7 79.3 T46.1 66.8 L55.5 72.2 Q57.3 66.1 58.4 63.2 T60.6 58.4 T64.2 51.2 Q65.7 60.6 67.1 65.1 T70.5 73.6 T74.6 81.5 T79 88.7 T83.4 95.4 T87.8 101.8 T92.2 108.1 T96.8 114.5 T101.6 120.8 T106.8 127.2 T115.8 136.8 Z" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /><path d="M109.5 150.8 Q98.6 149.1 94.2 148 T86 146.3 T77.4 144.1 T67.9 140.4 T49.6 127.3 L63.4 126 Q59 120.6 56.8 117.9 T52.7 113.5 T48.5 108.9 T39.3 93.3 L52.4 96.5 Q51.8 92 51.4 89.9 T50.1 84.6 T48.7 79.3 T46.1 66.8 L55.5 72.2 Q57.3 66.1 58.4 63.2 T60.6 58.4 T64.2 51.2 Q65.7 60.6 67.1 65.1 T70.5 73.6 T74.6 81.5 T79 88.7 T83.4 95.4 T87.8 101.8 T92.2 108.1 T96.8 114.5 T101.6 120.8 T106.8 127.2 T115.8 136.8 Z" fill="url(#dog-tailcoat)" /><path d="M100.9 149.5 Q98.6 149.1 94.2 148 T86 146.3 T77.4 144.1 T67.9 140.4 T49.6 127.3 L63.4 126 Q59 120.6 56.8 117.9 T52.7 113.5 T48.5 108.9 T39.3 93.3 L52.4 96.5 Q51.8 92 51.4 89.9 T50.1 84.6 T48.7 79.3 T46.1 66.8 L55.5 72.2 Q57.3 66.1 58.4 63.2 T60.6 58.4 T64.2 51.2 L62.4 58.5 Q61 68 60.9 73.8 T61.4 84.4 T63.1 94.1 T66.1 103.5 T71 113.2 T77.3 122.1 T84.1 129.3 T91.9 135.4 T104.7 142.6 Z" fill="#c2481a" opacity="0.5" /><path d="M63.4 126 Q75.6 127.5 83.9 133.9 M52.4 96.5 Q60.9 102.4 65.6 111.7 M55.5 72.2 Q58.1 80 59.2 90" fill="none" stroke="#8f3610" stroke-width="2" stroke-linecap="round" opacity="0.7" /><path d="M103.3 130.9 Q95.8 123.6 92.5 119.7 T86.2 111.7 T80.5 103.3 T75.8 95.2 T69.6 81.7" fill="none" stroke="#ffc48a" stroke-width="2.4" stroke-linecap="round" opacity="0.7" />
                </g>
            </g>

            <!-- Far legs -->
            <g class="dog-gait dog-gait--trot">
                <g transform="translate(143 154)"><g class="dog-leg dog-leg--trot-hind dog-far"><g transform="translate(0 53)"><g class="dog-shin dog-shin--trot-hind dog-far"><use href="#dog-lower" fill="#6c2a0e" stroke="#6c2a0e" stroke-width="4.5" stroke-linejoin="round" /></g></g><use href="#dog-upper-hind" fill="#6c2a0e" stroke="#6c2a0e" stroke-width="4.5" stroke-linejoin="round" /><g transform="translate(0 53)"><g class="dog-shin dog-shin--trot-hind dog-far"><use href="#dog-lower" fill="url(#dog-coat-far)" /><use href="#dog-sock" fill="#e6c9a3" /><path d="M8.5 56 v 5 M3 57 v 4.4" fill="none" stroke="#b08a62" stroke-width="1.6" stroke-linecap="round" /></g></g><use href="#dog-upper-hind" fill="url(#dog-coat-far)" /></g></g>
                <g transform="translate(266 158)"><g class="dog-leg dog-leg--trot-front dog-far"><g transform="translate(0 46)"><g class="dog-shin dog-shin--trot-front dog-far"><use href="#dog-lower" fill="#6c2a0e" stroke="#6c2a0e" stroke-width="4.5" stroke-linejoin="round" /></g></g><use href="#dog-upper-front" fill="#6c2a0e" stroke="#6c2a0e" stroke-width="4.5" stroke-linejoin="round" /><g transform="translate(0 46)"><g class="dog-shin dog-shin--trot-front dog-far"><use href="#dog-lower" fill="url(#dog-coat-far)" /><use href="#dog-sock" fill="#e6c9a3" /><path d="M8.5 56 v 5 M3 57 v 4.4" fill="none" stroke="#b08a62" stroke-width="1.6" stroke-linecap="round" /></g></g><use href="#dog-upper-front" fill="url(#dog-coat-far)" /></g></g>
            </g>
            <g class="dog-gait dog-gait--run">
                <g transform="translate(143 154)"><g class="dog-leg dog-leg--run-hind dog-far"><g transform="translate(0 53)"><g class="dog-shin dog-shin--run-hind dog-far"><use href="#dog-lower" fill="#6c2a0e" stroke="#6c2a0e" stroke-width="4.5" stroke-linejoin="round" /></g></g><use href="#dog-upper-hind" fill="#6c2a0e" stroke="#6c2a0e" stroke-width="4.5" stroke-linejoin="round" /><g transform="translate(0 53)"><g class="dog-shin dog-shin--run-hind dog-far"><use href="#dog-lower" fill="url(#dog-coat-far)" /><use href="#dog-sock" fill="#e6c9a3" /><path d="M8.5 56 v 5 M3 57 v 4.4" fill="none" stroke="#b08a62" stroke-width="1.6" stroke-linecap="round" /></g></g><use href="#dog-upper-hind" fill="url(#dog-coat-far)" /></g></g>
                <g transform="translate(266 158)"><g class="dog-leg dog-leg--run-front dog-far"><g transform="translate(0 46)"><g class="dog-shin dog-shin--run-front dog-far"><use href="#dog-lower" fill="#6c2a0e" stroke="#6c2a0e" stroke-width="4.5" stroke-linejoin="round" /></g></g><use href="#dog-upper-front" fill="#6c2a0e" stroke="#6c2a0e" stroke-width="4.5" stroke-linejoin="round" /><g transform="translate(0 46)"><g class="dog-shin dog-shin--run-front dog-far"><use href="#dog-lower" fill="url(#dog-coat-far)" /><use href="#dog-sock" fill="#e6c9a3" /><path d="M8.5 56 v 5 M3 57 v 4.4" fill="none" stroke="#b08a62" stroke-width="1.6" stroke-linecap="round" /></g></g><use href="#dog-upper-front" fill="url(#dog-coat-far)" /></g></g>
            </g>

            <!--
                The near side is one silhouette: the outlines of neck, body and legs first, then their coats
                on top. No line is left where a leg or the neck comes out of the body.
            -->
            <use href="#dog-neck" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" />
            <use href="#dog-torso" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" />
            <g class="dog-gait dog-gait--trot">
                <g transform="translate(130 156)"><g class="dog-leg dog-leg--trot-hind"><g transform="translate(0 53)"><g class="dog-shin dog-shin--trot-hind"><use href="#dog-lower" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /></g></g><use href="#dog-upper-hind" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /></g></g>
                <g transform="translate(255 160)"><g class="dog-leg dog-leg--trot-front"><g transform="translate(0 46)"><g class="dog-shin dog-shin--trot-front"><use href="#dog-lower" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /></g></g><use href="#dog-upper-front" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /></g></g>
            </g>
            <g class="dog-gait dog-gait--run">
                <g transform="translate(130 156)"><g class="dog-leg dog-leg--run-hind"><g transform="translate(0 53)"><g class="dog-shin dog-shin--run-hind"><use href="#dog-lower" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /></g></g><use href="#dog-upper-hind" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /></g></g>
                <g transform="translate(255 160)"><g class="dog-leg dog-leg--run-front"><g transform="translate(0 46)"><g class="dog-shin dog-shin--run-front"><use href="#dog-lower" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /></g></g><use href="#dog-upper-front" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" /></g></g>
            </g>

            <!-- Body -->
            <use href="#dog-neck" fill="url(#dog-coat-all)" />
            <use href="#dog-torso" fill="url(#dog-coat-all)" />
            <g clip-path="url(#dog-body-clip)">
                <path d="M318 96 C 308 124, 300 150, 292 174 C 286 192, 268 204, 246 202 C 262 194, 271 174, 277 152 C 282 130, 294 108, 318 96 Z" fill="url(#dog-cream)" />
                <path d="M154 190 C 174 180, 198 183, 216 189 C 234 195, 252 199, 272 192 L 276 210 L 154 210 Z" fill="url(#dog-cream)" opacity="0.92" />
            </g>
            <path d="M138 131 C 164 132, 196 134, 240 129" fill="none" stroke="#ffc48a" stroke-width="4" stroke-linecap="round" opacity="0.6" />
            <path d="M280 152 q 5 4 3 10 M274 168 q 5 3 3 9" fill="none" stroke="#c9a57c" stroke-width="1.6" stroke-linecap="round" opacity="0.8" />

            <!-- Near legs: thigh and shoulder in the body's own coat -->
            <g class="dog-gait dog-gait--trot">
                <g transform="translate(130 156)"><g class="dog-leg dog-leg--trot-hind"><g transform="translate(0 53)"><g class="dog-shin dog-shin--trot-hind"><use href="#dog-lower" fill="url(#dog-coat-shin)" /><use href="#dog-sock" fill="url(#dog-cream)" /><path d="M8.5 56 v 5 M3 57 v 4.4" fill="none" stroke="#c9a57c" stroke-width="1.6" stroke-linecap="round" /></g></g><use href="#dog-upper-hind" fill="url(#dog-coat-hind)" /><use href="#dog-muscle-hind" fill="none" stroke="#b8441a" stroke-width="2" stroke-linecap="round" opacity="0.5" /></g></g>
                <g transform="translate(255 160)"><g class="dog-leg dog-leg--trot-front"><g transform="translate(0 46)"><g class="dog-shin dog-shin--trot-front"><use href="#dog-lower" fill="url(#dog-coat-shin)" /><use href="#dog-sock" fill="url(#dog-cream)" /><path d="M8.5 56 v 5 M3 57 v 4.4" fill="none" stroke="#c9a57c" stroke-width="1.6" stroke-linecap="round" /></g></g><use href="#dog-upper-front" fill="url(#dog-coat-front)" /><use href="#dog-muscle-front" fill="none" stroke="#b8441a" stroke-width="2" stroke-linecap="round" opacity="0.5" /></g></g>
            </g>
            <g class="dog-gait dog-gait--run">
                <g transform="translate(130 156)"><g class="dog-leg dog-leg--run-hind"><g transform="translate(0 53)"><g class="dog-shin dog-shin--run-hind"><use href="#dog-lower" fill="url(#dog-coat-shin)" /><use href="#dog-sock" fill="url(#dog-cream)" /><path d="M8.5 56 v 5 M3 57 v 4.4" fill="none" stroke="#c9a57c" stroke-width="1.6" stroke-linecap="round" /></g></g><use href="#dog-upper-hind" fill="url(#dog-coat-hind)" /><use href="#dog-muscle-hind" fill="none" stroke="#b8441a" stroke-width="2" stroke-linecap="round" opacity="0.5" /></g></g>
                <g transform="translate(255 160)"><g class="dog-leg dog-leg--run-front"><g transform="translate(0 46)"><g class="dog-shin dog-shin--run-front"><use href="#dog-lower" fill="url(#dog-coat-shin)" /><use href="#dog-sock" fill="url(#dog-cream)" /><path d="M8.5 56 v 5 M3 57 v 4.4" fill="none" stroke="#c9a57c" stroke-width="1.6" stroke-linecap="round" /></g></g><use href="#dog-upper-front" fill="url(#dog-coat-front)" /><use href="#dog-muscle-front" fill="none" stroke="#b8441a" stroke-width="2" stroke-linecap="round" opacity="0.5" /></g></g>
            </g>

            <!-- Head: one seen from the side, one turned to whoever is watching; the act swaps them -->
            <g class="dog-headset">
                <g transform="translate(-52.6 -19.8) scale(1.18)">
                <g class="dog-head dog-head--side">
                    <!-- The ear on the far side -->
                    <g class="dog-ear dog-ear--far">
                        <path d="M294 70 C 294 54, 300 40, 308 33 C 314 46, 316 60, 312 72 Z" fill="#a83e15" stroke="#6c2a0e" stroke-width="2.4" stroke-linejoin="round" />
                    </g>
                    <use href="#dog-skull" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" />
                    <use href="#dog-skull" fill="url(#dog-headcoat)" />
                    <path d="M318 95 C 331 95, 344 99, 351 103 C 352 108, 349 110, 345 110 C 335 113, 325 114, 317 113 C 312 108, 313 99, 318 95 Z" fill="url(#dog-cream)" />
                    <path d="M292 106 C 298 114, 308 116, 317 113" fill="none" stroke="#c9531e" stroke-width="2" stroke-linecap="round" opacity="0.6" />

                    <!-- Mouth open, tongue out: it pants -->
                    <g class="dog-pant">
                        <path d="M318 112 C 326 113, 336 113, 344 110 C 340 120, 328 124, 318 119 Z" fill="#7a1f24" stroke="#8f3610" stroke-width="2" stroke-linejoin="round" />
                        <g class="dog-lick">
                            <path d="M326 114 C 325 126, 331 136, 338 133 C 344 130, 343 120, 339 113 Z" fill="url(#dog-tongue)" stroke="#c93f62" stroke-width="1.6" stroke-linejoin="round" />
                            <path d="M332 116 Q 333 124 335 129" fill="none" stroke="#c93f62" stroke-width="1.4" stroke-linecap="round" opacity="0.7" />
                        </g>
                    </g>
                    <path d="M318 112 C 328 114, 338 113, 346 109" fill="none" stroke="#8f3610" stroke-width="2.2" stroke-linecap="round" />

                    <!-- Nose -->
                    <ellipse cx="350" cy="99" rx="6.4" ry="5.4" fill="#2e1a10" />
                    <ellipse cx="348.6" cy="97" rx="2.2" ry="1.4" fill="#fff" opacity="0.7" />

                    <!-- Eye -->
                    <g class="dog-eye">
                        <ellipse cx="313" cy="84" rx="4.8" ry="6" fill="url(#dog-eye)" />
                        <circle cx="311.4" cy="81.6" r="2" fill="#fff" />
                        <circle cx="314.6" cy="87" r="0.9" fill="#fff" opacity="0.9" />
                    </g>
                    <path d="M306 76 Q 313 71 320 76" fill="none" stroke="#8f3610" stroke-width="2.2" stroke-linecap="round" />
                    <ellipse cx="303" cy="98" rx="6" ry="3.8" fill="#ff8f7a" opacity="0.45" />

                    <!-- The ear on the near side: up when it listens, back when it runs -->
                    <g class="dog-ear dog-ear--near">
                        <path d="M280 76 C 276 58, 280 42, 288 32 C 298 44, 304 58, 302 74 Z" fill="url(#dog-ear)" stroke="#8f3610" stroke-width="2.4" stroke-linejoin="round" />
                        <path d="M285 70 C 283 58, 285 48, 289 42 C 295 50, 298 60, 297 70 Z" fill="#ffc9a3" />
                    </g>
                </g>

                <g class="dog-head dog-head--front">
                    <g class="dog-jolt">
                        <g class="dog-perk dog-perk--left">
                            <path d="M276 78 C 268 60, 270 44, 277 32 C 289 42, 298 56, 299 70 Z" fill="url(#dog-ear)" stroke="#8f3610" stroke-width="2.4" stroke-linejoin="round" />
                            <path d="M280 73 C 275 60, 276 50, 279 43 C 287 50, 292 60, 293 70 Z" fill="#ffc9a3" />
                        </g>
                        <g class="dog-perk dog-perk--right">
                            <path d="M324 78 C 332 60, 330 44, 323 32 C 311 42, 302 56, 301 70 Z" fill="url(#dog-ear)" stroke="#8f3610" stroke-width="2.4" stroke-linejoin="round" />
                            <path d="M320 73 C 325 60, 324 50, 321 43 C 313 50, 308 60, 307 70 Z" fill="#ffc9a3" />
                        </g>
                        <use href="#dog-face" fill="#8f3610" stroke="#8f3610" stroke-width="4.5" stroke-linejoin="round" />
                        <use href="#dog-face" fill="url(#dog-headcoat)" />
                        <path d="M296 64 Q 300 60 304 64 C 305 76, 305 86, 304 92 L 296 92 C 295 86, 295 76, 296 64 Z" fill="url(#dog-cream)" />
                        <ellipse cx="300" cy="105" rx="17" ry="13.5" fill="url(#dog-cream)" />
                        <ellipse cx="279" cy="100" rx="6" ry="4" fill="#ff8f7a" opacity="0.5" />
                        <ellipse cx="321" cy="100" rx="6" ry="4" fill="#ff8f7a" opacity="0.5" />

                        <!-- Mouth: panting with its tongue out, and wide open for a bark -->
                        <g class="dog-grin">
                            <path d="M300 101 V 105 M290 106 Q 295 112 300 106 Q 305 112 310 106" fill="none" stroke="#8f3610" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
                            <g class="dog-lick dog-lick--front">
                                <path d="M294.6 109 C 294 122, 306 122, 305.4 109 Z" fill="url(#dog-tongue)" stroke="#c93f62" stroke-width="1.6" stroke-linejoin="round" />
                                <path d="M300 111 V 117" fill="none" stroke="#c93f62" stroke-width="1.4" stroke-linecap="round" opacity="0.7" />
                            </g>
                        </g>
                        <g class="dog-woof">
                            <path d="M289 105 Q 300 101 311 105 C 312 118, 306 125, 300 125 C 294 125, 288 118, 289 105 Z" fill="#7a1f24" stroke="#8f3610" stroke-width="2.2" stroke-linejoin="round" />
                            <path d="M293.6 116 C 296 111, 304 111, 306.4 116 C 305 122, 302 123.6, 300 123.6 C 298 123.6, 295 122, 293.6 116 Z" fill="url(#dog-tongue)" />
                            <path d="M292 106 l 2.6 3.6 l 2.6 -3.4 M303 106.2 l 2.6 3.4 l 2.4 -3.6" fill="#fff" />
                        </g>

                        <!-- Nose -->
                        <ellipse cx="300" cy="97" rx="7" ry="5.4" fill="#2e1a10" />
                        <ellipse cx="298" cy="95.2" rx="2.4" ry="1.4" fill="#fff" opacity="0.7" />

                        <!-- Eyes: open, and squeezed shut by a bark -->
                        <g class="dog-gaze">
                            <g class="dog-eye dog-eye--left">
                                <ellipse cx="288" cy="85" rx="4.8" ry="6" fill="url(#dog-eye)" />
                                <circle cx="286.4" cy="82.6" r="2" fill="#fff" />
                                <circle cx="289.6" cy="88" r="0.9" fill="#fff" opacity="0.9" />
                            </g>
                            <g class="dog-eye dog-eye--right">
                                <ellipse cx="312" cy="85" rx="4.8" ry="6" fill="url(#dog-eye)" />
                                <circle cx="310.4" cy="82.6" r="2" fill="#fff" />
                                <circle cx="313.6" cy="88" r="0.9" fill="#fff" opacity="0.9" />
                            </g>
                        </g>
                        <g class="dog-squint" fill="none" stroke="#2e1a10" stroke-width="2.8" stroke-linecap="round">
                            <path d="M283 87 Q 288 81 293 87" />
                            <path d="M307 87 Q 312 81 317 87" />
                        </g>
                        <path d="M282 76 Q 288 72 294 76 M306 76 Q 312 72 318 76" fill="none" stroke="#8f3610" stroke-width="2.2" stroke-linecap="round" />
                    </g>
                </g>

                <!-- The bark, as far as it can be seen -->
                <g class="dog-bark" fill="none" stroke="#ff9f1c" stroke-width="4.2" stroke-linecap="round">
                    <path d="M338 74 l 13 -8 M342 92 h 16 M338 110 l 13 8" />
                    <path d="M262 74 l -13 -8 M258 92 h -16 M262 110 l -13 8" />
                </g>

                </g>
            </g>
        </g>

        <!-- Glitter around it -->
        <g transform="translate(64 96) scale(0.8)"><use class="dog-twinkle" href="#dog-spark" fill="#ffd43b" /></g>
        <g transform="translate(372 150) scale(0.6)"><use class="dog-twinkle dog-twinkle--b" href="#dog-spark" fill="#ff9f6b" /></g>
        <g transform="translate(196 84) scale(0.55)"><use class="dog-twinkle dog-twinkle--c" href="#dog-spark" fill="#ffc078" /></g>
        <g transform="translate(46 228) scale(0.55)"><use class="dog-twinkle dog-twinkle--b" href="#dog-spark" fill="#ffd8a8" /></g>
    </svg>
</template>

<style scoped>
    /*
     * What the dog does is told by its box (CelebrationOverlay.vue sets these while it crosses):
     *   --celebration-stride  where it is in a stride (0 to 1): of its trot on the way in, of its gallop in the chase
     *   --celebration-act     how far it is through its stop (0 before, 1 from the moment it runs)
     * An animation that is paused and delayed by minus a share of its length shows exactly that share
     * of it, so these follow the box instead of the clock.
     */
    .dog-leg,
    .dog-shin,
    .dog-gait,
    .dog-figure,
    .dog-tail,
    .dog-ear,
    .dog-head,
    .dog-jolt,
    .dog-perk,
    .dog-grin,
    .dog-woof,
    .dog-gaze,
    .dog-squint,
    .dog-bark {
        animation-duration: 1s;
        animation-timing-function: linear;
        animation-fill-mode: both;
        animation-play-state: paused;
    }

    /*
     * Legs and shins turn around their joint, the origin of their own group. They go round with the
     * stride for ever: a delay of half a second more puts a leg half a stride ahead of its neighbour.
     */
    .dog-leg,
    .dog-shin {
        animation-iteration-count: infinite;
        animation-delay: calc(var(--celebration-stride, 0) * -1s);
    }

    .dog-leg--trot-front {
        animation-name: dog-trot-front;
    }

    .dog-shin--trot-front {
        animation-name: dog-trot-front-shin;
    }

    .dog-leg--trot-hind {
        animation-name: dog-trot-hind;
    }

    .dog-shin--trot-hind {
        animation-name: dog-trot-hind-shin;
    }

    .dog-leg--run-front {
        animation-name: dog-run-front;
    }

    .dog-shin--run-front {
        animation-name: dog-run-front-shin;
    }

    .dog-leg--run-hind {
        animation-name: dog-run-hind;
    }

    .dog-shin--run-hind {
        animation-name: dog-run-hind-shin;
    }

    /* A trot goes by diagonals: the near hind leg and the far front leg are half a stride from the other two. */
    .dog-leg--trot-hind:not(.dog-far),
    .dog-shin--trot-hind:not(.dog-far),
    .dog-leg--trot-front.dog-far,
    .dog-shin--trot-front.dog-far {
        animation-delay: calc((var(--celebration-stride, 0) + 0.5) * -1s);
    }

    /* In a gallop each pair lands almost together: the far legs trail the near ones a little. */
    .dog-leg--run-front.dog-far,
    .dog-shin--run-front.dog-far,
    .dog-leg--run-hind.dog-far,
    .dog-shin--run-hind.dog-far {
        animation-delay: calc((var(--celebration-stride, 0) + 0.91) * -1s);
    }

    /* Everything else follows the act. */
    .dog-gait,
    .dog-figure,
    .dog-tail,
    .dog-ear,
    .dog-head,
    .dog-jolt,
    .dog-perk,
    .dog-grin,
    .dog-woof,
    .dog-gaze,
    .dog-squint,
    .dog-bark {
        animation-delay: calc(var(--celebration-act, 0) * -1s);
    }

    /* One set of legs trots and stands, the other gallops. */
    .dog-gait--trot {
        animation-name: dog-until-run;
    }

    .dog-gait--run {
        opacity: 0;
        animation-name: dog-from-run;
    }

    /* The dog stands on its hind paws' spot: it jolts up from there, and crouches down onto it. */
    .dog-figure {
        transform-origin: 190px 268px;
        animation-name: dog-figure;
    }

    .dog-tail {
        transform-origin: 113px 143px;
        animation-name: dog-tail;
    }

    .dog-ear--near {
        transform-origin: 292px 74px;
        animation-name: dog-ear;
    }

    .dog-ear--far {
        transform-origin: 304px 71px;
        animation-name: dog-ear;
    }

    /* The two heads turn into each other edge on, like a card. */
    .dog-head {
        transform-origin: 300px 92px;
    }

    .dog-head--side {
        animation-name: dog-head-side;
    }

    .dog-head--front {
        opacity: 0;
        animation-name: dog-head-front;
    }

    .dog-jolt {
        transform-origin: 300px 120px;
        animation-name: dog-jolt;
    }

    .dog-perk--left {
        transform-origin: 288px 74px;
        animation-name: dog-perk-left;
    }

    .dog-perk--right {
        transform-origin: 312px 74px;
        animation-name: dog-perk-right;
    }

    .dog-grin {
        animation-name: dog-grin;
    }

    .dog-woof {
        transform-origin: 300px 105px;
        transform: scaleY(0);
        animation-name: dog-woof;
    }

    .dog-gaze {
        animation-name: dog-gaze;
    }

    .dog-squint {
        opacity: 0;
        animation-name: dog-squint;
    }

    .dog-bark {
        transform-origin: 300px 92px;
        opacity: 0;
        animation-name: dog-bark;
    }

    /* The rest goes by the clock. */
    .dog-headset {
        transform-origin: 284px 122px;
        animation: dog-nod 420ms ease-in-out infinite;
    }

    .dog-tail__wag {
        transform-origin: 113px 143px;
        animation: dog-wag 230ms ease-in-out infinite;
    }

    .dog-pant {
        transform-origin: 318px 112px;
        animation: dog-pant 260ms ease-in-out infinite;
    }

    .dog-lick {
        transform-origin: 332px 114px;
        animation: dog-lick 260ms ease-in-out infinite;
    }

    .dog-lick--front {
        transform-origin: 300px 109px;
    }

    .dog-eye {
        transform-origin: 313px 84px;
        animation: dog-blink 3.1s linear infinite;
    }

    .dog-eye--left {
        transform-origin: 288px 85px;
    }

    .dog-eye--right {
        transform-origin: 312px 85px;
    }

    .dog-twinkle {
        transform-box: fill-box;
        transform-origin: center;
        animation: dog-twinkle 1.1s ease-in-out infinite;
    }

    .dog-twinkle--b {
        animation-delay: -370ms;
    }

    .dog-twinkle--c {
        animation-delay: -730ms;
    }

    @keyframes dog-trot-front {
        0% {
            transform: rotate(6deg);
        }

        8.3% {
            transform: rotate(-10deg);
        }

        16.7% {
            transform: rotate(-21.7deg);
        }

        25% {
            transform: rotate(-26deg);
        }

        33.3% {
            transform: rotate(-21.7deg);
        }

        41.7% {
            transform: rotate(-10deg);
        }

        50% {
            transform: rotate(6deg);
        }

        58.3% {
            transform: rotate(18deg);
        }

        66.7% {
            transform: rotate(26.8deg);
        }

        75% {
            transform: rotate(30deg);
        }

        83.3% {
            transform: rotate(26.8deg);
        }

        91.7% {
            transform: rotate(18deg);
        }

        100% {
            transform: rotate(6deg);
        }
    }

    @keyframes dog-trot-front-shin {
        0% {
            transform: rotate(-8deg);
        }

        8.3% {
            transform: rotate(-4deg);
        }

        16.7% {
            transform: rotate(-1.1deg);
        }

        25% {
            transform: rotate(0deg);
        }

        33.3% {
            transform: rotate(-1.1deg);
        }

        41.7% {
            transform: rotate(-4deg);
        }

        50% {
            transform: rotate(-8deg);
        }

        58.3% {
            transform: rotate(-5deg);
        }

        66.7% {
            transform: rotate(-2.6deg);
        }

        75% {
            transform: rotate(21.9deg);
        }

        83.3% {
            transform: rotate(36.5deg);
        }

        91.7% {
            transform: rotate(8.6deg);
        }

        100% {
            transform: rotate(-8deg);
        }
    }

    @keyframes dog-trot-hind {
        0% {
            transform: rotate(-16deg);
        }

        8.3% {
            transform: rotate(-28deg);
        }

        16.7% {
            transform: rotate(-36.8deg);
        }

        25% {
            transform: rotate(-40deg);
        }

        33.3% {
            transform: rotate(-36.8deg);
        }

        41.7% {
            transform: rotate(-28deg);
        }

        50% {
            transform: rotate(-16deg);
        }

        58.3% {
            transform: rotate(-1deg);
        }

        66.7% {
            transform: rotate(10deg);
        }

        75% {
            transform: rotate(14deg);
        }

        83.3% {
            transform: rotate(10deg);
        }

        91.7% {
            transform: rotate(-1deg);
        }

        100% {
            transform: rotate(-16deg);
        }
    }

    @keyframes dog-trot-hind-shin {
        0% {
            transform: rotate(26deg);
        }

        8.3% {
            transform: rotate(28deg);
        }

        16.7% {
            transform: rotate(29.5deg);
        }

        25% {
            transform: rotate(30deg);
        }

        33.3% {
            transform: rotate(29.5deg);
        }

        41.7% {
            transform: rotate(28deg);
        }

        50% {
            transform: rotate(26deg);
        }

        58.3% {
            transform: rotate(17deg);
        }

        66.7% {
            transform: rotate(10.5deg);
        }

        75% {
            transform: rotate(25.9deg);
        }

        83.3% {
            transform: rotate(39.9deg);
        }

        91.7% {
            transform: rotate(27.2deg);
        }

        100% {
            transform: rotate(26deg);
        }
    }

    @keyframes dog-run-front {
        0% {
            transform: rotate(-62deg);
        }

        8.3% {
            transform: rotate(-55.2deg);
        }

        16.7% {
            transform: rotate(-36.5deg);
        }

        25% {
            transform: rotate(-11deg);
        }

        33.3% {
            transform: rotate(14.5deg);
        }

        41.7% {
            transform: rotate(33.2deg);
        }

        50% {
            transform: rotate(40deg);
        }

        58.3% {
            transform: rotate(33.2deg);
        }

        66.7% {
            transform: rotate(14.5deg);
        }

        75% {
            transform: rotate(-11deg);
        }

        83.3% {
            transform: rotate(-36.5deg);
        }

        91.7% {
            transform: rotate(-55.2deg);
        }

        100% {
            transform: rotate(-62deg);
        }
    }

    @keyframes dog-run-front-shin {
        0% {
            transform: rotate(-4deg);
        }

        8.3% {
            transform: rotate(-1.9deg);
        }

        16.7% {
            transform: rotate(4deg);
        }

        25% {
            transform: rotate(12deg);
        }

        33.3% {
            transform: rotate(20deg);
        }

        41.7% {
            transform: rotate(25.9deg);
        }

        50% {
            transform: rotate(28deg);
        }

        58.3% {
            transform: rotate(43.6deg);
        }

        66.7% {
            transform: rotate(73.6deg);
        }

        75% {
            transform: rotate(85.7deg);
        }

        83.3% {
            transform: rotate(60.3deg);
        }

        91.7% {
            transform: rotate(16.9deg);
        }

        100% {
            transform: rotate(-4deg);
        }
    }

    @keyframes dog-run-hind {
        0% {
            transform: rotate(58deg);
        }

        8.3% {
            transform: rotate(50.2deg);
        }

        16.7% {
            transform: rotate(29deg);
        }

        25% {
            transform: rotate(0deg);
        }

        33.3% {
            transform: rotate(-29deg);
        }

        41.7% {
            transform: rotate(-50.2deg);
        }

        50% {
            transform: rotate(-58deg);
        }

        58.3% {
            transform: rotate(-50.2deg);
        }

        66.7% {
            transform: rotate(-29deg);
        }

        75% {
            transform: rotate(0deg);
        }

        83.3% {
            transform: rotate(29deg);
        }

        91.7% {
            transform: rotate(50.2deg);
        }

        100% {
            transform: rotate(58deg);
        }
    }

    @keyframes dog-run-hind-shin {
        0% {
            transform: rotate(8deg);
        }

        8.3% {
            transform: rotate(22.9deg);
        }

        16.7% {
            transform: rotate(53.7deg);
        }

        25% {
            transform: rotate(71.8deg);
        }

        33.3% {
            transform: rotate(65.2deg);
        }

        41.7% {
            transform: rotate(48.6deg);
        }

        50% {
            transform: rotate(40deg);
        }

        58.3% {
            transform: rotate(37.9deg);
        }

        66.7% {
            transform: rotate(32deg);
        }

        75% {
            transform: rotate(24deg);
        }

        83.3% {
            transform: rotate(16deg);
        }

        91.7% {
            transform: rotate(10.1deg);
        }

        100% {
            transform: rotate(8deg);
        }
    }

    @keyframes dog-until-run {
        0%,
        99.8% {
            opacity: 1;
        }

        100% {
            opacity: 0;
        }
    }

    @keyframes dog-from-run {
        0%,
        99.8% {
            opacity: 0;
        }

        100% {
            opacity: 1;
        }
    }

    /* A jolt with each of the two barks; then down on its haunches, ready to spring. */
    @keyframes dog-figure {
        0%,
        25% {
            transform: none;
        }

        29% {
            transform: translateY(-7px) rotate(-2.5deg);
        }

        35%,
        39% {
            transform: none;
        }

        43% {
            transform: translateY(-7px) rotate(-2.5deg);
        }

        49%,
        82% {
            transform: none;
        }

        94% {
            transform: scale(1.05, 0.9) rotate(2deg);
        }

        99.8% {
            transform: scale(1.06, 0.88) rotate(2deg);
        }

        100% {
            transform: none;
        }
    }

    /* Up and wagging until the chase, then streaming out behind. */
    @keyframes dog-tail {
        0%,
        99.8% {
            transform: none;
        }

        100% {
            transform: rotate(-52deg);
        }
    }

    /* Pricked while it listens, laid back once it runs. */
    @keyframes dog-ear {
        0%,
        99.8% {
            transform: none;
        }

        100% {
            transform: rotate(-54deg);
        }
    }

    @keyframes dog-head-side {
        0%,
        5% {
            transform: scaleX(1);
            opacity: 1;
        }

        9% {
            transform: scaleX(0.3);
            opacity: 1;
        }

        9.1%,
        66.9% {
            transform: scaleX(0.3);
            opacity: 0;
        }

        67% {
            transform: scaleX(0.3);
            opacity: 1;
        }

        71%,
        100% {
            transform: scaleX(1);
            opacity: 1;
        }
    }

    @keyframes dog-head-front {
        0%,
        8.9% {
            transform: scaleX(0.3);
            opacity: 0;
        }

        9% {
            transform: scaleX(0.3);
            opacity: 1;
        }

        13%,
        63% {
            transform: scaleX(1);
            opacity: 1;
        }

        67% {
            transform: scaleX(0.3);
            opacity: 1;
        }

        67.1%,
        100% {
            transform: scaleX(0.3);
            opacity: 0;
        }
    }

    /* The head is thrown up by a bark. */
    @keyframes dog-jolt {
        0%,
        25% {
            transform: none;
        }

        29% {
            transform: translateY(-5px) rotate(-7deg);
        }

        35%,
        39% {
            transform: none;
        }

        43% {
            transform: translateY(-5px) rotate(7deg);
        }

        49%,
        100% {
            transform: none;
        }
    }

    /* Both ears go up when it hears the rabbit. */
    @keyframes dog-perk-left {
        0%,
        56% {
            transform: rotate(-8deg);
        }

        60%,
        100% {
            transform: rotate(8deg) scaleY(1.12);
        }
    }

    @keyframes dog-perk-right {
        0%,
        56% {
            transform: rotate(8deg);
        }

        60%,
        100% {
            transform: rotate(-8deg) scaleY(1.12);
        }
    }

    @keyframes dog-grin {
        0%,
        26%,
        35%,
        40%,
        49%,
        100% {
            opacity: 1;
        }

        27%,
        34%,
        41%,
        48% {
            opacity: 0;
        }
    }

    @keyframes dog-woof {
        0%,
        26%,
        35%,
        40%,
        49%,
        100% {
            transform: scaleY(0);
        }

        29%,
        32%,
        43%,
        46% {
            transform: scaleY(1);
        }
    }

    @keyframes dog-gaze {
        0%,
        26%,
        35%,
        40%,
        49%,
        100% {
            opacity: 1;
        }

        27%,
        34%,
        41%,
        48% {
            opacity: 0;
        }
    }

    @keyframes dog-squint {
        0%,
        26%,
        35%,
        40%,
        49%,
        100% {
            opacity: 0;
        }

        27%,
        34%,
        41%,
        48% {
            opacity: 1;
        }
    }

    @keyframes dog-bark {
        0%,
        26% {
            transform: scale(0.82);
            opacity: 0;
        }

        28% {
            opacity: 1;
        }

        36% {
            transform: scale(1.14);
            opacity: 0;
        }

        40% {
            transform: scale(0.82);
            opacity: 0;
        }

        42% {
            opacity: 1;
        }

        50%,
        100% {
            transform: scale(1.14);
            opacity: 0;
        }
    }

    @keyframes dog-nod {
        0%,
        100% {
            transform: rotate(-1.6deg);
        }

        50% {
            transform: rotate(1.6deg);
        }
    }

    @keyframes dog-wag {
        0%,
        100% {
            transform: rotate(-15deg);
        }

        50% {
            transform: rotate(17deg);
        }
    }

    @keyframes dog-pant {
        0%,
        100% {
            transform: rotate(-3deg);
        }

        50% {
            transform: rotate(5deg);
        }
    }

    @keyframes dog-lick {
        0%,
        100% {
            transform: scaleY(0.9);
        }

        50% {
            transform: scaleY(1.1);
        }
    }

    @keyframes dog-blink {
        0%,
        91%,
        100% {
            transform: scaleY(1);
        }

        95% {
            transform: scaleY(0.08);
        }
    }

    @keyframes dog-twinkle {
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
