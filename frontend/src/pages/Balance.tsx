import { useEffect, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { ApiError, api } from "../lib/api";
import type { Transaction, User } from "../lib/api";
import { useToast } from "../contexts/ToastContext";
import { useDocumentTitle } from "../lib/navigation";

export function Balance() {
  const { user, loaded, setUser } = useOutletContext<{
    user: User | null;
    loaded: boolean;
    setUser: (next: User) => void;
  }>();

  useDocumentTitle("Balance & Transactions");

  const [transactions, setTransactions] = useState<Transaction[] | null>(null);
  const [busy, setBusy] = useState(false);
  const { addToast } = useToast();

  useEffect(() => {
    if (loaded && user) {
      api.transactions().then(setTransactions).catch(console.error);
    }
  }, [loaded, user]);

  async function handleTransfer() {
    setBusy(true);
    try {
      const res = await api.payout();
      addToast({ message: res.detail, tone: "success" });
      setUser({ ...user!, balance: "0.00" });
      const newTransactions = await api.transactions();
      setTransactions(newTransactions);
    } catch (error) {
      addToast({
        message: error instanceof ApiError ? error.message : "Payout failed",
        tone: "error",
      });
    } finally {
      setBusy(false);
    }
  }

  if (!loaded) return null;
  if (!user) return null;

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-5 px-5 py-8 sm:px-8">
      <BackLink />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-ink">
          Balance
        </h1>
        <div className="text-2xl font-bold text-brand-dark">
          ${user.balance || "0.00"}
        </div>
      </div>

      <div className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-ink">Transfer Funds</h2>
          <p className="text-sm text-ink-soft">
            Withdraw your available balance to your Stripe account.
          </p>
        </div>
        <Button
          onClick={handleTransfer}
          loading={busy}
          disabled={!user.stripe_account_id || parseFloat(user.balance) <= 0}
        >
          Transfer to Stripe
        </Button>
      </div>
      {!user.stripe_account_id && (
        <p className="text-sm text-warn-dark -mt-2">
          You must connect a Stripe account in your{" "}
          <Link to="/profile" className="font-semibold underline">
            Profile
          </Link>{" "}
          before you can transfer funds.
        </p>
      )}

      <h2 className="mt-4 text-xl font-semibold tracking-tight text-ink">
        Transaction History
      </h2>
      {transactions === null ? (
        <div className="h-40 animate-pulse rounded-2xl border border-line bg-surface" />
      ) : transactions.length === 0 ? (
        <p className="text-ink-soft">No transactions yet.</p>
      ) : (
        <div className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface">
          {transactions.map((t) => (
            <div key={t.id} className="flex items-center justify-between p-4">
              <div>
                <p className="font-medium text-ink">{t.description}</p>
                <p className="text-xs text-ink-soft">
                  {new Date(t.created_at).toLocaleString()}
                </p>
              </div>
              <div
                className={`font-semibold ${parseFloat(t.amount) > 0 ? "text-brand-dark" : "text-ink"}`}
              >
                {parseFloat(t.amount) > 0 ? "+" : ""}
                {t.amount}
              </div>
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
