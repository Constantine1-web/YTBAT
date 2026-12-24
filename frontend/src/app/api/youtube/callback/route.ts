import { NextRequest, NextResponse } from "next/server";

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const code = searchParams.get("code");
  const state = searchParams.get("state");
  const error = searchParams.get("error");
  const target = new URL("/publishing", request.url);

  if (code) {
    target.searchParams.set("oauth_code", code);
  }
  if (state) {
    target.searchParams.set("oauth_state", state);
  }
  if (error) {
    target.searchParams.set("oauth_error", error);
  }

  return NextResponse.redirect(target);
}
