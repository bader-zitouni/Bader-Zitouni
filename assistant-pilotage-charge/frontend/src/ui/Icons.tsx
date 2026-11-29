import React from "react";

type IconProps = { size?: number; className?: string; style?: React.CSSProperties };

const base = (size = 16) => ({
  width: size, height: size, viewBox: "0 0 24 24",
  fill: "none", stroke: "currentColor", strokeWidth: 2,
  strokeLinecap: "round" as const, strokeLinejoin: "round" as const,
});

export const IconDashboard = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></svg>
);
export const IconBuilding = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><rect x="4" y="3" width="11" height="18" rx="1" /><rect x="15" y="8" width="5" height="13" rx="1" /><path d="M7 7h1M7 11h1M7 15h1M11 7h1M11 11h1M11 15h1M17 12h1M17 16h1" /></svg>
);
export const IconTeam = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><circle cx="9" cy="8" r="3" /><path d="M2 20c0-3.3 3.1-6 7-6s7 2.7 7 6" /><circle cx="17" cy="9" r="2.5" /><path d="M16 14.3c2.8.5 5 2.6 5 5.7" /></svg>
);
export const IconCalendarGrid = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><rect x="3" y="4" width="18" height="17" rx="2" /><path d="M3 9h18M8 2v4M16 2v4" /><path d="M7 13h2M11 13h2M15 13h2M7 17h2M11 17h2" /></svg>
);
export const IconAlert = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M10.6 3.5c.6-1 2.2-1 2.8 0l8.7 14.6c.6 1-.1 2.4-1.4 2.4H3.3c-1.3 0-2-1.3-1.4-2.4L10.6 3.5Z" /><path d="M12 9v5" /><circle cx="12" cy="17.5" r="0.9" fill="currentColor" stroke="none" /></svg>
);
export const IconSearch = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><circle cx="10.5" cy="10.5" r="6.5" /><path d="M20 20l-4.4-4.4" /></svg>
);
export const IconCheck = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M20 6L9 17l-5-5" /></svg>
);
export const IconClose = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M18 6L6 18M6 6l12 12" /></svg>
);
export const IconList = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M8 6h13M8 12h13M8 18h13" /><path d="M3 6h.01M3 12h.01M3 18h.01" /></svg>
);
export const IconTrend = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M3 17l6-6 4 4 8-9" /><path d="M15 6h6v6" /></svg>
);
export const IconBack = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M19 12H5M11 6l-6 6 6 6" /></svg>
);
export const IconArrowRight = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M5 12h14M13 6l6 6-6 6" /></svg>
);
export const IconArrowUp = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M12 19V5M6 11l6-6 6 6" /></svg>
);
export const IconArrowDown = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M12 5v14M18 13l-6 6-6-6" /></svg>
);
export const IconUpDown = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M8 9l4-5 4 5M8 15l4 5 4-5" /></svg>
);
export const IconMeeting = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><rect x="3" y="4" width="18" height="17" rx="2" /><path d="M3 9h18M8 2v4M16 2v4" /></svg>
);
export const IconClock = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3.5 2" /></svg>
);
export const IconCommit = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><circle cx="12" cy="12" r="3" /><path d="M2 12h7M15 12h7" /></svg>
);
export const IconTask = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><rect x="4" y="3" width="16" height="18" rx="2" /><path d="M8 8h8M8 12h8M8 16h5" /></svg>
);
export const IconFire = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M12 2c1 3-3 4-3 8a3 3 0 0 0 6 0c0-1-.5-1.5-1-2 1.5 1 3 3 3 5.5a5 5 0 0 1-10 0C7 9 12 7 12 2Z" /></svg>
);
export const IconActivity = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M3 12h4l2-8 4 16 2-8h6" /></svg>
);
export const IconMail = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></svg>
);
export const IconHex = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M12 2l8 4.6v10.8L12 22l-8-4.6V6.6L12 2Z" /></svg>
);
export const IconDiamond = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M12 3l7 9-7 9-7-9 7-9Z" /></svg>
);
export const IconStar = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style} fill="currentColor" stroke="none"><path d="M12 2.5l2.9 6.4 6.9.7-5.2 4.8 1.5 6.9L12 17.8l-6.1 3.5 1.5-6.9-5.2-4.8 6.9-.7L12 2.5Z" /></svg>
);
export const IconTrophy = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M8 4h8v5a4 4 0 0 1-8 0V4Z" /><path d="M8 5H4v1a4 4 0 0 0 4 4M16 5h4v1a4 4 0 0 1-4 4" /><path d="M12 13v3M9 20h6M10 16.5h4v3.5h-4z" /></svg>
);
export const IconMedal = ({ size, className, style, rank }: IconProps & { rank: 1 | 2 | 3 }) => {
  const color = rank === 1 ? "#d4af37" : rank === 2 ? "#9ca3af" : "#b45309";
  return (
    <svg {...base(size)} className={className} style={{ color, ...style }}>
      <circle cx="12" cy="14" r="7" fill="currentColor" stroke="none" opacity="0.18" />
      <circle cx="12" cy="14" r="7" />
      <path d="M9 8L6 2M15 8l3-6" />
      <text x="12" y="17.5" textAnchor="middle" fontSize="8" fontWeight="700" fill="currentColor" stroke="none">{rank}</text>
    </svg>
  );
};
export const IconIdea = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M9 18h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.5 10.9c.5.4.8 1 .8 1.6v.5h5.4v-.5c0-.6.3-1.2.8-1.6A6 6 0 0 0 12 3Z" /></svg>
);
export const IconTarget = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" fill="currentColor" stroke="none" /></svg>
);
export const IconChart = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M4 20V10M12 20V4M20 20v-7" /><path d="M2 20h20" /></svg>
);
export const IconTrash = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M4 7h16M9 7V4h6v3M6 7l1 13a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-13" /><path d="M10 11v6M14 11v6" /></svg>
);
export const IconSend = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M22 2L11 13" /><path d="M22 2l-7 20-4-9-9-4 20-7Z" /></svg>
);
export const IconHourglass = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M6 2h12M6 22h12" /><path d="M6 2c0 5 12 5 12 10s-12 5-12 10M18 2c0 5-12 5-12 10s12 5 12 10" opacity="0.9" /></svg>
);
export const IconUser = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><circle cx="12" cy="8" r="4" /><path d="M4 20c0-3.6 3.6-6.5 8-6.5s8 2.9 8 6.5" /></svg>
);
export const IconEdit = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5Z" /></svg>
);
export const IconWarning = ({ size, className, style }: IconProps) => (
  <svg {...base(size)} className={className} style={style}><path d="M10.6 3.5c.6-1 2.2-1 2.8 0l8.7 14.6c.6 1-.1 2.4-1.4 2.4H3.3c-1.3 0-2-1.3-1.4-2.4L10.6 3.5Z" /><path d="M12 9v5" /><circle cx="12" cy="17.5" r="0.9" fill="currentColor" stroke="none" /></svg>
);

// Assistant / ML marker — deliberately not a literal emoji: a circuit-node glyph
// used everywhere the UI needs to flag "machine-generated analysis".
export const IconAI = ({ size = 16, className, style }: IconProps) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} style={style}>
    <circle cx="12" cy="12" r="3.2" stroke="currentColor" strokeWidth="2" />
    <g stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3" />
      <path d="M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1" />
    </g>
    <circle cx="12" cy="2.5" r="1.1" fill="currentColor" stroke="none" />
    <circle cx="12" cy="21.5" r="1.1" fill="currentColor" stroke="none" />
    <circle cx="2.5" cy="12" r="1.1" fill="currentColor" stroke="none" />
    <circle cx="21.5" cy="12" r="1.1" fill="currentColor" stroke="none" />
  </svg>
);

export const StatusDot = ({ color, size = 9 }: { color: string; size?: number }) => (
  <span
    style={{
      display: "inline-block", width: size, height: size, borderRadius: "50%",
      background: color, boxShadow: `0 0 0 3px ${color}22`, flexShrink: 0,
    }}
  />
);
