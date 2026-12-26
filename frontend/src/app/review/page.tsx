"use client";

import React, { Suspense } from "react";
import { UnifiedReviewPublish } from "@/components/review/UnifiedReviewPublish";

export default function ReviewQueuePage() {
  return (
    <Suspense fallback={<div className="text-[13px] text-studio-muted p-6">Loading Review &amp; Publish...</div>}>
      <UnifiedReviewPublish oauthReturnPath="/review" />
    </Suspense>
  );
}
