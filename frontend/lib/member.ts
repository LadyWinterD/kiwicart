/**
 * This phone's household: its family code (sent with every API call) and, if set,
 * the name of the person using it. Saved on this device.
 */
export interface Member {
  code: string;
  /** "" until the person types a name (shown as "added by ...") */
  name: string;
  id: number | null;
}

const KEY = "kiwicart_member";
export const MEMBER_CHANGED = "kiwicart:member-changed";

export function getMember(): Member | null {
  if (typeof window === "undefined") return null;
  try {
    const m = JSON.parse(localStorage.getItem(KEY) ?? "null");
    return m && typeof m.code === "string" && m.code ? { code: m.code, name: m.name ?? "", id: m.id ?? null } : null;
  } catch {
    return null;
  }
}

/** The name saved on this phone (to fill in the join form). */
export function savedName(): string {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "null")?.name ?? "";
  } catch {
    return "";
  }
}

export function setMember(m: Member | null) {
  if (m) localStorage.setItem(KEY, JSON.stringify(m));
  else localStorage.removeItem(KEY);
  window.dispatchEvent(new Event(MEMBER_CHANGED));
}
