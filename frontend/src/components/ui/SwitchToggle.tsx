"use client";

import React from "react";

interface SwitchToggleProps {
  checked: boolean;
  disabled?: boolean;
  ariaLabel: string;
  onChange: () => void;
}

export function SwitchToggle({ checked, disabled = false, ariaLabel, onChange }: SwitchToggleProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={ariaLabel}
      disabled={disabled}
      onClick={onChange}
      className={`relative inline-flex h-[22px] w-[40px] shrink-0 items-center rounded-full border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent/60 disabled:opacity-50 disabled:cursor-not-allowed ${
        checked
          ? "border-studio-accent/60 bg-studio-accent"
          : "border-studio-borderStrong bg-studio-elevated"
      }`}
    >
      <span
        className={`inline-block h-[16px] w-[16px] transform rounded-full shadow transition-transform ${
          checked ? "translate-x-[20px] bg-[#0D0E13]" : "translate-x-[2px] bg-studio-text"
        }`}
      />
    </button>
  );
}
