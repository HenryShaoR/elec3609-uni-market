export type FieldErrors = Record<string, string[]>;

export class ApiError extends Error {
  status: number;
  fields: FieldErrors;

  constructor(status: number, fields: FieldErrors, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fields = fields;
  }

  get fieldCount() {
    return Object.keys(this.fields).filter((key) => !NON_FIELD.includes(key))
      .length;
  }
}

const NON_FIELD = ["detail", "non_field_errors", "reason", "email_context"];

const UNSAFE = ["POST", "PUT", "PATCH", "DELETE"];

function readCookie(name: string) {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

const API_URL = import.meta.env.VITE_API_TARGET ?? "";

let csrfPrimed = false;

async function csrfToken() {
  let token = readCookie("csrftoken");
  if (!token && !csrfPrimed) {
    csrfPrimed = true;
    await fetch(`${API_URL}/api/auth/csrf/`, {
      credentials: "include",
    }).catch(() => undefined);
    token = readCookie("csrftoken");
  }
  return token;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (UNSAFE.includes(method)) {
    headers["X-CSRFToken"] = await csrfToken();
  }

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      credentials: "include",
      ...init,
      headers: { ...headers, ...(init?.headers as Record<string, string>) },
    });
  } catch {
    throw new ApiError(
      0,
      {},
      "Could not reach the server. Check your connection and try again.",
    );
  }

  const body = await response.json().catch(() => ({}));

  if (!response.ok) {
    const fields: FieldErrors = {};
    for (const [key, value] of Object.entries(
      body as Record<string, unknown>,
    )) {
      if (Array.isArray(value)) {
        fields[key] = value.map(String);
      } else if (typeof value === "string") {
        fields[key] = [value];
      }
    }
    const summary =
      NON_FIELD.map((key) => fields[key]?.[0]).find(Boolean) ??
      (response.status === 429
        ? "Too many attempts. Wait a few minutes and try again."
        : "Something went wrong. Please try again.");
    throw new ApiError(response.status, fields, summary);
  }

  return body as T;
}

export interface User {
  id: number;
  username: string;
  email: string;
  display_name: string;
  stripe_account_id: string;
  balance: string;
  can_trade: boolean;
  is_staff: boolean;
  mfa_enabled: boolean;
}

export interface RegisterPayload {
  username: string;
  ticket: string;
  password: string;
  confirm_password: string;
  display_name: string;
}

export interface RegisterResponse {
  user: User;
  detail: string;
}

export interface LoginPayload {
  identifier: string;
  password: string;
  totp?: string;
  totp_code?: string;
}

export interface LoginResponse {
  user?: User;
  mfa_enabled: boolean;
  detail?: string;
}

export interface OtpResponse {
  detail: string;
  expires_in_minutes: number;
}

export interface OtpVerifyResponse {
  ticket: string;
  expires_in_minutes: number;
}

export interface Category {
  id: number;
  name: string;
  slug: string;
}

export interface Tag {
  id: number;
  name: string;
  slug: string;
}

export interface ProductSummary {
  id: number;
  title: string;
  price: string;
  condition: string;
  status: string;
  category: Category;
  seller: { id: number; username: string; display_name: string };
  cover: string | null;
  created_at: string;
}

export interface ProductImage {
  id: number;
  image: string;
  url: string;
  position: number;
  file?: File;
}

export interface Product {
  id: number;
  title: string;
  description: string;
  price: string;
  condition: string;
  status: string;
  category: Category;
  tags: Tag[];
  tag_names?: string[];
  images: ProductImage[];
  allows_pickup: boolean;
  allows_delivery: boolean;
  delivery_fee: string | null;
  seller: {
    id: number;
    username: string;
    display_name: string;
    date_joined: string;
    sold_count: number;
    rating_average: number | null;
    rating_count: number;
  };
  is_mine: boolean;
  is_saved: boolean;
  my_order: {
    number: string;
    status: string;
    expires_at: string;
    seconds_remaining: number;
  } | null;
  created_at: string;
  updated_at: string;
}

export interface SavedEntry {
  id: number;
  product: ProductSummary;
  created_at: string;
}

export interface Notification {
  id: number;
  kind: string;
  title: string;
  body: string;
  product_id: number | null;
  is_read: boolean;
  created_at: string;
}

export type OrderRole = "buyer" | "seller";

export interface Party {
  id: number;
  username: string;
  display_name: string;
}

export interface Order {
  id: number;
  number: string;
  status: string;
  status_label: string;
  product: ProductSummary;
  buyer: Party;
  seller: Party;
  price: string;
  delivery_fee: string | null;
  total: string;
  refunded_amount: string;
  created_at: string;
  expires_at: string;
  closed_at: string | null;
  paid_at: string | null;
  completion_due_at: string | null;
  completion_remaining: string | null;
  completion_paused_at: string | null;
  completion_seconds_remaining: number | null;
  seconds_remaining: number;
  role: OrderRole;
  shipping_address: string | null;
  rating?: OrderRating | null;
}

export interface OrderRating {
  id: number;
  score: number;
  comment: string;
  created_at: string;
}

export interface OrderCounts {
  buyer: number;
  seller: number;
  count: number;
}

export interface TotpGenerateResponse {
  user_id: number;
  secret: string;
  token: string;
  otpauth_url: string;
  is_confirmed: boolean;
  created_at: string;
  updated_at: string;
  last_used_at: string | null;
  detail: string;
}

export interface TotpVerifyResponse {
  detail: string;
  verified: boolean;
  user: User;
}

export interface Profile {
  user: User;
  date_joined: string;
  rating_average: number | null;
  rating_count: number;
  sold_count: number;
  listing_count: number;
  mfa_enabled: boolean;
}

export interface Review {
  id: number;
  score: number;
  comment: string;
  created_at: string;
  rater: { username: string; display_name: string };
}

export interface PublicProfile {
  username: string;
  display_name: string;
  date_joined: string;
  rating_average: number | null;
  rating_count: number;
  sold_count: number;
  reviews: Review[];
}

export interface ReportedProduct extends ProductSummary {
  description: string;
  is_deleted: boolean;
  removed_by: string;
  high_risk_at: string | null;
  images?: ProductImage[];
}

export interface Report {
  order_number: string | null;
  order_status: string | null;
  order_completion_due_at: string | null;
  order_completion_seconds_remaining: number | null;
  id: number;
  product: ReportedProduct | null;
  reason: string;
  reason_label: string;
  detail: string;
  status: string;
  status_label: string;
  resolution_note: string;
  created_at: string;
  resolved_at: string | null;
}

export interface PeerReviewMessage {
  id: number;
  sender_role: "reporter" | "seller";
  type: "text" | "image";
  text: string;
  created_at: string;
}

export interface PeerReviewTicket {
  id: number;
  product: ReportedProduct;
  reason: string;
  reason_label: string;
  detail: string;
  created_at: string;
  conversation?: PeerReviewMessage[] | null;
}

export interface PeerVoteResult {
  same_choice_pct: number;
  opposite_choice_pct: number;
  total_votes: number;
  resolved: boolean;
  skipped?: boolean;
}

export interface AdminParty {
  id: number;
  username: string;
  display_name: string;
}

export interface AdminReportOrder {
  id: number;
  number: string;
  price: string;
  delivery_fee: string;
  total: string;
  status:
    "pending" | "paid" | "completed" | "cancelled" | "expired" | "refunded";
  buyer?: AdminParty | null;
}

export interface AdminReport extends Report {
  reporter: AdminParty;
  seller: AdminParty | null;
  reporter_order: string | null;
  conversation_id: number | null;
  order?: AdminReportOrder | null;
}

export interface AdminMember {
  id: number;
  username: string;
  display_name: string;
  email: string;
  is_active: boolean;
  is_staff: boolean;
  date_joined: string;
  listing_count: number;
  report_count: number;
}

export interface AdminListing {
  id: number;
  title: string;
  price: string;
  status: string;
  category: string;
  seller: AdminParty;
  open_reports: number;
  is_deleted: boolean;
  removed_by: string;
  high_risk_at: string | null;
  created_at: string;
}

export interface AdminOverview {
  members: {
    total: number;
    joined_this_week: number;
    suspended: number;
    staff: number;
    selling: number;
  };
  listings: {
    total: number;
    available: number;
    reserved: number;
    sold: number;
    removed: number;
    deleted_by_seller: number;
    added_this_week: number;
    flagged: number;
  };
  orders: {
    total: number;
    pending: number;
    paid: number;
    cancelled: number;
    expired: number;
    settled_value: string | number;
  };
  reports: {
    open: number;
    upheld: number;
    dismissed: number;
    total: number;
  };
  activity: {
    date: string;
    joined: number;
    listed: number;
    ordered: number;
  }[];
}

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface ProductFilters {
  q?: string;
  category?: string;
  condition?: string;
  tag?: string;
  status?: string;
  min_price?: string;
  max_price?: string;
  seller?: string;
  sort?: string;
  page?: string;
}

export interface Conversation {
  id: number;
  product: {
    id: number;
    title: string;
    price: string;
    cover_url: string | null;
    status: "available" | "reserved" | "sold";
    is_deleted: boolean;
    allows_pickup: boolean;
    allows_delivery: boolean;
    delivery_fee: string | null;
  };
  buyer: User;
  seller: User;
  last_message: string | null;
  unread_count: number;
  buyer_read_count: number;
  seller_read_count: number;
  updated_at: string;
  created_at: string;
}

export interface Message {
  id: number;
  sender: number;
  type: "text" | "image" | "offer";
  text: string;
  created_at: string;
  offer?: ChatOffer | null;
}

export interface ChatOffer {
  id: number;
  price: string;
  original_price: string;
  expires_at: string;
  status: "active" | "accepted" | "expired" | "unavailable";
  order_number: string | null;
  order_status: Order["status"] | null;
}

export interface CatalogMeta {
  price_ceiling: number;
  conditions: { value: string; label: string }[];
  statuses: { value: string; label: string }[];
  sorts: { value: string; label: string }[];
  page_size: number;
}

export interface AvailabilityResponse {
  username?: { value: string; available: boolean; suggestion?: string };
  email?: { value: string; educational: boolean };
}

export interface PasswordPolicy {
  min_length: number;
  guidance: string[];
  rules: { code: string; label: string }[];
}

export interface Transaction {
  id: number;
  amount: string;
  type: "earning" | "withdrawal";
  description: string;
  created_at: string;
}

export const api = {
  register: (payload: RegisterPayload) =>
    request<RegisterResponse>("/api/auth/register/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  sendOtp: (email: string, purpose: "registration" | "password_reset") =>
    request<OtpResponse>("/api/auth/otp/send/", {
      method: "POST",
      body: JSON.stringify({ email, purpose }),
    }),

  verifyOtp: (
    email: string,
    purpose: "registration" | "password_reset",
    code: string,
  ) =>
    request<OtpVerifyResponse>("/api/auth/otp/verify/", {
      method: "POST",
      body: JSON.stringify({ email, purpose, code }),
    }),

  login: (payload: LoginPayload) =>
    request<LoginResponse>("/api/auth/login/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  logout: () =>
    request<{ detail: string }>("/api/auth/logout/", { method: "POST" }),

  me: () => request<{ user: User | null }>("/api/auth/me/"),

  publicProfile: (username: string, signal?: AbortSignal) =>
    request<PublicProfile>(`/api/users/${encodeURIComponent(username)}/`, {
      signal,
    }),

  profile: (signal?: AbortSignal) =>
    request<Profile>("/api/auth/profile/", { signal }),

  updateProfile: (patch: {
    display_name?: string;
    stripe_account_id?: string;
  }) =>
    request<Profile>("/api/auth/profile/", {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  confirmPasswordReset: (payload: {
    ticket: string;
    password: string;
    confirm_password: string;
  }) =>
    request<{ detail: string }>("/api/auth/password-reset/confirm/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getPresignedUrl: (filename: string, contentType: string) =>
    request<{ url: string; key: string }>("/api/storage/presigned-url/", {
      method: "POST",
      body: JSON.stringify({ filename, content_type: contentType }),
    }),

  deleteImage: (key: string) =>
    request<void>("/api/storage/delete/", {
      method: "POST",
      body: JSON.stringify({ key }),
    }),

  products: (filters: ProductFilters, signal?: AbortSignal) => {
    const query = new URLSearchParams(
      Object.entries(filters).filter(([, value]) => Boolean(value)) as [
        string,
        string,
      ][],
    );
    return request<Page<ProductSummary>>(`/api/products/?${query}`, { signal });
  },

  product: (id: string | number, signal?: AbortSignal) =>
    request<Product>(`/api/products/${id}/`, { signal }),

  createProduct: (payload: Partial<Product> | Record<string, unknown>) =>
    request<Product>("/api/products/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateProduct: (
    id: string | number,
    patch: Partial<Product> | Record<string, unknown>,
  ) =>
    request<Product>(`/api/products/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  deleteProduct: (id: string | number) =>
    request<null>(`/api/products/${id}/`, { method: "DELETE" }),

  notifications: () => request<Notification[]>("/api/auth/notifications/"),

  unreadCount: () =>
    request<{ count: number }>("/api/auth/notifications/unread-count/"),

  markNotificationsRead: () =>
    request<{ detail: string }>("/api/auth/notifications/", { method: "POST" }),

  markNotificationRead: (id: number) =>
    request<Notification>(`/api/auth/notifications/${id}/read/`, {
      method: "POST",
    }),

  saved: () => request<SavedEntry[]>("/api/products/saved/"),

  savedCount: () => request<{ count: number }>("/api/products/saved/count/"),

  saveProduct: (productId: number) =>
    request<SavedEntry>("/api/products/saved/", {
      method: "POST",
      body: JSON.stringify({ product_id: productId }),
    }),

  unsaveProduct: (productId: number) =>
    request<null>(`/api/products/saved/${productId}/`, { method: "DELETE" }),

  bulkUnsave: (productIds: number[]) =>
    request<{ removed: number; count: number }>(
      "/api/products/saved/bulk-remove/",
      {
        method: "POST",
        body: JSON.stringify({ product_ids: productIds }),
      },
    ),

  orders: (role?: OrderRole, signal?: AbortSignal) =>
    request<Order[]>(`/api/orders/${role ? `?role=${role}` : ""}`, { signal }),

  order: (number: string, signal?: AbortSignal) =>
    request<Order>(`/api/orders/${number}/`, { signal }),

  completeOrder: (number: string) =>
    request<Order>(`/api/orders/${number}/complete/`, { method: "POST" }),

  rateOrder: (number: string, payload: { score: number; comment?: string }) =>
    request<Order>(`/api/orders/${number}/rate/`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  reserveProduct: (productId: number, isDelivery?: boolean, offerId?: number) =>
    request<Order>("/api/orders/", {
      method: "POST",
      body: JSON.stringify({
        product_id: productId,
        is_delivery: isDelivery ?? null,
        offer_id: offerId,
      }),
    }),

  checkoutSession: (number: string) =>
    request<{ url: string }>(`/api/payments/checkout/${number}/`, {
      method: "POST",
    }),

  connectStripe: () =>
    request<{ url: string }>("/api/payments/connect/", { method: "POST" }),

  disconnectStripe: () =>
    request<null>("/api/payments/connect/", { method: "DELETE" }),

  totpGenerate: (payload?: { user_id?: number; identifier?: string }) =>
    request<TotpGenerateResponse>("/api/totp/generate/", {
      method: "POST",
      body: payload ? JSON.stringify(payload) : "{}",
    }),

  totpVerify: (payload: {
    user_id?: number;
    identifier?: string;
    token: string;
  }) =>
    request<TotpVerifyResponse>("/api/totp/verify/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  totpDisable: () =>
    request<{ detail: string }>("/api/totp/disable/", {
      method: "POST",
    }),

  transactions: () => request<Transaction[]>("/api/payments/transactions/"),

  payout: () =>
    request<{ detail: string }>("/api/payments/payout/", { method: "POST" }),

  cancelOrder: (number: string) =>
    request<Order>(`/api/orders/${number}/cancel/`, { method: "POST" }),

  openOrderCount: () => request<OrderCounts>("/api/orders/open-count/"),

  reports: (signal?: AbortSignal) =>
    request<Report[]>("/api/reports/", { signal }),

  adminOverview: (signal?: AbortSignal) =>
    request<AdminOverview>("/api/admin/overview/", { signal }),

  adminReports: (state: string, signal?: AbortSignal) =>
    request<AdminReport[]>(
      `/api/admin/reports/${state ? `?status=${state}` : ""}`,
      { signal },
    ),

  resolveReport: (
    id: number,
    body: {
      status: string;
      note?: string;
      take_down?: boolean;
      suspend_seller?: boolean;
      refund_amount?: number | string | null;
    },
  ) =>
    request<AdminReport>(`/api/admin/reports/${id}/resolve/`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  adminMembers: (query: string, signal?: AbortSignal) =>
    request<AdminMember[]>(`/api/admin/users/${query}`, { signal }),

  suspendMember: (id: number) =>
    request<AdminMember>(`/api/admin/users/${id}/suspend/`, { method: "POST" }),

  restoreMember: (id: number) =>
    request<AdminMember>(`/api/admin/users/${id}/restore/`, { method: "POST" }),

  adminListings: (query: string, signal?: AbortSignal) =>
    request<AdminListing[]>(`/api/admin/listings/${query}`, { signal }),

  takeDownListing: (id: number) =>
    request<AdminListing>(`/api/admin/listings/${id}/take-down/`, {
      method: "POST",
    }),

  restoreListing: (id: number) =>
    request<AdminListing>(`/api/admin/listings/${id}/restore/`, {
      method: "POST",
    }),

  reportProduct: (body: {
    order_number?: string | null;
    product_id: number;
    reason: string;
    detail?: string;
    order_id?: number | string;
  }) =>
    request<Report>("/api/reports/", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  peerReviewNext: (signal?: AbortSignal) =>
    request<{ ticket: PeerReviewTicket | null }>("/api/peer-review/next/", {
      signal,
    }),

  peerReviewVote: (id: number, decision: "uphold" | "dismiss" | "skip") =>
    request<PeerVoteResult>(`/api/peer-review/${id}/vote/`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    }),

  categories: () => request<Category[]>("/api/products/categories/"),

  catalogMeta: () => request<CatalogMeta>("/api/products/meta/"),

  availability: (
    params: { username?: string; email?: string },
    signal?: AbortSignal,
  ) => {
    const query = new URLSearchParams(
      Object.entries(params).filter(([, value]) => Boolean(value)) as [
        string,
        string,
      ][],
    );
    return request<AvailabilityResponse>(`/api/auth/availability/?${query}`, {
      signal,
    });
  },

  passwordPolicy: () => request<PasswordPolicy>("/api/auth/password-policy/"),

  // Chat
  conversations: () => request<Conversation[]>("/api/messages/"),
  conversation: (id: number) => request<Conversation>(`/api/messages/${id}/`),
  startConversation: (productId: number, buyerId: number) =>
    request<Conversation>("/api/messages/", {
      method: "POST",
      body: JSON.stringify({ product_id: productId, buyer_id: buyerId }),
    }),
  messages: (conversationId: number) =>
    request<Message[]>(`/api/messages/${conversationId}/messages/`),
  unreadMessagesCount: () =>
    request<{ count: number }>("/api/messages/unread-count/"),
  sendMessage: (conversationId: number, text: string) =>
    request<Message>(`/api/messages/${conversationId}/messages/`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
};
