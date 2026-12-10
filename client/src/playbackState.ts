import {ProcessingStates} from "./backend/models";

export const LIBRARY_SORT_OPTIONS = [
    {value: "newest", label: "Newest added"},
    {value: "oldest", label: "Oldest added"},
    {value: "shortest", label: "Shortest first"},
    {value: "longest", label: "Longest first"},
    {value: "library", label: "Library order"},
] as const;

export type LibrarySort = (typeof LIBRARY_SORT_OPTIONS)[number]["value"];

export interface LibraryFilter {
    search: string;
    status: ProcessingStates | "all";
    sort: LibrarySort;
}

export const DEFAULT_LIBRARY_FILTER: LibraryFilter = {search: "", status: ProcessingStates.FINISHED, sort: "newest"};

export function readLibrarySort(value: string | null): LibrarySort {
    return LIBRARY_SORT_OPTIONS.find(option => option.value === value)?.value ?? DEFAULT_LIBRARY_FILTER.sort;
}

export type RepeatMode = "off" | "queue" | "track";

export const REPEAT_LABELS: Record<RepeatMode, string> = {
    off: "Repeat off", queue: "Repeat queue", track: "Repeat track",
};

interface PlaybackState extends LibraryFilter {
    autoplay: boolean;
    repeat: RepeatMode;
    shuffle: boolean;
    seed: number;
    anchor: string;
    track: string;
    position: number;
    start: number;
}

function integer(value: string | null, fallback: number): number {
    if (value === null || value.trim() === "") return fallback;
    const parsed = Number(value);
    return Number.isSafeInteger(parsed) && Math.abs(parsed) <= 1_000_000_000 ? parsed : fallback;
}

export function readPlaybackState(): PlaybackState {
    const params = new URLSearchParams(window.location.search);
    const status = params.get("status");
    const repeat = params.get("repeat");
    const position = integer(params.get("position"), 0);
    const track = params.get("track") ?? "";
    // Playback bookmarks created before sorting used library order.
    const sort = params.get("sort") ?? (track ? "library" : null);
    return {
        autoplay: params.get("autoplay") === "1",
        repeat: repeat === "queue" || repeat === "track" ? repeat : "off",
        shuffle: params.get("shuffle") === "1",
        seed: integer(params.get("seed"), 1 + crypto.getRandomValues(new Uint32Array(1))[0] % 999_999_999),
        anchor: params.get("anchor") ?? track,
        track, position,
        start: Math.min(integer(params.get("from"), 0), position),
        search: params.get("q") ?? DEFAULT_LIBRARY_FILTER.search,
        status: status === "all" || Object.values(ProcessingStates).includes(status as ProcessingStates)
            ? status as LibraryFilter["status"] : DEFAULT_LIBRARY_FILTER.status,
        sort: readLibrarySort(sort),
    };
}

export function writePlaybackState(state: PlaybackState): void {
    const url = new URL(window.location.href);
    const values = {
        autoplay: state.autoplay ? "1" : "0", shuffle: state.shuffle ? "1" : "0",
        repeat: state.repeat === "off" ? "" : state.repeat,
        seed: String(state.seed), track: state.track, anchor: state.anchor,
        position: state.track ? String(state.position) : "",
        from: state.start ? String(state.start) : "", q: state.search,
        status: state.status === DEFAULT_LIBRARY_FILTER.status ? "" : state.status,
        sort: state.sort === DEFAULT_LIBRARY_FILTER.sort && !state.track ? "" : state.sort,
    };
    for (const [key, value] of Object.entries(values)) {
        if (value) url.searchParams.set(key, value);
        else url.searchParams.delete(key);
    }
    if (url.href !== window.location.href) window.history.replaceState(window.history.state, "", url);
}
