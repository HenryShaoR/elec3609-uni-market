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
import { Balance } from "./pages/Balance";
import { Reports } from "./pages/Reports";
import { PeerReview } from "./pages/PeerReview";
import { UserProfile } from "./pages/UserProfile";
import { EditListing } from "./pages/EditListing";
import { Orders } from "./pages/Orders";
import { OrderDetail } from "./pages/OrderDetail";
import { ResetPassword } from "./pages/ResetPassword";
import { Messages } from "./pages/Messages";
import { AdminLayout } from "./layouts/AdminLayout";
import { Overview } from "./pages/admin/Overview";
import { AdminReports } from "./pages/admin/AdminReports";
import { AdminUsers } from "./pages/admin/AdminUsers";
import { AdminListings } from "./pages/admin/AdminListings";
import { AuthLayout } from "./layouts/AuthLayout";
import { Layout } from "./layouts/Layout.tsx";
import { ToastProvider } from "./contexts/ToastContext";

export default function App() {
  return (
    <ToastProvider>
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
            <Route path="/balance" element={<Balance />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/peer-review" element={<PeerReview />} />
            <Route path="/users/:username" element={<UserProfile />} />
            <Route path="/orders" element={<Orders />} />
            <Route path="/orders/:number" element={<OrderDetail />} />
            <Route path="/messages" element={<Messages />} />
          </Route>
          <Route path="/admin" element={<AdminLayout />}>
            <Route index element={<Overview />} />
            <Route path="reports" element={<AdminReports />} />
            <Route path="users" element={<AdminUsers />} />
            <Route path="listings" element={<AdminListings />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  );
}
