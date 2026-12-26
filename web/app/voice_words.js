// The words on the screen while the user talks with Genie. lines: the chat since the talk began. partial: what the user is saying right now.

export function myWords(lines, partial) {
  return partial || (lines.findLast((line) => line.role === "user")?.text ?? "");
}

// For the "Show text" button: her answer to the user's last words
export function herWords(lines) {
  const after = lines.slice(lines.findLastIndex((line) => line.role === "user") + 1);
  return after.filter((line) => ["assistant", "error"].includes(line.role)).map((line) => line.text).join("\n");
}

// The only two notes on this screen. The browser's own voice service (backup) cannot always hear the user while Genie speaks.
export function voiceNote(status) {
  if (status?.state === "listening") return status.text;
  return status?.state === "speaking" && status.backup ? "Tap Genie to stop her" : "";
}
