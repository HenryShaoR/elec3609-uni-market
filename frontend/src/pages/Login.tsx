import { Link } from 'react-router-dom'
import { AuthLayout } from '../components/AuthLayout'

export function Login() {
  return (
    <AuthLayout>
      <h2 className="text-2xl font-semibold tracking-tight text-ink">Log in</h2>
      <p className="mt-2 text-sm leading-relaxed text-ink-soft">
        Not built yet — registration and email verification are the first slice.
      </p>
      <Link
        to="/register"
        className="mt-6 inline-block text-sm font-medium text-relay underline underline-offset-4"
      >
        Create an account
      </Link>
    </AuthLayout>
  )
}
