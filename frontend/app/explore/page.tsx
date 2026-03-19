import { Suspense } from "react";
import type { Metadata } from "next";
import { SearchForm } from "./_components/SearchForm";
import { SearchResults } from "./_components/SearchResults";
import { Skeleton } from "@/components/ui/skeleton";

type Props = { searchParams: Promise<{ keywords?: string }> };

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const params = await searchParams;
  const kw = params.keywords;
  const title = kw ? `${kw} trend on Hacker News` : "Explore HN Trends";
  return { title, openGraph: { title } };
}

export default function ExplorePage() {
  return (
    <main className="mx-auto max-w-7xl px-4 py-6 space-y-6">
      <h1 className="text-2xl font-bold">Explore Trends</h1>
      <Suspense fallback={<Skeleton className="h-40 w-full" />}>
        <SearchForm />
      </Suspense>
      <Suspense fallback={<Skeleton className="h-96 w-full" />}>
        <SearchResults />
      </Suspense>
    </main>
  );
}
