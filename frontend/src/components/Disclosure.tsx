import { useState, type ReactNode } from "react";

/** A closed section renders nothing until it is first opened, so no request starts early. */
export function Disclosure({
  title,
  note,
  children,
  open = false,
  className = "",
}: {
  title: ReactNode;
  note?: ReactNode;
  children: ReactNode;
  open?: boolean;
  className?: string;
}) {
  const [opened, setOpened] = useState(open);
  return (
    <details
      className={`disclosure ${className}`}
      open={open || undefined}
      onToggle={(event) => {
        if (event.target === event.currentTarget && event.currentTarget.open)
          setOpened(true);
      }}
    >
      <summary>
        {title}
        {note && <span>{note}</span>}
      </summary>
      {opened && <div className="disclosure-body">{children}</div>}
    </details>
  );
}
