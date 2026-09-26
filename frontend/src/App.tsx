import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ForgotPassword } from "./pages/ForgotPassword";
import { Landing } from "./pages/Landing";
import { Login } from "./pages/Login";
import { Browse } from "./pages/Browse";
import { ProductDetail } from "./pages/ProductDetail";
import { Register } from "./pages/Register";
import { Saved } from "./pages/Saved";
import { Notifications } from "./pages/Notifications";
import { Profile } from "./pages/Profile";
import { Reports } from "./pages/Reports";
import { AdminDashboard } from "./pages/AdminDashboard";
import { UserProfile } from "./pages/UserProfile";
import { EditListing } from "./pages/EditListing";
import { Orders } from "./pages/Orders";
import { OrderDetail } from "./pages/OrderDetail";
import { ResetPassword } from "./pages/ResetPassword";
import { AuthLayout } from "./layouts/AuthLayout";
import { Layout } from "./layouts/Layout.tsx";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route element={<AuthLayout />}>
          <Route path="/register" element={<Register />} />
          <Route path="/login" element={<Login />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
        </Route>
        <Route element={<Layout />}>
          <Route path="/products" element={<Browse />} />
          <Route path="/products/new" element={<EditListing />} />
          <Route path="/products/:id" element={<ProductDetail />} />
          <Route path="/products/:id/edit" element={<EditListing />} />
          <Route path="/saved" element={<Saved />} />
          <Route path="/notifications" element={<Notifications />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/admin" element={<AdminDashboard />} />
          <Route path="/users/:username" element={<UserProfile />} />
          <Route path="/orders" element={<Orders />} />
          <Route path="/orders/:number" element={<OrderDetail />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
