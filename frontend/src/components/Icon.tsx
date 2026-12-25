const paths = {
  // Two lines crossing at an interchange: the product mark.
  mark: (
    <>
      <path d="M3 5h5l8 14h5" />
      <path d="M3 19h5l8-14h5" />
      <circle cx="12" cy="12" r="3.4" fill="var(--signal)" />
    </>
  ),
  person: (
    <>
      <circle cx="12" cy="8" r="3.5" />
      <path d="M5 20.5a7 7 0 0 1 14 0" />
    </>
  ),
  close: <path d="m6 6 12 12M6 18 18 6" />,
  check: <path d="m5 12.5 4.5 4.5L19 7" />,
  back: <path d="M20 12H5m6-6-6 6 6 6" />,
  file: <path d="M6 3h8l4 4v14H6zM14 3v4h4M12 18v-6m-2.5 2.5L12 12l2.5 2.5" />,
  external: <path d="M10 5H5v14h14v-5M14 4h6v6M20 4l-9 9" />,
};

export function Icon({ name, size = 20 }: { name: keyof typeof paths; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={name === "mark" ? 2.6 : 2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
}
