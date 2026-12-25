/** Turns wicket alerts on and off in this browser. The server sends them, see public/sw.js. */
import { getPushKey, subscribe, unsubscribe } from "@/lib/api";

const KEY = "krikbuzz.alerts-until";

/** "home-screen": an iPhone only allows alerts for sites that were added to the Home Screen. */
export type Support = "yes" | "home-screen" | "no";

export function support(): Support {
  const iPhone = /iPhone|iPad/.test(navigator.userAgent) || isIPadAsMac();
  if ("serviceWorker" in navigator && "PushManager" in window && "Notification" in window)
    return window.isSecureContext ? "yes" : "no";
  return iPhone ? "home-screen" : "no";
}

/** iPads call themselves a Mac, but no Mac has a touch screen. */
const isIPadAsMac = () => /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1;

/** When the alerts end by themselves (a time in ms), or 0 if they are off. */
export function alertsUntil(): number {
  try {
    const until = Number(localStorage.getItem(KEY)) || 0;
    return until > Date.now() && Notification.permission === "granted" ? until : 0;
  } catch {
    return 0;
  }
}

function remember(until: number): void {
  try {
    localStorage.setItem(KEY, String(until));
  } catch {
    // Storage is blocked: the alerts work, but the button forgets it after a reload
  }
}

/** Has to start with a tap: browsers ignore a request for permission that comes by itself. */
export async function turnOn(matchId: string, token?: string): Promise<number> {
  const permission = await Notification.requestPermission();
  if (permission !== "granted")
    throw new Error(
      permission === "denied"
        ? "Notifications are blocked for this site. Allow them in your browser's settings."
        : "Alerts need your permission to show notifications.",
    );
  const { pushManager } = await navigator.serviceWorker.ready;
  const options = { userVisibleOnly: true, applicationServerKey: await getPushKey() };
  let subscription: PushSubscription;
  try {
    // Signed up with another key before (or not at all): start fresh
    subscription = await pushManager.subscribe(options).catch(async () => {
      await (await pushManager.getSubscription())?.unsubscribe();
      return pushManager.subscribe(options);
    });
  } catch {
    throw new Error("Your browser couldn't turn on notifications. Some browsers block them.");
  }
  const until = await subscribe(matchId, subscription.toJSON(), token);
  remember(until);
  return until;
}

export async function turnOff(): Promise<void> {
  remember(0);
  const { pushManager } = await navigator.serviceWorker.ready;
  const subscription = await pushManager.getSubscription();
  if (!subscription) return;
  await subscription.unsubscribe(); // from now on, nothing can arrive any more
  await unsubscribe(subscription.endpoint).catch(() => {}); // else the server notices it itself
}
