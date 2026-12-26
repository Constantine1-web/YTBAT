"use client";

import React from "react";
import { Check } from "lucide-react";

const STEPS = [
  { id: 1, label: "Topic & Niche" },
  { id: 2, label: "Script & Facts" },
  { id: 3, label: "Auto-Produce" },
  { id: 4, label: "Preview & Fix" },
  { id: 5, label: "Review & Publish" },
];

export function WorkflowStepper({ currentStep }: { currentStep: number }) {
  return (
    <div className="studio-card px-4 py-3 flex items-center justify-between gap-2 overflow-x-auto">
      {STEPS.map((step, idx) => {
        const done = step.id < currentStep;
        const active = step.id === currentStep;
        return (
          <React.Fragment key={step.id}>
            <div className="flex items-center gap-2 shrink-0">
              <span
                className={`h-6 w-6 rounded-full text-[11px] font-bold flex items-center justify-center border transition-colors ${
                  done
                    ? "bg-[#142B24] text-[#42D6A0] border-[#264C3F]"
                    : active
                      ? "bg-[#211B3A] text-[#C7B8FF] border-[#8A6CFF]"
                      : "bg-studio-panel2 text-studio-subtle border-studio-border"
                }`}
              >
                {done ? <Check className="h-3.5 w-3.5" /> : step.id}
              </span>
              <span
                className={`text-[12px] font-medium whitespace-nowrap ${
                  active ? "text-studio-text" : done ? "text-[#83EDC3]" : "text-studio-muted"
                }`}
              >
                {step.label}
              </span>
            </div>
            {idx < STEPS.length - 1 && (
              <div
                className={`hidden sm:block flex-1 h-[1px] min-w-[16px] ${
                  done ? "bg-[#264C3F]" : "bg-studio-border"
                }`}
              />
            )}
          </React.Fragment>
        );
      })}
    </div>
  );
}
