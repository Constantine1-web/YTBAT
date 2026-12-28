"use client";

import React from "react";
import { useParams } from "next/navigation";
import { NLEWorkspace } from "@/components/studio/NLEWorkspace";

export default function ProductionDetailPage() {
  const params = useParams<{ id: string }>();
  if (!params?.id) return null;
  return <NLEWorkspace productionId={params.id} />;
}
