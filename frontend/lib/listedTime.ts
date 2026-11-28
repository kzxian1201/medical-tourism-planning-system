// frontend/lib/listedTime.ts
// Readable flight times without inventing a time zone.
// The contract types departure_time / arrival_time as plain strings, and the flight search
// returns wall-clock values such as "2026-12-01T08:00" with no offset. Nothing says which
// zone they are in, so this never converts: it only reformats a bare local date-time
// ("YYYY-MM-DDTHH:MM" with optional seconds) as text. Any other shape (an offset, "Z",
// a placeholder such as "TBD") is returned unchanged.
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const BARE_LOCAL = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?$/;

export function formatListedTime(value: string | null | undefined): string {
  if (typeof value !== 'string') return value ?? '';
  const m = BARE_LOCAL.exec(value.trim());
  if (!m) return value;
  const [, y, mo, d, hh, mm] = m;
  const month = MONTHS[Number(mo) - 1];
  const day = Number(d);
  if (!month || day < 1 || day > 31 || Number(hh) > 23 || Number(mm) > 59) return value;
  return `${day} ${month} ${y}, ${hh}:${mm}`;
}

/** True when the value was reformatted, so the page can say the zone is not stated. */
export const isBareLocalTime = (value: string | null | undefined): boolean =>
  typeof value === 'string' && formatListedTime(value) !== value;
