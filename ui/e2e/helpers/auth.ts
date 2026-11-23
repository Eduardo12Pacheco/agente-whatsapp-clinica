import { fileURLToPath } from "node:url";

export type Role = "recepcion" | "clinician" | "admin";

/** Storage-state file written by global setup for each demo role. */
export function statePathFor(role: Role): string {
  return fileURLToPath(new URL(`../.auth/${role}.json`, import.meta.url));
}

export const AUTH_STATE = {
  recepcion: statePathFor("recepcion"),
  clinician: statePathFor("clinician"),
  admin: statePathFor("admin"),
} as const;
