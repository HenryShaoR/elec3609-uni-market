export type FieldErrors = Record<string, string[]>

export class ApiError extends Error {
  status: number
  fields: FieldErrors

  constructor(status: number, fields: FieldErrors, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fields = fields
  }

  get fieldCount() {
    return Object.keys(this.fields).filter((key) => !NON_FIELD.includes(key)).length
  }
}

const NON_FIELD = ['detail', 'non_field_errors', 'reason', 'email_context']

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      headers: { 'Content-Type': 'application/json' },
      ...init,
    })
  } catch {
    throw new ApiError(0, {}, 'Could not reach the server. Check your connection and try again.')
  }

  const body = await response.json().catch(() => ({}))

  if (!response.ok) {
    const fields: FieldErrors = {}
    for (const [key, value] of Object.entries(body as Record<string, unknown>)) {
      if (Array.isArray(value)) fields[key] = value.map(String)
      else if (typeof value === 'string') fields[key] = [value]
    }
    const summary =
      NON_FIELD.map((key) => fields[key]?.[0]).find(Boolean) ??
      (response.status === 429
        ? 'Too many attempts. Wait a few minutes and try again.'
        : 'Something went wrong. Please try again.')
    throw new ApiError(response.status, fields, summary)
  }

  return body as T
}

export interface User {
  id: number
  username: string
  email: string
  display_name: string
  is_email_verified: boolean
  can_trade: boolean
}

export interface RegisterPayload {
  username: string
  email: string
  password: string
  confirm_password: string
  display_name?: string
}

export interface RegisterResponse {
  user: User
  detail: string
  debug_verification_link?: string
}

export interface VerifyResponse {
  detail: string
  user?: User
  reason?: 'invalid' | 'expired' | 'used' | 'already_verified'
  email?: string
}

export interface AvailabilityResponse {
  username?: { value: string; available: boolean; suggestion?: string }
  email?: { value: string; available: boolean; educational: boolean }
}

export interface PasswordPolicy {
  min_length: number
  allowed_email_suffixes: string[]
  rules: { code: string; label: string }[]
}

export const api = {
  register: (payload: RegisterPayload) =>
    request<RegisterResponse>('/api/auth/register/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  verifyEmail: (token: string) =>
    request<VerifyResponse>('/api/auth/verify-email/', {
      method: 'POST',
      body: JSON.stringify({ token }),
    }),

  resendVerification: (email: string) =>
    request<{ detail: string; debug_verification_link?: string }>(
      '/api/auth/resend-verification/',
      { method: 'POST', body: JSON.stringify({ email }) },
    ),

  availability: (params: { username?: string; email?: string }, signal?: AbortSignal) => {
    const query = new URLSearchParams(
      Object.entries(params).filter(([, value]) => Boolean(value)) as [string, string][],
    )
    return request<AvailabilityResponse>(`/api/auth/availability/?${query}`, { signal })
  },

  passwordPolicy: () => request<PasswordPolicy>('/api/auth/password-policy/'),
}
