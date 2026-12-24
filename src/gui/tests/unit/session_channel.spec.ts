import { describe, expect, it, vi } from 'vitest'
import { announceSession, onSessionMessage } from '@/services/session_channel'

describe('session channel', () => {
    it('hears the other tabs, not the one it is in, until it stops listening', async () => {
        const otherTab = new BroadcastChannel('taranis-session')
        const heard = vi.fn()
        const heardByOther = vi.fn()
        otherTab.onmessage = (event) => heardByOther(event.data)
        const stop = onSessionMessage(heard)

        announceSession({ type: 'signed-in', userId: 1 })
        await vi.waitFor(() => expect(heardByOther).toHaveBeenCalledWith({ type: 'signed-in', userId: 1 }))
        expect(heard).not.toHaveBeenCalled()

        otherTab.postMessage({ type: 'signed-out' })
        await vi.waitFor(() => expect(heard).toHaveBeenCalledExactlyOnceWith({ type: 'signed-out' }))

        stop()
        otherTab.postMessage({ type: 'signed-out' })
        announceSession({ type: 'signed-out' })
        await vi.waitFor(() => expect(heardByOther).toHaveBeenCalledTimes(2))
        expect(heard).toHaveBeenCalledTimes(1)
        otherTab.close()
    })
})
