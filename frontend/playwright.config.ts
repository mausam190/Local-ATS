import { defineConfig } from "@playwright/test";

const baseURL = process.env.ATS_SMOKE_URL ?? "http://127.0.0.1:8080";
export default defineConfig({ testDir: "./e2e", use: { baseURL } });
