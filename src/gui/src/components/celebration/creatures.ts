import type { Component } from 'vue'
import type { Direction, PathKind } from './choreography'
import type { TrailKind } from './trail'

export const CREATURE_IDS = ['unicorn', 'phoenix', 'otter', 'penguin', 'seal', 'dog'] as const

export type CreatureId = (typeof CREATURE_IDS)[number]

export type Creature = {
    id: CreatureId
    /** Its drawing: loaded when it is first needed, so the creatures stay out of the main bundle. */
    load: () => Promise<{ default: Component }>
    /** How it crosses the screen. */
    path: PathKind
    /** What it leaves behind. */
    trail: TrailKind
    /** How long the crossing takes, in milliseconds. */
    duration: number
    /** Its size next to the others (1: the usual size). */
    scale: number
    /** Where the trail leaves it, from its centre, in shares of its box's width (drawn facing right). */
    emitter: { x: number; y: number }
    /** What it lets go of on the way, or the scene it plays in: shown on its own, in front of the creature (a scene may put some of itself behind). */
    prop?: CreatureProp
}

/**
 * What a prop is told when it comes on: where the creature was then, the screen, the width of the
 * creature's box (all in pixels), and which way the creature is crossing.
 */
export type PropProps = {
    from: { x: number; y: number }
    view: { width: number; height: number }
    size: number
    direction: Direction
}

export type CreatureProp = {
    /** Its drawing and all it does once it is on; it has to be done before the creature has left. */
    load: () => Promise<{ default: Component }>
    /** How far through its act the creature is when the prop comes on (0 to 1); from the very start if not given. */
    at?: number
    /** Where on the creature it comes on, from its centre, in shares of its box's width (drawn facing right); its centre if not given. */
    from?: { x: number; y: number }
}

export const CREATURES: Record<CreatureId, Creature> = {
    unicorn: {
        id: 'unicorn',
        load: () => import('./creatures/Unicorn.vue'),
        path: 'gallop',
        trail: 'rainbow',
        duration: 4200,
        scale: 1,
        emitter: { x: -0.3, y: -0.02 }
    },
    phoenix: {
        id: 'phoenix',
        load: () => import('./creatures/Phoenix.vue'),
        path: 'soar',
        trail: 'embers',
        duration: 4400,
        scale: 1.08,
        emitter: { x: -0.34, y: 0.07 }
    },
    otter: {
        id: 'otter',
        load: () => import('./creatures/Otter.vue'),
        path: 'swim',
        trail: 'bubbles',
        duration: 4800,
        scale: 1,
        emitter: { x: -0.36, y: 0.06 }
    },
    penguin: {
        id: 'penguin',
        load: () => import('./creatures/Penguin.vue'),
        path: 'toddle',
        trail: 'snow',
        // It walks in, stops to throw its snowball, and walks on.
        duration: 7400,
        // A chick, upright: it fills less of its box than the others do of theirs.
        scale: 1.15,
        // The snow falls from above its hat.
        emitter: { x: 0, y: -0.4 },
        prop: {
            load: () => import('./props/Snowball.vue'),
            // The moment the mitten opens (pen-let-go in Penguin.vue), and where the mitten is then.
            at: 0.47,
            from: { x: -0.235, y: -0.18 }
        }
    },
    seal: {
        id: 'seal',
        load: () => import('./creatures/SealPup.vue'),
        path: 'plunge',
        trail: 'splash',
        // Another little story: it galumphs along its rock, leaps off it into the screen as if that were water, comes up
        // further out for a look round, and swims away.
        duration: 7600,
        scale: 0.96,
        // Its hind flippers.
        emitter: { x: -0.36, y: 0.04 },
        // Its rock, and what it throws up going in and coming out: there from the start, the rock behind it and its splashes in front.
        prop: { load: () => import('./props/Rock.vue') }
    },
    dog: {
        id: 'dog',
        load: () => import('./creatures/Dog.vue'),
        path: 'chase',
        trail: 'paws',
        // A whole little story: it trots in, stops to bark at the bush, and chases the rabbit out. The longest of them all.
        duration: 8200,
        scale: 1,
        // Its hind paws, on the ground.
        emitter: { x: -0.19, y: 0.295 },
        // The bush and the rabbit in it: there from the start, and the dog runs past behind them.
        prop: { load: () => import('./props/Bunny.vue') }
    }
}

/** A creature at random, but not the one that came last. */
export function pickCreature(last: CreatureId | null, random: () => number = Math.random): Creature {
    const candidates = CREATURE_IDS.filter((id) => id !== last)
    const index = Math.min(candidates.length - 1, Math.floor(random() * candidates.length))
    return CREATURES[candidates[index] as CreatureId]
}

/** The creature after `last` in the cast, for showing them one by one. */
export function nextCreature(last: CreatureId | null): Creature {
    const index = last === null ? 0 : (CREATURE_IDS.indexOf(last) + 1) % CREATURE_IDS.length
    return CREATURES[CREATURE_IDS[index] as CreatureId]
}
