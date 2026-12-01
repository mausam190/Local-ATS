import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { App } from "./App";

test("renders an application heading", () => {
  expect(renderToStaticMarkup(<App />)).toContain("<h1>Recruiting ATS</h1>");
});
