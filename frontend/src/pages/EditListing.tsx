import { Link, useParams } from "react-router-dom";
import { Button } from "../components/Button";
import { useDocumentTitle } from "../lib/navigation";

export function EditListing() {
  useDocumentTitle("Edit listing");

  const { id } = useParams();
  return (
    <>
      {" "}
      <main className="mx-auto max-w-lg px-5 py-20 text-center sm:px-8">
        <h1 className="animate-rise text-2xl font-semibold tracking-tight text-ink">
          Editing is not built yet
        </h1>
        <p className="mt-3 animate-rise text-sm leading-relaxed text-ink-soft [animation-delay:0.06s]">
          The create and edit form is the next screen on the list. Status
          changes and deleting already work from the listing page.
        </p>
        <Link
          to={`/products/${id}`}
          className="mt-7 inline-block animate-rise [animation-delay:0.12s]"
        >
          <Button>Back to the listing</Button>
        </Link>
      </main>
    </>
  );
}
