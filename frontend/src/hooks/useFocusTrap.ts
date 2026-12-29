import { useEffect, useRef, type RefObject } from 'react'

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(', ')

function getFocusable(container: HTMLElement): HTMLElement[] {
  return Array.from(
    container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
  ).filter((el) => el.getClientRects().length > 0)
}

/**
 * Traps keyboard focus inside `ref` while `active` is true.
 *
 * - Moves focus to the first focusable element when activated (unless focus
 *   is already inside the container).
 * - Tab / Shift+Tab cycle within the container instead of escaping it.
 * - Escape calls `onClose` (if provided).
 * - When deactivated/unmounted, focus is restored to whatever element had it
 *   before the trap engaged (e.g. the button that opened the dialog).
 */
export function useFocusTrap(
  ref: RefObject<HTMLElement | null>,
  active: boolean,
  onClose?: () => void,
) {
  // Keep the latest onClose without re-binding listeners on every render.
  const onCloseRef = useRef(onClose)
  useEffect(() => {
    onCloseRef.current = onClose
  })

  useEffect(() => {
    if (!active) return
    const container = ref.current
    if (!container) return

    const previouslyFocused =
      document.activeElement instanceof HTMLElement ? document.activeElement : null

    if (!container.contains(document.activeElement)) {
      const first = getFocusable(container)[0]
      if (first) {
        first.focus()
      } else {
        container.tabIndex = -1
        container.focus()
      }
    }

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.stopPropagation()
        onCloseRef.current?.()
        return
      }
      if (e.key !== 'Tab') return

      const focusables = getFocusable(container!)
      if (focusables.length === 0) {
        e.preventDefault()
        return
      }
      const first = focusables[0]
      const last = focusables[focusables.length - 1]
      const current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null
      const inside = current !== null && container!.contains(current)

      if (e.shiftKey) {
        if (!inside || current === first) {
          e.preventDefault()
          last.focus()
        }
      } else if (!inside || current === last) {
        e.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', onKeyDown, true)
    return () => {
      document.removeEventListener('keydown', onKeyDown, true)
      previouslyFocused?.focus()
    }
  }, [ref, active])
}

export default useFocusTrap
