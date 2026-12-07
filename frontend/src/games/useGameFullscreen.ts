import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

export function useGameFullscreen() {
  const [full, setFull] = useState(false);
  const [host] = useState(() => document.createElement("div"));
  const anchor = useRef<HTMLDivElement>(null);
  const shell = useRef<HTMLDivElement>(null);
  const native = useRef(false);

  useLayoutEffect(() => {
    anchor.current?.appendChild(host);
    return () => host.remove();
  }, [host]);
  useLayoutEffect(() => {
    host.className = full ? "game-portal game-portal-full" : "game-portal";
    if (!full) {
      anchor.current?.appendChild(host);
      return;
    }
    const root = document.documentElement;
    const bodyOverflow = document.body.style.overflow;
    const rootOverflow = root.style.overflow;
    if (anchor.current)
      anchor.current.style.minHeight = `${host.offsetHeight}px`;
    document.body.appendChild(host);
    document.body.style.overflow = "hidden";
    root.style.overflow = "hidden";
    const resize = () => {
      host.style.setProperty(
        "--game-height",
        `${window.visualViewport?.height || innerHeight}px`,
      );
      window.dispatchEvent(new Event("resize"));
    };
    resize();
    window.visualViewport?.addEventListener("resize", resize);
    return () => {
      document.body.style.overflow = bodyOverflow;
      root.style.overflow = rootOverflow;
      if (anchor.current) anchor.current.style.minHeight = "";
      window.visualViewport?.removeEventListener("resize", resize);
    };
  }, [full, host]);
  useEffect(() => {
    const change = () => {
      if (document.fullscreenElement === shell.current) {
        native.current = true;
        setFull(true);
      } else if (native.current) {
        native.current = false;
        setFull(false);
      }
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFull(false);
    };
    document.addEventListener("fullscreenchange", change);
    window.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("fullscreenchange", change);
      window.removeEventListener("keydown", escape);
    };
  }, []);
  const toggle = async () => {
    if (full) {
      if (document.fullscreenElement === shell.current)
        await document.exitFullscreen().catch(() => {});
      setFull(false);
      return;
    }
    // Move the existing portal without remounting Phaser, then use the gesture
    // for native fullscreen. CSS viewport mode also supports iOS/denied APIs.
    flushSync(() => setFull(true));
    try {
      await shell.current?.requestFullscreen?.({ navigationUI: "hide" });
    } catch {
      /* The viewport-sized portal remains fully usable. */
    }
  };
  return { full, toggle, host, anchor, shell };
}
