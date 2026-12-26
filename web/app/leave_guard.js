import { useEffect } from "react";

export const mayLeave = (isChanged) => !isChanged || window.confirm("You have changes that are not saved. Leave without saving?");

// For closing the tab or loading another page: the browser asks with its own words.
export function useCloseGuard(isChanged) {
  useEffect(() => {
    if (!isChanged) return;
    const onClose = (event) => event.preventDefault();
    window.addEventListener("beforeunload", onClose);
    return () => window.removeEventListener("beforeunload", onClose);
  }, [isChanged]);
}
