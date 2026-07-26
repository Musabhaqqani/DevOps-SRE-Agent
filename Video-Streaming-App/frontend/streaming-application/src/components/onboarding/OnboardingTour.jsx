import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { TOUR_STEPS } from "./tourSteps";
import { ChevronRightIcon } from "../icons";

const SPOTLIGHT_PADDING = 8;
const VIEWPORT_MARGIN = 16;
const MAX_MEASURE_ATTEMPTS = 45;

// A step's target can exist twice in the DOM at once (the sidebar renders a
// desktop copy and a mobile-drawer copy) with only one actually visible —
// pick the first one with real layout size instead of whichever is first.
const findVisibleElement = (selector) => {
  const candidates = document.querySelectorAll(selector);
  for (const el of candidates) {
    const rect = el.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0) return el;
  }
  return null;
};

const OnboardingTour = ({ isOpen, resetToken, onClose, navigate, currentRoute }) => {
  const [stepIndex, setStepIndex] = useState(0);
  const [rect, setRect] = useState(null);
  const [targetMissing, setTargetMissing] = useState(false);
  const tooltipRef = useRef(null);
  const [tooltipPos, setTooltipPos] = useState(null);

  const step = TOUR_STEPS[stepIndex];
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === TOUR_STEPS.length - 1;

  useEffect(() => {
    if (isOpen) setStepIndex(0);
  }, [isOpen, resetToken]);

  // Navigate to the step's page before trying to measure its target.
  // `navigate`/`currentRoute` identity churns on unrelated App re-renders
  // (uploads/incidents polling) — keying only on the step avoids re-firing
  // this every poll tick.
  useEffect(() => {
    const current = TOUR_STEPS[stepIndex];
    if (isOpen && current.route && current.route !== currentRoute) {
      navigate(current.route);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, stepIndex]);

  useEffect(() => {
    if (!isOpen || !step.selector) {
      setRect(null);
      setTargetMissing(false);
      return undefined;
    }

    let cancelled = false;
    let frame = null;
    let attempts = 0;
    setTargetMissing(false);

    const measure = () => {
      if (cancelled) return;
      const el = findVisibleElement(step.selector);
      if (el) {
        el.scrollIntoView({ block: "center", behavior: "smooth" });
        window.requestAnimationFrame(() => {
          if (cancelled) return;
          const r = el.getBoundingClientRect();
          setRect({ top: r.top, left: r.left, width: r.width, height: r.height });
        });
      } else if (attempts < MAX_MEASURE_ATTEMPTS) {
        attempts += 1;
        frame = window.requestAnimationFrame(measure);
      } else {
        // Target never appeared (e.g. narrow viewport, mobile nav closed) —
        // fall back to a centered card rather than getting stuck.
        setRect(null);
        setTargetMissing(true);
      }
    };

    measure();

    const onReflow = () => {
      const el = findVisibleElement(step.selector);
      if (el) {
        const r = el.getBoundingClientRect();
        setRect({ top: r.top, left: r.left, width: r.width, height: r.height });
      }
    };
    window.addEventListener("scroll", onReflow, true);
    window.addEventListener("resize", onReflow);

    return () => {
      cancelled = true;
      if (frame) window.cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onReflow, true);
      window.removeEventListener("resize", onReflow);
    };
  }, [isOpen, step]);

  useLayoutEffect(() => {
    const tooltipEl = tooltipRef.current;
    if (!isOpen || !tooltipEl) return;

    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const tw = tooltipEl.offsetWidth;
    const th = tooltipEl.offsetHeight;

    if (!rect) {
      setTooltipPos({ top: (vh - th) / 2, left: (vw - tw) / 2 });
      return;
    }

    const placement = step.placement || "bottom";
    let top = 0;
    let left = 0;

    if (placement === "top") {
      top = rect.top - th - 16;
      left = rect.left + rect.width / 2 - tw / 2;
    } else if (placement === "left") {
      top = rect.top + rect.height / 2 - th / 2;
      left = rect.left - tw - 16;
    } else if (placement === "right") {
      top = rect.top + rect.height / 2 - th / 2;
      left = rect.left + rect.width + 16;
    } else {
      top = rect.top + rect.height + 16;
      left = rect.left + rect.width / 2 - tw / 2;
    }

    top = Math.min(Math.max(top, VIEWPORT_MARGIN), vh - th - VIEWPORT_MARGIN);
    left = Math.min(Math.max(left, VIEWPORT_MARGIN), vw - tw - VIEWPORT_MARGIN);

    setTooltipPos({ top, left });
  }, [isOpen, rect, step]);

  const handleNext = () => {
    if (isLast) {
      onClose();
    } else {
      setStepIndex((i) => i + 1);
    }
  };

  const handleBack = () => {
    if (!isFirst) setStepIndex((i) => i - 1);
  };

  useEffect(() => {
    if (!isOpen) return undefined;
    const onKeyDown = (event) => {
      if (event.key === "Escape") onClose();
      else if (event.key === "ArrowRight" || event.key === "Enter") handleNext();
      else if (event.key === "ArrowLeft") handleBack();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, stepIndex]);

  if (!isOpen) return null;

  const showSpotlight = !!rect && !targetMissing;

  return (
    <>
      <div
        className="fixed inset-0"
        style={{
          zIndex: 190,
          background: showSpotlight ? "transparent" : "rgba(2, 6, 23, 0.78)",
          backdropFilter: showSpotlight ? undefined : "blur(1px)",
        }}
      />

      {showSpotlight && (
        <div
          className="fixed rounded-2xl border-2 border-cyan-300/90"
          style={{
            zIndex: 195,
            top: rect.top - SPOTLIGHT_PADDING,
            left: rect.left - SPOTLIGHT_PADDING,
            width: rect.width + SPOTLIGHT_PADDING * 2,
            height: rect.height + SPOTLIGHT_PADDING * 2,
            boxShadow: "0 0 0 9999px rgba(2, 6, 23, 0.78), 0 0 24px rgba(34, 211, 238, 0.35)",
            pointerEvents: "none",
            transition: "top 0.2s ease, left 0.2s ease, width 0.2s ease, height 0.2s ease",
          }}
        />
      )}

      <div
        ref={tooltipRef}
        role="dialog"
        aria-modal="true"
        aria-label={step.title}
        className="fixed w-[min(340px,calc(100vw-32px))] rounded-2xl border border-white/10 bg-slate-900 p-5 shadow-2xl shadow-slate-950/60"
        style={{
          zIndex: 210,
          top: tooltipPos ? tooltipPos.top : -9999,
          left: tooltipPos ? tooltipPos.left : -9999,
          visibility: tooltipPos ? "visible" : "hidden",
        }}
      >
        <div className="flex items-center justify-between text-xs font-medium uppercase tracking-[0.2em] text-slate-500">
          <span>
            Step {stepIndex + 1} of {TOUR_STEPS.length}
          </span>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-500 transition hover:text-slate-300"
          >
            Skip tour
          </button>
        </div>

        <h3 className="mt-2.5 text-lg font-semibold text-white">{step.title}</h3>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-300">{step.body}</p>

        <div className="mt-4 flex items-center justify-between gap-2">
          <div className="flex gap-1.5">
            {TOUR_STEPS.map((s, index) => (
              <span
                key={s.id}
                className={`h-1.5 w-1.5 rounded-full transition-colors ${
                  index === stepIndex ? "bg-cyan-300" : "bg-white/15"
                }`}
              />
            ))}
          </div>

          <div className="flex items-center gap-2">
            {!isFirst && (
              <button
                type="button"
                onClick={handleBack}
                className="rounded-full border border-white/10 px-3.5 py-1.5 text-sm font-medium text-slate-300 transition hover:border-white/20 hover:text-white"
              >
                Back
              </button>
            )}
            <button
              type="button"
              onClick={handleNext}
              className="flex items-center gap-1 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3.5 py-1.5 text-sm font-medium text-cyan-200 transition hover:bg-cyan-500/20"
            >
              {isLast ? "Finish" : "Next"}
              {!isLast && <ChevronRightIcon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>
      </div>
    </>
  );
};

export default OnboardingTour;
