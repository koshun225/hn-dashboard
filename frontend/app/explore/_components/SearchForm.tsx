"use client";

import { useQueryStates, parseAsString, parseAsInteger } from "nuqs";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";

const CURRENT_YEAR = new Date().getFullYear();

const parsers = {
  keyword1: parseAsString.withDefault(""),
  keyword2: parseAsString.withDefault(""),
  keyword3: parseAsString.withDefault(""),
  keyword4: parseAsString.withDefault(""),
  keyword5: parseAsString.withDefault(""),
  start_year: parseAsInteger.withDefault(2010),
  end_year: parseAsInteger.withDefault(CURRENT_YEAR),
  granularity: parseAsString.withDefault("yearly"),
};

export function SearchForm() {
  const [params, setParams] = useQueryStates(parsers, { shallow: false });

  const keywordFields = [
    { key: "keyword1" as const, label: "Keyword 1" },
    { key: "keyword2" as const, label: "Keyword 2" },
    { key: "keyword3" as const, label: "Keyword 3" },
    { key: "keyword4" as const, label: "Keyword 4" },
    { key: "keyword5" as const, label: "Keyword 5" },
  ];

  return (
    <div className="rounded-lg border border-[#30363d] bg-[#161b22] p-4 space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {keywordFields.map(({ key, label }) => (
          <div key={key} className="space-y-1">
            <label className="text-xs text-[#f0f6fc]/50">{label}</label>
            <Input
              type="text"
              placeholder={label}
              value={params[key]}
              onChange={(e) => setParams({ [key]: e.target.value || null })}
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
