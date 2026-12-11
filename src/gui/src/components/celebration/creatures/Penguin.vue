<template>
    <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
    <!-- prettier-ignore -->
    <svg class="pen" viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <radialGradient id="pen-aura">
                <stop offset="0" stop-color="#a5d8ff" stop-opacity="0.6" />
                <stop offset="0.55" stop-color="#91a7ff" stop-opacity="0.28" />
                <stop offset="1" stop-color="#c0b5ff" stop-opacity="0" />
            </radialGradient>
            <linearGradient id="pen-down" gradientUnits="userSpaceOnUse" x1="0" y1="118" x2="0" y2="276">
                <stop offset="0" stop-color="#f1f4f8" />
                <stop offset="0.5" stop-color="#d9e1eb" />
                <stop offset="1" stop-color="#b3c0d2" />
            </linearGradient>
            <linearGradient id="pen-down-arm" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stop-color="#eef2f7" />
                <stop offset="1" stop-color="#bcc8d9" />
            </linearGradient>
            <radialGradient id="pen-belly" cx="0.45" cy="0.35" r="0.75">
                <stop offset="0" stop-color="#ffffff" />
                <stop offset="1" stop-color="#eef2f8" />
            </radialGradient>
            <radialGradient id="pen-cap" cx="0.4" cy="0.3" r="0.9">
                <stop offset="0" stop-color="#4a5470" />
                <stop offset="0.6" stop-color="#2f3649" />
                <stop offset="1" stop-color="#20263a" />
            </radialGradient>
            <linearGradient id="pen-knit" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stop-color="#6a8fca" />
                <stop offset="0.5" stop-color="#4d72ad" />
                <stop offset="1" stop-color="#3c5e98" />
            </linearGradient>
            <radialGradient id="pen-pompom" cx="0.38" cy="0.32" r="0.8">
                <stop offset="0" stop-color="#f3f8ff" />
                <stop offset="0.6" stop-color="#bcd1ee" />
                <stop offset="1" stop-color="#86a6d6" />
            </radialGradient>
            <radialGradient id="pen-snow" cx="0.36" cy="0.3" r="0.85">
                <stop offset="0" stop-color="#ffffff" />
                <stop offset="0.6" stop-color="#eef5fd" />
                <stop offset="1" stop-color="#c7dcf3" />
            </radialGradient>
            <radialGradient id="pen-eye" cx="0.4" cy="0.3" r="0.8">
                <stop offset="0" stop-color="#3b4468" />
                <stop offset="0.6" stop-color="#151a2c" />
                <stop offset="1" stop-color="#07080f" />
            </radialGradient>

            <path id="pen-footshape" d="M-17 4 C -19 -6, -9 -11, 1 -11 C 11 -11, 21 -6, 21 4 C 17 7.5, 13 5, 11 2 C 9 6.5, 4 7, 2 2 C 0 7, -5 6.5, -7 2 C -9 5, -13 7.5, -17 4 Z" />
            <path id="pen-spark" d="M0 -10 Q 1.6 -1.6 10 0 Q 1.6 1.6 0 10 Q -1.6 1.6 -10 0 Q -1.6 -1.6 0 -10 Z" />
            <g id="pen-flake" fill="none" stroke-linecap="round">
                <path d="M0 -9 V 9 M-7.8 -4.5 L 7.8 4.5 M-7.8 4.5 L 7.8 -4.5" stroke-width="1.8" />
                <path d="M-2.6 -6.6 L 0 -4.6 L 2.6 -6.6 M-2.6 6.6 L 0 4.6 L 2.6 6.6" stroke-width="1.4" />
            </g>
        </defs>

        <ellipse cx="200" cy="158" rx="190" ry="142" fill="url(#pen-aura)" />

        <!-- The snow it stands on -->
        <g class="pen-ground">
            <ellipse cx="200" cy="285" rx="92" ry="7.5" fill="#b9d3f0" opacity="0.7" />
            <ellipse cx="196" cy="283" rx="78" ry="5.5" fill="#eef6ff" />
        </g>

        <g class="pen-figure">
            <!-- The arm on the far side, held out for balance -->
            <g transform="translate(266 178) scale(-1 1)">
                <g class="pen-arm pen-arm--balance">
                    <g class="pen-arm__wave pen-arm__wave--b">
                    <path d="M-12 -8 C -16 -19, 16 -19, 12 -8 C 15 10, 14 28, 11 41 L -11 41 C -14 28, -15 10, -12 -8 Z" fill="url(#pen-down-arm)" stroke="#6d7f9c" stroke-width="2.2" stroke-linejoin="round" /><path d="M-6 0 q 3 4 6 0 M1 12 q 3 4 6 0 M-7 22 q 3 4 6 0" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" opacity="0.8" /><path d="M-15 50 C -19.5 63, -15.5 81, 0 83 C 15.5 81, 19.5 63, 15 50 Z" fill="url(#pen-knit)" stroke="#2c4672" stroke-width="2.2" stroke-linejoin="round" /><path d="M13 53 C 24 50, 27 63, 17.5 68 C 15.6 63, 14 57, 13 53 Z" fill="url(#pen-knit)" stroke="#2c4672" stroke-width="2.2" stroke-linejoin="round" /><path d="M-9 60 l 3 3.6 l 3 -3.6 M-1 60 l 3 3.6 l 3 -3.6 M-9 69 l 3 3.6 l 3 -3.6 M-1 69 l 3 3.6 l 3 -3.6 M7 64.5 l 2.4 3" fill="none" stroke="#b9cff0" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" opacity="0.75" /><rect x="-15.5" y="37" width="31" height="15" rx="6" fill="#7ea2d6" stroke="#2c4672" stroke-width="2.2" /><path d="M-9 40 v 9 M-3 40 v 9 M3 40 v 9 M9 40 v 9" fill="none" stroke="#365688" stroke-width="1.5" stroke-linecap="round" opacity="0.7" />
                    </g>
                </g>
            </g>

            <!-- Body: an egg of grey down with a pale belly -->
            <g fill="#6d7f9c" stroke="#6d7f9c" stroke-width="4.5" stroke-linejoin="round">
                <path d="M200 118 C 250 118, 284 164, 282 214 C 280 254, 246 275, 200 275 C 154 275, 120 254, 118 214 C 116 164, 150 118, 200 118 Z" />
                <ellipse cx="124" cy="190" rx="8" ry="11" transform="rotate(14 124 190)" /><ellipse cx="119" cy="212" rx="8.5" ry="12" transform="rotate(4 119 212)" /><ellipse cx="122" cy="236" rx="8.5" ry="12" transform="rotate(-12 122 236)" /><ellipse cx="276" cy="190" rx="8" ry="11" transform="rotate(-14 276 190)" /><ellipse cx="281" cy="212" rx="8.5" ry="12" transform="rotate(-4 281 212)" /><ellipse cx="278" cy="236" rx="8.5" ry="12" transform="rotate(12 278 236)" />
            </g>
            <g fill="url(#pen-down)">
                <path d="M200 118 C 250 118, 284 164, 282 214 C 280 254, 246 275, 200 275 C 154 275, 120 254, 118 214 C 116 164, 150 118, 200 118 Z" />
                <ellipse cx="124" cy="190" rx="8" ry="11" transform="rotate(14 124 190)" /><ellipse cx="119" cy="212" rx="8.5" ry="12" transform="rotate(4 119 212)" /><ellipse cx="122" cy="236" rx="8.5" ry="12" transform="rotate(-12 122 236)" /><ellipse cx="276" cy="190" rx="8" ry="11" transform="rotate(-14 276 190)" /><ellipse cx="281" cy="212" rx="8.5" ry="12" transform="rotate(-4 281 212)" /><ellipse cx="278" cy="236" rx="8.5" ry="12" transform="rotate(12 278 236)" />
            </g>
            <ellipse cx="206" cy="212" rx="50" ry="55" fill="url(#pen-belly)" />
            <path d="M176 196 q 4 5 8 0 M196 186 q 4 5 8 0 M218 196 q 4 5 8 0 M186 216 q 4 5 8 0 M210 214 q 4 5 8 0 M198 236 q 4 5 8 0 M226 230 q 4 5 8 0 M174 234 q 4 5 8 0" fill="none" stroke="#d3dce8" stroke-width="1.8" stroke-linecap="round" />
            <path d="M134 226 q 5 6 10 0 M138 244 q 5 6 10 0 M258 240 q 5 6 10 0 M262 222 q 5 6 10 0" fill="none" stroke="#f4f7fb" stroke-width="1.8" stroke-linecap="round" opacity="0.9" />

            <!-- Feet, in front of the belly: one step each, by the stride -->
            <g transform="translate(176 277) scale(1.12)">
                <g class="pen-foot pen-foot--a">
                    <use href="#pen-footshape" fill="#3c4356" stroke="#20263a" stroke-width="2" stroke-linejoin="round" />
                    <path d="M-8 -6 Q 1 -9 10 -6" fill="none" stroke="#6b7590" stroke-width="2" stroke-linecap="round" />
                </g>
            </g>
            <g transform="translate(228 277) scale(1.12)">
                <g class="pen-foot pen-foot--b">
                    <use href="#pen-footshape" fill="#3c4356" stroke="#20263a" stroke-width="2" stroke-linejoin="round" />
                    <path d="M-8 -6 Q 1 -9 10 -6" fill="none" stroke="#6b7590" stroke-width="2" stroke-linecap="round" />
                </g>
            </g>

            <!-- Head: a dark cap around a white face -->
            <circle cx="200" cy="104" r="56" fill="#20263a" stroke="#20263a" stroke-width="4.5" />
            <circle cx="200" cy="104" r="56" fill="url(#pen-cap)" />
            <path d="M207 86 C 192 63, 156 70, 153 104 C 151 133, 180 150, 207 148 C 236 150, 258 131, 256 104 C 254 70, 222 63, 207 86 Z" fill="#ffffff" />
            <path d="M160 126 C 172 142, 190 149, 207 148 C 228 149, 246 140, 253 124 C 244 136, 228 142, 207 141 C 188 142, 172 137, 160 126 Z" fill="#dfe6f0" opacity="0.8" />
            <ellipse cx="168" cy="124" rx="9" ry="5.6" fill="#ff9db0" opacity="0.6" />
            <ellipse cx="246" cy="123" rx="7.6" ry="5.4" fill="#ff9db0" opacity="0.6" />

            <!-- Eyes: open, and squeezed shut with glee once the snowball is on its way -->
            <g class="pen-look">
                <g class="pen-eye">
                    <ellipse cx="184" cy="104" rx="8.2" ry="9.8" fill="url(#pen-eye)" />
                    <path d="M177.6 109 Q 184 116 190.4 109 Q 184 112.6 177.6 109 Z" fill="#6f7fc0" opacity="0.8" />
                    <circle cx="181" cy="100" r="3.2" fill="#fff" />
                    <circle cx="187" cy="108.4" r="1.5" fill="#fff" opacity="0.9" />
                </g>
                <g class="pen-eye pen-eye--b">
                    <ellipse cx="231" cy="104" rx="7.6" ry="9.6" fill="url(#pen-eye)" />
                    <path d="M225 109 Q 231 116 237 109 Q 231 112.6 225 109 Z" fill="#6f7fc0" opacity="0.8" />
                    <circle cx="228.2" cy="100" r="3" fill="#fff" />
                    <circle cx="234" cy="108.4" r="1.4" fill="#fff" opacity="0.9" />
                </g>
            </g>
            <g class="pen-glee" fill="none" stroke="#151a2c" stroke-width="3.2" stroke-linecap="round">
                <path d="M175.6 107 Q 184 96.6 192.4 107" />
                <path d="M223.4 107 Q 231 96.6 238.6 107" />
            </g>

            <!-- Beak -->
            <path class="pen-chirp" d="M200 124 Q 208 140 216 124 Z" fill="#ff8fa3" stroke="#2a3042" stroke-width="2" stroke-linejoin="round" />
            <path d="M196.6 114 Q 208 107 219.4 114 Q 216.4 127.4 208 130.6 Q 199.6 127.4 196.6 114 Z" fill="#3c4356" stroke="#20263a" stroke-width="2" stroke-linejoin="round" />
            <path d="M201 114.6 Q 208 111 215 114.6" fill="none" stroke="#8791ad" stroke-width="2" stroke-linecap="round" />
            <path d="M201.6 123 Q 208 127 214.4 123" fill="none" stroke="#f4a261" stroke-width="1.8" stroke-linecap="round" />

            <!-- Scarf: a band around the neck, knotted at the side, two ends hanging -->
            <g transform="translate(246 168)">
                <g class="pen-tail pen-tail--b"><path d="M3.9 47.2 l-1 8.1 M0.3 46 l-1.7 7.9 M-3.3 44.9 l-2.5 7.6 M-6.9 43.7 l-3.2 7.4 M-10.5 42.5 l-4 7.1" fill="none" stroke="#365688" stroke-width="3" stroke-linecap="round" /><path d="M-9.4 0.7 Q-10.6 7.3 -10.9 10.7 T-11.2 17.5 T-10.7 24.6 T-10.4 31.7 T-12.3 41.9 L5.7 47.8 Q7.9 40.6 7.9 36.8 T7.7 29.1 T7.4 21.5 T7.7 14.1 T9.4 3.3 Z" fill="url(#pen-knit)" stroke="#2c4672" stroke-width="2.2" stroke-linejoin="round" /><path d="M4.7 2.7 Q3.5 9.7 3.1 13.2 T2.7 20.5 T3.1 28 T3.4 35.5 T1.2 46.3 M0 2 Q-1.2 8.9 -1.6 12.4 T-1.9 19.5 T-1.5 26.8 T-1.2 34.3 T-3.3 44.9 M-4.7 1.3 Q-5.9 8.1 -6.3 11.5 T-6.5 18.5 T-6.1 25.7 T-5.8 33 T-7.8 43.4" fill="none" stroke="#b9cff0" stroke-width="1.3" stroke-linecap="round" opacity="0.6" /></g>
                <g class="pen-tail "><path d="M35.2 51.8 l5.2 6.3 M31.5 53.8 l4.5 6.7 M27.8 55.7 l3.8 7.1 M24.1 57.7 l3 7.4 M20.4 59.7 l2.3 7.8" fill="none" stroke="#365688" stroke-width="3" stroke-linecap="round" /><path d="M-8.1 4.9 Q-5.7 15 -4.5 20.1 T-1.5 30.1 T2.9 39.5 T8.8 48.3 T18.5 60.7 L37.1 50.8 Q30.9 43.3 27.8 39.4 T22.2 31.3 T18.1 22.6 T15.4 13.3 T12.1 -0.9 Z" fill="url(#pen-knit)" stroke="#2c4672" stroke-width="2.2" stroke-linejoin="round" /><path d="M7 0.6 Q9.3 10.1 10.4 15 T13.2 24.4 T17.4 33.4 T23 41.6 T32.4 53.3 M2 2 Q4.3 11.8 5.5 16.7 T8.3 26.3 T12.6 35.4 T18.3 43.8 T27.8 55.7 M-3 3.4 Q-0.7 13.4 0.5 18.4 T3.4 28.2 T7.7 37.5 T13.5 46.1 T23.2 58.2" fill="none" stroke="#b9cff0" stroke-width="1.3" stroke-linecap="round" opacity="0.6" /></g>
            </g>
            <path d="M146 142 C 168 164, 240 166, 262 142 C 269 148, 271 158, 266 165 C 240 189, 164 187, 140 165 C 135 158, 138 148, 146 142 Z" fill="url(#pen-knit)" stroke="#2c4672" stroke-width="2.4" stroke-linejoin="round" />
            <path d="M155.7 151.6 L150.5 167.6 M165.3 156.9 L161 172.9 M175 161.1 L171.5 177.1 M184.7 164.1 L182 180.1 M194.3 165.9 L192.5 181.9 M204 166.5 L203 182.5 M213.7 165.9 L213.5 181.9 M223.3 164.1 L224 180.1 M233 161.1 L234.5 177.1 M242.7 156.9 L245 172.9 M252.3 151.6 L255.5 167.6" fill="none" stroke="#b9cff0" stroke-width="1.4" stroke-linecap="round" opacity="0.55" />
            <path d="M150 150 C 172 170, 238 171, 259 150" fill="none" stroke="#9dbbe6" stroke-width="2.4" stroke-linecap="round" opacity="0.7" />
            <ellipse cx="247" cy="168" rx="11" ry="10" fill="#4d72ad" stroke="#2c4672" stroke-width="2.2" />
            <path d="M241 163 q 6 5 12 0 M241 170 q 6 5 12 0" fill="none" stroke="#b9cff0" stroke-width="1.4" stroke-linecap="round" opacity="0.7" />

            <!-- Hat: a knitted dome, a ribbed brim, a pompom on top -->
            <g class="pen-hat">
                <g class="pen-pompom">
                    <path d="M222.4 17.9 Q224.9 21 221.9 23.5 T218.4 29.9 T214.1 33.4 T207.1 35.4 T201.5 34.9 T195.1 31.4 T191.6 27.1 T189.6 20.1 T190.1 14.5 T193.6 8.1 T197.9 4.6 T204.9 2.6 T210.5 3.1 T216.9 6.6 T220.4 10.9 T222.4 17.9 Z" fill="url(#pen-pompom)" stroke="#5b78aa" stroke-width="2" stroke-linejoin="round" />
                    <path d="M197 13 q 4 -4 8 0 M204 22 q 4 -4 8 0 M195 24 q 3 -3 6 0 M210 12 q 3 -2 5 1 M200 30 q 3 -3 6 0" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" opacity="0.9" />
                </g>
                <path d="M146 72 C 141 38, 172 23, 204 23 C 236 23, 265 38, 260 72 Z" fill="url(#pen-knit)" stroke="#2c4672" stroke-width="2.4" stroke-linejoin="round" />
                <path d="M153 59 Q159 38 193.8 25 M170 56.2 Q174 38 197.2 25 M187 54.5 Q189 38 200.6 25 M204 54 Q204 38 204 25 M221 54.7 Q219 38 207.4 25 M238 56.5 Q234 38 210.8 25 M255 59.5 Q249 38 214.2 25" fill="none" stroke="#365688" stroke-width="1.5" stroke-linecap="round" opacity="0.65" />
                <path d="M152 47.9 L159 51.4 L166 43.2 L173 47.4 L180 40 L187 45 L194 38.3 L201 44 L208 38.1 L215 44.5 L222 39.4 L229 46.6 L236 42.2 L243 50.1 L250 46.4 L257 55.1" fill="none" stroke="#b9cff0" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.9" />
                <g fill="#eaf2ff" opacity="0.9"><circle cx="160" cy="41.4" r="1.7" /><circle cx="173" cy="36.6" r="1.7" /><circle cx="186" cy="33.5" r="1.7" /><circle cx="199" cy="32.1" r="1.7" /><circle cx="212" cy="32.4" r="1.7" /><circle cx="225" cy="34.5" r="1.7" /><circle cx="238" cy="38.2" r="1.7" /><circle cx="251" cy="43.7" r="1.7" /></g>
                <path d="M140 62 Q 203 46 266 62 Q 269 74 266 85 Q 203 71 140 85 Q 137 74 140 62 Z" fill="#7ea2d6" stroke="#2c4672" stroke-width="2.4" stroke-linejoin="round" />
                <path d="M149 62.4 L150.6 80.6 M158 60.6 L159.3 79.1 M167 59.1 L168.1 77.8 M176 58 L176.8 76.8 M185 57.2 L185.5 76.1 M194 56.7 L194.3 75.6 M203 56.5 L203 75.5 M212 56.7 L211.7 75.6 M221 57.2 L220.5 76.1 M230 58 L229.2 76.8 M239 59.1 L237.9 77.8 M248 60.6 L246.7 79.1 M257 62.4 L255.4 80.6" fill="none" stroke="#365688" stroke-width="1.6" stroke-linecap="round" opacity="0.6" />
                <path d="M148 64 Q 203 51 258 64" fill="none" stroke="#c9dcf6" stroke-width="2" stroke-linecap="round" opacity="0.8" />
            </g>

            <!-- The arm that throws: raised with the snowball, flung forward by the act -->
            <g transform="translate(136 178)">
                <g class="pen-arm pen-arm--throw">
                    <g class="pen-arm__wave">
                    <g class="pen-held"><path d="M23.7 93.7 Q25.6 100 24.6 106.8 T18 117.5 T6.2 124.2 T-6.4 124.5 T-16.9 117.2 T-23.9 106.1 T-24.2 93.7 T-17.7 82 T-6.8 75.9 T6.6 76.3 T17.5 82.3 T23.7 93.7 Z" fill="#8fb2dc" /><path d="M21.7 94.3 Q23.4 100 22.5 106.2 T16.4 116.1 T5.7 122.1 T-5.9 122.5 T-15.5 115.7 T-21.8 105.6 T-22.1 94.3 T-16.2 83.5 T-6.2 78 T6 78.3 T16 83.8 T21.7 94.3 Z" fill="url(#pen-snow)" /><path d="M-13 108 Q -2 118 12 110" fill="none" stroke="#b9d3f0" stroke-width="3" stroke-linecap="round" opacity="0.9" /><circle cx="-7" cy="92" r="4.4" fill="#fff" /><circle cx="6" cy="104" r="2" fill="#dcebfb" /><circle cx="9" cy="91" r="1.6" fill="#dcebfb" /></g><path d="M-12 -8 C -16 -19, 16 -19, 12 -8 C 15 10, 14 28, 11 41 L -11 41 C -14 28, -15 10, -12 -8 Z" fill="url(#pen-down-arm)" stroke="#6d7f9c" stroke-width="2.2" stroke-linejoin="round" /><path d="M-6 0 q 3 4 6 0 M1 12 q 3 4 6 0 M-7 22 q 3 4 6 0" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" opacity="0.8" /><path d="M-15 50 C -19.5 63, -15.5 81, 0 83 C 15.5 81, 19.5 63, 15 50 Z" fill="url(#pen-knit)" stroke="#2c4672" stroke-width="2.2" stroke-linejoin="round" /><path d="M13 53 C 24 50, 27 63, 17.5 68 C 15.6 63, 14 57, 13 53 Z" fill="url(#pen-knit)" stroke="#2c4672" stroke-width="2.2" stroke-linejoin="round" /><path d="M-9 60 l 3 3.6 l 3 -3.6 M-1 60 l 3 3.6 l 3 -3.6 M-9 69 l 3 3.6 l 3 -3.6 M-1 69 l 3 3.6 l 3 -3.6 M7 64.5 l 2.4 3" fill="none" stroke="#b9cff0" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" opacity="0.75" /><rect x="-15.5" y="37" width="31" height="15" rx="6" fill="#7ea2d6" stroke="#2c4672" stroke-width="2.2" /><path d="M-9 40 v 9 M-3 40 v 9 M3 40 v 9 M9 40 v 9" fill="none" stroke="#365688" stroke-width="1.5" stroke-linecap="round" opacity="0.7" />
                    </g>
                </g>
            </g>
        </g>

        <!-- Snowflakes and glitter around it -->
        <use class="pen-flake" href="#pen-flake" x="56" y="150" stroke="#74c0fc" />
        <use class="pen-flake pen-flake--b" href="#pen-flake" x="346" y="92" stroke="#91a7ff" />
        <use class="pen-flake pen-flake--c" href="#pen-flake" x="330" y="244" stroke="#66d9e8" />
        <g transform="translate(92 34) scale(0.7)"><use class="pen-twinkle" href="#pen-spark" fill="#a5d8ff" /></g>
        <g transform="translate(316 40) scale(0.6)"><use class="pen-twinkle pen-twinkle--b" href="#pen-spark" fill="#ffd43b" /></g>
        <g transform="translate(64 236) scale(0.55)"><use class="pen-twinkle pen-twinkle--c" href="#pen-spark" fill="#b197fc" /></g>
    </svg>
</template>

<style scoped>
    /*
     * What the chick does is told by its box (CelebrationOverlay.vue sets these while it crosses):
     *   --celebration-stride  where it is in a pair of steps (0 to 1): each foot takes one
     *   --celebration-act     how far it is through its throw (0 before, 1 after)
     *   --celebration-lean    how far the box is turned: the snow under it turns back by it
     * An animation that is paused and delayed by minus a share of its length shows exactly that share
     * of it, so these two follow the box instead of the clock.
     */
    .pen-foot,
    .pen-arm,
    .pen-held,
    .pen-figure,
    .pen-look,
    .pen-glee,
    .pen-chirp {
        animation-duration: 1s;
        animation-timing-function: linear;
        animation-fill-mode: both;
        animation-play-state: paused;
    }

    .pen-foot {
        animation-delay: calc(var(--celebration-stride, 0) * -1s);
    }

    .pen-arm,
    .pen-held,
    .pen-figure,
    .pen-look,
    .pen-glee,
    .pen-chirp {
        animation-delay: calc(var(--celebration-act, 0) * -1s);
    }

    /* A foot steps around its heel, the origin of its own group. */
    .pen-foot--a {
        animation-name: pen-step-a;
    }

    .pen-foot--b {
        animation-name: pen-step-b;
    }

    /* An arm turns around its shoulder, the origin of its own group. */
    .pen-arm--throw {
        animation-name: pen-throw;
    }

    .pen-arm--balance {
        animation-name: pen-balance;
    }

    .pen-held {
        animation-name: pen-let-go;
    }

    /* The whole chick stretches into the throw and hops after it, standing on its feet. */
    .pen-figure {
        transform-origin: 200px 278px;
        animation-name: pen-heave;
    }

    .pen-look {
        animation-name: pen-look;
    }

    /* Shut and silent until the act says otherwise. */
    .pen-glee {
        opacity: 0;
        animation-name: pen-glee;
    }

    .pen-chirp {
        transform-origin: 208px 124px;
        transform: scaleY(0);
        animation-name: pen-chirp;
    }

    .pen-ground {
        transform-origin: 200px 284px;
        transform: rotate(calc(-1 * var(--celebration-lean, 0deg)));
    }

    /* The rest goes by the clock. */
    .pen-arm__wave {
        animation: pen-wave 700ms ease-in-out infinite;
    }

    .pen-arm__wave--b {
        animation-delay: -350ms;
    }

    .pen-tail {
        animation: pen-flutter 820ms ease-in-out infinite;
    }

    .pen-tail--b {
        animation-delay: -300ms;
    }

    .pen-pompom {
        transform-origin: 205px 30px;
        animation: pen-wobble 640ms ease-in-out infinite;
    }

    .pen-eye {
        transform-origin: 184px 104px;
        animation: pen-blink 3.3s linear infinite;
    }

    .pen-eye--b {
        transform-origin: 231px 104px;
    }

    .pen-flake {
        transform-box: fill-box;
        transform-origin: center;
        animation: pen-drift 2.2s linear infinite;
    }

    .pen-flake--b {
        animation-delay: -730ms;
    }

    .pen-flake--c {
        animation-delay: -1460ms;
    }

    .pen-twinkle {
        transform-box: fill-box;
        transform-origin: center;
        animation: pen-twinkle 1.1s ease-in-out infinite;
    }

    .pen-twinkle--b {
        animation-delay: -370ms;
    }

    .pen-twinkle--c {
        animation-delay: -730ms;
    }

    @keyframes pen-step-a {
        0%,
        50%,
        100% {
            transform: none;
        }

        25% {
            transform: translate(6px, -11px) rotate(-16deg);
        }
    }

    @keyframes pen-step-b {
        0%,
        50%,
        100% {
            transform: none;
        }

        75% {
            transform: translate(6px, -11px) rotate(-16deg);
        }
    }

    /* Held up with the snowball, drawn back, flung forward, then thrown up in triumph. */
    @keyframes pen-throw {
        0% {
            transform: rotate(150deg);
        }

        30% {
            transform: rotate(170deg);
        }

        44% {
            transform: rotate(176deg);
            animation-timing-function: cubic-bezier(0.5, 0, 0.9, 0.6);
        }

        54% {
            transform: rotate(34deg);
            animation-timing-function: ease-out;
        }

        64% {
            transform: rotate(24deg);
            animation-timing-function: ease-in-out;
        }

        82% {
            transform: rotate(134deg);
        }

        100% {
            transform: rotate(122deg);
        }
    }

    @keyframes pen-balance {
        0% {
            transform: rotate(38deg);
        }

        44% {
            transform: rotate(66deg);
            animation-timing-function: ease-in;
        }

        54% {
            transform: rotate(16deg);
            animation-timing-function: ease-in-out;
        }

        82% {
            transform: rotate(134deg);
        }

        100% {
            transform: rotate(122deg);
        }
    }

    @keyframes pen-let-go {
        0%,
        46.5% {
            opacity: 1;
        }

        47%,
        100% {
            opacity: 0;
        }
    }

    @keyframes pen-heave {
        0% {
            transform: none;
        }

        30% {
            transform: rotate(-3deg) scale(0.98, 1.03);
        }

        44% {
            transform: rotate(-5deg) scale(0.97, 1.05);
            animation-timing-function: ease-in;
        }

        54% {
            transform: rotate(4deg) scale(1.05, 0.94);
            animation-timing-function: ease-out;
        }

        68% {
            transform: translateY(-14px) scale(0.98, 1.03);
            animation-timing-function: ease-in;
        }

        80% {
            transform: scale(1.04, 0.96);
            animation-timing-function: ease-out;
        }

        90% {
            transform: translateY(-6px);
            animation-timing-function: ease-in;
        }

        100% {
            transform: none;
        }
    }

    @keyframes pen-look {
        0%,
        54%,
        96%,
        100% {
            opacity: 1;
        }

        56%,
        93% {
            opacity: 0;
        }
    }

    @keyframes pen-glee {
        0%,
        54%,
        96%,
        100% {
            opacity: 0;
        }

        56%,
        93% {
            opacity: 1;
        }
    }

    @keyframes pen-chirp {
        0%,
        54%,
        96%,
        100% {
            transform: scaleY(0);
        }

        58%,
        92% {
            transform: scaleY(1);
        }
    }

    @keyframes pen-wave {
        0%,
        100% {
            transform: rotate(-4deg);
        }

        50% {
            transform: rotate(4deg);
        }
    }

    @keyframes pen-flutter {
        0%,
        100% {
            transform: rotate(-6deg);
        }

        50% {
            transform: rotate(7deg);
        }
    }

    @keyframes pen-wobble {
        0%,
        100% {
            transform: rotate(-7deg);
        }

        50% {
            transform: rotate(7deg);
        }
    }

    @keyframes pen-blink {
        0%,
        91%,
        100% {
            transform: scaleY(1);
        }

        95% {
            transform: scaleY(0.08);
        }
    }

    @keyframes pen-drift {
        0% {
            transform: translateY(-16px) rotate(0deg);
            opacity: 0;
        }

        20%,
        70% {
            opacity: 1;
        }

        100% {
            transform: translateY(22px) rotate(120deg);
            opacity: 0;
        }
    }

    @keyframes pen-twinkle {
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
