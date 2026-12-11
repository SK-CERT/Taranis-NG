<template>
    <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
    <!-- prettier-ignore -->
    <svg class="uni" viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <radialGradient id="uni-aura">
                <stop offset="0" stop-color="#ff9fe0" stop-opacity="0.5" />
                <stop offset="0.5" stop-color="#a08cff" stop-opacity="0.28" />
                <stop offset="1" stop-color="#6cc5ff" stop-opacity="0" />
            </radialGradient>
            <!-- One gradient across the whole figure, so the neck joins the chest without a seam. -->
            <linearGradient id="uni-coat-all" gradientUnits="userSpaceOnUse" x1="0" y1="50" x2="0" y2="186">
                <stop offset="0" stop-color="#ffffff" />
                <stop offset="0.6" stop-color="#fbf6ff" />
                <stop offset="1" stop-color="#dccbf7" />
            </linearGradient>
            <linearGradient id="uni-coat-hind" gradientUnits="userSpaceOnUse" x1="0" y1="-30" x2="0" y2="58">
                <stop offset="15.9%" stop-color="#faf4ff" stop-opacity="0" />
                <stop offset="43.2%" stop-color="#ece1fb" />
                <stop offset="75%" stop-color="#dccbf7" />
                <stop offset="1" stop-color="#f1e9fd" />
            </linearGradient>
            <linearGradient id="uni-coat-front" gradientUnits="userSpaceOnUse" x1="0" y1="-30" x2="0" y2="62">
                <stop offset="15.2%" stop-color="#f8f3fe" stop-opacity="0" />
                <stop offset="41.3%" stop-color="#ebe0fb" />
                <stop offset="69.6%" stop-color="#dccbf7" />
                <stop offset="1" stop-color="#f1e9fd" />
            </linearGradient>
            <linearGradient id="uni-belly" gradientUnits="userSpaceOnUse" x1="150" y1="0" x2="236" y2="0">
                <stop offset="0" stop-color="#cdb9f3" stop-opacity="0" />
                <stop offset="0.3" stop-color="#cdb9f3" stop-opacity="0.55" />
                <stop offset="0.7" stop-color="#cdb9f3" stop-opacity="0.55" />
                <stop offset="1" stop-color="#cdb9f3" stop-opacity="0" />
            </linearGradient>
            <linearGradient id="uni-coat" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#f3ebff" />
                <stop offset="0.5" stop-color="#ffffff" />
                <stop offset="1" stop-color="#e9defb" />
            </linearGradient>
            <linearGradient id="uni-coat-far" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#dfd2f6" />
                <stop offset="1" stop-color="#c2aeea" />
            </linearGradient>
            <linearGradient id="uni-horn" x1="0" y1="1" x2="1" y2="0">
                <stop offset="0" stop-color="#ffb347" />
                <stop offset="0.5" stop-color="#ffdd6b" />
                <stop offset="1" stop-color="#fff8d6" />
            </linearGradient>
            <linearGradient id="uni-hoof" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#ffe9a6" />
                <stop offset="1" stop-color="#f0b03a" />
            </linearGradient>
            <linearGradient id="uni-hoof-far" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#e6c988" />
                <stop offset="1" stop-color="#c7902f" />
            </linearGradient>
            <radialGradient id="uni-eye" cx="0.4" cy="0.3" r="0.8">
                <stop offset="0" stop-color="#6a4bc4" />
                <stop offset="0.6" stop-color="#3a2678" />
                <stop offset="1" stop-color="#221447" />
            </radialGradient>
            <!-- The locks of the mane and the tail: pale at the root, deeper at the tip. -->
            <linearGradient id="uni-pink" x1="1" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#ffc6e2" />
                <stop offset="1" stop-color="#ff7dbd" />
            </linearGradient>
            <linearGradient id="uni-lilac" x1="1" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#e0d0ff" />
                <stop offset="1" stop-color="#a587f7" />
            </linearGradient>
            <linearGradient id="uni-sky" x1="1" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#c6e9ff" />
                <stop offset="1" stop-color="#64b8f5" />
            </linearGradient>
            <linearGradient id="uni-mint" x1="1" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#c9f7df" />
                <stop offset="1" stop-color="#63d5a2" />
            </linearGradient>
            <linearGradient id="uni-sun" x1="1" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#fff5b8" />
                <stop offset="1" stop-color="#ffcf4a" />
            </linearGradient>

            <!--
                A leg hangs from its joint at the origin, so it swings around it. Its top is a haunch or a
                shoulder as broad as the body it belongs to, and stays inside the body however it swings.
            -->
            <path id="uni-upper-hind" d="M-22 -8 C -24 -26, 19 -28, 21 -6 C 22 12, 10 32, 5.6 50 C 5.6 57, -5.6 57, -5.6 50 C -7 32, -20 12, -22 -8 Z" />
            <path id="uni-upper-front" d="M-17 -8 C -19 -25, 15 -27, 17 -6 C 18 12, 8 34, 5.2 54 C 5.2 61, -5.2 61, -5.2 54 C -6 34, -15 12, -17 -8 Z" />
            <path id="uni-muscle-hind" d="M19 -2 C 20 12, 11 28, 6.5 42" />
            <path id="uni-muscle-front" d="M-15 -2 C -16 12, -8.5 30, -5.5 44" />
            <path id="uni-cannon" d="M-4.6 -3 C -4.6 -8.5, 4.6 -8.5, 4.6 -3 L 3.5 32 C 4.6 35, 5.6 37, 5.8 40.5 L -5.8 40.5 C -5.6 37, -4.6 35, -3.5 32 Z" />
            <path id="uni-hoofshape" d="M-5.8 40 L 5.8 40 L 8.2 50.5 Q 8.6 54 5.8 54 L -6.2 54 Q -9 54 -8.4 50.5 Z" />

            <!-- Silhouettes are drawn twice: as an outline, and as the coat on top of it. -->
            <path id="uni-torso" d="M248 120 C 232 113, 212 119, 196 123 C 176 127, 156 119, 138 117 C 120 115, 106 127, 106 144 C 106 160, 116 172, 130 177 C 146 180, 160 170, 180 170 C 200 170, 216 181, 236 181 C 254 181, 268 169, 270 152 C 272 136, 262 125, 248 120 Z" />
            <path id="uni-head" d="M276 56 C 280 48, 288 44, 296 48 C 312 56, 330 72, 344 84 C 350 89, 349 98, 341 101 C 335 103, 329 100, 325 96 C 316 95, 308 98, 300 96 C 292 95, 284 90, 281 82 C 272 100, 265 124, 261 146 C 252 162, 232 148, 230 124 C 232 92, 250 62, 276 56 Z" />
            <path id="uni-spark" d="M0 -10 Q 1.6 -1.6 10 0 Q 1.6 1.6 0 10 Q -1.6 1.6 -10 0 Q -1.6 -1.6 0 -10 Z" />
        </defs>

        <ellipse cx="200" cy="146" rx="198" ry="142" fill="url(#uni-aura)" />

        <g class="uni-figure">
        <!-- Tail -->
        <g class="uni-tail">
            <path class="uni-lock uni-lock--t5" d="M114.1 148.4 Q106 151.4 101.6 151.9 T92.4 151.9 T83.1 150.8 T74.6 151.1 T67.2 155 T60.6 162.6 T50.1 174.7 Q58.1 170.3 61.8 167.4 T69.4 162.8 T77.8 161 T87.1 161.8 T96.8 162.7 T106 161.6 T117.9 155.6 Z" fill="url(#uni-sun)" />
            <path class="uni-lock uni-lock--t5" d="M108.9 157.4 Q100.2 159.5 95.4 159.2 T85.8 158.2 T72.4 158.1" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />
            <path class="uni-lock uni-lock--t4" d="M112.6 141.9 Q101.5 144.5 95.9 145.6 T84.5 146.8 T72.8 146 T61 144.5 T49.7 145.2 T39.1 150.3 T23.8 164.5 Q34.5 158.4 40 156.8 T51.4 155.7 T63.5 157.9 T75.8 160.9 T87.8 161.7 T99.2 159.2 T115.4 152.1 Z" fill="url(#uni-mint)" />
            <path class="uni-lock uni-lock--t4" d="M103.6 153 Q92.6 156.6 86.8 156.9 T74.8 156 T56.6 152.2" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />
            <path class="uni-lock uni-lock--t3" d="M111.6 134.8 Q98 135.8 91.4 137.5 T78.1 141.1 T64.8 144.1 T51.3 145.1 T37.6 144.6 T24 145.4 T4.9 154.2 Q18.1 151.5 25.1 153 T39.3 156.9 T53.4 161 T66.9 162 T79.9 159 T92.8 153.8 T112.4 147.2 Z" fill="url(#uni-sky)" />
            <path class="uni-lock uni-lock--t3" d="M98.9 146.1 Q85.8 150.9 79.3 153.2 T66.2 156.2 T45.8 154.8" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />
            <path class="uni-lock uni-lock--t2" d="M112.7 128.2 Q98.4 125.4 91.2 125.3 T76.7 126.8 T62.2 131 T48.1 135.6 T34 138 T19.8 137.8 T-1.7 137 Q13.3 142.7 20.6 146.2 T34.9 151.7 T48.6 153.3 T62.3 150.8 T76.1 146.5 T90.1 143.3 T111.3 141.8 Z" fill="url(#uni-lilac)" />
            <path class="uni-lock uni-lock--t2" d="M97.6 136.7 Q83.4 138.1 76.3 140.1 T62.3 144.4 T41.6 148.5" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />
            <path class="uni-lock uni-lock--t1" d="M115.7 123 Q102.9 116.9 96.4 114 T82.8 109.8 T68.7 109.8 T54.5 113.7 T40.7 119.3 T27.4 122.9 T7 121.5 Q21.2 128.8 27.8 130.5 T40.8 131.7 T53.8 129.8 T67 127.6 T80.2 127.6 T93.1 130 T112.3 135 Z" fill="url(#uni-pink)" />
            <path class="uni-lock uni-lock--t1" d="M100.6 126.9 Q87.7 122.7 81 121.8 T67.5 121.8 T47.3 126.5" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />
        </g>

        <!-- Far legs -->
        <g transform="translate(146 148)">
                <g class="uni-leg uni-leg--hind uni-far">
                    <g transform="translate(0 52)"><g class="uni-shin uni-shin--hind uni-far"><use href="#uni-cannon" fill="#a892dc" stroke="#a892dc" stroke-width="4" stroke-linejoin="round" /></g></g>
                    <use href="#uni-upper-hind" fill="#a892dc" stroke="#a892dc" stroke-width="4" stroke-linejoin="round" />
                    <g transform="translate(0 52)"><g class="uni-shin uni-shin--hind uni-far"><use href="#uni-cannon" fill="url(#uni-coat-far)" /><use href="#uni-hoofshape" fill="url(#uni-hoof-far)" stroke="#a9781f" stroke-width="1.2" stroke-linejoin="round" /></g></g>
                    <use href="#uni-upper-hind" fill="url(#uni-coat-far)" />
                </g>
            </g>
        <g transform="translate(261 150)">
                <g class="uni-leg uni-leg--front uni-far">
                    <g transform="translate(0 56)"><g class="uni-shin uni-shin--front uni-far"><use href="#uni-cannon" fill="#a892dc" stroke="#a892dc" stroke-width="4" stroke-linejoin="round" /></g></g>
                    <use href="#uni-upper-front" fill="#a892dc" stroke="#a892dc" stroke-width="4" stroke-linejoin="round" />
                    <g transform="translate(0 56)"><g class="uni-shin uni-shin--front uni-far"><use href="#uni-cannon" fill="url(#uni-coat-far)" /><use href="#uni-hoofshape" fill="url(#uni-hoof-far)" stroke="#a9781f" stroke-width="1.2" stroke-linejoin="round" /></g></g>
                    <use href="#uni-upper-front" fill="url(#uni-coat-far)" />
                </g>
            </g>

        <!--
            The near side is one silhouette: the outlines of neck, body and legs first, then their coats
            on top. No line is left where a leg or the neck comes out of the body.
        -->
        <g class="uni-headset">
            <use href="#uni-head" fill="#b3a0e3" stroke="#b3a0e3" stroke-width="4.5" stroke-linejoin="round" />
        </g>
        <use href="#uni-torso" fill="#b3a0e3" stroke="#b3a0e3" stroke-width="4.5" stroke-linejoin="round" />
        <g transform="translate(133 150)"><g class="uni-leg uni-leg--hind"><g transform="translate(0 52)"><g class="uni-shin uni-shin--hind"><use href="#uni-cannon" fill="#b3a0e3" stroke="#b3a0e3" stroke-width="4" stroke-linejoin="round" /></g></g><use href="#uni-upper-hind" fill="#b3a0e3" stroke="#b3a0e3" stroke-width="4.5" stroke-linejoin="round" /></g></g>
        <g transform="translate(250 152)"><g class="uni-leg uni-leg--front"><g transform="translate(0 56)"><g class="uni-shin uni-shin--front"><use href="#uni-cannon" fill="#b3a0e3" stroke="#b3a0e3" stroke-width="4" stroke-linejoin="round" /></g></g><use href="#uni-upper-front" fill="#b3a0e3" stroke="#b3a0e3" stroke-width="4.5" stroke-linejoin="round" /></g></g>

        <!-- Body -->
        <use href="#uni-torso" fill="url(#uni-coat-all)" />
        <path d="M150 172 C 160 170, 170 170, 180 170 C 200 170, 216 181, 236 181 C 222 176, 204 164, 180 163 C 168 163, 158 166, 150 172 Z" fill="url(#uni-belly)" />
        <path d="M142 123 C 162 126, 190 130, 236 124" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" opacity="0.75" />
        <g transform="translate(172 144) scale(0.62)"><use class="uni-twinkle uni-twinkle--b" href="#uni-spark" fill="#ffc9ea" /></g>
        <g transform="translate(190 156) scale(0.4)"><use class="uni-twinkle uni-twinkle--c" href="#uni-spark" fill="#bfe0ff" /></g>
        <g transform="translate(188 138) scale(0.38)"><use class="uni-twinkle" href="#uni-spark" fill="#ffe58a" /></g>

        <!-- Near legs: haunch and shoulder in the body's own coat -->
        <g transform="translate(133 150)"><g class="uni-leg uni-leg--hind"><g transform="translate(0 52)"><g class="uni-shin uni-shin--hind"><use href="#uni-cannon" fill="url(#uni-coat)" /><use href="#uni-hoofshape" fill="url(#uni-hoof)" stroke="#d08f1e" stroke-width="1.2" stroke-linejoin="round" /><path d="M-4.6 43.5 L 2.6 43.5" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" opacity="0.75" /></g></g><use href="#uni-upper-hind" fill="url(#uni-coat-hind)" /><use href="#uni-muscle-hind" fill="none" stroke="#cdb9f3" stroke-width="2" stroke-linecap="round" opacity="0.6" /></g></g>
        <g transform="translate(250 152)"><g class="uni-leg uni-leg--front"><g transform="translate(0 56)"><g class="uni-shin uni-shin--front"><use href="#uni-cannon" fill="url(#uni-coat)" /><use href="#uni-hoofshape" fill="url(#uni-hoof)" stroke="#d08f1e" stroke-width="1.2" stroke-linejoin="round" /><path d="M-4.6 43.5 L 2.6 43.5" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" opacity="0.75" /></g></g><use href="#uni-upper-front" fill="url(#uni-coat-front)" /><use href="#uni-muscle-front" fill="none" stroke="#cdb9f3" stroke-width="2" stroke-linecap="round" opacity="0.6" /></g></g>

        <!-- Neck and head -->
        <g class="uni-headset">
            <use href="#uni-head" fill="url(#uni-coat-all)" />
            <path d="M262 144 C 266 122, 272 102, 281 84" fill="none" stroke="#cdb9f3" stroke-width="5" stroke-linecap="round" opacity="0.45" />
            <ellipse cx="338" cy="93" rx="11" ry="8" fill="#ffd3ea" opacity="0.6" transform="rotate(38 338 93)" />

            <!-- Mane, streaming back from the crest of the neck -->
            <path class="uni-lock uni-lock--m6" d="M233.2 98.4 Q224.2 98.2 219.5 97.4 T210.1 95.7 T200.8 94.9 T192.1 97 T184.3 102.6 T177.1 110.1 T165.8 118.7 Q174.6 117.7 178.6 115.7 T186.6 111.7 T194.9 108.7 T203.7 108 T212.9 108.9 T221.9 109.5 T234.8 107.6 Z" fill="url(#uni-pink)" />
            <path class="uni-lock uni-lock--m5" d="M238.7 86.1 Q228.3 86.1 223 85.9 T212.4 84.8 T201.6 82.9 T190.8 82 T180.5 84.3 T171 90.6 T158.1 103.8 Q167.4 98.6 172.3 96.6 T182.3 94.1 T192.9 94.7 T203.6 97.1 T214.2 99 T224.4 98.9 T239.3 95.9 Z" fill="url(#uni-sun)" />
            <path class="uni-lock uni-lock--m5" d="M229 94.3 Q218.8 95 213.6 94.4 T203 92.4 T186.8 89.9" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />
            <path class="uni-lock uni-lock--m4" d="M245.2 74.7 Q233.5 74.4 227.7 74.9 T216.1 75.7 T204.4 75.5 T192.5 74.4 T180.7 74 T169.2 76.6 T153.6 88 Q164.4 83.2 170.2 83.1 T182 84.5 T193.9 88 T205.5 90.8 T216.7 91 T227.9 88.9 T244.8 85.3 Z" fill="url(#uni-mint)" />
            <path class="uni-lock uni-lock--m3" d="M252.8 65.5 Q240.4 63.5 234.2 63.9 T221.7 65.3 T209.3 67.5 T197 68.6 T184.7 68.3 T172.4 68.1 T154.4 72.7 Q166.8 72.9 173.1 75 T185.5 79.5 T197.5 83.1 T209.2 83.6 T221 81.5 T233 78.6 T251.2 76.5 Z" fill="url(#uni-sky)" />
            <path class="uni-lock uni-lock--m3" d="M239.5 72.8 Q227.2 74.8 221.2 76.2 T209.3 78.4 T191.4 77.7" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />
            <path class="uni-lock uni-lock--m2" d="M262.3 58.6 Q249.9 54.3 243.5 53.1 T230.4 52.5 T217.2 54.7 T204.3 57.9 T191.6 60 T179 60 T159.8 58.7 Q173 64 179.4 66.9 T191.8 71.2 T203.8 72.4 T216 70.8 T228.4 68.6 T241 67.7 T259.7 69.4 Z" fill="url(#uni-lilac)" />
            <path class="uni-lock uni-lock--m1" d="M271.8 53 Q260.6 46.9 254.7 44 T242.7 39.7 T229.9 38.7 T216.9 41.1 T204.2 45 T191.9 47.6 T173.5 46.2 Q186.1 52.4 192 54.1 T203.8 55.6 T215.6 54.8 T227.6 53.8 T239.5 54.6 T251.1 57.5 T268.2 63 Z" fill="url(#uni-pink)" />
            <path class="uni-lock uni-lock--m1" d="M258 55.3 Q246.6 50.9 240.5 49.7 T228.3 48.9 T209.9 51.5" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />

            <!-- Ear -->
            <path d="M279 55 Q 273 32 287 22 Q 297 36 294 54 Z" fill="url(#uni-coat)" stroke="#b3a0e3" stroke-width="2.2" stroke-linejoin="round" />
            <path d="M283 51 Q 280 37 287 30 Q 292 40 290 51 Z" fill="#ffc2e2" />

            <!-- Forelock, blown back between the ears -->
            <path class="uni-lock uni-lock--f2" d="M288.4 46.9 Q283.4 44.3 280.6 43.6 T274.9 42.8 T269.2 42.4 T263.7 41.7 T258.3 40.4 T252.8 39.3 T244.4 40.2 Q249.8 41.7 252.4 43.5 T257.2 47.2 T261.9 50.4 T266.7 52 T272 52.2 T277.4 52.1 T285.6 53.1 Z" fill="url(#uni-sun)" />
            <path class="uni-lock uni-lock--f1" d="M293.9 44.2 Q290 40.4 287.8 38.9 T282.9 36.7 T277.5 36.1 T271.9 36.8 T266.6 37.6 T261.6 37.4 T254.3 35.5 Q259 39.7 261.1 41.6 T265.3 44.3 T269.6 45.4 T274.2 45.5 T279 45.7 T283.6 46.9 T290.1 49.8 Z" fill="url(#uni-pink)" />
            <path class="uni-lock uni-lock--f1" d="M287.2 45.4 Q282.7 43.3 280.3 42.8 T275.3 42.4 T267.9 42.7" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" opacity="0.6" />

            <!-- Horn -->
            <path d="M297.5 46.5 Q 322 22 349 1 Q 330 30 308.5 55.5 Q 301 53 297.5 46.5 Z" fill="url(#uni-horn)" stroke="#e8921c" stroke-width="1.8" stroke-linejoin="round" />
            <path d="M303.1 41.8 Q312.2 40.1 316.1 44.6 M311.7 34.1 Q320.1 31.7 323.2 35.5 M320.3 26.3 Q328 23.2 330.4 26.3 M328.9 18.5 Q335.9 14.8 337.5 17.2 M337.5 10.8 Q343.8 6.4 344.6 8.1" fill="none" stroke="#e8921c" stroke-width="1.6" stroke-linecap="round" />
            <path d="M304 45 Q 324 24 343 8" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" opacity="0.75" />
            <g transform="translate(349 2) scale(1.2)"><use class="uni-twinkle uni-twinkle--horn" href="#uni-spark" fill="#fff6c2" /></g>

            <!-- Face -->
            <ellipse cx="295" cy="85" rx="7" ry="4.4" fill="#ff9ec4" opacity="0.55" transform="rotate(20 295 85)" />
            <g class="uni-eye">
                <ellipse cx="305" cy="71" rx="6.2" ry="8" fill="url(#uni-eye)" transform="rotate(14 305 71)" />
                <path d="M300.4 75.6 Q 306 81 310.6 74.6 Q 305.6 77.6 300.4 75.6 Z" fill="#a68bff" opacity="0.9" />
                <circle cx="302.8" cy="67.6" r="2.5" fill="#fff" />
                <circle cx="307.4" cy="74.4" r="1.2" fill="#fff" opacity="0.9" />
            </g>
            <path d="M297.4 66.6 Q 304 59 313.4 65.4 M297.4 66.6 L 291.6 63.4 M299.6 63.4 L 295.4 58.6 M303.4 61.4 L 301 56" fill="none" stroke="#2c1a5e" stroke-width="2" stroke-linecap="round" />
            <ellipse cx="340" cy="90.5" rx="1.7" ry="2.5" fill="#a98ad8" transform="rotate(38 340 90.5)" />
            <path d="M327 96.4 Q 333.6 100.6 339.4 97.6" fill="none" stroke="#8a6cc4" stroke-width="2" stroke-linecap="round" />
        </g>
        </g>

        <!-- Glitter around it -->
        <g transform="translate(72 84) scale(0.9)"><use class="uni-twinkle" href="#uni-spark" fill="#ffd43b" /></g>
        <g transform="translate(378 56) scale(0.7)"><use class="uni-twinkle uni-twinkle--b" href="#uni-spark" fill="#ff9ecb" /></g>
        <g transform="translate(206 30) scale(0.6)"><use class="uni-twinkle uni-twinkle--c" href="#uni-spark" fill="#8fd3ff" /></g>
        <g transform="translate(40 222) scale(0.6)"><use class="uni-twinkle uni-twinkle--b" href="#uni-spark" fill="#c5a8ff" /></g>
        <g transform="translate(316 216) scale(0.75)"><use class="uni-twinkle uni-twinkle--c" href="#uni-spark" fill="#ffd43b" /></g>
    </svg>
</template>

<style scoped>
    /* One stride lasts as long as one bound of the gallop path (GALLOP_STRIDE_MS in choreography.ts). */
    .uni {
        --stride: 560ms;
    }

    /* The whole figure rocks as one: nothing slides against anything else. */
    .uni-figure {
        transform-origin: 188px 150px;
        animation: uni-rock var(--stride) ease-in-out infinite;
    }

    .uni-headset {
        transform-origin: 246px 138px;
        animation: uni-nod var(--stride) ease-in-out infinite;
    }

    /* Legs and shins turn around their joint, the origin of their own group. */
    .uni-leg,
    .uni-shin {
        animation-duration: var(--stride);
        animation-timing-function: ease-in-out;
        animation-iteration-count: infinite;
    }

    .uni-leg--front {
        animation-name: uni-front;
    }

    .uni-shin--front {
        animation-name: uni-front-shin;
    }

    .uni-leg--hind {
        animation-name: uni-hind;
    }

    .uni-shin--hind {
        animation-name: uni-hind-shin;
    }

    /* The far pair trails the near one a little, as in a real gallop. */
    .uni-far {
        animation-delay: -110ms;
    }

    /* Every lock swings around its root; the ones further down follow a little later. */
    .uni-lock {
        animation: uni-wave 760ms ease-in-out infinite;
    }

    .uni-lock--m1 {
        transform-origin: 270px 58px;
    }

    .uni-lock--m2 {
        transform-origin: 261px 64px;
        animation-delay: -110ms;
    }

    .uni-lock--m3 {
        transform-origin: 252px 71px;
        animation-delay: -220ms;
    }

    .uni-lock--m4 {
        transform-origin: 245px 80px;
        animation-delay: -330ms;
    }

    .uni-lock--m5 {
        transform-origin: 239px 91px;
        animation-delay: -440ms;
    }

    .uni-lock--m6 {
        transform-origin: 234px 103px;
        animation-delay: -550ms;
    }

    .uni-lock--f1 {
        transform-origin: 292px 47px;
        animation-delay: -60ms;
    }

    .uni-lock--f2 {
        transform-origin: 287px 50px;
        animation-delay: -200ms;
    }

    .uni-lock--t1 {
        transform-origin: 114px 129px;
        animation-name: uni-swish;
    }

    .uni-lock--t2 {
        transform-origin: 112px 135px;
        animation-name: uni-swish;
        animation-delay: -120ms;
    }

    .uni-lock--t3 {
        transform-origin: 112px 141px;
        animation-name: uni-swish;
        animation-delay: -240ms;
    }

    .uni-lock--t4 {
        transform-origin: 114px 147px;
        animation-name: uni-swish;
        animation-delay: -360ms;
    }

    .uni-lock--t5 {
        transform-origin: 116px 152px;
        animation-name: uni-swish;
        animation-delay: -480ms;
    }

    .uni-eye {
        transform-origin: 305px 71px;
        animation: uni-blink 3.4s linear infinite;
    }

    .uni-twinkle {
        transform-box: fill-box;
        transform-origin: center;
        animation: uni-twinkle 1.1s ease-in-out infinite;
    }

    .uni-twinkle--b {
        animation-delay: -370ms;
    }

    .uni-twinkle--c {
        animation-delay: -730ms;
    }

    .uni-twinkle--horn {
        animation-duration: 800ms;
    }

    @keyframes uni-rock {
        0%,
        100% {
            transform: rotate(-2.5deg);
        }

        50% {
            transform: rotate(3deg);
        }
    }

    @keyframes uni-nod {
        0%,
        100% {
            transform: rotate(-2.5deg);
        }

        50% {
            transform: rotate(3deg);
        }
    }

    /* Stretched out at 0%, gathered under the belly at 50%. */
    @keyframes uni-front {
        0%,
        100% {
            transform: rotate(-58deg);
        }

        50% {
            transform: rotate(36deg);
        }
    }

    @keyframes uni-front-shin {
        0%,
        100% {
            transform: rotate(-4deg);
        }

        50% {
            transform: rotate(24deg);
        }

        76% {
            transform: rotate(82deg);
        }
    }

    @keyframes uni-hind {
        0%,
        100% {
            transform: rotate(56deg);
        }

        50% {
            transform: rotate(-42deg);
        }
    }

    @keyframes uni-hind-shin {
        0%,
        100% {
            transform: rotate(-8deg);
        }

        26% {
            transform: rotate(64deg);
        }

        50% {
            transform: rotate(16deg);
        }
    }

    @keyframes uni-wave {
        0%,
        100% {
            transform: rotate(-4deg);
        }

        50% {
            transform: rotate(6deg);
        }
    }

    @keyframes uni-swish {
        0%,
        100% {
            transform: rotate(-7deg);
        }

        50% {
            transform: rotate(8deg);
        }
    }

    @keyframes uni-blink {
        0%,
        91%,
        100% {
            transform: scaleY(1);
        }

        95% {
            transform: scaleY(0.08);
        }
    }

    @keyframes uni-twinkle {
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
