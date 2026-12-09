export const escapeHTML = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
export const formatNumber = (value) =>
  new Intl.NumberFormat("en").format(value);
export function parseSSE(buffer) {
  const frames = buffer.replace(/\r\n/g, "\n").split("\n\n");
  const remainder = frames.pop();
  const events = frames.flatMap((frame) => {
    const data = frame
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trim())
      .join("\n");
    return data ? [data === "[DONE]" ? null : JSON.parse(data)] : [];
  });
  return { events, remainder };
}
