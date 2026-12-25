type Point = [number, number];

/** A transit-style path: straight runs joined by rounded corners. */
function track(points: Point[], radius = 22) {
  const [start, ...rest] = points;
  let d = `M${start.join(" ")}`;
  rest.forEach((point, i) => {
    const next = rest[i + 1];
    if (!next) {
      d += `L${point.join(" ")}`;
      return;
    }
    const before = i ? rest[i - 1] : start;
    const toward = (from: Point, to: Point): Point => {
      const [dx, dy] = [to[0] - from[0], to[1] - from[1]];
      const length = Math.hypot(dx, dy);
      const step = Math.min(radius, length / 2);
      return [from[0] + (dx / length) * step, from[1] + (dy / length) * step];
    };
    d += `L${toward(point, before).join(" ")}Q${point.join(" ")} ${toward(point, next).join(" ")}`;
  });
  return d;
}

const X = 24;
const STEP = 16;
const HEAD = 272;
const at = (i: number) => X + i * STEP;

/** Where each line starts, in the order the lines sit once they run side by side. */
const heads = [
  { text: "A subject you study", y: 26, line: 1 },
  { text: "A tool you use", y: 68, line: 7 },
  { text: "Something you enjoy", y: 110, line: 8 },
  { text: "A project you finished", y: 152, line: 6 },
  { text: "What friends ask you for", y: 194, line: 3 },
].map((head) => ({ ...head, colour: `var(--line-${head.line})` }));

/** Each stop sits across the lines that reach it. */
const stops = [
  { y: 296, lines: 5, title: "Your skills", note: "You confirm each one" },
  { y: 408, lines: 5, title: "Careers that use them", note: "With the source for every link" },
  { y: 580, lines: 3, title: "What to learn next", note: "Steps, hours and cost" },
];

function run(i: number, y: number): Point[] {
  const x = at(i);
  const start: Point[] = [
    [HEAD, y],
    [x + 24, y],
    [x, y + 24],
  ];
  // Two lines branch away after the second stop: skills usually lead to more than one place.
  if (i === 4) return [...start, [x, 442], [x + 36, 478], [500, 478]];
  if (i === 3) return [...start, [x, 458], [x + 36, 494], [500, 494]];
  return [...start, [x, 580]];
}

export function RouteMap() {
  return (
    <figure className="route-map">
      <svg viewBox="0 0 500 606" role="img" aria-labelledby="route-map-title">
        <title id="route-map-title">
          Things you can do run as lines through three stops: your skills, careers that use them,
          and what to learn next.
        </title>
        {heads.map(({ text, y, colour }, i) => (
          <path
            key={text}
            className="track"
            pathLength={1}
            d={track(run(i, y))}
            stroke={colour}
            style={{ animationDelay: `${i * 90}ms` }}
          />
        ))}
        {heads.map(({ text, y, colour }) => (
          <g key={text} className="head">
            <circle cx={HEAD} cy={y} r="8.5" stroke={colour} />
            <text x={HEAD + 22} y={y + 6}>
              {text}
            </text>
          </g>
        ))}
        {stops.map(({ y, lines, title, note }) => {
          const right = at(lines - 1) + 16;
          return (
            <g key={title} className="stop">
              <rect x={at(0) - 16} y={y - 16} width={right - at(0) + 16} height="32" rx="16" />
              <text className="stop-title" x={right + 20} y={y - 1}>
                {title}
              </text>
              <text className="stop-note" x={right + 20} y={y + 20}>
                {note}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
