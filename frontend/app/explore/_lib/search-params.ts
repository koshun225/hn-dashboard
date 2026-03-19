import { parseAsString, parseAsInteger } from "nuqs";

const CURRENT_YEAR = new Date().getFullYear();

export const searchParsers = {
  keywords: parseAsString.withDefault(""),
  start_year: parseAsInteger.withDefault(2010),
  end_year: parseAsInteger.withDefault(CURRENT_YEAR),
  granularity: parseAsString.withDefault("yearly"),
};
