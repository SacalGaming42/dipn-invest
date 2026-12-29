import { useEffect, useRef, useState, type ReactNode } from 'react'

interface InfoTipProps {
  children: ReactNode
  hint: string
}

function InfoTip({ children, hint }: InfoTipProps) {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLSpanElement | null>(null)

  useEffect(() => {
    if (!open) return
    function onDocClick(e: MouseEvent) {
      if (!containerRef.current?.contains(e.target as Node)) setOpen(false)
    }
    function onEsc(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    document.addEventListener('keydown', onEsc)
    return () => {
      document.removeEventListener('mousedown', onDocClick)
      document.removeEventListener('keydown', onEsc)
    }
  }, [open])

  return (
    <span className="info-tip" ref={containerRef}>
      {children}
      <button
        type="button"
        className="info-tip__icon"
        aria-label={hint}
        aria-expanded={open}
        onClick={(e) => {
          e.preventDefault()
          setOpen((v) => !v)
        }}
      >
        ?
      </button>
      <span className="info-tip__bubble" role="tooltip">
        {hint}
      </span>
    </span>
  )
}

export default InfoTip
