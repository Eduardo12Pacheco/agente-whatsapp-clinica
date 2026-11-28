const RING_SIZE = 36;
const RING_STROKE = 3;
const FIVE_MINUTES = 5 * 60 * 1000;

/** Circular SLA countdown shared by approvals and the simulator (T31/WP-6). */
export function CountdownRing({
  remaining,
  total,
  testId = "approval-countdown-ring",
}: {
  remaining: number;
  total: number;
  testId?: string;
}) {
  const radius = (RING_SIZE - RING_STROKE) / 2;
  const circumference = 2 * Math.PI * radius;
  const ratio = total > 0 ? Math.max(0, Math.min(1, remaining / total)) : 0;
  const urgent = remaining > 0 && remaining < FIVE_MINUTES;
  return (
    <svg
      width={RING_SIZE}
      height={RING_SIZE}
      viewBox={`0 0 ${RING_SIZE} ${RING_SIZE}`}
      data-testid={testId}
      aria-hidden="true"
      className="shrink-0"
    >
      <circle
        cx={RING_SIZE / 2}
        cy={RING_SIZE / 2}
        r={radius}
        fill="none"
        stroke="var(--surface-2)"
        strokeWidth={RING_STROKE}
      />
      <circle
        cx={RING_SIZE / 2}
        cy={RING_SIZE / 2}
        r={radius}
        fill="none"
        stroke={urgent ? "var(--danger)" : "var(--accent)"}
        strokeWidth={RING_STROKE}
        strokeLinecap="round"
        strokeDasharray={circumference}
        strokeDashoffset={circumference * (1 - ratio)}
        transform={`rotate(-90 ${RING_SIZE / 2} ${RING_SIZE / 2})`}
      />
    </svg>
  );
}
