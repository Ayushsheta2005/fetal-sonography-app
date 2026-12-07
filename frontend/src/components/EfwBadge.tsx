// EFW size badge based on the FMF EFW centile for the scan's GA
// (computed server-side in GET /db/reports: <10th SGA, >90th LGA, else AGA).

export type EfwCategory = 'SGA' | 'AGA' | 'LGA'

export const EFW_COLORS: Record<EfwCategory, string> = { SGA: '#f87171', AGA: '#34d399', LGA: '#fbbf24' }

export function centileLabel(c: number) {
  if (c < 1) return '<1st'
  if (c > 99) return '>99th'
  const n = Math.round(c)
  const suffix = n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th'
  return `${n}${suffix}`
}

interface Props {
  efw: number | null
  centile?: number | null
  category?: EfwCategory | null
  size?: 'sm' | 'md'
}

export default function EfwBadge({ efw, centile, category, size = 'md' }: Props) {
  const fontSize = size === 'sm' ? 10 : 11
  const padding = size === 'sm' ? '2px 8px' : '3px 10px'
  if (!efw) return size === 'sm' ? null : <span style={{ fontSize, color: '#475569' }}>EFW: —</span>

  if (!category || centile == null) {
    return (
      <span title="FMF EFW centile is only defined from 21w 3d onwards"
        style={{ background: '#94a3b822', border: '1px solid #94a3b855', color: '#94a3b8', padding, borderRadius: 12, fontSize, fontWeight: 600 }}>
        {Math.round(efw)}g · centile n/a
      </span>
    )
  }

  const color = EFW_COLORS[category]
  return (
    <span title={`FMF EFW centile for GA: ${centile}`}
      style={{ background: `${color}22`, border: `1px solid ${color}55`, color, padding, borderRadius: 12, fontSize, fontWeight: 700 }}>
      {category} · {Math.round(efw)}g · {centileLabel(centile)}
    </span>
  )
}
