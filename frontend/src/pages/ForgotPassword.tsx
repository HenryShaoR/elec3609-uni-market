import { Link } from 'react-router-dom'
import { AuthLayout } from '../components/AuthLayout'

export function ForgotPassword() {
  return (
    <AuthLayout>
      <h2 className="text-2xl font-semibold tracking-tight text-ink">Forgot password</h2>
      <p className="mt-2 text-sm leading-relaxed text-ink-soft">
        Password reset is not built yet.
      </p>
      <Link
        to="/login"
        className="mt-6 inline-block text-sm font-medium text-relay underline underline-offset-4"
      >
        Back to log in
      </Link>
    </AuthLayout>
  )
}
