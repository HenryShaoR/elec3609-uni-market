import { useEffect, useState } from "react";
import { useNavigate, useParams, useOutletContext } from "react-router-dom";
import { loadStripe } from "@stripe/stripe-js";
import {
  Elements,
  ElementsConsumer,
  PaymentElement,
} from "@stripe/react-stripe-js";
import { api, ApiError, type User } from "../lib/api";
import { BackLink } from "../components/BackLink";
import { Alert } from "../components/Alert";
import { Button } from "../components/Button";

const stripePromise = loadStripe(
  import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY || "",
);

export function OrderPayment() {
  const { number } = useParams();
  const navigate = useNavigate();
  const [clientSecret, setClientSecret] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const { user, loaded: authLoaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();

  useEffect(() => {
    if (authLoaded && user === null) {
      navigate(`/login?next=/orders/${number}/pay`, { replace: true });
    }
  }, [authLoaded, user, navigate, number]);

  useEffect(() => {
    if (!number || !authLoaded || user === null) return;

    api
      .paymentIntent(number)
      .then((res) => setClientSecret(res.clientSecret))
      .catch((err) => {
        setError(
          err instanceof ApiError
            ? err.message
            : "Could not initialize payment.",
        );
      });
  }, [number, authLoaded, user]);

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-6 px-5 py-8 sm:px-8">
      <BackLink fallback={`/orders/${number}`} />

      {error && <Alert tone="error">{error}</Alert>}

      {!clientSecret && !error && (
        <div className="flex justify-center p-12">
          <div className="size-8 animate-spin rounded-full border-4 border-line border-t-brand" />
        </div>
      )}

      {clientSecret && (
        <Elements
          stripe={stripePromise}
          options={{ clientSecret, appearance: { theme: "night" } }}
        >
          <ElementsConsumer>
            {({ stripe, elements }) => (
              <form
                id="payment-form"
                onSubmit={async (e) => {
                  e.preventDefault();

                  if (!stripe || !elements) {
                    return;
                  }

                  setIsLoading(true);
                  setMessage(null);

                  const { error: stripeError, paymentIntent } =
                    await stripe.confirmPayment({
                      elements,
                      redirect: "if_required",
                    });

                  if (stripeError) {
                    setMessage(
                      stripeError.message || "An unexpected error occurred.",
                    );
                    setIsLoading(false);
                  } else if (
                    paymentIntent &&
                    paymentIntent.status === "succeeded"
                  ) {
                    navigate(`/orders/${number}`);
                  } else {
                    setMessage("Unexpected status: " + paymentIntent?.status);
                    setIsLoading(false);
                  }
                }}
                className="flex w-full animate-rise flex-col gap-2"
              >
                <div className="flex flex-col gap-2">
                  <h3 className="text-xl font-semibold text-ink">
                    Complete Payment
                  </h3>
                  <p className="text-sm text-ink-soft">
                    Enter your payment details below.
                  </p>
                </div>

                <PaymentElement id="payment-element" />

                {message && (
                  <div className="rounded px-3 py-2 text-sm text-flag">
                    {message}
                  </div>
                )}

                <div className="mt-4 flex justify-between gap-3">
                  <Button
                    variant="ghost"
                    type="button"
                    onClick={() => navigate(`/orders/${number}`)}
                    disabled={isLoading}
                  >
                    Cancel
                  </Button>
                  <Button type="submit" loading={isLoading}>
                    Pay Now
                  </Button>
                </div>
              </form>
            )}
          </ElementsConsumer>
        </Elements>
      )}
    </main>
  );
}
