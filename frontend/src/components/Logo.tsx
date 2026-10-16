import { useId } from 'react'

/**
 * ReportX mark: an X drawn as a small graph. One stroke runs over the other, and each end is a node,
 * which is the idea of the product (evidence connected into a picture). The strokes draw themselves in
 * once on load (see .logo-* in motion.css); nothing animates for people who prefer reduced motion.
 */
export function LogoMark({ size = 34, animate = true }: { size?: number; animate?: boolean }) {
  const id = useId().replace(/:/g, '')
  const grad = `rx-g-${id}`
  return (
    <svg className={`logo-mark${animate ? ' logo-animate' : ''}`} width={size} height={size} viewBox="0 0 32 32" aria-hidden focusable="false">
      <defs>
        <linearGradient id={grad} x1="6" y1="4" x2="27" y2="28" gradientUnits="userSpaceOnUse">
          <stop stopColor="#5ef0d6" /><stop offset="1" stopColor="#5aa2ff" />
        </linearGradient>
      </defs>
      <rect className="logo-tile" width="32" height="32" rx="9" />
      <rect className="logo-rim" x=".75" y=".75" width="30.5" height="30.5" rx="8.25" fill="none" strokeWidth="1.5" />
      <g fill="none" stroke={`url(#${grad})`} strokeWidth="2.6" strokeLinecap="round">
        <path className="logo-stroke s1" pathLength={1} d="M9.5 9.5 22.5 22.5" />
        <path className="logo-stroke s2" pathLength={1} d="M22.5 9.5 18 14M14 18l-4.5 4.5" />
      </g>
      <g className="logo-nodes" stroke={`url(#${grad})`} strokeWidth="2">
        <circle className="n1" cx="9.5" cy="9.5" r="2.3" /><circle className="n2" cx="22.5" cy="9.5" r="2.3" />
        <circle className="n3" cx="9.5" cy="22.5" r="2.3" /><circle className="n4" cx="22.5" cy="22.5" r="2.3" />
      </g>
    </svg>
  )
}

export function Brand({ small }: { small?: boolean }) {
  return (
    <>
      <div className="brand-mark"><LogoMark size={small ? 28 : 36} /></div>
      <div className="brand-word">Report<span>X</span><small>SECURITY WORKSPACE</small></div>
    </>
  )
}
