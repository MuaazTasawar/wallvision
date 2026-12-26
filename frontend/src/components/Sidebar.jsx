const NAV_ITEMS = [
  { key: 'dashboard', label: 'Dashboard', icon: 'M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z' },
  { key: 'live', label: 'Live pipeline', icon: 'M2 12h4l3-8 5 16 3-8h5' },
  { key: 'dataset', label: 'Upload', icon: 'M12 16V4M7 9l5-5 5 5M4 20h16' },
]

export default function Sidebar({ active }) {
  return (
    <aside className="lg:w-[210px] shrink-0 flex flex-wrap lg:flex-col items-center lg:items-stretch gap-3 lg:gap-6 px-4 lg:pr-0 pt-4 lg:py-6">
      <div className="flex items-center gap-2 lg:px-2">
        <span className="logo" aria-hidden="true">W</span>
        <span className="font-semibold text-[0.95rem]">WallVision</span>
      </div>

      <nav aria-label="Views" className="flex lg:flex-col gap-1">
        {NAV_ITEMS.map((item) => (
          <a
            key={item.key}
            href={`#${item.key}`}
            className={`nav-item ${active === item.key ? 'active' : ''}`}
            aria-current={active === item.key ? 'page' : undefined}
          >
            <svg
              width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true"
            >
              <path d={item.icon} />
            </svg>
            {item.label}
          </a>
        ))}
      </nav>

      <p className="dim hidden lg:block mt-auto px-2 text-[0.72rem] leading-relaxed">
        For education and research. Not a medical device.
      </p>
    </aside>
  )
}
