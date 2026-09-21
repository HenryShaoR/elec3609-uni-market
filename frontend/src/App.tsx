import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { SavedCountProvider } from './components/SavedCountProvider'
import { EditListing } from './pages/EditListing'
import { ForgotPassword } from './pages/ForgotPassword'
import { Landing } from './pages/Landing'
import { Login } from './pages/Login'
import { Browse } from './pages/Browse'
import { ProductDetail } from './pages/ProductDetail'
import { Register } from './pages/Register'
import { Saved } from './pages/Saved'
import { ResetPassword } from './pages/ResetPassword'
import { VerifyEmail } from './pages/VerifyEmail'

export default function App() {
  return (
    <BrowserRouter>
      <SavedCountProvider>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/register" element={<Register />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/login" element={<Login />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/products" element={<Browse />} />
        <Route path="/products/:id" element={<ProductDetail />} />
        <Route path="/products/:id/edit" element={<EditListing />} />
        <Route path="/saved" element={<Saved />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      </SavedCountProvider>
    </BrowserRouter>
  )
}
