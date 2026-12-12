import Link from "next/link";
import { FileQuestion } from "lucide-react";
import { Button, Card, CardContent } from "@/components/ui";

export default function NotFound() {
  return (
    <Card>
      <CardContent className="flex flex-col items-center gap-3 p-12 text-center">
        <FileQuestion className="h-9 w-9 text-[var(--foreground-subtle)]" />
        <h1 className="type-h2">Page not found</h1>
        <p className="type-small max-w-md text-[var(--foreground-muted)]">
          The requested clinical route does not exist or is not yet available.
        </p>
        <div className="mt-2 flex gap-2.5">
          <Button asChild variant="primary" size="sm">
            <Link href="/">Return to overview</Link>
          </Button>
          <Button asChild variant="secondary" size="sm">
            <Link href="/patients">View patients</Link>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
