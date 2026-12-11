<template>
    <!-- A drawing: it reads best with one shape to a line, so its layout is kept as written. -->
    <!-- prettier-ignore -->
    <svg class="phx" viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <radialGradient id="phx-aura">
                <stop offset="0" stop-color="#ffd166" stop-opacity="0.6" />
                <stop offset="0.5" stop-color="#ff7b3d" stop-opacity="0.3" />
                <stop offset="1" stop-color="#e64980" stop-opacity="0" />
            </radialGradient>
            <linearGradient id="phx-body" gradientUnits="userSpaceOnUse" x1="0" y1="78" x2="0" y2="188">
                <stop offset="0" stop-color="#ffe680" />
                <stop offset="0.5" stop-color="#ffab2e" />
                <stop offset="1" stop-color="#ee5a1f" />
            </linearGradient>
            <!-- A wing's colours follow the distance from its shoulder: gold coverts, then orange, crimson, and violet tips. -->
            <radialGradient id="phx-wing-near" gradientUnits="userSpaceOnUse" cx="-10" cy="-20" r="128">
                <stop offset="0.14" stop-color="#ffd43b" />
                <stop offset="0.38" stop-color="#ff8a1f" />
                <stop offset="0.62" stop-color="#e8332e" />
                <stop offset="0.84" stop-color="#c2255c" />
                <stop offset="1" stop-color="#7b2cbf" />
            </radialGradient>
            <radialGradient id="phx-wing-far" gradientUnits="userSpaceOnUse" cx="-10" cy="-20" r="128">
                <stop offset="0.14" stop-color="#e0a020" />
                <stop offset="0.38" stop-color="#d9661a" />
                <stop offset="0.62" stop-color="#b8242a" />
                <stop offset="0.84" stop-color="#96184a" />
                <stop offset="1" stop-color="#5c1f94" />
            </radialGradient>
            <radialGradient id="phx-covert" gradientUnits="userSpaceOnUse" cx="-10" cy="-20" r="92">
                <stop offset="0.2" stop-color="#fff0a8" />
                <stop offset="0.7" stop-color="#ffc233" />
                <stop offset="1" stop-color="#ff8a1f" />
            </radialGradient>
            <radialGradient id="phx-covert-far" gradientUnits="userSpaceOnUse" cx="-10" cy="-20" r="92">
                <stop offset="0.2" stop-color="#e6c66e" />
                <stop offset="0.7" stop-color="#d99a22" />
                <stop offset="1" stop-color="#cc6a18" />
            </radialGradient>
            <!-- The train's colours follow the distance from the root of the tail. -->
            <radialGradient id="phx-train-a" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="176">
                <stop offset="0.05" stop-color="#ff8a1f" />
                <stop offset="0.4" stop-color="#e8332e" />
                <stop offset="0.75" stop-color="#c2255c" />
                <stop offset="1" stop-color="#7b2cbf" />
            </radialGradient>
            <radialGradient id="phx-train-b" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="150">
                <stop offset="0.05" stop-color="#e8332e" />
                <stop offset="0.45" stop-color="#ff8a1f" />
                <stop offset="0.8" stop-color="#ffc233" />
                <stop offset="1" stop-color="#fff0a8" />
            </radialGradient>
            <radialGradient id="phx-train-c" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="184">
                <stop offset="0.05" stop-color="#ffc233" />
                <stop offset="0.35" stop-color="#ff7a1f" />
                <stop offset="0.7" stop-color="#e02d3c" />
                <stop offset="1" stop-color="#a61e6e" />
            </radialGradient>
            <linearGradient id="phx-crest" x1="1" y1="1" x2="0" y2="0">
                <stop offset="0" stop-color="#ffb02e" />
                <stop offset="1" stop-color="#e02d5c" />
            </linearGradient>
            <linearGradient id="phx-beak" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stop-color="#ffe07a" />
                <stop offset="1" stop-color="#f08c00" />
            </linearGradient>
            <radialGradient id="phx-eye" cx="0.4" cy="0.3" r="0.8">
                <stop offset="0" stop-color="#7a2a14" />
                <stop offset="0.6" stop-color="#3d0f0a" />
                <stop offset="1" stop-color="#1f0705" />
            </radialGradient>

            <!-- The silhouette is drawn twice: as an outline, and as the plumage on top of it. -->
            <g id="phx-figure">
                <path d="M174 170 C 192 150, 222 142, 244 146 C 262 138, 274 120, 282 104 C 286 94, 292 88, 300 86 L 306 98 C 300 108, 298 122, 292 138 C 288 156, 274 174, 254 180 C 230 187, 198 184, 174 176 Z" />
                <ellipse cx="308" cy="86" rx="16.5" ry="14.5" />
            </g>
            <path id="phx-spark" d="M0 -10 Q 1.6 -1.6 10 0 Q 1.6 1.6 0 10 Q -1.6 1.6 -10 0 Q -1.6 -1.6 0 -10 Z" />
        </defs>

        <ellipse cx="200" cy="150" rx="198" ry="144" fill="url(#phx-aura)" />

        <g class="phx-figure">
            <!-- Far wing -->
            <g transform="translate(244 148) rotate(7)">
                <g class="phx-wing phx-wing--far">
                <path d="M-8 -12 Q-18.6 -14.3 -22.7 -13 T-30.5 -9.5 T-37.4 -4.4 T-43.5 1.8 T-51.3 13 Q-42.2 11.7 -38 10.6 T-29.9 8.1 T-22.4 4.9 T-15.5 0.4 T-8 -12 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-15.4 -8.3 Q-22.8 -4.3 -26.4 -2.3 T-33.7 1.9 T-44.3 8.4" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-13 -22 Q-24.2 -25.1 -28.9 -24 T-37.9 -21 T-46.2 -16.2 T-53.9 -10.2 T-64.1 0.8 Q-54.1 0 -49.4 -0.9 T-40.2 -2.9 T-31.4 -5.8 T-23.2 -9.9 T-13 -22 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-21.7 -18.7 Q-30.4 -15.2 -34.7 -13.4 T-43.2 -9.6 T-55.8 -3.5" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-17 -32 Q-28.8 -36 -34.1 -35.3 T-44.3 -32.9 T-54 -28.7 T-63.2 -23.3 T-75.9 -12.9 Q-64.9 -13 -59.7 -13.5 T-49.4 -14.9 T-39.4 -17.1 T-29.9 -20.6 T-17 -32 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-27 -29.4 Q-36.9 -26.5 -41.9 -25 T-51.7 -21.8 T-66.3 -16.6" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-20 -42 Q-32 -47.1 -37.6 -46.9 T-48.7 -45.5 T-59.5 -42.2 T-69.8 -37.6 T-84.5 -28.3 Q-72.9 -27.4 -67.3 -27.5 T-56.3 -27.9 T-45.5 -29.2 T-35 -31.9 T-20 -42 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-30.9 -40.3 Q-41.7 -38.4 -47.1 -37.4 T-57.9 -35.1 T-73.9 -31.2" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-23 -52 Q-35.1 -58.3 -41 -58.7 T-52.9 -58.3 T-64.5 -56.1 T-76 -52.5 T-92.6 -44.7 Q-80.5 -42.7 -74.6 -42.2 T-62.9 -41.6 T-51.3 -41.9 T-39.9 -43.4 T-23 -52 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-34.7 -51.5 Q-46.3 -50.6 -52.1 -50.1 T-63.7 -48.9 T-81 -46.6" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-25 -62 Q-36.7 -69.5 -42.7 -70.5 T-54.9 -71.5 T-67 -70.5 T-79.1 -68.1 T-96.9 -62 Q-84.8 -58.8 -78.8 -57.7 T-66.9 -55.9 T-55.1 -54.9 T-43.2 -55.3 T-25 -62 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-37 -62.7 Q-49 -63.1 -55 -63.2 T-67 -63.2 T-85 -62.7" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-16.4 -54 Q-27 -61.9 -32.8 -63.4 T-44.4 -65.4 T-56.3 -65.8 T-68.2 -64.9 T-86 -61.3 Q-74.5 -57.3 -68.8 -55.8 T-57.5 -53 T-46.1 -50.9 T-34.6 -50 T-16.4 -54 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-27.9 -55.9 Q-39.5 -57.5 -45.3 -58.2 T-56.9 -59.4 T-74.3 -60.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-18 -57 Q-28 -67.4 -33.9 -70.3 T-46.1 -75.2 T-58.9 -78.4 T-72 -80.4 T-92.1 -81.1 Q-80.5 -74.5 -74.6 -71.6 T-62.8 -66.1 T-50.8 -61.3 T-38.5 -57.6 T-18 -57 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-30.1 -61.7 Q-42.3 -66.2 -48.5 -68.3 T-60.8 -72.3 T-79.5 -77.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-19.6 -60 Q-28 -72.8 -33.7 -77.1 T-45.5 -85 T-58.1 -91.3 T-71.4 -96.4 T-92.3 -102 Q-81.4 -92.6 -75.8 -88.4 T-64.5 -80.1 T-52.9 -72.4 T-40.8 -65.7 T-19.6 -60 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31.3 -67.7 Q-43.2 -75.1 -49.2 -78.7 T-61.3 -85.7 T-79.8 -95.7" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-21.2 -63 Q-27.5 -78 -32.5 -83.7 T-43.1 -94.5 T-54.9 -104 T-67.6 -112.5 T-88 -123.2 Q-78.5 -111.1 -73.5 -105.5 T-63.5 -94.4 T-53 -83.8 T-41.8 -74 T-21.2 -63 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31.7 -73.7 Q-42.5 -84.1 -48 -89.2 T-59.2 -99.2 T-76.3 -113.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-22.8 -66 Q-26 -82.2 -29.8 -89 T-38.1 -102.1 T-47.9 -114.1 T-58.8 -125.3 T-76.8 -140.4 Q-69.8 -126.4 -66 -119.7 T-58.3 -106.4 T-50 -93.7 T-40.9 -81.5 T-22.8 -66 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31.1 -78.9 Q-39.7 -91.6 -44.1 -97.9 T-53.1 -110.3 T-67.1 -128.5" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-24.4 -69 Q-23.8 -84.6 -25.9 -91.6 T-31 -105.2 T-37.6 -118.1 T-45.5 -130.3 T-59.4 -147.5 Q-55.8 -133.2 -53.8 -126.3 T-49.4 -112.7 T-44.4 -99.4 T-38.4 -86.5 T-24.4 -69 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-29.5 -82.4 Q-34.8 -95.7 -37.7 -102.3 T-43.5 -115.4 T-52.8 -134.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-26 -72 Q-22 -85.5 -22.4 -91.9 T-24.2 -104.6 T-27.7 -117 T-32.5 -129 T-41.8 -146.3 Q-41.8 -133.2 -41.4 -126.8 T-40.3 -114.2 T-38.5 -101.8 T-35.6 -89.6 T-26 -72 Z" fill="url(#phx-wing-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-27.9 -84.5 Q-30.1 -97 -31.4 -103.2 T-34 -115.6 T-38.4 -134.1" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-8 -11 Q-14 -14.2 -16.3 -13.9 T-20.5 -12.6 T-24.2 -10.1 T-27.6 -6.8 T-31.7 -0.4 Q-26.6 0.4 -24.2 0.4 T-19.6 0.1 T-15.4 -1 T-11.7 -3.1 T-8 -11 Z" fill="url(#phx-covert-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-12 -9.4 Q-16 -7.7 -18 -6.8 T-21.9 -5 T-27.8 -2.3" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-13 -20 Q-19.2 -23.7 -21.8 -23.6 T-26.8 -22.6 T-31.5 -20.5 T-35.8 -17.4 T-41.7 -11.2 Q-36 -10 -33.3 -9.8 T-28.1 -9.8 T-23.2 -10.5 T-18.6 -12.4 T-13 -20 Z" fill="url(#phx-covert-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-17.8 -18.7 Q-22.6 -17.3 -25 -16.6 T-29.8 -15.1 T-36.9 -12.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-17 -29 Q-23.1 -33.4 -25.8 -33.6 T-31.2 -33.2 T-36.4 -31.5 T-41.4 -28.9 T-48.5 -23.4 Q-42.7 -21.6 -39.9 -21.1 T-34.4 -20.5 T-29.1 -20.7 T-24 -22 T-17 -29 Z" fill="url(#phx-covert-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-22.3 -28.2 Q-27.5 -27.4 -30.2 -26.9 T-35.4 -26 T-43.3 -24.5" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-20 -38 Q-25.7 -43.2 -28.6 -43.8 T-34.3 -44.1 T-40.1 -43.2 T-45.7 -41.3 T-54 -36.8 Q-48.1 -34.2 -45.3 -33.4 T-39.6 -32 T-34 -31.5 T-28.4 -32.1 T-20 -38 Z" fill="url(#phx-covert-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-25.7 -38 Q-31.3 -37.9 -34.2 -37.8 T-39.8 -37.6 T-48.3 -37.2" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-23 -47 Q-28.3 -53 -31.2 -54 T-37.2 -55.1 T-43.3 -55 T-49.5 -54 T-58.8 -50.8 Q-53.1 -47.3 -50.2 -46.1 T-44.4 -43.9 T-38.6 -42.6 T-32.6 -42.4 T-23 -47 Z" fill="url(#phx-covert-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-28.9 -47.8 Q-34.9 -48.5 -37.9 -48.9 T-43.9 -49.5 T-52.8 -50.3" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-25 -56 Q-29.5 -62.9 -32.4 -64.4 T-38.4 -66.7 T-44.7 -67.8 T-51.3 -67.9 T-61.5 -66.5 Q-56.1 -62 -53.4 -60.2 T-47.7 -57 T-41.9 -54.6 T-35.8 -53.3 T-25 -56 Z" fill="url(#phx-covert-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31 -57.9 Q-37.1 -59.8 -40.1 -60.7 T-46.2 -62.4 T-55.4 -64.9" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-26 -64 Q-28.4 -71.9 -30.8 -74.1 T-35.9 -78 T-41.7 -80.8 T-48 -82.7 T-58.2 -84.1 Q-54.3 -78.4 -52.1 -75.9 T-47.6 -71.3 T-42.6 -67.3 T-37.1 -64.3 T-26 -64 Z" fill="url(#phx-covert-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31.3 -67.5 Q-36.6 -71 -39.3 -72.7 T-44.6 -76 T-52.8 -80.9" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-27 -70 Q-26.6 -78 -28.1 -80.7 T-31.5 -85.7 T-36 -89.9 T-41.2 -93.4 T-50.1 -97.6 Q-48.4 -91.1 -47.2 -88.2 T-44.5 -82.7 T-41.3 -77.6 T-37.1 -73.4 T-27 -70 Z" fill="url(#phx-covert-far)" stroke="#7d1626" stroke-width="1.1" stroke-linejoin="round" /><path d="M-30.7 -74.7 Q-34.5 -79.4 -36.4 -81.7 T-40.3 -86.3 T-46.1 -93.1" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M0 0 Q -22 -32 -26 -72" fill="none" stroke="#7d1626" stroke-width="13" stroke-linecap="round" />
                <path d="M0 0 Q -22 -32 -26 -72" fill="none" stroke="#d9781c" stroke-width="9.5" stroke-linecap="round" />
                </g>
            </g>

            <!-- The train of the tail, each plume around the root of the tail -->
            <g transform="translate(176 172)">
                <g class="phx-plume phx-plume--5"><path d="M2.9 5.7 Q-10.1 7.7 -16.8 7.9 T-30.1 7.8 T-43 8.2 T-54.7 11.3 T-65.6 17.8 T-76.4 26 T-87.9 32.8 T-100.3 34.9 T-119.8 28.3 Q-106.4 37.8 -99.6 40.3 T-86.3 42.2 T-73.8 38.8 T-61.9 32.7 T-50.1 27.1 T-37.9 23.6 T-25 21.6 T-12.2 18.9 T5.1 10.3 Z" fill="url(#phx-train-b)" stroke="#a51e2e" stroke-width="1.2" stroke-linejoin="round" /><path d="M-8 12.4 Q-21 14.3 -27.6 14.7 T-40.4 15.9 T-52.4 19.2 T-63.8 25.2 T-75.1 32.4 T-87.1 37.5 T-106.5 36.1" fill="none" stroke="#ffe9a0" stroke-width="1.4" stroke-linecap="round" opacity="0.7" /></g>
                <g class="phx-plume phx-plume--1"><path d="M7.2 -10.6 Q-4 -20 -10 -24.3 T-22.7 -31.5 T-36.6 -35.1 T-51.3 -34.7 T-66 -32.3 T-80.2 -30.9 T-93.9 -32.6 T-107.8 -37.1 T-129.4 -43.1 Q-114.7 -36 -107.8 -30.9 T-94.5 -22 T-81.6 -16.5 T-68.6 -15.3 T-55 -16.6 T-41.1 -17.5 T-27.6 -15.8 T-14.6 -11.8 T4.8 -5.4 Z" fill="url(#phx-train-b)" stroke="#a51e2e" stroke-width="1.2" stroke-linejoin="round" /><path d="M-6.2 -14.7 Q-18.5 -21.5 -25.1 -23.7 T-38.9 -26.3 T-53.1 -25.7 T-67.3 -23.8 T-80.9 -23.7 T-94.2 -27.3 T-114.8 -37.8" fill="none" stroke="#ffe9a0" stroke-width="1.4" stroke-linecap="round" opacity="0.7" /></g>
                <g class="phx-plume phx-plume--4"><path d="M-0.7 0.9 Q-16.4 1.5 -24.2 1.7 T-40 1.1 T-55.9 -1.2 T-71.7 -3.6 T-87.1 -3.5 T-102 1.1 T-116.6 9.7 T-131.5 18.9 T-154.6 25.6 Q-138.8 27.3 -131 25.6 T-115.7 21.4 T-100.4 17.1 T-84.9 15.4 T-69.1 16.6 T-53 18.7 T-37 19.1 T-21.5 16.2 T0.7 7.1 Z" fill="url(#phx-train-a)" stroke="#a51e2e" stroke-width="1.2" stroke-linejoin="round" /><path d="M-15.2 7.7 Q-30.6 10.2 -38.5 10.1 T-54.4 8.7 T-70.4 6.5 T-86 6 T-101.2 9.1 T-116.1 15.5 T-138.9 25.2" fill="none" stroke="#ffe9a0" stroke-width="1.4" stroke-linecap="round" opacity="0.7" /><g transform="translate(-123.6 19.3) rotate(176)"><ellipse rx="10.5" ry="6.6" fill="#ffd43b" stroke="#a51e2e" stroke-width="1.2" /><ellipse cx="1" rx="6.6" ry="4.2" fill="#e8336d" /><ellipse cx="2" rx="3.4" ry="2.4" fill="#5f3dc4" /><circle cx="3.4" cy="-0.9" r="1" fill="#fff" /></g></g>
                <g class="phx-plume phx-plume--2"><path d="M2.7 -7.1 Q-12.6 -13.2 -20.5 -14.6 T-36.7 -15.7 T-53.1 -14.4 T-69.3 -12.7 T-85.3 -12.9 T-101.2 -15.6 T-117.1 -18.8 T-133.2 -19.2 T-156.8 -10.2 Q-141 -14 -133 -12.4 T-117.2 -7.1 T-101.6 0.4 T-86.4 6.1 T-71 7.7 T-55.3 5.6 T-39.2 2.3 T-23 -0.1 T1.3 -0.9 Z" fill="url(#phx-train-a)" stroke="#a51e2e" stroke-width="1.2" stroke-linejoin="round" /><path d="M-13.7 -7 Q-29.8 -7.7 -37.9 -6.7 T-54.2 -4.4 T-70.2 -2.5 T-85.8 -3.4 T-101.4 -7.6 T-117.2 -12.9 T-141.1 -16.1" fill="none" stroke="#ffe9a0" stroke-width="1.4" stroke-linecap="round" opacity="0.7" /><g transform="translate(-125.1 -15.5) rotate(179.2)"><ellipse rx="10.5" ry="6.6" fill="#ffd43b" stroke="#a51e2e" stroke-width="1.2" /><ellipse cx="1" rx="6.6" ry="4.2" fill="#e8336d" /><ellipse cx="2" rx="3.4" ry="2.4" fill="#5f3dc4" /><circle cx="3.4" cy="-0.9" r="1" fill="#fff" /></g></g>
                <g class="phx-plume phx-plume--3"><path d="M0 -3.4 Q-16.8 -5.5 -25.3 -5 T-42.1 -3.9 T-58.9 -3.6 T-75.8 -5.2 T-92.8 -8.1 T-109.7 -9.4 T-126.4 -6.3 T-142.8 2.2 T-166.9 19.9 Q-150.6 12.3 -142.4 9.6 T-125.8 6.6 T-108.9 8.2 T-92 12.8 T-75.1 17.1 T-58.4 18.5 T-41.7 16 T-25.1 11.1 T0 3.4 Z" fill="url(#phx-train-c)" stroke="#a51e2e" stroke-width="1.2" stroke-linejoin="round" /><path d="M-16.8 1.4 Q-33.5 4.7 -41.9 6 T-58.6 7.4 T-75.4 5.9 T-92.4 2.4 T-109.3 -0.6 T-126.1 0.1 T-150.8 10" fill="none" stroke="#ffe9a0" stroke-width="1.4" stroke-linecap="round" opacity="0.7" /><g transform="translate(-134.4 1.8) rotate(176.8)"><ellipse rx="10.5" ry="6.6" fill="#ffd43b" stroke="#a51e2e" stroke-width="1.2" /><ellipse cx="1" rx="6.6" ry="4.2" fill="#e8336d" /><ellipse cx="2" rx="3.4" ry="2.4" fill="#5f3dc4" /><circle cx="3.4" cy="-0.9" r="1" fill="#fff" /></g></g>
            </g>

            <!-- Crest, around the crown of the head -->
            <g transform="translate(299 76)">
                <g class="phx-crest phx-crest--3"><path d="M0.4 -0.9 Q-5.5 -4.7 -8.7 -6 T-15.4 -7.8 T-22.3 -8.3 T-29.2 -7.5 T-39.1 -4.8 Q-32.4 -4.5 -29.2 -3.9 T-22.8 -2.8 T-16.5 -1.7 T-10.1 -0.6 T-0.4 0.9 Z" fill="url(#phx-crest)" stroke="#a51e2e" stroke-width="1" stroke-linejoin="round" /><circle cx="-38.1" cy="-5" r="4.2" fill="#ffd43b" stroke="#c2255c" stroke-width="1.4" /><circle cx="-39.2" cy="-6.2" r="1.2" fill="#fff" opacity="0.9" /></g>
                <g class="phx-crest phx-crest--2"><path d="M0.6 -0.7 Q-6.2 -7.6 -10.2 -10.3 T-18.6 -14.9 T-27.8 -17.9 T-37.3 -19.2 T-51.6 -18.8 Q-42.4 -17.1 -38 -15.7 T-29.4 -12.6 T-21.1 -9.2 T-12.9 -5.5 T-0.6 0.7 Z" fill="url(#phx-crest)" stroke="#a51e2e" stroke-width="1" stroke-linejoin="round" /><circle cx="-50.2" cy="-18.8" r="4.2" fill="#ffd43b" stroke="#c2255c" stroke-width="1.4" /><circle cx="-51.3" cy="-20" r="1.2" fill="#fff" opacity="0.9" /></g>
                <g class="phx-crest phx-crest--1"><path d="M0.8 -0.5 Q-4.2 -9.9 -7.5 -14.1 T-15.1 -21.6 T-23.9 -27.6 T-33.6 -31.9 T-49 -35.6 Q-39.6 -31.3 -35.2 -28.7 T-26.9 -23 T-19 -16.9 T-11.5 -10.3 T-0.8 0.5 Z" fill="url(#phx-crest)" stroke="#a51e2e" stroke-width="1" stroke-linejoin="round" /><circle cx="-47.4" cy="-35.2" r="4.2" fill="#ffd43b" stroke="#c2255c" stroke-width="1.4" /><circle cx="-48.5" cy="-36.4" r="1.2" fill="#fff" opacity="0.9" /></g>
                <g class="phx-crest phx-crest--2"><path d="M0.9 -0.2 Q-0.3 -8.8 -1.9 -12.9 T-5.8 -20.6 T-11.3 -27.4 T-18.1 -32.8 T-29.3 -38.9 Q-23.1 -33.3 -20.5 -30.2 T-15.5 -23.8 T-11 -17.2 T-6.8 -10.5 T-0.9 0.2 Z" fill="url(#phx-crest)" stroke="#a51e2e" stroke-width="1" stroke-linejoin="round" /><circle cx="-28.2" cy="-38.2" r="4.2" fill="#ffd43b" stroke="#c2255c" stroke-width="1.4" /><circle cx="-29.3" cy="-39.4" r="1.2" fill="#fff" opacity="0.9" /></g>
                <g class="phx-crest phx-crest--3"><path d="M1 0 Q2.2 -6.2 2.1 -9.4 T1 -15.7 T-1.5 -21.5 T-5.2 -26.6 T-12 -33 Q-9.3 -27.7 -8.3 -24.9 T-6.5 -19.3 T-4.9 -13.9 T-3.4 -8.5 T-1 0 Z" fill="url(#phx-crest)" stroke="#a51e2e" stroke-width="1" stroke-linejoin="round" /><circle cx="-11.4" cy="-32.3" r="4.2" fill="#ffd43b" stroke="#c2255c" stroke-width="1.4" /><circle cx="-12.5" cy="-33.5" r="1.2" fill="#fff" opacity="0.9" /></g>
            </g>

            <!-- Body, neck and head -->
            <use href="#phx-figure" fill="#a8321a" stroke="#a8321a" stroke-width="4.5" stroke-linejoin="round" />
            <use href="#phx-figure" fill="url(#phx-body)" />
            <path d="M182 176 C 206 184, 232 186, 254 180 C 274 174, 288 156, 292 138 C 286 152, 272 166, 252 171 C 228 177, 204 177, 182 176 Z" fill="#d9431a" opacity="0.4" />
            <path d="M196 156 C 214 148, 232 146, 246 149 C 262 142, 274 126, 281 110" fill="none" stroke="#fff3c4" stroke-width="3.5" stroke-linecap="round" opacity="0.7" />
            <path d="M246 160 q 5 5 10 0 M260 152 q 5 5 10 0 M234 168 q 5 5 10 0 M252 170 q 5 5 10 0 M270 140 q 4.5 4.5 9 0 M276 126 q 4 4 8 0 M222 160 q 5 5 10 0" fill="none" stroke="#fff0a8" stroke-width="1.8" stroke-linecap="round" opacity="0.85" />

            <!-- Feet, tucked up -->
            <path d="M226 183 q 2 9 10 8 M226 183 q 6 6 13 2 M240 183 q 2 9 10 8 M240 183 q 6 6 13 2" fill="none" stroke="#e8921c" stroke-width="2.6" stroke-linecap="round" />

            <!-- Beak -->
            <path d="M321 80 C 333 77, 345 83, 351 96 C 341 91, 332 91, 322 93 Z" fill="url(#phx-beak)" stroke="#b86a00" stroke-width="1.6" stroke-linejoin="round" />
            <path d="M322 92.5 C 329 94, 335 94, 340 92 C 335 99, 328 100, 321 98 Z" fill="#f59f00" stroke="#b86a00" stroke-width="1.4" stroke-linejoin="round" />
            <path d="M325 83 Q 336 82 344 89" fill="none" stroke="#fff" stroke-width="1.4" stroke-linecap="round" opacity="0.7" />

            <!-- Face -->
            <ellipse cx="311" cy="87" rx="9.5" ry="8.5" fill="#fff3c4" opacity="0.75" />
            <ellipse cx="305" cy="93" rx="5" ry="3" fill="#ff8a5c" opacity="0.55" />
            <g class="phx-eye">
                <ellipse cx="312" cy="85" rx="4.4" ry="5.4" fill="url(#phx-eye)" />
                <circle cx="310.6" cy="83" r="1.7" fill="#fff" />
                <circle cx="313.6" cy="87.4" r="0.8" fill="#fff" opacity="0.9" />
            </g>
            <path d="M306 80.6 Q 312 76 318.6 80.4 M306 80.6 L 299.6 77.6" fill="none" stroke="#7a1414" stroke-width="1.8" stroke-linecap="round" />

            <!-- Near wing -->
            <g transform="translate(234 152)">
                <g class="phx-wing">
                <path d="M-8 -12 Q-18.6 -14.3 -22.7 -13 T-30.5 -9.5 T-37.4 -4.4 T-43.5 1.8 T-51.3 13 Q-42.2 11.7 -38 10.6 T-29.9 8.1 T-22.4 4.9 T-15.5 0.4 T-8 -12 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-15.4 -8.3 Q-22.8 -4.3 -26.4 -2.3 T-33.7 1.9 T-44.3 8.4" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-13 -22 Q-24.2 -25.1 -28.9 -24 T-37.9 -21 T-46.2 -16.2 T-53.9 -10.2 T-64.1 0.8 Q-54.1 0 -49.4 -0.9 T-40.2 -2.9 T-31.4 -5.8 T-23.2 -9.9 T-13 -22 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-21.7 -18.7 Q-30.4 -15.2 -34.7 -13.4 T-43.2 -9.6 T-55.8 -3.5" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-17 -32 Q-28.8 -36 -34.1 -35.3 T-44.3 -32.9 T-54 -28.7 T-63.2 -23.3 T-75.9 -12.9 Q-64.9 -13 -59.7 -13.5 T-49.4 -14.9 T-39.4 -17.1 T-29.9 -20.6 T-17 -32 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-27 -29.4 Q-36.9 -26.5 -41.9 -25 T-51.7 -21.8 T-66.3 -16.6" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-20 -42 Q-32 -47.1 -37.6 -46.9 T-48.7 -45.5 T-59.5 -42.2 T-69.8 -37.6 T-84.5 -28.3 Q-72.9 -27.4 -67.3 -27.5 T-56.3 -27.9 T-45.5 -29.2 T-35 -31.9 T-20 -42 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-30.9 -40.3 Q-41.7 -38.4 -47.1 -37.4 T-57.9 -35.1 T-73.9 -31.2" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-23 -52 Q-35.1 -58.3 -41 -58.7 T-52.9 -58.3 T-64.5 -56.1 T-76 -52.5 T-92.6 -44.7 Q-80.5 -42.7 -74.6 -42.2 T-62.9 -41.6 T-51.3 -41.9 T-39.9 -43.4 T-23 -52 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-34.7 -51.5 Q-46.3 -50.6 -52.1 -50.1 T-63.7 -48.9 T-81 -46.6" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-25 -62 Q-36.7 -69.5 -42.7 -70.5 T-54.9 -71.5 T-67 -70.5 T-79.1 -68.1 T-96.9 -62 Q-84.8 -58.8 -78.8 -57.7 T-66.9 -55.9 T-55.1 -54.9 T-43.2 -55.3 T-25 -62 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-37 -62.7 Q-49 -63.1 -55 -63.2 T-67 -63.2 T-85 -62.7" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-16.4 -54 Q-27 -61.9 -32.8 -63.4 T-44.4 -65.4 T-56.3 -65.8 T-68.2 -64.9 T-86 -61.3 Q-74.5 -57.3 -68.8 -55.8 T-57.5 -53 T-46.1 -50.9 T-34.6 -50 T-16.4 -54 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-27.9 -55.9 Q-39.5 -57.5 -45.3 -58.2 T-56.9 -59.4 T-74.3 -60.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-18 -57 Q-28 -67.4 -33.9 -70.3 T-46.1 -75.2 T-58.9 -78.4 T-72 -80.4 T-92.1 -81.1 Q-80.5 -74.5 -74.6 -71.6 T-62.8 -66.1 T-50.8 -61.3 T-38.5 -57.6 T-18 -57 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-30.1 -61.7 Q-42.3 -66.2 -48.5 -68.3 T-60.8 -72.3 T-79.5 -77.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-19.6 -60 Q-28 -72.8 -33.7 -77.1 T-45.5 -85 T-58.1 -91.3 T-71.4 -96.4 T-92.3 -102 Q-81.4 -92.6 -75.8 -88.4 T-64.5 -80.1 T-52.9 -72.4 T-40.8 -65.7 T-19.6 -60 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31.3 -67.7 Q-43.2 -75.1 -49.2 -78.7 T-61.3 -85.7 T-79.8 -95.7" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-21.2 -63 Q-27.5 -78 -32.5 -83.7 T-43.1 -94.5 T-54.9 -104 T-67.6 -112.5 T-88 -123.2 Q-78.5 -111.1 -73.5 -105.5 T-63.5 -94.4 T-53 -83.8 T-41.8 -74 T-21.2 -63 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31.7 -73.7 Q-42.5 -84.1 -48 -89.2 T-59.2 -99.2 T-76.3 -113.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-22.8 -66 Q-26 -82.2 -29.8 -89 T-38.1 -102.1 T-47.9 -114.1 T-58.8 -125.3 T-76.8 -140.4 Q-69.8 -126.4 -66 -119.7 T-58.3 -106.4 T-50 -93.7 T-40.9 -81.5 T-22.8 -66 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31.1 -78.9 Q-39.7 -91.6 -44.1 -97.9 T-53.1 -110.3 T-67.1 -128.5" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-24.4 -69 Q-23.8 -84.6 -25.9 -91.6 T-31 -105.2 T-37.6 -118.1 T-45.5 -130.3 T-59.4 -147.5 Q-55.8 -133.2 -53.8 -126.3 T-49.4 -112.7 T-44.4 -99.4 T-38.4 -86.5 T-24.4 -69 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-29.5 -82.4 Q-34.8 -95.7 -37.7 -102.3 T-43.5 -115.4 T-52.8 -134.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-26 -72 Q-22 -85.5 -22.4 -91.9 T-24.2 -104.6 T-27.7 -117 T-32.5 -129 T-41.8 -146.3 Q-41.8 -133.2 -41.4 -126.8 T-40.3 -114.2 T-38.5 -101.8 T-35.6 -89.6 T-26 -72 Z" fill="url(#phx-wing-near)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-27.9 -84.5 Q-30.1 -97 -31.4 -103.2 T-34 -115.6 T-38.4 -134.1" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-8 -11 Q-14 -14.2 -16.3 -13.9 T-20.5 -12.6 T-24.2 -10.1 T-27.6 -6.8 T-31.7 -0.4 Q-26.6 0.4 -24.2 0.4 T-19.6 0.1 T-15.4 -1 T-11.7 -3.1 T-8 -11 Z" fill="url(#phx-covert)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-12 -9.4 Q-16 -7.7 -18 -6.8 T-21.9 -5 T-27.8 -2.3" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-13 -20 Q-19.2 -23.7 -21.8 -23.6 T-26.8 -22.6 T-31.5 -20.5 T-35.8 -17.4 T-41.7 -11.2 Q-36 -10 -33.3 -9.8 T-28.1 -9.8 T-23.2 -10.5 T-18.6 -12.4 T-13 -20 Z" fill="url(#phx-covert)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-17.8 -18.7 Q-22.6 -17.3 -25 -16.6 T-29.8 -15.1 T-36.9 -12.8" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-17 -29 Q-23.1 -33.4 -25.8 -33.6 T-31.2 -33.2 T-36.4 -31.5 T-41.4 -28.9 T-48.5 -23.4 Q-42.7 -21.6 -39.9 -21.1 T-34.4 -20.5 T-29.1 -20.7 T-24 -22 T-17 -29 Z" fill="url(#phx-covert)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-22.3 -28.2 Q-27.5 -27.4 -30.2 -26.9 T-35.4 -26 T-43.3 -24.5" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-20 -38 Q-25.7 -43.2 -28.6 -43.8 T-34.3 -44.1 T-40.1 -43.2 T-45.7 -41.3 T-54 -36.8 Q-48.1 -34.2 -45.3 -33.4 T-39.6 -32 T-34 -31.5 T-28.4 -32.1 T-20 -38 Z" fill="url(#phx-covert)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-25.7 -38 Q-31.3 -37.9 -34.2 -37.8 T-39.8 -37.6 T-48.3 -37.2" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-23 -47 Q-28.3 -53 -31.2 -54 T-37.2 -55.1 T-43.3 -55 T-49.5 -54 T-58.8 -50.8 Q-53.1 -47.3 -50.2 -46.1 T-44.4 -43.9 T-38.6 -42.6 T-32.6 -42.4 T-23 -47 Z" fill="url(#phx-covert)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-28.9 -47.8 Q-34.9 -48.5 -37.9 -48.9 T-43.9 -49.5 T-52.8 -50.3" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-25 -56 Q-29.5 -62.9 -32.4 -64.4 T-38.4 -66.7 T-44.7 -67.8 T-51.3 -67.9 T-61.5 -66.5 Q-56.1 -62 -53.4 -60.2 T-47.7 -57 T-41.9 -54.6 T-35.8 -53.3 T-25 -56 Z" fill="url(#phx-covert)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31 -57.9 Q-37.1 -59.8 -40.1 -60.7 T-46.2 -62.4 T-55.4 -64.9" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-26 -64 Q-28.4 -71.9 -30.8 -74.1 T-35.9 -78 T-41.7 -80.8 T-48 -82.7 T-58.2 -84.1 Q-54.3 -78.4 -52.1 -75.9 T-47.6 -71.3 T-42.6 -67.3 T-37.1 -64.3 T-26 -64 Z" fill="url(#phx-covert)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-31.3 -67.5 Q-36.6 -71 -39.3 -72.7 T-44.6 -76 T-52.8 -80.9" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M-27 -70 Q-26.6 -78 -28.1 -80.7 T-31.5 -85.7 T-36 -89.9 T-41.2 -93.4 T-50.1 -97.6 Q-48.4 -91.1 -47.2 -88.2 T-44.5 -82.7 T-41.3 -77.6 T-37.1 -73.4 T-27 -70 Z" fill="url(#phx-covert)" stroke="#a51e2e" stroke-width="1.1" stroke-linejoin="round" /><path d="M-30.7 -74.7 Q-34.5 -79.4 -36.4 -81.7 T-40.3 -86.3 T-46.1 -93.1" fill="none" stroke="#fff3c4" stroke-width="1" stroke-linecap="round" opacity="0.55" />
                <path d="M0 0 Q -22 -32 -26 -72" fill="none" stroke="#a51e2e" stroke-width="13" stroke-linecap="round" />
                <path d="M0 0 Q -22 -32 -26 -72" fill="none" stroke="#ffb02e" stroke-width="9.5" stroke-linecap="round" />
                <path d="M-3 -6 Q -23 -34 -25 -66" fill="none" stroke="#fff0b0" stroke-width="2.4" stroke-linecap="round" opacity="0.8" />
                </g>
            </g>
        </g>

        <!-- Embers and glitter around it -->
        <circle class="phx-ember" cx="88" cy="96" r="3.4" fill="#ffb02e" />
        <circle class="phx-ember phx-ember--b" cx="330" cy="186" r="2.8" fill="#ff7b3d" />
        <circle class="phx-ember phx-ember--c" cx="130" cy="246" r="3" fill="#ffd43b" />
        <g transform="translate(360 52) scale(0.8)"><use class="phx-twinkle" href="#phx-spark" fill="#ffd43b" /></g>
        <g transform="translate(108 60) scale(0.6)"><use class="phx-twinkle phx-twinkle--b" href="#phx-spark" fill="#ff8fa3" /></g>
        <g transform="translate(300 232) scale(0.6)"><use class="phx-twinkle phx-twinkle--c" href="#phx-spark" fill="#ffc233" /></g>
        <g transform="translate(46 150) scale(0.5)"><use class="phx-twinkle phx-twinkle--b" href="#phx-spark" fill="#ffd43b" /></g>
    </svg>
</template>

<style scoped>
    /* One beat lasts as long as one lift of the soaring path (WING_BEAT_MS in choreography.ts). */
    .phx {
        --beat: 620ms;
    }

    /* A wing turns around its shoulder, the origin of its own group: raised at 0%, swept down at 50%. */
    .phx-wing {
        animation: phx-flap var(--beat) ease-in-out infinite;
    }

    .phx-wing--far {
        animation-delay: -50ms;
    }

    .phx-figure {
        transform-origin: 214px 160px;
        animation: phx-heave var(--beat) ease-in-out infinite;
    }

    /* Plumes ripple: each swings around the root of the tail, the origin of their group, one after the other. */
    .phx-plume {
        animation: phx-ripple 1100ms ease-in-out infinite;
    }

    .phx-plume--2 {
        animation-delay: -180ms;
    }

    .phx-plume--3 {
        animation-delay: -360ms;
    }

    .phx-plume--4 {
        animation-delay: -540ms;
    }

    .phx-plume--5 {
        animation-delay: -720ms;
    }

    /* The crest sways around the crown, the origin of its group. */
    .phx-crest {
        animation: phx-sway 900ms ease-in-out infinite;
    }

    .phx-crest--2 {
        animation-delay: -150ms;
    }

    .phx-crest--3 {
        animation-delay: -300ms;
    }

    .phx-eye {
        transform-origin: 312px 85px;
        animation: phx-blink 3.8s linear infinite;
    }

    .phx-twinkle {
        transform-box: fill-box;
        transform-origin: center;
        animation: phx-twinkle 1.1s ease-in-out infinite;
    }

    .phx-twinkle--b {
        animation-delay: -370ms;
    }

    .phx-twinkle--c {
        animation-delay: -730ms;
    }

    .phx-ember {
        animation: phx-rise 1.4s ease-out infinite;
    }

    .phx-ember--b {
        animation-delay: -450ms;
    }

    .phx-ember--c {
        animation-delay: -900ms;
    }

    @keyframes phx-flap {
        0%,
        100% {
            transform: rotate(-6deg) scaleY(1);
        }

        50% {
            transform: rotate(14deg) scaleY(-0.72);
        }
    }

    @keyframes phx-heave {
        0%,
        100% {
            transform: translateY(3px) rotate(1.5deg);
        }

        50% {
            transform: translateY(-3px) rotate(-1.5deg);
        }
    }

    @keyframes phx-ripple {
        0%,
        100% {
            transform: rotate(-5deg) scaleY(1);
        }

        50% {
            transform: rotate(6deg) scaleY(0.62);
        }
    }

    @keyframes phx-sway {
        0%,
        100% {
            transform: rotate(-5deg);
        }

        50% {
            transform: rotate(7deg);
        }
    }

    @keyframes phx-blink {
        0%,
        91%,
        100% {
            transform: scaleY(1);
        }

        95% {
            transform: scaleY(0.08);
        }
    }

    @keyframes phx-twinkle {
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

    @keyframes phx-rise {
        0% {
            transform: translateY(10px) scale(0.5);
            opacity: 0;
        }

        25% {
            opacity: 1;
        }

        100% {
            transform: translateY(-34px) scale(1.1);
            opacity: 0;
        }
    }
</style>
