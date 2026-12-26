import { useId, type ReactNode } from "react";
import s from "./layouts.module.css";

const colors = ["#4653f7", "#f56435", "#15736d", "#963cec", "#bb3e32", "#dc9b07"];
export function Stamp({ n }: { n: number }) {
  return (
    <span className={s.stamp} style={{ color: colors[n] }}>
      <svg viewBox="0 0 40 40" fill="currentColor" aria-hidden="true">
        {
          [
            <g fill="none" stroke="currentColor" strokeWidth="3" transform="rotate(-36 20 20)">
              <ellipse cx="20" cy="20" rx="19" ry="8" />
              <circle cx="20" cy="20" r="13" />
            </g>,
            <path d="M4 5h32L25 16H4zm0 14h22L4 38z" />,
            <path d="M1 33 17 5l7 12-4 7-3-5-8 14zm16 0 11-19 11 19z" />,
            <path
              d="M4 19h7l5-12 6 25 6-17 3 4h5"
              stroke="currentColor"
              strokeWidth="4"
              fill="none"
              strokeLinecap="round"
              strokeLinejoin="round"
            />,
            <path d="M3 4h11v32H3zm14 16L26 4h12L27 20l11 16H26z" />,
            <g>
              {[0, 60, 120].map((x) => (
                <ellipse key={x} cx="20" cy="20" rx="6" ry="19" transform={`rotate(${x} 20 20)`} />
              ))}
              <circle cx="20" cy="20" r="4" fill="white" />
            </g>,
          ][n]
        }
      </svg>
    </span>
  );
}
const times = <T,>(count: number, fn: (index: number) => T) => Array.from({ length: count }, (_, i) => fn(i));
export function Art({ n }: { n: number }) {
  const id = "paint" + useId().replace(/[^a-zA-Z0-9]/g, "");
  const grad = (key: string, colors: string[], vertical = false) => (
    <linearGradient id={id + key} x2={vertical ? "0%" : "100%"} y2={vertical ? "100%" : "0%"}>
      {colors.map((color, i) => (
        <stop key={i} offset={i / (colors.length - 1)} stopColor={color} />
      ))}
    </linearGradient>
  );
  const ink = (k: string) => "url(#" + id + k + ")";
  let image: ReactNode;
  if (n === 0)
    image = (
      <>
        {grad("s", ["#2531c7", "#738aff", "#d6edff"])}
        {grad("b", ["#071876", "#2434dc", "#a5d9ff", "#f2f9ff", "#5b67ff", "#280797"], true)}
        <rect width="600" height="270" fill={ink("s")} />
        <g transform="translate(300 140) rotate(-24)">
          {times(48, (i) => (
            <ellipse
              key={i}
              cx={(i - 24) * 7.4}
              cy={Math.sin(i / 10) * 36}
              rx="104"
              ry="132"
              transform={"rotate(" + (i * 3.6 - 92) + " " + (i - 24) * 7.4 + " 0)"}
              stroke={ink("b")}
              strokeWidth="14"
              fill="none"
            />
          ))}
        </g>
      </>
    );
  if (n === 1)
    image = (
      <>
        {grad("s", ["#ff975b", "#ff5021", "#ff7043"])}
        <rect width="600" height="270" fill={ink("s")} />
        <g transform="translate(318 144) rotate(-13)">
          {times(18, (i) => (
            <path
              key={i}
              d="M28 0 241 -20 222 30 24 11Z"
              transform={"rotate(" + i * 20 + ")"}
              fill={i % 3 ? "#201716" : "#ffcf9b"}
            />
          ))}
        </g>
      </>
    );
  if (n === 2)
    image = (
      <>
        {grad("s", ["#75c7c1", "#ffe7b2", "#ffa07c"], true)}
        <rect width="600" height="270" fill={ink("s")} />
        <circle cx="405" cy="100" r="68" fill="#fff8ce" />
        {["#88aba0", "#4f918c", "#276665", "#0a4246", "#062632"].map((fill, i) => (
          <path
            key={i}
            fill={fill}
            d={
              "M0 " +
              (90 + i * 35) +
              times(
                61,
                (j) =>
                  " L" +
                  j * 10 +
                  " " +
                  (116 +
                    i * 35 +
                    Math.sin(j / 6 + i * 3) * 33 +
                    Math.sin(j / 3 + i * 8) * 13 +
                    Math.cos(j * 9) * 4 +
                    Math.sin(j * 19) * 4),
              ).join("") +
              "V280H0Z"
            }
          />
        ))}
      </>
    );
  if (n === 3)
    image = (
      <>
        {grad("s", ["#161129", "#45136c", "#19072f"])}
        {grad("b", ["#765eff", "#ffc1f2", "#ac66ff", "#ff70cf", "#926cff"])}
        <rect width="600" height="270" fill={ink("s")} />
        {times(55, (i) => (
          <path
            key={i}
            fill="none"
            strokeWidth="1.9"
            stroke={ink("b")}
            d={`M-10 ${i * 4 + 83} C125 ${-330 + i * 14} 175 ${385 - i * 3} 300 ${232 - i * 2.6} S420 ${i * 6 - 150} 630 ${285 - i * 3}`}
          />
        ))}
      </>
    );
  if (n === 4)
    image = (
      <>
        <rect width="600" height="270" fill="#f7dcb6" />
        <circle cx="176" cy="98" r="75" fill="#dc4833" />
        <path d="M0 160h142a105 105 0 0 1 105 105v5H0Z" fill="#e78a62" />
        <path d="M220 275V162a142 142 0 1 1 284 0v113" fill="#842f25" />
        {times(13, (i) => (
          <path
            key={i}
            d={`M${234 + i * 8} 275V162a${128 - i * 8} ${128 - i * 8} 0 0 1 ${256 - i * 16} 0V275`}
            stroke="#fcc698"
            strokeWidth="3"
            fill="none"
          />
        ))}
        <path d="M390 270a230 205 0 0 1 230-205v205" fill="#243735" />
      </>
    );
  if (n === 5)
    image = (
      <>
        <rect width="600" height="270" fill="#ffe063" />
        {(
          [
            [88, 65, 1.3, "#ffa32c"],
            [299, 160, 1.1, "#fff9df"],
            [540, 75, 1.25, "#ff9130"],
            [52, 290, 1, "#283522"],
            [490, 285, 0.85, "#fff9df"],
          ] as const
        ).map(([x, y, r, c], j) => (
          <g key={j} transform={`translate(${x} ${y}) scale(${r})`}>
            {times(10, (i) => (
              <ellipse key={i} cy="-66" rx="29" ry="58" fill={c} transform={"rotate(" + i * 36 + ")"} />
            ))}
            <circle r="33" fill="#312429" />
          </g>
        ))}
      </>
    );
  return (
    <svg
      aria-hidden="true"
      className={s.art}
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 600 270"
      preserveAspectRatio="xMidYMid slice"
    >
      {image}
    </svg>
  );
}

// The catalogue shares the lab's ribbon, with no dependency on experimental assets.
export function SilkBanner({ title }: { title: string }) {
  const id = useId();
  const colors = ["#fff3e5", "#ffccb9", "#f3aacc", "#9b5998", "#ffbad6", "#fff6dc"];
  return (
    <div className={s.silk}>
      <h1>
        <svg aria-hidden="true" viewBox="-22 -22 44 44" fill="currentColor">
          {[0, 90, 180, 270].map(angle => (
            <path key={angle} transform={`rotate(${angle})`} d="M0 0 Q-21 0 -20 -14 Q-19 -22 -9 -17 Q-2 -13 0 0" />
          ))}
        </svg>
        Silk
      </h1>
      <span>{title}</span>
      <svg viewBox="0 0 600 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            {colors.map((color, i) => <stop key={color} offset={i / (colors.length - 1)} stopColor={color} />)}
          </linearGradient>
        </defs>
        <g transform="translate(302 147) rotate(-26)" stroke="white" strokeWidth="1.2" strokeOpacity=".58" fill={`url(#${id})`}>
          {Array.from({ length: 52 }, (_, i) => (
            <rect key={i} x={-270 + i * 7} y="-120" width="180" height="246" rx="85"
              transform={`rotate(${(68 * Math.sin(i * .113)).toFixed(4)} ${-180 + 7 * i} 0)`} />
          ))}
        </g>
      </svg>
    </div>
  );
}
