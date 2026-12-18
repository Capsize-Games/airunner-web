/**
 * indexHtmlBeacon tests — the UwUChat shell must load the first-party
 * stats beacon so usePageviewCount can call window.capsizeCount.
 *
 * Mutation test: remove the beacon <script> from client/index.html →
 * the uwuchat-site test FAILS. Regression: the 2026-12-07 redesign
 * shipped a shell without the beacon, and uwuchat recorded no hits
 * after 2026-12-08 while airunner.art kept counting.
 *
 * data-no-onload is required because PageviewCounter already counts
 * the initial route on mount; without it the beacon auto-counts on
 * DOMContentLoaded as well and every landing view double-counts.
 */
import { readFileSync } from "fs";
import * as path from "path";
import { describe, it, expect } from "vitest";

// Vitest runs with cwd = client/ (see the "test" script in package.json);
// jsdom rewrites import.meta.url to an http URL, so resolve from cwd.
const html = readFileSync(path.resolve(process.cwd(), "index.html"), "utf-8");

function beaconTag(): string {
  const match = html.match(/<script[^>]*capsize-count\.js[^>]*>/);
  return match ? match[0] : "";
}

describe("client/index.html stats beacon", () => {
  it("loads the capsize-count beacon for the uwuchat site", () => {
    const tag = beaconTag();
    expect(tag).not.toBe("");
    expect(tag).toContain('src="https://stats.capsize.online/capsize-count.js"');
    expect(tag).toContain('data-site="uwuchat"');
  });

  it("suppresses beacon auto-count so the route hook is the only counter", () => {
    expect(beaconTag()).toContain("data-no-onload");
  });

  it("loads the beacon over https only", () => {
    expect(beaconTag()).not.toContain('src="http://');
  });
});
