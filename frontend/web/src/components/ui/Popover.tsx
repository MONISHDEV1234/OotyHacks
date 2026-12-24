import { useEffect, useRef, useState, type ReactNode } from 'react';

/** A button that opens a small panel under it. Escape, a click elsewhere, or the button again closes it. */
export function Popover({ button, children, className = 'btn', align = 'right-0' }: { button: ReactNode; children: ReactNode; className?: string; align?: string }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    // the browser's own select lists open in the top layer: a click there must not close the panel
    const away = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); root.current?.querySelector('button')?.focus(); } };
    document.addEventListener('pointerdown', away);
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', key); };
  }, [open]);
  return (
    <div ref={root} className="relative">
      <button type="button" className={className} aria-expanded={open} onClick={() => setOpen((o) => !o)}>{button}</button>
      {open && <div className={`pop rise absolute top-[calc(100%+.5rem)] z-30 w-72 max-w-[calc(100vw-2.5rem)] p-4 ${align}`} style={{ animationDuration: '.18s' }}>{children}</div>}
    </div>
  );
}
