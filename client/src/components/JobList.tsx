import React, {useEffect, useMemo, useRef, useState} from "react";
import {flushSync} from "react-dom";
import {focusInView, isNavigationKey} from "../keyboard";
import {Socket} from "socket.io-client";
import {Pause, Play, X} from "lucide-react";
import type {MusicPlayerHandle} from "./AudioPlayer";
import {type Atom, CONTENT_MODE, ProcessingStates} from "../backend/models.ts";
import styles from "./JobList.module.css";
import {BACKEND_URL} from "../backend/backend.ts";
import {
    DEFAULT_LIBRARY_FILTER, LIBRARY_SORT_OPTIONS, readLibrarySort, type LibraryFilter, type LibrarySort,
} from "../playbackState";
import {displayArtwork, displaySource, displayTitle, useScreenshotMode} from "../screenshotMode";

interface JobStatusesProps {
    socket: Socket;
    onMusicSelected: (selection: Atom) => void;
    currentTrackUrl: string | undefined;
    onTogglePlayback: MusicPlayerHandle["togglePlay"];
    onPoolChanged?: (tracks: Atom[]) => void;
    onLibraryChanged?: (tracks: Atom[], ready: boolean) => void;
    filter?: LibraryFilter;
    onFilterChanged?: (filter: LibraryFilter) => void;
}

type SelectedProcessingState = ProcessingStates | "all";
const PAGE_SIZE = 48;
const BACKGROUND_PAGE_SIZE = 512;

interface LibraryPage {
    jobs: Atom[];
    total: number;
    next_offset: number | null;
    scan?: {state: "loading" | "complete" | "failed" | "cancelled"; processed: number; error: string | null};
}

const RETRIABLE_STATES = new Set<ProcessingStates>([
    ProcessingStates.FAILED,
    ProcessingStates.INVALID,
    ProcessingStates.CANCELLED,
]);

function sortJobs(jobs: Atom[], sort: LibrarySort): Atom[] {
    if (sort === "library") return jobs;

    const field = sort === "shortest" || sort === "longest" ? "duration_seconds" : "added_at";
    const direction = sort === "longest" || sort === "newest" ? -1 : 1;
    const sortKey = (job: Atom) => {
        const value = job[field];
        return value != null && Number.isFinite(value) ? direction * value : Infinity;
    };
    return jobs.sort((left, right) => {
        const a = sortKey(left);
        const b = sortKey(right);
        return a === b ? 0 : a - b;
    });
}

function adjacentIndex(key: string, index: number, columns: number): number | undefined {
    switch (key) {
        case "ArrowLeft": return index % columns === 0 ? undefined : index - 1;
        case "ArrowRight": return (index + 1) % columns === 0 ? undefined : index + 1;
        case "ArrowUp": return index - columns;
        case "ArrowDown": return index + columns;
    }
}

const SongCard = React.memo(({job, onSelect, onTogglePlayback, onRetry, active, onFocus, onNavigate}: {
    job: Atom;
    onSelect: (job: Atom) => void;
    onTogglePlayback?: MusicPlayerHandle["togglePlay"];
    onRetry: () => void;
    active: boolean;
    onFocus: () => void;
    onNavigate: (event: React.KeyboardEvent<HTMLDivElement>) => void;
}) => {
    const screenshotMode = useScreenshotMode();
    const cardRef = useRef<HTMLDivElement>(null);
    const [thumbnailVisible, setThumbnailVisible] = useState(false);
    const [cue, setCue] = useState<"pause" | "intro" | "play">();

    // Drop an unfinished animation when playback moves to another tile.
    if (cue && !onTogglePlayback) setCue(undefined);

    useEffect(() => {
        const el = cardRef.current;
        if (!el) return;
        const observer = new IntersectionObserver(
            ([entry]) => {
                if (entry.isIntersecting) {
                    setThumbnailVisible(true);
                    observer.disconnect();
                }
            },
            {rootMargin: "300px"},
        );
        observer.observe(el);
        return () => observer.disconnect();
    }, []);

    const thumbnail = thumbnailVisible || screenshotMode ? displayArtwork(job, screenshotMode) : undefined;

    const status = job.status.toLowerCase();
    const statusLabel = status.charAt(0).toUpperCase() + status.slice(1);
    const statusClass = styles[status] ?? "";

    const activate = async () => {
        if (job.status !== ProcessingStates.FINISHED || job.content_type !== CONTENT_MODE.AUDIO) return;
        if (!onTogglePlayback) {
            onSelect(job);
            setCue("play");
            return;
        }
        setCue(undefined);
        const action = await onTogglePlayback();
        if (action) setCue(action === "play" ? "intro" : "pause");
    };

    const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
        if (event.target !== event.currentTarget || !isNavigationKey(event.nativeEvent)) return;
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            if (!event.repeat) void activate();
            return;
        }
        onNavigate(event);
    };

    return (
        <div
            ref={cardRef}
            role="button"
            data-library-card=""
            tabIndex={active ? 0 : -1}
            onFocus={onFocus}
            className={`${styles.card} ${statusClass} ${onTogglePlayback ? styles.playing : ""}`}
            onClick={activate}
            onKeyDown={handleKeyDown}
        >
            <div className={styles.thumbnail} style={{backgroundImage: thumbnail ? `url("${thumbnail}")` : undefined}} />
            {cue && <span key={cue} aria-hidden="true"
                data-playback-cue={cue === "play" ? "play" : "pause"}
                className={`${styles.playbackCue} ${cue === "intro" ? styles.cueIntro : ""}`}
                onAnimationEnd={() => setCue(cue === "intro" ? "play" : undefined)}>
                {cue === "play" ? <Play fill="currentColor"/> : <Pause fill="currentColor"/>}
            </span>}
            <div className={styles.cardContent}>
                <div className={styles.cardHeader}>
                    <span className={styles.contentType}>
                        {job.content_type === CONTENT_MODE.AUDIO ? "Track" : job.content_type}
                    </span>
                    <span className={styles.statusChip}>{statusLabel}</span>
                </div>
                <h3 className={styles.jobName}>{displayTitle(job, screenshotMode) || "Untitled"}</h3>
                <p className={styles.jobUrl}>{displaySource(job, screenshotMode)}</p>
                {job.status === ProcessingStates.FAILED && (
                    <details
                        className={styles.errorDetails}
                        onClick={(event) => event.stopPropagation()}
                        onKeyDown={(event) => event.stopPropagation()}
                    >
                        <summary tabIndex={active ? 0 : -1}>Error details</summary>
                        <pre>{screenshotMode ? "Demo download could not be completed. Try again later."
                            : job.error_message || "Error details were not recorded. Retry this download to capture the reason."}</pre>
                    </details>
                )}
                {RETRIABLE_STATES.has(job.status) && (
                    <button
                        className={styles.retryButton}
                        tabIndex={active ? 0 : -1}
                        disabled={screenshotMode}
                        onClick={(e) => { e.stopPropagation(); onRetry(); }}
                        aria-label="Retry download"
                    >
                        Retry
                    </button>
                )}
            </div>
        </div>
    );
});

export const JobList = ({
                            socket,
                            onMusicSelected,
                            currentTrackUrl,
                            onTogglePlayback,
                            onPoolChanged,
                            onLibraryChanged,
                            filter,
                            onFilterChanged,
                        }: JobStatusesProps) => {
    const screenshotMode = useScreenshotMode();
    const [jobs, setJobs] = useState<Array<Atom>>([]);
    const [loading, setLoading] = useState(true);
    const [scanning, setScanning] = useState(false);
    const [scanFailed, setScanFailed] = useState(false);
    const [total, setTotal] = useState(0);
    const [loadError, setLoadError] = useState("");
    const [reloadKey, setReloadKey] = useState(0);
    const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
    const [localStatus, setLocalStatus] =
        useState<SelectedProcessingState>(DEFAULT_LIBRARY_FILTER.status);
    const [localSearch, setLocalSearch] = useState(DEFAULT_LIBRARY_FILTER.search);
    const [localSort, setLocalSort] = useState(DEFAULT_LIBRARY_FILTER.sort);
    const searchInputRef = useRef<HTMLInputElement>(null);
    const gridRef = useRef<HTMLDivElement>(null);
    const [focusedId, setFocusedId] = useState<string>();
    const selectedJobProcessingState = filter?.status ?? localStatus;
    const searchQuery = filter?.search ?? localSearch;
    const sort = filter?.sort ?? localSort;

    useEffect(() => {
        setVisibleCount(PAGE_SIZE);
        setFocusedId(undefined);
    }, [searchQuery, selectedJobProcessingState, sort]);

    useEffect(() => {
        const handleSlash = (event: KeyboardEvent) => {
            if (event.key !== "/" || !isNavigationKey(event)) return;
            const target = event.target;
            if (!(target instanceof HTMLElement) || target.isContentEditable) return;
            if (target !== document.body && target.parentElement !== gridRef.current) return;
            const input = searchInputRef.current;
            if (!input || input.disabled || input.closest("[inert]") || !input.getClientRects().length) return;
            event.preventDefault();
            input.focus();
            input.select();
        };
        document.addEventListener("keydown", handleSlash);
        return () => document.removeEventListener("keydown", handleSlash);
    }, []);

    useEffect(() => {
        let controller: AbortController;
        let nextPageTimer: ReturnType<typeof setTimeout>;
        const updates = new Map<string, Atom>();
        const handleUpdate = (data: Atom) => {
            updates.set(data.id, data);
            setJobs((previous) => previous.some((job) => job.id === data.id)
                ? previous.map((job) => job.id === data.id ? {...job, ...data} : job)
                : [data, ...previous]);
        };
        const requestData = () => {
            controller?.abort();
            clearTimeout(nextPageTimer);
            controller = new AbortController();
            const {signal} = controller;
            const received = new Map<string, Atom>();
            updates.clear();
            setLoading(true);
            setLoadError("");

            let pollDelay = 75;
            const loadPage = async (offset: number) => {
                try {
                    const limit = offset === 0 ? PAGE_SIZE : BACKGROUND_PAGE_SIZE;
                    const response = await fetch(`${BACKEND_URL}/library?offset=${offset}&limit=${limit}`, {signal});
                    if (!response.ok) throw new Error(`Library request failed (${response.status})`);
                    const page: LibraryPage = await response.json();
                    if (signal.aborted) return;
                    const scanActive = page.scan?.state === "loading";
                    setScanning(scanActive);
                    setScanFailed(page.scan?.state === "failed");
                    for (const job of page.jobs) received.set(job.id, job);
                    // Live status changes take precedence over an in-flight page.
                    for (const [id, job] of updates) received.set(id, {...received.get(id), ...job});
                    const snapshot = [...received.values()];
                    setJobs((previous) => {
                        if (page.next_offset === null) return snapshot;
                        const merged = new Map(previous.map((job) => [job.id, job]));
                        for (const job of snapshot) merged.set(job.id, job);
                        return [...merged.values()];
                    });
                    setTotal(page.total);
                    const nextOffset = page.next_offset;
                    if (nextOffset === null && scanActive) {
                        nextPageTimer = setTimeout(() => void loadPage(offset + page.jobs.length), pollDelay);
                        pollDelay = Math.min(500, pollDelay * 2);
                    } else if (nextOffset === null) {
                        setLoading(false);
                        if (page.scan?.state === "failed") {
                            setLoadError(page.scan.error || "Could not finish preparing your library.");
                        }
                        socket.emit("request_statistics");
                    } else {
                        void loadPage(nextOffset);
                    }
                } catch (error) {
                    if (signal.aborted) return;
                    console.error("Library loading failed:", error);
                    setLoadError("Could not finish loading the library. Your loaded tracks are still available.");
                    setLoading(false);
                }
            };
            void loadPage(0);
        };

        socket.on("atom_update_status", handleUpdate);
        socket.on("connect", requestData);
        requestData();

        return () => {
            controller.abort();
            clearTimeout(nextPageTimer);
            socket.off("atom_update_status", handleUpdate);
            socket.off("connect", requestData);
        };
    }, [socket, reloadKey]);

    const filterJobs = (
        jobs: Array<Atom>,
        processingState: SelectedProcessingState,
        query: string
    ) => {
        const tokens = query.trim().split(/\s+/).filter(Boolean);
        return jobs.filter((job) => {
            if (processingState !== "all" && job.status !== processingState) return false;
            if (!tokens.length) return true;
            const title = job.content_name?.toLowerCase() ?? "";
            const artist = job.artist?.toLowerCase() ?? "";
            const url = job.url.toLowerCase();
            return tokens.every(token => title.includes(token) || artist.includes(token) || url.includes(token));
        });
    };

    const updateSearch = (search: string) => {
        setLocalSearch(search);
        onFilterChanged?.({search, status: selectedJobProcessingState, sort});
    };

    const handleFilterChange = (event: React.ChangeEvent<HTMLSelectElement>) => {
        const status = event.target.value as SelectedProcessingState;
        setLocalStatus(status);
        onFilterChanged?.({search: searchQuery, status, sort});
    };

    const handleSortChange = (event: React.ChangeEvent<HTMLSelectElement>) => {
        const sort = readLibrarySort(event.target.value);
        setLocalSort(sort);
        onFilterChanged?.({search: searchQuery, status: selectedJobProcessingState, sort});
    };

    const handleRetry = async (job: Atom) => {
        if (screenshotMode) return;
        try {
            await fetch(`${BACKEND_URL}/jobs/${job.id}/retry`, {method: "POST"});
        } catch (error) {
            console.error("Retry failed:", error);
        }
    };

    const filteredJobs = useMemo(() => sortJobs(filterJobs(
        jobs,
        selectedJobProcessingState,
        searchQuery.toLowerCase()
    ), sort), [jobs, selectedJobProcessingState, searchQuery, sort]);
    const playablePool = useMemo(() => filteredJobs.filter(
        (job) => job.status === ProcessingStates.FINISHED && job.content_type === CONTENT_MODE.AUDIO,
    ), [filteredJobs]);

    const visibleJobs = filteredJobs.slice(0, visibleCount);
    const activeId = visibleJobs.some(job => job.id === focusedId) ? focusedId : visibleJobs[0]?.id;

    const focusCard = (index: number) => {
        if (index >= visibleCount) {
            flushSync(() => setVisibleCount(count => count + PAGE_SIZE));
        }
        const card = gridRef.current?.children[index];
        if (card instanceof HTMLElement) focusInView(card);
    };

    const handleSearchKey = (event: React.KeyboardEvent<HTMLInputElement>) => {
        if (!isNavigationKey(event.nativeEvent)) return;
        if (event.key === "Escape" && searchQuery) {
            event.preventDefault();
            updateSearch("");
        } else if (event.key === "ArrowDown" && visibleJobs.length) {
            event.preventDefault();
            focusCard(0);
        }
    };

    const navigate = (event: React.KeyboardEvent<HTMLDivElement>, index: number) => {
        const grid = gridRef.current;
        const input = searchInputRef.current;
        if (!grid || !input) return;
        if (!event.key.startsWith("Arrow")) return;
        const columns = getComputedStyle(grid).gridTemplateColumns.split(" ").length;
        const next = adjacentIndex(event.key, index, columns);
        event.preventDefault();
        if (next === undefined || next >= filteredJobs.length) {
            if (event.key === "ArrowRight") {
                focusInView(document.querySelector<HTMLElement>('#queue-tracks [tabindex="0"]'));
            }
            return;
        }
        if (next < 0) input.focus();
        else focusCard(next);
    };

    useEffect(() => {
        onPoolChanged?.(playablePool);
    }, [onPoolChanged, playablePool]);

    useEffect(() => {
        onLibraryChanged?.(jobs.filter(job => job.status === ProcessingStates.FINISHED
            && job.content_type === CONTENT_MODE.AUDIO), !loading);
    }, [jobs, loading, onLibraryChanged]);

    const emptyStateMessage = searchQuery
        ? "No matches yet. Try different keywords or clear the filters."
        : selectedJobProcessingState === ProcessingStates.FINISHED
            ? "Downloading is quiet. Finished tracks will land here once processed."
            : "Queue something new and we will list it right away.";

    return (
        <div className={styles.container}>
            <div className={styles.header}>
                <div>
                    <h2 className={styles.title}>Library</h2>
                    <p className={styles.caption}>
                        Click a track to play. Click it again to pause or resume.
                    </p>
                </div>
                <div className={styles.filterControls}>
                    <label className={styles.filterCluster}>
                        <span className={styles.filterLabel}>Sort</span>
                        <select value={sort} onChange={handleSortChange} className={styles.filterSelect}>
                            {LIBRARY_SORT_OPTIONS.map(({value, label}) => (
                                <option key={value} value={value}>{label}</option>
                            ))}
                        </select>
                    </label>
                    <label className={styles.filterCluster}>
                        <span className={styles.filterLabel}>Status</span>
                        <select
                            id="statusFilter"
                            value={selectedJobProcessingState}
                            onChange={handleFilterChange}
                            className={styles.filterSelect}
                        >
                            <option value="all">All</option>
                            {Object.values(ProcessingStates).map((state) => (
                                <option key={state} value={state}>{state}</option>
                            ))}
                        </select>
                    </label>
                </div>
            </div>
            <div className={styles.searchRow}>
                <div className={styles.searchField}>
                    <input
                        ref={searchInputRef}
                        type="text"
                        placeholder="Search by title, artist or URL"
                        value={screenshotMode ? "" : searchQuery}
                        disabled={screenshotMode}
                        onChange={event => updateSearch(event.target.value)}
                        onKeyDown={handleSearchKey}
                        className={styles.searchInput}
                        aria-label="Search tracks"
                    />
                    {!screenshotMode && searchQuery && <button type="button" className={styles.clearSearch}
                        aria-label="Clear search" title="Clear search" onClick={() => {
                            updateSearch("");
                            searchInputRef.current?.focus();
                        }}><X size={18} aria-hidden="true"/></button>}
                </div>
                {!screenshotMode && <div className={styles.keyHint}>
                    <span><kbd>/</kbd> Search</span>
                    <span><kbd>Esc</kbd> Clear</span>
                    <span><kbd>↓</kbd> Browse</span>
                    <span><kbd>← ↑ ↓ →</kbd> Move</span>
                    <span><kbd>Enter</kbd> Play / pause</span>
                    <span><kbd>Q</kbd> Queue</span>
                </div>}
            </div>
            {loading && (
                <p className={styles.loadingText} role="status">
                    {scanning ? `Preparing your library in the background… ${total} ${total === 1 ? "track" : "tracks"} available. You can keep using the app.` :
                        jobs.length === 0 ? "Loading your first tracks…" :
                        `Loading library… ${jobs.length} of ${Math.max(total, jobs.length)} tracks available. You can already browse and play.`}
                </p>
            )}
            {loadError && (
                <div role="alert">
                    <p>{screenshotMode ? "Could not finish loading the demo library." : loadError}</p>
                    {!scanFailed && <button className={styles.filterSelect} onClick={() => setReloadKey((key) => key + 1)}>Retry loading</button>}
                </div>
            )}
            <div className={styles.gridContainer} ref={gridRef}>
                {loading && jobs.length === 0 ? (
                    Array.from({length: 6}, (_, index) => (
                        <div key={index} className={styles.skeletonCard} aria-hidden="true">
                            <span /><span /><span />
                        </div>
                    ))
                ) : filteredJobs.length === 0 && !loadError ? (
                    <div className={styles.emptyState}>
                        <span className={styles.emptyGlow} aria-hidden="true" />
                        <h3>{loading ? "Looking for matching tracks…" : "Nothing here just yet"}</h3>
                        <p>{loading ? "More tracks are still loading. Matches will appear here as they arrive." : emptyStateMessage}</p>
                    </div>
                ) : (
                    visibleJobs.map((job, index) => (
                        <SongCard
                            key={job.id}
                            job={job}
                            active={job.id === activeId}
                            onFocus={() => setFocusedId(job.id)}
                            onNavigate={event => navigate(event, index)}
                            onSelect={onMusicSelected}
                            onTogglePlayback={currentTrackUrl === job.url ? onTogglePlayback : undefined}
                            onRetry={() => handleRetry(job)}
                        />
                    ))
                )}
            </div>
            {filteredJobs.length > 0 && (
                <div className={styles.listFooter}>
                    <p className={styles.loadingText}>
                        Showing {Math.min(visibleCount, filteredJobs.length)} of {filteredJobs.length} matching tracks{loading ? " loaded so far" : ""}
                    </p>
                    {visibleCount < filteredJobs.length && (
                        <button className={styles.filterSelect} onClick={() => setVisibleCount((count) => count + PAGE_SIZE)}>
                            Show more tracks
                        </button>
                    )}
                </div>
            )}
        </div>
    );
};

export default JobList;
