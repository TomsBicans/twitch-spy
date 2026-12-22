export function isNavigationKey(event: KeyboardEvent): boolean {
    return !event.defaultPrevented && !event.isComposing && event.keyCode !== 229
        && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey
        && !document.fullscreenElement && !document.querySelector('dialog[open], [role="dialog"]');
}

export function focusInView(element: HTMLElement | null): void {
    if (!element) return;
    element.focus({preventScroll: true});
    element.scrollIntoView({block: "nearest"});
}
