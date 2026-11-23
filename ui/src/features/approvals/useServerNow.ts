import { useEffect, useState } from "react";

import { useClock } from "@/api/queries";

/**
 * Server clock offset derived from `GET /clock`, ticked locally every second so
 * approval countdowns follow the demo/frozen clock and never the host wall clock.
 * Returns epoch milliseconds (0 until the first server clock response).
 */
export function useServerNow(): number {
  const clock = useClock();
  const [serverNow, setServerNow] = useState(0);

  useEffect(() => {
    if (!clock.data?.now) return undefined;
    const offset = new Date(clock.data.now).getTime() - Date.now();
    const update = () => setServerNow(Date.now() + offset);
    // The countdown needs an immediate value and then one tick per second.
    update();
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [clock.data?.now]);

  return serverNow;
}
