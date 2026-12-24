import axios, { type AxiosRequestConfig } from 'axios'

const abortControllers = {}

/** Dispatched when core says the session no longer holds (password changed, logged out elsewhere). */
export const SESSION_INVALID_EVENT = 'session-invalid'

/**
 * The readable half of the session (src/core/auth/session_cookie.py). The access token is in an
 * HttpOnly cookie that no script can read, and core accepts it only from a request that repeats this
 * cookie's value in the X-CSRF-TOKEN header.
 */
export const CSRF_COOKIE = 'taranis_csrf'
const CSRF_HEADER = 'X-CSRF-TOKEN'

const ApiService = {
    init(baseURL) {
        axios.defaults.baseURL = baseURL
        // Also when a development GUI calls core on another port, which is another origin.
        axios.defaults.withCredentials = true
        // axios reads the cookie some time after the call where it can (Cookie Store). Reading it at
        // the call is no better: right after a sign-in, Safari's document.cookie may still lack it.
        axios.defaults.withXSRFToken = true
        axios.defaults.xsrfCookieName = CSRF_COOKIE
        axios.defaults.xsrfHeaderName = CSRF_HEADER
        // Only this code ends the session here: a plain 401 can also mean a missing permission.
        axios.interceptors.response.use(undefined, (error) => {
            if (error?.response?.status === 401 && error.response.data?.code === 'SESSION_INVALID') {
                window.dispatchEvent(new Event(SESSION_INVALID_EVENT))
            }
            return Promise.reject(error)
        })
    },

    /** The CSRF header as of now, for the request that dropSession() follows: axios would find no cookie. */
    csrfHeader(): Record<string, string> {
        const cookie = document.cookie.split('; ').find((item) => item.startsWith(`${CSRF_COOKIE}=`))
        return cookie ? { [CSRF_HEADER]: cookie.slice(CSRF_COOKIE.length + 1) } : {}
    },

    /**
     * Makes the session unusable from this browser without core's help: signing out must work while
     * core does not answer, and the token's own cookie is out of reach here.
     */
    dropSession() {
        document.cookie = `${CSRF_COOKIE}=; Expires=Thu, 01 Jan 1970 00:00:00 GMT; Path=/`
    },

    get(resource, data = {}) {
        return axios.get(resource, data)
    },

    getWithCancel(resType, resource) {
        // resType: cancel key that abort request (support for multiple cancels)
        if (resType in abortControllers) {
            abortControllers[resType].abort()
        }

        abortControllers[resType] = new AbortController()
        const promise = axios
            .get(resource, {
                signal: abortControllers[resType].signal
            })
            .catch(function (e) {
                if (axios.isCancel(e)) {
                    console.debug('Request canceled:', resource)
                } else {
                    throw e
                }
            })
        return promise
    },

    post(resource, data, config = {}) {
        return axios.post(resource, data, config)
    },

    put(resource, data) {
        return axios.put(resource, data)
    },

    delete(resource, config?: AxiosRequestConfig) {
        return axios.delete(resource, config)
    },

    upload(resource, form_data) {
        return axios.post(resource, form_data, {
            headers: {
                'Content-Type': 'multipart/form-data'
            }
        })
    },

    async download(resource, data = {}, fileName = 'download', method = 'POST') {
        try {
            const config: AxiosRequestConfig = {
                url: resource, // full API path
                method,
                responseType: 'blob' as const
            }
            if (method === 'POST') config.data = data

            const response = await axios(config)

            // Determine filename from header
            let filename = fileName
            const disposition = response.headers['content-disposition']
            if (disposition) {
                const match = disposition.match(/filename\*?=(?:UTF-8'')?"?([^";\r\n]+)"?/i)
                if (match) {
                    const value = match[1].trim()
                    try {
                        filename = decodeURIComponent(value)
                    } catch {
                        filename = value
                    }
                }
            }

            // Wrap in Blob for download
            const blob = new Blob([response.data])
            const url = window.URL.createObjectURL(blob)

            const link = document.createElement('a')
            link.href = url
            link.download = filename
            document.body.appendChild(link)
            link.click()
            link.remove()

            window.URL.revokeObjectURL(url)
            return true
        } catch (err) {
            console.error('Download failed:', err)
            return false
        }
    }
}

export default ApiService
