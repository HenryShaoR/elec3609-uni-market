import { lazy, type ComponentType } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Landing } from "./pages/Landing";
import { AdminLayout } from "./layouts/AdminLayout";
import { AuthLayout } from "./layouts/AuthLayout";
import { Layout } from "./layouts/Layout.tsx";
import { ToastProvider } from "./contexts/ToastContext";

function page<T>(load: () => Promise<T>, pick: (module: T) => ComponentType) {
  return lazy(() => load().then((module) => ({ default: pick(module) })));
}

const Register = page(
  () => import("./pages/Register"),
  (m) => m.Register,
);
const Login = page(
  () => import("./pages/Login"),
  (m) => m.Login,
);
const ForgotPassword = page(
  () => import("./pages/ForgotPassword"),
  (m) => m.ForgotPassword,
);
const ResetPassword = page(
  () => import("./pages/ResetPassword"),
  (m) => m.ResetPassword,
);
const Browse = page(
  () => import("./pages/Browse"),
  (m) => m.Browse,
);
const EditListing = page(
  () => import("./pages/EditListing"),
  (m) => m.EditListing,
);
const ProductDetail = page(
  () => import("./pages/ProductDetail"),
  (m) => m.ProductDetail,
);
const Saved = page(
  () => import("./pages/Saved"),
  (m) => m.Saved,
);
const Notifications = page(
  () => import("./pages/Notifications"),
  (m) => m.Notifications,
);
const Profile = page(
  () => import("./pages/Profile"),
  (m) => m.Profile,
);
const Balance = page(
  () => import("./pages/Balance"),
  (m) => m.Balance,
);
const Reports = page(
  () => import("./pages/Reports"),
  (m) => m.Reports,
);
const PeerReview = page(
  () => import("./pages/PeerReview"),
  (m) => m.PeerReview,
);
const UserProfile = page(
  () => import("./pages/UserProfile"),
  (m) => m.UserProfile,
);
const Orders = page(
  () => import("./pages/Orders"),
  (m) => m.Orders,
);
const OrderDetail = page(
  () => import("./pages/OrderDetail"),
  (m) => m.OrderDetail,
);
const Messages = page(
  () => import("./pages/Messages"),
  (m) => m.Messages,
);
const Overview = page(
  () => import("./pages/admin/Overview"),
  (m) => m.Overview,
);
const AdminReports = page(
  () => import("./pages/admin/AdminReports"),
  (m) => m.AdminReports,
);
const AdminUsers = page(
  () => import("./pages/admin/AdminUsers"),
  (m) => m.AdminUsers,
);
const AdminListings = page(
  () => import("./pages/admin/AdminListings"),
  (m) => m.AdminListings,
);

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
