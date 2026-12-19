import { createContext, useContext } from "react";
import type { Handler } from "./types";

export const HandlerContext = createContext<Handler | null>(null);

/** Return the handler who is signed in. */
export function useHandler() {
  const handler = useContext(HandlerContext);
  if (!handler) throw new Error("This page is only for a signed-in handler");
  return handler;
}
