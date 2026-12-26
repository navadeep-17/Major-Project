import { useEffect, useId, useRef, useState, type ReactNode } from "react";

export interface Option<T> {
  key: string;
  value: T;
  label: string;
  detail?: ReactNode;
  disabled?: boolean;
}

/** A text box with server suggestions. Follows the ARIA combobox pattern with a listbox popup. */
export function Combobox<T>({
  label,
  hint,
  placeholder,
  text,
  onText,
  search,
  onPick,
  pickOnEnter,
  onRaw,
  onPasteList,
  inputRef,
  name,
  maxLength = 120,
}: {
  label: ReactNode;
  hint?: ReactNode;
  placeholder?: string;
  text: string;
  onText: (text: string) => void;
  search: (text: string, signal: AbortSignal) => Promise<Option<T>[]>;
  onPick: (value: T) => void;
  /** Enter picks this option straight away. Otherwise Enter moves into the list. */
  pickOnEnter?: (option: Option<T>) => boolean;
  /** Enter after a search that found nothing. A search that failed is tried again instead. */
  onRaw?: (text: string) => void;
  onPasteList?: (text: string) => void;
  inputRef?: React.RefObject<HTMLInputElement | null>;
  name?: string;
  maxLength?: number;
}) {
  const id = useId();
  const own = useRef<HTMLInputElement>(null);
  const input = inputRef ?? own;
  const list = useRef<HTMLUListElement>(null);
  const [options, setOptions] = useState<Option<T>[]>([]);
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(-1);
  const [state, setState] = useState<"idle" | "searching" | "ready" | "failed">("idle");
  const [attempt, setAttempt] = useState(0);
  const enterWaiting = useRef(false);
  const latest = useRef(search);
  latest.current = search;
  // Only a keystroke starts a lookup. Text set by the page (a quick pick) also counts.
  const query = text.trim();

  useEffect(() => {
    setOptions([]);
    setAt(-1);
    // Enter answered the earlier words. More typing means the student isn't done.
    enterWaiting.current = false;
    if (!query) {
      setState("idle");
      setOpen(false);
      return;
    }
    setState("searching");
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const found = await latest.current(query, controller.signal);
        if (controller.signal.aborted) return;
        setOptions(found);
        setState("ready");
        setOpen(document.activeElement === input.current);
        if (enterWaiting.current) enter(found);
      } catch {
        if (!controller.signal.aborted) setState("failed");
      } finally {
        enterWaiting.current = false;
      }
    }, 160);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, attempt]);

  useEffect(() => {
    list.current?.children[at]?.scrollIntoView({ block: "nearest" });
  }, [at]);

  function pick(option: Option<T> | undefined) {
    if (!option || option.disabled) return;
    setOpen(false);
    setAt(-1);
    onPick(option.value);
  }
  function enter(found: Option<T>[]) {
    const direct = found.find((o) => !o.disabled && pickOnEnter?.(o));
    if (direct) pick(direct);
    else if (found.length) {
      setOpen(true);
      setAt(found.findIndex((o) => !o.disabled));
    } else if (query) onRaw?.(query);
  }
  function move(step: number) {
    if (!options.length) return;
    setOpen(true);
    setAt((current) => {
      let next = current;
      for (let i = 0; i < options.length; i++) {
        next = (next + step + options.length) % options.length;
        if (current < 0 && step < 0 && i === 0) next = options.length - 1;
        if (!options[next].disabled) return next;
      }
      return current;
    });
  }

  const expanded = open && options.length > 0;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {hint && <small id={id + "-hint"}>{hint}</small>}
      <div className="combobox">
        <input
          ref={input}
          id={id}
          name={name}
          type="text"
          role="combobox"
          aria-expanded={expanded}
          aria-controls={id + "-list"}
          aria-autocomplete="list"
          aria-activedescendant={expanded && at >= 0 ? `${id}-${at}` : undefined}
          aria-describedby={hint ? id + "-hint" : undefined}
          autoComplete="off"
          autoCapitalize="off"
          spellCheck={false}
          enterKeyHint="search"
          maxLength={maxLength}
          placeholder={placeholder}
          value={text}
          onChange={(event) => onText(event.target.value)}
          onPaste={(event) => {
            const pasted = event.clipboardData.getData("text");
            if (onPasteList && /[,\n;•]/.test(pasted.trim())) {
              event.preventDefault();
              onPasteList(pasted);
            }
          }}
          onFocus={() => options.length && setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              move(event.key === "ArrowDown" ? 1 : -1);
            } else if (event.key === "Escape") {
              if (open) event.preventDefault();
              setOpen(false);
              setAt(-1);
            } else if (event.key === "Enter") {
              event.preventDefault();
              if (expanded && at >= 0) pick(options[at]);
              else if (state === "searching") enterWaiting.current = !!query;
              else if (state === "failed") setAttempt((n) => n + 1);
              else enter(options);
            }
          }}
        />
        <ul ref={list} id={id + "-list"} role="listbox" className="combobox-list" aria-label="Suggestions" hidden={!expanded}>
          {options.map((option, i) => (
            <li
              key={option.key}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === at}
              aria-disabled={option.disabled || undefined}
              onMouseMove={() => !option.disabled && setAt(i)}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => pick(option)}
            >
              <strong>{option.label}</strong>
              {option.detail && <small>{option.detail}</small>}
            </li>
          ))}
        </ul>
      </div>
      <span role="status" className={state === "failed" ? "hint" : "sr-only"}>
        {state === "searching"
          ? "Searching"
          : state === "ready"
            ? options.length
              ? `${options.length} suggestions. Use the arrow keys to choose.`
              : "No suggestions"
            : state === "failed"
              ? "Suggestions aren’t working right now. Type the full name, or press Enter to try again."
              : ""}
      </span>
    </div>
  );
}
