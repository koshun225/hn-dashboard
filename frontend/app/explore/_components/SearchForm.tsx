"use client";

import { useQueryStates } from "nuqs";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { searchParsers } from "../_lib/search-params";

const CURRENT_YEAR = new Date().getFullYear();

const KEYWORD_LABELS = [
  "Keyword 1",
  "Keyword 2",
  "Keyword 3",
  "Keyword 4",
  "Keyword 5",
];

export function SearchForm() {
  const [params, setParams] = useQueryStates(searchParsers, { shallow: false });

  // Split the single comma-separated string into an array of 5 slots
  const keywordSlots = (() => {
    const parts = params.keywords.split(",").map((k) => k.trim());
    const slots: string[] = [];
    for (let i = 0; i < 5; i++) {
      slots.push(parts[i] ?? "");
    }
    return slots;
  })();

  function handleKeywordChange(index: number, value: string) {
    const updated = [...keywordSlots];
    updated[index] = value;
    // Collapse to a comma-separated string, dropping trailing empty slots
    const joined = updated
      .map((k) => k.trim())
      .join(",")
      .replace(/,+$/, "");
    setParams({ keywords: joined || null });
  }

  return (
    <div className="rounded-lg border border-[#30363d] bg-[#161b22] p-4 space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {KEYWORD_LABELS.map((label, idx) => (
          <div key={label} className="space-y-1">
            <label className="text-xs text-[#f0f6fc]/50">{label}</label>
            <Input
              type="text"
              placeholder={label}
              value={keywordSlots[idx]}
              onChange={(e) => handleKeywordChange(idx, e.target.value)}
            />
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-end gap-4">
        <div className="space-y-1">
          <label className="text-xs text-[#f0f6fc]/50">Start Year</label>
          <Input
            type="number"
            className="w-28"
            value={params.start_year}
            min={2006}
            max={CURRENT_YEAR}
            onChange={(e) =>
              setParams({ start_year: e.target.value ? Number(e.target.value) : null })
            }
          />
        </div>

        <div className="space-y-1">
          <label className="text-xs text-[#f0f6fc]/50">End Year</label>
          <Input
            type="number"
            className="w-28"
            value={params.end_year}
            min={2006}
            max={CURRENT_YEAR}
            onChange={(e) =>
              setParams({ end_year: e.target.value ? Number(e.target.value) : null })
            }
          />
        </div>

        <div className="space-y-1">
          <label className="text-xs text-[#f0f6fc]/50">Granularity</label>
          <div className="flex rounded-lg overflow-hidden border border-[#30363d]">
            <Button
              variant={params.granularity === "yearly" ? "default" : "ghost"}
              size="sm"
              className="rounded-none"
              onClick={() => setParams({ granularity: "yearly" })}
            >
              Yearly
            </Button>
            <Button
              variant={params.granularity === "monthly" ? "default" : "ghost"}
              size="sm"
              className="rounded-none border-l border-[#30363d]"
              onClick={() => setParams({ granularity: "monthly" })}
            >
              Monthly
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
