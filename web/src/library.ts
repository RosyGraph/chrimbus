export type Entry = {
  name: string;
  status?: string;
  load: (signal: AbortSignal) => Promise<unknown>;
} & ({ source: "repo" | "local" } | { source: "shared"; id: number });

async function readJSON(url: string, signal: AbortSignal) {
  const response = await fetch(url, { signal });
  if (!response.ok)
    throw new Error(`Could not load animation data (HTTP ${response.status})`);
  return response.json();
}

// Import asset URLs, not parsed frames. Even a tiny, valid show should stay
// out of the initial bundle. Newly committed JSON appears on the next build.
const files = import.meta.glob<string>("./examples/*.json", {
  query: "?url&no-inline",
  import: "default",
  eager: true,
});

export const examples: Entry[] = Object.entries(files)
  .map(([path, url]): Entry => ({
    source: "repo",
    name: path.slice("./examples/".length, -".json".length),
    load: (signal: AbortSignal) => readJSON(url, signal),
  }))
  .sort((a, b) => a.name.localeCompare(b.name, "en", { numeric: true }));

export const galleryURL = import.meta.env.VITE_CHRIMBUS_GALLERY_URL?.replace(
  /\/$/,
  "",
);

interface Page {
  items: { id: number; claimed: boolean }[];
  next?: number;
}

// A link can point to an older submission outside the loaded pages.
export function submission(id: number, claimed?: boolean): Entry {
  return {
    source: "shared",
    id,
    name: `Submission #${id}`,
    status: claimed === undefined ? undefined : claimed ? "Claimed" : "Queued",
    load: (signal) => readJSON(`${galleryURL}/${id}`, signal),
  };
}

export function initialEntry(params: URLSearchParams): Entry | undefined {
  const name = params.get("animation");
  const id = params.get("submission");
  if (id !== null) {
    if (
      !galleryURL ||
      name !== null ||
      !/^[1-9]\d*$/.test(id) ||
      !Number.isSafeInteger(Number(id))
    )
      return undefined;
    return submission(Number(id));
  }
  if (name !== null) return examples.find((entry) => entry.name === name);
  return (
    examples.find((entry) => entry.name === "v0-twinkly_snow") ?? examples[0]
  );
}

export async function submissions(signal: AbortSignal, before?: number) {
  const suffix = before ? `?before=${before}` : "";
  const page: Page = await readJSON(galleryURL + suffix, signal);
  return {
    entries: page.items.map(({ id, claimed }) => submission(id, claimed)),
    next: page.next,
  };
}
