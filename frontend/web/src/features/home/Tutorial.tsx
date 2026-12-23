import { ArrowRight, ChevronLeft, GraduationCap, Keyboard, LayoutGrid, Play, Search, X } from 'lucide-react';
import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { GROUPS } from '@/app/pages';
import { BUCKET, BUCKETS } from '@/lib/buckets';

// each page of the tour is framed in its own colour; the colours are tokens, never raw values
const FRAME = ['var(--color-brand-700)', 'var(--color-bucket-unfamiliar)', 'var(--color-bucket-ambiguous)', 'var(--color-plane)'];
const START = ['/feed', '/discover', '/inbox', '/analyze'];
const pages = GROUPS.flatMap((g) => g.pages);

/** A short tour of how to get around, in a small window over a blurred page. Opened from the landing page. */
export function Tutorial() {
  const { t } = useTranslation();
  const dialog = useRef<HTMLDialogElement>(null);
  const [step, setStep] = useState(0);
  const last = FRAME.length - 1;
  // start on the main button (not the close button), and keep focus inside when Next turns into Done
  const primary = () => dialog.current?.querySelector<HTMLElement>('[data-primary]')?.focus();
  const open = () => { setStep(0); dialog.current?.showModal(); primary(); };
  useEffect(() => { if (dialog.current?.open && !dialog.current.contains(document.activeElement)) primary(); }, [step]);
  const close = () => dialog.current?.close();
  const keys = (e: KeyboardEvent) => {
    if (e.key === 'ArrowRight') setStep((s) => Math.min(s + 1, last));
    else if (e.key === 'ArrowLeft') setStep((s) => Math.max(s - 1, 0));
  };

  const body: ReactNode[] = [
    <>
      <p>{t('tutorial.p1.body')}</p>
      <ul className="mt-4 grid grid-cols-2 gap-2">
        {BUCKETS.map((b) => {
          const Icon = BUCKET[b].icon;
          return (
            <li key={b} className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/[.03] px-2.5 py-2">
              <Icon size={15} aria-hidden style={{ color: BUCKET[b].light }} className="shrink-0" />{t(BUCKET[b].labelKey)}
            </li>
          );
        })}
      </ul>
      <p className="mt-4">{t('tutorial.p1.next')}</p>
    </>,
    <ul className="space-y-3.5">
      {([[LayoutGrid, 'tutorial.p2.menus'], [ArrowRight, 'tutorial.p2.logo'], [Search, 'tutorial.p2.search'], [Keyboard, 'tutorial.p2.keys']] as const).map(([Icon, key]) => (
        <li key={key} className="flex gap-3"><Icon size={16} aria-hidden className="mt-0.5 shrink-0 opacity-70" /><span>{t(key)}</span></li>
      ))}
    </ul>,
    <>
      <p>{t('tutorial.p3.body')}</p>
      <ul className="mt-3 space-y-1">
        {START.map((to) => pages.find((p) => p.to === to)).filter((p) => !!p).map((p) => (
          <li key={p.to}>
            <Link to={p.to} viewTransition onClick={close} className="press group flex items-start gap-3 rounded-lg px-2.5 py-2 hover:bg-white/[.06]">
              <p.icon size={16} aria-hidden className="mt-0.5 shrink-0 opacity-70" />
              <span className="min-w-0 flex-1"><span className="block font-medium">{t(p.label)}</span><span className="block text-[13px] opacity-75">{t(p.blurb)}</span></span>
              <ArrowRight size={14} aria-hidden className="mt-1 shrink-0 opacity-40 transition-transform duration-200 group-hover:translate-x-0.5 group-hover:opacity-100" />
            </Link>
          </li>
        ))}
      </ul>
    </>,
    <div className="space-y-3">
      <p>{t('tutorial.p4.open')}</p>
      <p>{t('tutorial.p4.trust')}</p>
      <p>{t('tutorial.p4.demo')}</p>
      <Link to="/observations?story=1" viewTransition onClick={close} className="btn !mt-4 !px-3.5 !py-1.5"><Play size={13} aria-hidden />{t('tutorial.demo')}</Link>
    </div>,
  ];
  const titles = [t('tutorial.p1.title'), t('tutorial.p2.title'), t('tutorial.p3.title'), t('tutorial.p4.title')];

  return (
    <>
      {/* a faint green glow so it is found without shouting; the label shows from 900 px up, the icon alone below */}
      <button type="button" onClick={open} aria-label={t('tutorial.open')}
        className="btn rise h-9 !border-brand-700/30 !px-2.5 !shadow-[0_0_18px_-6px_color-mix(in_oklab,var(--color-brand-700)_55%,transparent),inset_0_1px_0_rgb(255_255_255/.06)] hover:!border-brand-700/50 min-[900px]:!px-3.5"
        style={{ '--i': 2 } as CSSProperties}>
        <GraduationCap size={15} aria-hidden className="text-brand-300" /><span className="hidden min-[900px]:inline">{t('tutorial.open')}</span>
      </button>
      <dialog ref={dialog} aria-labelledby="tutorial-title" onKeyDown={keys} onClick={(e) => { if (e.target === dialog.current) close(); }}
        className="stamp m-auto w-[min(27rem,calc(100vw-2rem))] max-w-none overflow-visible rounded-2xl border-2 bg-transparent p-0 text-ink-1 outline outline-1 outline-white/10 transition-[border-color,box-shadow] duration-500 backdrop:bg-plane/45 backdrop:backdrop-blur-md"
        style={{ borderColor: FRAME[step], boxShadow: `0 24px 90px -24px ${FRAME[step]}` }}>
        <div className="rounded-[14px] bg-surface-1/95 p-6 backdrop-blur-xl">
          <div className="flex items-center justify-between">
            <p className="font-mono text-[11px] uppercase tracking-[0.08em]">{t('tutorial.step', { n: step + 1, total: FRAME.length })}</p>
            <button type="button" onClick={close} className="press -mr-2 rounded-md p-1.5 opacity-70 hover:bg-white/[.06] hover:opacity-100" aria-label={t('tutorial.close')}><X size={16} /></button>
          </div>
          <div key={step} className="rise" style={{ animationDuration: '.3s' } as CSSProperties}>
            <h2 id="tutorial-title" className="mt-2 text-xl font-semibold tracking-[-0.02em]">{titles[step]}</h2>
            <div className="mt-3 min-h-[23.5rem] text-[14px] leading-relaxed sm:min-h-[18.5rem]">{body[step]}</div>
          </div>
          <div className="mt-6 flex items-center gap-3">
            <div className="flex flex-1 items-center gap-1.5" aria-label={t('tutorial.pages')} role="group">
              {FRAME.map((c, i) => (
                <button key={c} type="button" aria-current={i === step ? 'step' : undefined} aria-label={titles[i]} onClick={() => setStep(i)}
                  className={`h-1.5 rounded-full ring-1 ring-white/20 transition-all duration-300 ${i === step ? 'w-6' : 'w-1.5 opacity-60 hover:opacity-100'}`} style={{ background: c }} />
              ))}
            </div>
            {step > 0 && <button type="button" onClick={() => setStep(step - 1)} className="btn !px-3 !py-1.5"><ChevronLeft size={14} aria-hidden />{t('tutorial.back')}</button>}
            {step < last
              ? <button type="button" data-primary onClick={() => setStep(step + 1)} className="btn btn-primary !px-3.5 !py-1.5">{t('tutorial.next')}<ArrowRight size={14} aria-hidden /></button>
              : <button type="button" data-primary onClick={close} className="btn btn-primary !px-3.5 !py-1.5">{t('tutorial.done')}</button>}
          </div>
        </div>
      </dialog>
    </>
  );
}
