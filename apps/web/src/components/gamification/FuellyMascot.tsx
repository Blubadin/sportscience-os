"use client";

export type FlameState =
  | "UNLIT"
  | "IGNITED"
  | "BLAZING"
  | "AT_RISK"
  | "FROZEN"
  | "EXTINGUISHED";

interface FuellyMascotProps {
  state: FlameState;
  size?: number;
  className?: string;
}

/**
 * Custom clean flat-vector SVG mascot ("Fuelly") strictly aligned to
 * SPORTSCIENCE OS Design Tokens (#101C2B, #1C9D91, #E6A23C, #8492A6, #E6F5F3).
 */
export function FuellyMascot({
  state,
  size = 56,
  className = "",
}: FuellyMascotProps) {
  const animClass =
    state === "BLAZING"
      ? "animate-bounce"
      : state === "IGNITED"
        ? "animate-pulse"
        : state === "AT_RISK"
          ? "animate-pulse"
          : "";

  const outerFill =
    state === "BLAZING"
      ? "#1C9D91"
      : state === "IGNITED"
        ? "#E6A23C"
        : state === "AT_RISK"
          ? "#F0B96B"
          : state === "FROZEN"
            ? "#1C9D91"
            : "#8492A6";

  const innerFill =
    state === "BLAZING"
      ? "#E6F5F3"
      : state === "IGNITED"
        ? "#FDF6EC"
        : state === "AT_RISK"
          ? "#FDF6EC"
          : state === "FROZEN"
            ? "#E6F5F3"
            : "#CBD5E1";

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      role="img"
      aria-label={`Fuelly mascot state: ${state}`}
      className={`${animClass} ${className}`}
    >
      {/* Crystal Freeze Shield */}
      {state === "FROZEN" && (
        <path
          d="M32 6L52 15V31C52 43.5 43.5 53.5 32 58C20.5 53.5 12 43.5 12 31V15L32 6Z"
          fill="#E6F5F3"
          stroke="#1C9D91"
          strokeWidth="2.5"
        />
      )}

      {/* Gentle puff of smoke when extinguished */}
      {state === "EXTINGUISHED" && (
        <g opacity="0.55">
          <circle cx="28" cy="18" r="4" fill="#8492A6" />
          <circle cx="36" cy="14" r="5" fill="#94A3B8" />
          <circle cx="31" cy="24" r="3" fill="#CBD5E1" />
        </g>
      )}

      {/* Flame Silhouette */}
      {state === "EXTINGUISHED" ? (
        <ellipse cx="32" cy="46" rx="14" ry="8" fill="#526071" />
      ) : (
        <path
          d={
            state === "AT_RISK"
              ? "M32 18C32 18 44 29 44 40C44 47.2 38.6 52 32 52C25.4 52 20 47.2 20 40C20 33.5 24 27.5 26.5 24.5C27 28 29.5 29.5 29.5 29.5C29.5 25 32 18 32 18Z"
              : state === "UNLIT"
                ? "M32 22C32 22 43 32 43 42C43 48.2 38.1 52 32 52C25.9 52 21 48.2 21 42C21 35 27 28 32 22Z"
                : "M32 9C32 9 48 23 48 38C48 47.5 40.8 54 32 54C23.2 54 16 47.5 16 38C16 29.5 21.5 22 25 18C25 22.5 28 25 28 25C27.5 18.5 32 9 32 9Z"
          }
          fill={outerFill}
        />
      )}

      {/* Warm Inner Core */}
      {state !== "EXTINGUISHED" && (
        <path
          d={
            state === "UNLIT" || state === "AT_RISK"
              ? "M32 32C32 32 38 38 38 43C38 46.8 35.3 49 32 49C28.7 49 26 46.8 26 43C26 39 29.5 35 32 32Z"
              : "M32 24C32 24 41 33 41 41C41 46.5 37 50 32 50C27 50 23 46.5 23 41C23 34.5 28.5 28 32 24Z"
          }
          fill={innerFill}
        />
      )}

      {/* Athlete Headband on BLAZING Hot Streak */}
      {state === "BLAZING" && (
        <g>
          <rect x="20" y="29" width="24" height="5" rx="2.5" fill="#101C2B" />
          <path d="M44 30.5L51 28L49 32.5L44 33Z" fill="#101C2B" />
        </g>
      )}

      {/* Eyes & Expression */}
      {state === "UNLIT" && (
        <g stroke="#101C2B" strokeWidth="2" strokeLinecap="round">
          <path d="M26 41H30" />
          <path d="M34 41H38" />
          <circle cx="32" cy="45" r="1.2" fill="#101C2B" stroke="none" />
        </g>
      )}

      {(state === "IGNITED" || state === "BLAZING") && (
        <g>
          <circle cx="27" cy="40" r="2.2" fill="#101C2B" />
          <circle cx="37" cy="40" r="2.2" fill="#101C2B" />
          <path
            d="M28 45C29.2 46.8 34.8 46.8 36 45"
            stroke="#101C2B"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </g>
      )}

      {state === "AT_RISK" && (
        <g>
          <circle cx="27" cy="40" r="2" fill="#101C2B" />
          <circle cx="37" cy="40" r="2" fill="#101C2B" />
          <path
            d="M28.5 46C30 44.5 34 44.5 35.5 46"
            stroke="#101C2B"
            strokeWidth="2"
            strokeLinecap="round"
          />
          {/* Sweat drop */}
          <path
            d="M44 26C44 26 47 30 47 31.8C47 33.4 45.7 34.6 44 34.6C42.3 34.6 41 33.4 41 31.8C41 30 44 26 44 26Z"
            fill="#1C9D91"
          />
        </g>
      )}

      {state === "FROZEN" && (
        <g>
          <circle cx="27" cy="40" r="1.8" fill="#101C2B" />
          <circle cx="37" cy="40" r="1.8" fill="#101C2B" />
          <path
            d="M29 45H35"
            stroke="#101C2B"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </g>
      )}

      {state === "EXTINGUISHED" && (
        <g>
          <circle cx="27" cy="45" r="1.5" fill="#FDF6EC" />
          <circle cx="37" cy="45" r="1.5" fill="#FDF6EC" />
          <circle cx="32" cy="48.5" r="1.2" fill="#E6A23C" />
        </g>
      )}
    </svg>
  );
}
