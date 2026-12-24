/**
 * The tabs of a browser share one session, because they share its cookie. One that signs out, or
 * signs in as somebody else, tells the others: they would go on showing one user's screen while
 * core already answers them as another, or as nobody.
 */
export type SessionMessage = { type: 'signed-in'; userId: string | number } | { type: 'signed-out' }

// One object for the whole page: a channel does not hear itself, but it would hear a second one here.
let channel: BroadcastChannel | null = null
const sessionChannel = (): BroadcastChannel => (channel ??= new BroadcastChannel('taranis-session'))

export const announceSession = (message: SessionMessage): void => {
    sessionChannel().postMessage(message)
}

/** Listens to the other tabs until the returned function is called. */
export const onSessionMessage = (handler: (message: SessionMessage) => void): (() => void) => {
    const listener = (event: MessageEvent<SessionMessage>): void => handler(event.data)
    sessionChannel().addEventListener('message', listener)
    return () => sessionChannel().removeEventListener('message', listener)
}
