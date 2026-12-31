import { useEffect, useRef } from "react";
import { ReviewTimer } from "./reviewTimer";

export default function useReviewTimer(key) {
  const timer = useRef(null);
  timer.current ??= new ReviewTimer();
  useEffect(() => {
    const current = timer.current;
    const update = () => current.setVisible(document.visibilityState === "visible");
    update();
    document.addEventListener("visibilitychange", update);
    return () => {
      document.removeEventListener("visibilitychange", update);
      current.focus(null);
    };
  }, []);
  useEffect(() => timer.current.focus(key), [key]);
  return timer.current;
}
