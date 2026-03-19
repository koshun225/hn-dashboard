import Link from "next/link";

export function Header() {
  return (
    <header className="border-b border-[#30363d] bg-[#161b22]">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4">
        <Link href="/" className="text-lg font-bold text-[#f0f6fc]">
          HN Trend Dashboard
        </Link>
        <nav className="flex gap-4">
          <Link href="/" className="text-sm text-[#f0f6fc]/70 hover:text-[#f0f6fc]">
            Dashboard
          </Link>
          <Link href="/explore" className="text-sm text-[#f0f6fc]/70 hover:text-[#f0f6fc]">
            Explore
          </Link>
        </nav>
      </div>
    </header>
  );
}
