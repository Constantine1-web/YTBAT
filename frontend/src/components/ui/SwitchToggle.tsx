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
      className={`relative inline-flex h-[24px] w-[42px] shrink-0 items-center rounded-full border transition-colors focus:outline-none focus:ring-2 focus:ring-studio-accent/50 disabled:opacity-50 ${
        checked ? "border-[#8A6CFF]/60 bg-[#7B5CF0]" : "border-[#3A3550] bg-[#242133]"
      }`}
    >
      <span
        className={`inline-block h-[16px] w-[16px] transform rounded-full bg-white shadow transition-transform ${
          checked ? "translate-x-[21px]" : "translate-x-[3px]"
        }`}
      />
    </button>
  );
}
