import type { ReactNode } from "react";

export function Problem({
  title,
  children,
  retry,
}: {
  title: string;
  children?: ReactNode;
  retry?: () => void;
}) {
  return (
    <div role="alert" className="notice error">
      <h2>{title}</h2>
      {typeof children === "string" ? <p>{children}</p> : children}
      {retry && (
        <div className="row">
          <button type="button" className="button small" onClick={retry}>
            Try again
          </button>
        </div>
      )}
    </div>
  );
}

export const Loading = ({ children }: { children: ReactNode }) => (
  <p role="status" className="loading">
    {children}
  </p>
);
