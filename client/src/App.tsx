import {lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState} from "react";
import type {VisualizerPlayback} from './visualizer/audio';
import "./App.css";
import styles from "./App.module.css";
import URLInput from "./components/URLInput.tsx";
import MusicPlayer, {type MusicPlayerHandle} from "./components/AudioPlayer.tsx";
import ArtworkView from "./components/ArtworkView.tsx";
import PlaybackQueue from "./components/PlaybackQueue";
import {displayArtist, displayArtwork, displayTitle, ScreenshotModeContext, useScreenshotController} from "./screenshotMode";
import type {Atom} from "./backend/models.ts";
import JobOverview from "./components/JobOverview.tsx";
import JobList from "./components/JobList.tsx";
import SyncPanel from "./components/SyncPanel.tsx";
import Diagnostics from "./components/Diagnostics.tsx";
import {BACKEND_URL} from "./backend/backend.ts";
import {io} from "socket.io-client";
import {useMusicQueue} from "./useMusicQueue";
import {isNavigationKey} from "./keyboard";
import {DEFAULT_LIBRARY_FILTER} from "./playbackState";

const socket = io(BACKEND_URL);
const SidebarVisualizer = lazy(() => import('./visualizer/SidebarVisualizer'));

function App() {
    const screenshot = useScreenshotController();
    const screenshotMode = screenshot.enabled;
    const appShellRef = useRef<HTMLDivElement>(null);
    const dockRef = useRef<HTMLDivElement>(null);
    const playerRef = useRef<MusicPlayerHandle>(null);
    const [artworkExpanded, setArtworkExpanded] = useState(false);
    const closeArtwork = useCallback(() => setArtworkExpanded(false), []);
    const [trackColor, setTrackColor] = useState("#4a4a4a");
    const [playback, setPlayback] = useState<VisualizerPlayback | null>(null);
    const syncDialogRef = useRef<HTMLDialogElement>(null);
    const [showDiagnostics, setShowDiagnostics] = useState(window.location.hash === "#diagnostics");
    useEffect(() => {
        const onHashChange = () => {
            const diagnostics = window.location.hash === "#diagnostics";
            setShowDiagnostics(diagnostics);
            if (diagnostics) closeArtwork();
        };
        window.addEventListener("hashchange", onHashChange);
        return () => window.removeEventListener("hashchange", onHashChange);
    }, [closeArtwork]);
    const [pool, setPool] = useState<Atom[]>([]);
    const [library, setLibrary] = useState<Atom[]>([]);
    const [libraryReady, setLibraryReady] = useState(false);
    const onLibraryChanged = useCallback((tracks: Atom[], ready: boolean) => {
        setLibrary(tracks);
        setLibraryReady(ready);
    }, []);
    const [queueOpen, setQueueOpen] = useState(false);
    useEffect(() => {
        const toggleQueue = (event: KeyboardEvent) => {
            if (event.key.toLowerCase() !== "q" || event.repeat || !isNavigationKey(event)) return;
            const target = event.target;
            if (!(target instanceof HTMLElement) || target.isContentEditable
                || target.closest('input, textarea, select, summary, [role="textbox"], [role="slider"]')) return;
            event.preventDefault();
            setQueueOpen(open => !open);
        };
        document.addEventListener("keydown", toggleQueue);
        return () => document.removeEventListener("keydown", toggleQueue);
    }, []);
    const queue = useMusicQueue(pool, library, libraryReady, screenshotMode);
    const {currentTrack} = queue;
    const trackTitle = displayTitle(currentTrack, screenshotMode);
    const trackArtist = displayArtist(currentTrack, screenshotMode);
    const [isConnected, setIsConnected] = useState<boolean>(socket.connected);
    const [desktopMessage, setDesktopMessage] = useState<string | undefined>(undefined);

    useLayoutEffect(() => {
        const dock = dockRef.current;
        if (!dock) return;
        const updateDockHeight = () => {
            appShellRef.current?.style.setProperty("--player-dock-height", `${dock.getBoundingClientRect().height}px`);
        };
        updateDockHeight();
        const observer = new ResizeObserver(updateDockHeight);
        observer.observe(dock);
        return () => observer.disconnect();
    }, []);

    useEffect(() => {
        const handleConnect = () => setIsConnected(true);
        const handleDisconnect = () => setIsConnected(false);
        socket.on("connect", handleConnect);
        socket.on("disconnect", handleDisconnect);
        return () => {
            socket.off("connect", handleConnect);
            socket.off("disconnect", handleDisconnect);
        };
    }, []);

    const closeDiagnostics = () => {
        if (window.location.hash === "#diagnostics") window.location.hash = "";
        setShowDiagnostics(false);
    };

    const returnToLibrary = () => {
        closeDiagnostics();
        closeArtwork();
        setQueueOpen(false);
        if (queue.filter.search !== DEFAULT_LIBRARY_FILTER.search || queue.filter.status !== DEFAULT_LIBRARY_FILTER.status) {
            queue.setFilter({...DEFAULT_LIBRARY_FILTER, sort: queue.filter.sort});
        }
        window.scrollTo(0, 0);
    };

    const quitApplication = async () => {
        const token = document.querySelector<HTMLMetaElement>('meta[name="twitch-spy-shutdown-token"]')?.content;
        if (!token || token.startsWith("__TWITCH_SPY_")) return;
        await fetch(`${BACKEND_URL}/shutdown`, {
            method: "POST",
            headers: {"X-Twitch-Spy-Shutdown": token},
        });
        window.close();
    };

    const openMusicDirectory = async () => {
        const token = document.querySelector<HTMLMetaElement>('meta[name="twitch-spy-shutdown-token"]')?.content;
        try {
            const response = await fetch(`${BACKEND_URL}/open-music-directory`, {
                method: "POST",
                headers: token && !token.startsWith("__TWITCH_SPY_")
                    ? {"X-Twitch-Spy-Shutdown": token}
                    : {},
            });
            if (!response.ok) {
                const data = await response.json().catch(() => ({}));
                setDesktopMessage(data.error ?? `Could not open music folder (HTTP ${response.status})`);
                return;
            }
            setDesktopMessage("Music folder opened.");
        } catch (error) {
            setDesktopMessage(`Could not open music folder: ${String(error)}`);
        }
    };

    return (
        <ScreenshotModeContext.Provider value={screenshotMode}>
        <div ref={appShellRef} className={`${styles.appShell} ${queueOpen ? styles.queueOpen : ""}`}>
            <aside className={styles.sidebar}>
                <div className={styles.brand}>
                    <div className={styles.brandTop}>
                        <span className={styles.badge}>yt-dlp</span>
                        <span
                            className={`${styles.statusDot} ${isConnected ? styles.dotOnline : styles.dotOffline}`}
                            title={isConnected ? "Backend connected" : "Backend disconnected"}
                        />
                    </div>
                    <h1 className={styles.appTitle}>
                        <button type="button" className={styles.homeButton} onClick={returnToLibrary}
                            aria-label="twitch-spy home" title="Back to library">twitch-spy</button>
                    </h1>
                    <p className={styles.appSubtitle}>music library</p>
                    <div className={styles.desktopActions}>
                        <button type="button" className={styles.desktopButton} onClick={() => { closeArtwork(); window.location.hash = "diagnostics"; setShowDiagnostics(true); }}>Health and logs</button>
                        <button type="button" disabled={screenshotMode} className={styles.desktopButton} onClick={openMusicDirectory}>Open music folder</button>
                        <button type="button" disabled={screenshotMode} className={styles.desktopButton} onClick={quitApplication}>Quit application</button>
                    </div>
                    {!screenshotMode && desktopMessage && <p className={styles.desktopMessage}>{desktopMessage}</p>}
                </div>

                <div className={styles.sidebarSection}>
                    <span className={styles.sectionLabel}>Download</span>
                    <URLInput socket={socket} />
                </div>

                <div className={styles.sidebarSection}>
                    <span className={styles.sectionLabel}>Queue</span>
                    <JobOverview socket={socket} />
                </div>

                <div className={styles.visualizerSlot}>
                    <Suspense fallback={<p>Loading visualizer...</p>}>
                        <SidebarVisualizer trackColor={trackColor} playback={playback} title={trackTitle} artist={trackArtist}
                            repeatMode={queue.repeatMode} onRepeatModeChange={queue.cycleRepeatMode}/>
                    </Suspense>
                </div>

                <div className={`${styles.sidebarSection} ${styles.syncSection}`}>
                    <button type="button" disabled={screenshotMode} className={styles.syncButton}
                        onClick={() => syncDialogRef.current?.showModal()}>
                        Sync to device
                    </button>
                </div>
            </aside>

            <dialog ref={syncDialogRef} className={styles.syncDialog} aria-labelledby="sync-title">
                <div className={styles.syncDialogHeader}>
                    <h2 id="sync-title">Sync to device</h2>
                    <button type="button" className={styles.desktopButton}
                        onClick={() => syncDialogRef.current?.close()}>Close</button>
                </div>
                {!screenshotMode && <SyncPanel socket={socket} />}
            </dialog>

            <main className={styles.mainContent}>
                {showDiagnostics && <Diagnostics
                    onScreenshotToggle={() => { syncDialogRef.current?.close(); screenshot.toggle(); }}
                    onClose={closeDiagnostics} />}
                <div className={artworkExpanded ? styles.libraryHidden : undefined} inert={artworkExpanded}>
                    <JobList
                        socket={socket}
                        onMusicSelected={queue.selectTrack}
                        onTogglePlayback={async () => playerRef.current?.togglePlay()}
                        onPoolChanged={setPool}
                        onLibraryChanged={onLibraryChanged}
                        filter={queue.filter} onFilterChanged={queue.setFilter}
                        currentTrackUrl={currentTrack?.url}
                    />
                </div>
                {artworkExpanded && <ArtworkView artwork={displayArtwork(currentTrack, screenshotMode)}
                    title={trackTitle} artist={trackArtist} color={trackColor} onClose={closeArtwork}/>}
            </main>

            {queueOpen && <PlaybackQueue currentTrack={currentTrack} history={queue.history}
                upcoming={queue.upcoming} shuffle={queue.shuffle} autoplay={queue.autoplay}
                repeatMode={queue.repeatMode} currentPosition={queue.position}
                loading={!libraryReady} onJump={queue.jumpTo} onClose={() => setQueueOpen(false)}/>}

            <div ref={dockRef} className={styles.nowPlayingDock}>
                <MusicPlayer ref={playerRef} onTrackColorChange={setTrackColor} entry={currentTrack} onPlaybackReady={setPlayback}
                    artworkExpanded={artworkExpanded} onArtworkToggle={() => setArtworkExpanded(value => !value)}
                    autoplay={queue.autoplay} onAutoplayChange={queue.toggleAutoplay}
                    repeatMode={queue.repeatMode} onRepeatModeChange={queue.cycleRepeatMode}
                    loopCurrentTrack={queue.loopCurrentTrack} onTrackEnded={queue.onTrackEnded}
                    shuffle={queue.shuffle} onShuffleChange={queue.toggleShuffle}
                    onNext={queue.next} onPrevious={queue.previous}
                    queueOpen={queueOpen} onQueueToggle={() => setQueueOpen(value => !value)}
                    canNext={queue.canNext} canPrevious={queue.canPrevious} poolSize={pool.length}/>
            </div>
        </div>
        </ScreenshotModeContext.Provider>
    );
}

export default App;
