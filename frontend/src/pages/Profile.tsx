import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import QRCode from "qrcode";
import { Alert } from "../components/Alert";
import { Avatar } from "../components/Avatar";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { CodeInput } from "../components/CodeInput";
import { Modal } from "../components/Modal";
import { RatingSummary } from "../components/RatingSummary";
import { ApiError, api } from "../lib/api";
import type {
  Profile as ProfileData,
  TotpGenerateResponse,
  TotpStatusResponse,
  User,
} from "../lib/api";
import { loginPath, useDocumentTitle } from "../lib/navigation";
import { memberFor } from "../lib/profile";
import { useToast } from "../contexts/ToastContext";
import { ImageContainer } from "../components/ImageContainer";

export function Profile() {
  const navigate = useNavigate();
  const { user, loaded, setUser } = useOutletContext<{
    user: User | null;
    loaded: boolean;
    setUser: (next: User) => void;
  }>();

  useDocumentTitle("Your profile");

  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const { addToast } = useToast();
  const [busy, setBusy] = useState(false);
  const nameInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editing) nameInput.current?.focus();
  }, [editing]);

  useEffect(() => {
    if (loaded && user === null) {
      navigate(loginPath(window.location.pathname), { replace: true });
    }
  }, [loaded, user, navigate]);

  useEffect(() => {
    const controller = new AbortController();
    api
      .profile(controller.signal)
      .then(setProfile)
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status !== 403)
          addToast({ message: error.message, tone: "error" });
      });
    return () => controller.abort();
  }, [addToast]);

  async function saveName() {
    setBusy(true);
    try {
      const next = await api.updateProfile({ display_name: draft.trim() });
      setProfile(next);
      setUser(next.user);
      setEditing(false);
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError
            ? error.message
            : "Could not save your display name.",
        tone: "error",
      });
    } finally {
      setBusy(false);
    }
  }

  async function connectStripe() {
    setBusy(true);
    try {
      const { url } = await api.connectStripe();
      window.location.href = url;
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError
            ? error.message
            : "Could not connect to Stripe.",
        tone: "error",
      });
      setBusy(false);
    }
  }
  async function disconnectStripe() {
    setBusy(true);
    try {
      await api.disconnectStripe();
      if (me) {
        const nextUser = { ...me, stripe_account_id: "" };
        setUser(nextUser);
        if (profile) setProfile({ ...profile, user: nextUser });
      }
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError
            ? error.message
            : "Could not disconnect Stripe.",
        tone: "error",
      });
    } finally {
      setBusy(false);
    }
  }

  const [totpStatus, setTotpStatus] = useState<TotpStatusResponse | null>(null);
  const [totpLoading, setTotpLoading] = useState(false);
  const [setupModalOpen, setSetupModalOpen] = useState(false);
  const [setupData, setSetupData] = useState<TotpGenerateResponse | null>(null);
  const [verifyCode, setVerifyCode] = useState("");
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [confirmDisableOpen, setConfirmDisableOpen] = useState(false);

  const qrCode = useMemo(() => {
    if (!setupData?.otpauth_url) return null;
    let qrCodeUrl = null;
    QRCode.toDataURL(
      setupData.otpauth_url,
      {
        errorCorrectionLevel: "L",
        margin: 0.5,
        width: 300,
        color: {
          dark: "#000000",
          light: "#ffffff",
        },
      },
      (error, url) => {
        if (error) {
          addToast({ message: error.message, tone: "error" });
        } else {
          qrCodeUrl = url;
        }
      },
    );
    return qrCodeUrl;
  }, [setupData, addToast]);

  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    api
      .totpStatus(user.id, controller.signal)
      .then(setTotpStatus)
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status !== 403) {
          // Non-blocking
        }
      });
    return () => controller.abort();
  }, [user]);

  async function startTotpSetup() {
    setTotpLoading(true);
    setVerifyError(null);
    setVerifyCode("");
    try {
      const data = await api.totpGenerate();
      setSetupData(data);
      setSetupModalOpen(true);
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError
            ? error.message
            : "Could not initialize TOTP setup.",
        tone: "error",
      });
    } finally {
      setTotpLoading(false);
    }
  }

  async function handleVerifyTotp(codeToVerify?: string) {
    const code = (codeToVerify ?? verifyCode).trim();
    if (code.length !== 6 || !me) return;
    setVerifying(true);
    setVerifyError(null);
    try {
      await api.totpVerify({ user_id: me.id, token: code });
      addToast({
        message: "Two-factor authentication (TOTP) enabled successfully!",
        tone: "success",
      });
      setTotpStatus({
        user_id: me.id,
        has_totp: true,
        is_confirmed: true,
        last_used_at: new Date().toISOString(),
      });
      setSetupModalOpen(false);
      setSetupData(null);
    } catch (error) {
      if (error instanceof ApiError) {
        setVerifyError(error.fields.token?.[0] || error.message);
      } else {
        setVerifyError(
          "Verification failed. Please check your code and try again.",
        );
      }
    } finally {
      setVerifying(false);
    }
  }

  async function disableTotp() {
    setTotpLoading(true);
    try {
      await api.totpDisable();
      addToast({
        message: "Two-factor authentication (TOTP) disabled.",
        tone: "success",
      });
      if (me) {
        setTotpStatus({
          user_id: me.id,
          has_totp: false,
          is_confirmed: false,
          last_used_at: null,
        });
      }
      setConfirmDisableOpen(false);
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError
            ? error.message
            : "Could not disable two-factor authentication.",
        tone: "error",
      });
    } finally {
      setTotpLoading(false);
    }
  }

  const me = profile?.user ?? user;

  return (
    <>
      <main className="mx-auto flex max-w-2xl flex-col gap-5 px-5 py-8 sm:px-8">
        <BackLink />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Your profile
          </h1>
          {me !== null && (
            <Link to="/orders?tab=products">
              <Button variant="ghost">My Products</Button>
            </Link>
          )}
        </div>

        {profile === null || me === null ? (
          <>
            <div className="h-28 animate-pulse rounded-2xl border border-line bg-surface" />
            <div className="h-56 animate-pulse rounded-2xl border border-line bg-surface" />
          </>
        ) : (
          <>
            <section className="flex animate-rise items-center gap-4 rounded-2xl border border-line bg-surface p-5">
              <Avatar name={me.display_name || me.username} size="lg" />
              <div className="flex min-w-0 flex-col gap-1">
                <span className="truncate text-lg font-semibold tracking-tight text-ink">
                  {me.display_name || me.username}
                </span>
                <span className="text-sm text-ink-soft">@{me.username}</span>
                {profile.rating_average === null ? (
                  <span className="text-xs leading-relaxed text-ink-faint">
                    No ratings yet — buyers can rate you once a sale completes.
                  </span>
                ) : (
                  <RatingSummary
                    score={profile.rating_average}
                    count={profile.rating_count}
                    size="md"
                  />
                )}
              </div>
            </section>

            <dl className="animate-rise divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface text-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <dt className="shrink-0 text-ink-soft">Display name</dt>
                <dd className="flex min-w-0 flex-1 items-center justify-end gap-2">
                  <span
                    className={`truncate font-medium text-ink transition-opacity duration-200 ease-soft ${editing ? "opacity-0" : "opacity-100 delay-150"
                      }`}
                  >
                    {me.display_name || "\u2014"}
                  </span>

                  <div
                    className={`relative h-9 shrink-0 overflow-hidden transition-[width] duration-250 ease-swift ${editing ? "w-40 sm:w-56" : "w-0"
                      }`}
                  >
                    <input
                      ref={nameInput}
                      value={draft}
                      maxLength={60}
                      onChange={(event) => setDraft(event.target.value)}
                      placeholder={me.username}
                      aria-label="Display name"
                      tabIndex={editing ? 0 : -1}
                      className="absolute inset-y-0 right-0 w-40 rounded-lg border border-line bg-paper px-2.5 text-sm text-ink transition-[border-color,box-shadow] duration-200 focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)] focus:outline-none sm:w-56"
                    />
                  </div>

                  <div
                    className={`relative h-10.5 shrink-0 transition-[width] duration-250 ease-swift ${editing ? "w-38" : "w-15"
                      }`}
                  >
                    <div
                      className={`absolute inset-y-0 right-0 flex items-center whitespace-nowrap transition-opacity duration-200 ease-soft ${editing
                        ? "pointer-events-none opacity-0"
                        : "opacity-100 delay-150"
                        }`}
                    >
                      <Button
                        variant="ghost"
                        tabIndex={editing ? -1 : 0}
                        onClick={() => {
                          setDraft(me.display_name);
                          setEditing(true);
                        }}
                      >
                        Edit
                      </Button>
                    </div>

                    <div
                      className={`absolute inset-y-0 right-0 flex items-center gap-2 whitespace-nowrap transition-opacity duration-200 ease-soft ${editing
                        ? "opacity-100 delay-150"
                        : "pointer-events-none opacity-0"
                        }`}
                    >
                      <Button
                        variant="ghost"
                        tabIndex={editing ? 0 : -1}
                        onClick={() => setEditing(false)}
                        disabled={busy}
                      >
                        Cancel
                      </Button>
                      <Button
                        loading={busy}
                        tabIndex={editing ? 0 : -1}
                        onClick={saveName}
                      >
                        Save
                      </Button>
                    </div>
                  </div>
                </dd>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <dt className="shrink-0 text-ink-soft">Stripe Account ID</dt>
                <dd className="flex min-w-0 flex-1 items-center justify-end gap-4">
                  <span className="truncate font-medium text-ink">
                    {me.stripe_account_id || "Not connected"}
                  </span>
                  <Button
                    variant="ghost"
                    onClick={
                      me.stripe_account_id ? disconnectStripe : connectStripe
                    }
                    loading={busy}
                  >
                    {me.stripe_account_id ? "Disconnect" : "Connect"}
                  </Button>
                </dd>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <dt className="shrink-0 text-ink-soft">MFA</dt>
                <dd className="flex min-w-0 flex-1 items-center justify-end gap-4">
                  <span className="truncate font-medium text-ink">
                    {totpStatus === null ? (
                      <span className="text-xs text-ink-faint">
                        Checking...
                      </span>
                    ) : totpStatus.is_confirmed ? (
                      <span className="inline-flex items-center gap-1.5 rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">
                        <span className="size-1.5 rounded-full bg-emerald-500" />
                        Enabled
                      </span>
                    ) : (
                      <span className="text-ink-soft">Not enabled</span>
                    )}
                  </span>
                  <Button
                    variant="ghost"
                    onClick={
                      totpStatus?.is_confirmed
                        ? () => setConfirmDisableOpen(true)
                        : startTotpSetup
                    }
                    loading={totpLoading}
                  >
                    {totpStatus?.is_confirmed ? "Disable" : "Enable"}
                  </Button>
                </dd>
              </div>

              <Row label="Username">@{me.username}</Row>
              <Row label="Educational email">
                <span className="flex items-center gap-2">
                  {me.email}
                  <span className="rounded-md bg-brand-tint px-1.5 py-0.5 text-[11px] font-semibold text-brand-dark">
                    Verified
                  </span>
                </span>
              </Row>
              <Row label="Member for">{memberFor(profile.date_joined)}</Row>
              <Row label="Items sold">{profile.sold_count}</Row>
              <Row label="Can trade">{me.can_trade ? "Yes" : "Suspended"}</Row>
              <Row label="Reports you sent">
                <Link
                  to="/reports"
                  className="font-medium text-brand-dark underline underline-offset-4 transition-opacity duration-200 hover:opacity-70"
                >
                  View
                </Link>
              </Row>
            </dl>
          </>
        )}
      </main>

      {setupModalOpen && setupData && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/20 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md animate-rise rounded-2xl border border-line bg-paper p-6 shadow-2xl">
            <div className="flex items-start gap-3">
              <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand-tint text-brand-dark">
                <ShieldCheck className="size-5" />
              </div>
              <div className="flex flex-col gap-0.5">
                <h3 className="text-lg font-semibold tracking-tight text-ink">
                  Set up Two-Factor Authentication
                </h3>
                <p className="text-xs text-ink-soft">
                  Setup 2FA using any standard TOTP authenticator app.
                </p>
              </div>
            </div>

            {verifyError && (
              <div className="mt-4">
                <Alert tone="error">{verifyError}</Alert>
              </div>
            )}

            <div className="mt-5 flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <span className="text-xs font-medium text-ink-soft">
                  1. Use your authenticator app to scan the QR code
                </span>
                <ImageContainer
                  alt="TOTP QR Code"
                  src={qrCode}
                  className="w-48 h-48 mx-auto"
                />
              </div>

              <div className="flex flex-col gap-2">
                <span className="text-xs font-medium text-ink-soft">
                  2. Enter the 6-digit code from your app
                </span>
                <div className="flex justify-center py-1">
                  <CodeInput
                    value={verifyCode}
                    onChange={(val) => {
                      setVerifyCode(val);
                      setVerifyError(null);
                    }}
                    onComplete={(val) => handleVerifyTotp(val)}
                    disabled={verifying}
                    autoFocus
                  />
                </div>
              </div>
            </div>

            <div className="mt-6 flex items-center justify-end gap-3 border-t border-line/60 pt-4">
              <Button
                variant="ghost"
                type="button"
                onClick={() => {
                  setSetupModalOpen(false);
                  setSetupData(null);
                }}
                disabled={verifying}
              >
                Cancel
              </Button>
              <Button
                type="button"
                onClick={() => handleVerifyTotp()}
                loading={verifying}
                disabled={verifyCode.length !== 6}
              >
                Verify & Enable
              </Button>
            </div>
          </div>
        </div>
      )}

      {confirmDisableOpen && (
        <Modal
          title="Disable Two-Factor Authentication"
          content="Are you sure you want to disable TOTP two-factor authentication? Your account will no longer be protected by 2FA on login."
          footer={
            <>
              <Button
                variant="ghost"
                type="button"
                onClick={() => setConfirmDisableOpen(false)}
                disabled={totpLoading}
              >
                Cancel
              </Button>
              <Button
                variant="danger"
                type="button"
                onClick={disableTotp}
                loading={totpLoading}
              >
                Disable
              </Button>
            </>
          }
        />
      )}
    </>
  );
}

function Row({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 px-4 py-3">
      <dt className="shrink-0 text-ink-soft">{label}</dt>
      <dd className="text-right font-medium text-ink">{children}</dd>
    </div>
  );
}
