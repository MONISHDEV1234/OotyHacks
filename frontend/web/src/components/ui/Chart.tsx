import { ChartLine, Table2 } from 'lucide-react';
import type { EChartsCoreOption, EChartsType } from 'echarts/core';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { INK } from '@/lib/buckets';
import { reducedMotion, useSeen } from '@/lib/hooks';

export const axis = (o: Record<string, unknown> = {}) => ({
  axisLine: { lineStyle: { color: INK.axis } }, axisTick: { show: false }, axisLabel: { color: INK.ink2, fontSize: 12 },
  splitLine: { lineStyle: { color: INK.hairline } }, nameTextStyle: { color: INK.ink2, fontSize: 12 }, ...o,
});

/** ECharts wrapper with the table view required by doc 03 §6. */
export function Chart({ option, height = 240, label, table, toggle = 'right-4 top-4', onReady }: {
  option: EChartsCoreOption; height?: number; label: string; table?: { head: string[]; rows: (string | number)[][] };
  toggle?: string; // where the Table button sits in the panel around the chart (the nearest positioned element)
  onReady?: (chart: EChartsType) => void;
}) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | null>(null);
  const [asTable, setAsTable] = useState(false);
  const [figure, seen] = useSeen<HTMLElement>(); // the lines draw when the chart is on screen, not before
  const { t } = useTranslation();
  const ready = useRef(onReady);
  ready.current = onReady;

  const latest = useRef(option);
  latest.current = option;
  const apply = (c: EChartsType) => c.setOption({ animation: !reducedMotion(), animationDuration: 900, textStyle: { fontFamily: 'Schibsted Grotesk Variable', color: INK.ink2 }, ...latest.current,
    tooltip: { backgroundColor: INK.surface3, borderWidth: 0, padding: [8, 12], extraCssText: 'border-radius:10px;box-shadow:0 12px 32px -8px rgb(0 0 0/.6)', textStyle: { color: INK.ink1, fontSize: 13 }, axisPointer: { lineStyle: { color: INK.axis }, shadowStyle: { color: INK.ink1, opacity: 0.04 } }, ...(latest.current.tooltip as object | undefined) } }, { notMerge: true });

  useEffect(() => {
    if (asTable || !seen) return;
    let gone = false;
    let ro: ResizeObserver | undefined;
    void import('./echarts').then(({ init }) => {
      if (gone || !el.current) return;
      const c = init(el.current);
      chart.current = c;
      apply(c);
      ready.current?.(c);
      ro = new ResizeObserver(() => c.resize());
      ro.observe(el.current);
    });
    return () => { gone = true; ro?.disconnect(); chart.current?.dispose(); chart.current = null; };
  }, [asTable, seen]);

  useEffect(() => { if (chart.current) apply(chart.current); }, [option]);

  return (
    <figure ref={figure} className="m-0">
      {table && <button className={`btn btn-quiet btn-sm absolute z-10 ${toggle}`} aria-pressed={asTable} onClick={() => setAsTable((v) => !v)}>{asTable ? <ChartLine size={14} aria-hidden /> : <Table2 size={14} aria-hidden />}<span className="max-sm:sr-only">{asTable ? t('chart.chart') : t('chart.table')}</span></button>}
      {asTable && table ? <Table {...table} height={height} /> : <div ref={el} style={{ height }} role="img" aria-label={label} />}
    </figure>
  );
}

function Table({ head, rows, height }: { head: string[]; rows: (string | number)[][]; height: number }): ReactNode {
  return (
    <div className="overflow-auto" style={{ height }}>
      <table className="w-full text-left text-sm tabular-nums">
        <thead><tr>{head.map((h) => <th key={h} className="border-b border-axis py-1.5 pr-3 font-medium text-ink-2">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className="border-b border-hairline py-1.5 pr-3">{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}
